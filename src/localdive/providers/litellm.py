"""Models reached through the LiteLLM SDK: a provider's own API, or a LiteLLM proxy."""

import math
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from types import ModuleType
from typing import Any

import httpx

from localdive import ledger
from localdive.config import redact_text
from localdive.interfaces import BrainReply
from localdive.providers.openai_compat import (
    IDLE_SECONDS,
    ModelEvent,
    ProviderError,
    _ask_for_json,
    json_text,
    model_error,
    on_loopback,
    strip_reasoning,
    token_table,
)

# LiteLLM sends its ollama routes here when no api_base is set.
_OLLAMA_URL = "http://localhost:11434"


def _litellm() -> ModuleType:
    try:
        import litellm
    except ImportError as exc:
        raise ProviderError(
            "The litellm runtime needs the LiteLLM SDK, which is not installed.",
            "missing",
            "Install it with: pip install 'localdive[litellm]'",
        ) from exc
    # Its help banner would land in the middle of localdive's own error output.
    litellm.suppress_debug_info = True
    return litellm


def _route(
    model: str, api_base: str | None, api_key: str | None, provider: str | None = None
) -> tuple[str, str, str | None, str | None]:
    """(model name, provider, api key, address) as LiteLLM resolves them for one call."""
    litellm = _litellm()
    try:
        name, provider, key, base = litellm.get_llm_provider(
            model, custom_llm_provider=provider, api_base=api_base, api_key=api_key
        )
    except litellm.BadRequestError as exc:
        raise ProviderError(
            f"LiteLLM does not know which provider serves {model}.",
            "invalid",
            "Name the provider in front of the model, e.g. ollama_chat/qwen3-vl:8b.",
        ) from exc
    if base is None and provider in {"ollama", "ollama_chat"}:
        base = _OLLAMA_URL
    return name, provider, key, base


def runs_here(model: str, api_base: str | None = None, api_key: str | None = None) -> bool:
    """Whether what the model is sent stays on this machine, as far as LiteLLM's route shows.

    A LiteLLM proxy on this machine may forward to a cloud provider, so its own model list
    decides: every deployment behind the name has to be on this machine too.
    """
    name, provider, key, base = _route(model, api_base, api_key)
    if provider == "litellm_proxy" and base is not None and on_loopback(base, name):
        return _proxy_runs_here(base, name, key)
    return _on_this_machine(provider, name, base)


def _on_this_machine(provider: str, name: str, base: str | None) -> bool:
    # A proxy behind the proxy would need its own key to show where it sends the model.
    return provider != "litellm_proxy" and base is not None and on_loopback(base, name)


def _proxy_runs_here(base: str, model: str, api_key: str | None) -> bool:
    root = base.rstrip("/").removesuffix("/v1")
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else None
    try:
        response = httpx.get(f"{root}/v1/model/info", headers=headers, timeout=5.0)
        response.raise_for_status()
        entries = response.json()["data"]
        deployments = [
            entry["litellm_params"]
            for entry in entries
            if isinstance(entry, dict) and entry.get("model_name") == model
        ]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return False
    return bool(deployments) and all(_deployment_runs_here(item) for item in deployments)


def _deployment_runs_here(params: Any) -> bool:
    model = params.get("model") if isinstance(params, dict) else None
    if not isinstance(model, str):
        return False
    try:
        name, provider, _, base = _route(
            model, params.get("api_base"), None, params.get("custom_llm_provider")
        )
    except ProviderError:
        return False
    return _on_this_machine(provider, name, base)


def _caused_by(exc: BaseException, kinds: tuple[type[BaseException], ...]) -> bool:
    """LiteLLM reports a refused connection as a server error, with the real one as cause."""
    seen: BaseException | None = exc
    while seen is not None:
        if isinstance(seen, kinds):
            return True
        seen = seen.__cause__ or seen.__context__
    return False


class LiteLLMBrain:
    """One model through LiteLLM. model names the provider, e.g. anthropic/claude-sonnet-4-5."""

    def __init__(
        self,
        model: str,
        *,
        role: str = "brain",
        api_base: str | None = None,
        api_key: str | None = None,
        secrets: Iterable[str] = (),
        vision: bool = True,
        timeout: float = 60.0,
        load_timeout: float = 600.0,
        on_event: ModelEvent | None = None,
    ) -> None:
        self._litellm = _litellm()
        _, self._provider, _, base = _route(model, api_base, api_key)
        self.model = model
        self.role = role
        self.api_base = api_base
        self.api_key = api_key
        self.vision = vision
        self.timeout = timeout
        self.load_timeout = load_timeout
        self._server = f"the model server at {base}" if base else f"the {self._provider} API"
        self._on_event = on_event
        self._last_answer = -math.inf
        self._schema = True
        self._secrets = sorted(
            {s.strip() for s in [api_key or "", *secrets] if s.strip()}, key=len, reverse=True
        )

    def runs_here(self) -> bool:
        return runs_here(self.model, self.api_base, self.api_key)

    def load(self) -> float:
        """Make the provider load the model. Returns the seconds it took, 0 when it was ready."""
        if time.monotonic() - self._last_answer < IDLE_SECONDS:
            return 0.0
        self._emit("loading")
        started = time.monotonic()
        with self._errors(f"loading {self.model}", self.load_timeout):
            # A local server loads on demand, so the shortest possible answer proves it is ready.
            self._complete([{"role": "user", "content": "Hi"}], 1, timeout=self.load_timeout)
        seconds = time.monotonic() - started
        self._emit("ready", seconds)
        return seconds

    def step(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> BrainReply:
        self.load()
        fields: dict[str, Any] = {"tools": tools, "tool_choice": "auto"} if tools else {}
        if schema is not None:
            response_format = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            }
            if self._schema and self._litellm.supports_response_schema(model=self.model):
                fields["response_format"] = response_format
            else:
                messages = _ask_for_json(messages, response_format)
        started = time.monotonic()
        with self._errors(f"waiting for {self.model} to answer", self.timeout):
            try:
                response = self._complete(messages, max_tokens, **fields)
            except self._litellm.BadRequestError as exc:
                too_long = isinstance(exc, self._litellm.ContextWindowExceededError)
                if "response_format" not in fields or too_long:
                    raise
                # Providers take different parts of JSON Schema in strict mode. A schema one
                # refuses becomes an instruction from then on, as OpenAICompatBrain does it.
                self._schema = False
                fields.pop("response_format")
                messages = _ask_for_json(messages, response_format)
                response = self._complete(messages, max_tokens, **fields)
            data = response.model_dump()
            ledger.note_usage(data)
            message = data["choices"][0]["message"]
            content = strip_reasoning(message.get("content") or "")
            if schema is not None:
                content = json_text(content)
            tool_calls = message.get("tool_calls") or []
        self._emit("call", time.monotonic() - started)
        return BrainReply(content=content or None, tool_calls=tool_calls, raw=data)

    def first_token(self, prompt: list[dict[str, Any]] | str) -> dict[str, float]:
        """Log probabilities of the likeliest first tokens, empty when the provider has none.

        A string is sent as it is, without the chat template of the model.
        """
        self.load()
        started = time.monotonic()
        with self._errors(f"waiting for {self.model} to answer", self.timeout):
            if isinstance(prompt, str):
                response = self._litellm.text_completion(
                    model=self.model,
                    prompt=prompt,
                    temperature=0,
                    max_tokens=1,
                    logprobs=20,
                    api_base=self.api_base,
                    api_key=self.api_key,
                    timeout=self.timeout,
                    drop_params=True,
                )
            else:
                response = self._complete(prompt, 1, logprobs=True, top_logprobs=20)
            data = response.model_dump()
            ledger.note_usage(data)
            table = token_table(data["choices"][0].get("logprobs"))
        self._emit("call", time.monotonic() - started)
        return table

    def stream(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Iterator[str]:
        """Yield the text of the answer while it is written."""
        self.load()
        fields: dict[str, Any] = {"tools": tools, "tool_choice": "auto"} if tools else {}
        started = time.monotonic()
        with self._errors(f"waiting for {self.model} to answer", self.timeout):
            for chunk in self._complete(messages, None, stream=True, **fields):
                if chunk.choices and (content := chunk.choices[0].delta.content):
                    yield content
        self._emit("call", time.monotonic() - started)

    def _complete(
        self,
        messages: list[dict[str, Any]],
        max_tokens: int | None,
        timeout: float | None = None,
        **fields: Any,
    ) -> Any:
        # drop_params leaves out what a provider does not take, such as logprobs on Anthropic.
        # A proxy only knows the real model, so it is asked to drop them itself.
        if self._provider == "litellm_proxy":
            fields["extra_body"] = {"drop_params": True}
        response = self._litellm.completion(
            model=self.model,
            messages=messages,
            temperature=0,
            max_tokens=max_tokens or 1024,
            # Answer without hidden reasoning, like the other runtimes. Reasoning models also
            # take temperature 0 only with reasoning off.
            reasoning_effort="none",
            api_base=self.api_base,
            api_key=self.api_key,
            timeout=timeout or self.timeout,
            drop_params=True,
            **fields,
        )
        self._last_answer = time.monotonic()
        return response

    def _emit(self, phase: str, seconds: float = 0.0) -> None:
        if self._on_event is not None:
            self._on_event(
                {"role": self.role, "model": self.model, "phase": phase, "seconds": seconds}
            )

    @contextmanager
    def _errors(self, doing: str, limit: float) -> Iterator[None]:
        import openai  # LiteLLM raises subclasses of the OpenAI SDK's errors for every provider.

        try:
            try:
                yield
            except openai.APIError as exc:
                raise self._api_error(exc, doing, limit) from exc
            except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                raise ProviderError(
                    f"Got an unusable answer from {self._server} while {doing}: {exc}",
                    "invalid",
                    "Try again. If it repeats, check the model name and base_url.",
                ) from exc
        except ProviderError as err:
            if not self._secrets:
                raise
            raise ProviderError(
                redact_text(str(err), self._secrets), err.kind, redact_text(err.fix, self._secrets)
            ) from err.__cause__

    def _api_error(self, exc: Exception, doing: str, limit: float) -> ProviderError:
        litellm = self._litellm
        detail = str(getattr(exc, "message", exc))
        if isinstance(exc, litellm.APIConnectionError) or _caused_by(
            exc, (httpx.ConnectError, httpx.ConnectTimeout)
        ):
            return ProviderError(
                f"Cannot connect to {self._server}: {detail}",
                "unreachable",
                "Start it, or set base_url if it runs on another address.",
            )
        if isinstance(exc, litellm.Timeout):
            return ProviderError(
                f"Waited longer than {limit:g} seconds for {self._server} while {doing}.",
                "timeout",
                f"Try again, or set a larger timeout for the {self.role}.",
            )
        if isinstance(exc, litellm.AuthenticationError):
            return ProviderError(
                f"The API key of the {self.role} was rejected by {self._server}.",
                "error",
                f"Check api_key_env or api_key for the {self.role} in the configuration.",
            )
        if isinstance(exc, litellm.PermissionDeniedError):
            return ProviderError(
                f"The request of the {self.role} was refused by {self._server}: {detail}",
                "error",
                "The API key may be valid, but it is not allowed to use this model.",
            )
        if isinstance(exc, litellm.RateLimitError):
            return ProviderError(
                f"{self.model} is over its rate limit or quota at {self._server}: {detail}",
                "error",
                "Wait a minute and try again, or raise the limit with the provider.",
            )
        if isinstance(exc, litellm.NotFoundError):
            return ProviderError(
                f"{self.model} is not available at {self._server}: {detail}",
                "missing",
                f"Check the model name of the {self.role}.",
            )
        status = getattr(exc, "status_code", None)
        return model_error(
            detail, self.model, self.role, f"HTTP {status}" if status else "an error"
        )
