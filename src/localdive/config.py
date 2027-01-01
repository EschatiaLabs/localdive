import json
import math
import os
import re
import sys
from collections.abc import Iterable
from copy import deepcopy
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import tomli_w
from platformdirs import user_config_dir

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROLES = ("brain", "eyes", "decider", "stt", "tts")
# Enough for a screenshot, or for a plan with a long list of controls. Larger sizes cost memory:
# qwen3.5:4b needs 3.7 GB with 8,192 tokens and 5.6 GB with 32,768.
CONTEXTS = {"brain": 8192, "decider": 8192, "eyes": 4096}
INPUT_GAIN_DB_RANGE = (-12.0, 24.0)
VAD_THRESHOLD_RANGE = (0.05, 0.95)

_DEFAULTS: dict[str, Any] = {
    "profile": "balanced",
    # 0: follow the monitor under the cursor; 1..N: pin capture and grounding to that monitor.
    "monitor": 0,
    "max_side": 1280,
    "max_steps": 25,
    # Seconds a task may run before no further step starts. 0: no time limit.
    "max_seconds": 0,
    # Actions a task may do on the computer, also those that need no model. 0: no limit.
    "max_actions": 0,
    # 1: one action per model turn; 2: let the LLM planner also propose the next action.
    "lookahead_steps": 1,
    "planner": "decision",
    "act_min_confidence": 0.6,
    "cursor_speed": 0.2,
    # Pause when the user moves the mouse during a task, then resume once still.
    "takeover": True,
    # Direct accessibility actions (AT-SPI2 DoAction/EditableText/Value):
    # "auto", "always", "turbo", or "off".
    "a11y_actions": "auto",
    "dry_run": False,
    # Time every stage of a task and write the spans to the action log.
    "ledger": True,
    "allow_risky": False,
    # Show model thoughts next to the pointer. Off by default: thoughts may repeat private text.
    "show_thoughts": False,
    # Keep a line per finished task and remind a local language model of the last ones.
    "task_history": False,
    # Empty: the language of the system.
    "language": "",
    # Free text of the user that every plan and answer follows.
    "instructions": "",
    # Pinned model names surfaced at the top of Settings model dropdowns.
    "favorite_models": [],
    "listen": {
        "mode": "always",
        # A phrase such as "hey computer": always-on listening then waits for it. Empty: off.
        "wake_word": "",
        "barge_in": "auto",
        "partial_transcripts": True,
        "partial_interval": 0.6,
        "input_device": "",
        "agc": False,
        "input_gain_db": 0.0,
        "vad_threshold": 0.5,
        "echo_cancellation": True,
    },
    "reply": {
        "voice": True,
        "output_device": "",
    },
    "hotkeys": {
        "push_to_talk": "ctrl+alt+space",
        "text_box": "ctrl+alt+l",
        "stop": "escape escape",
    },
}

_HOSTED: dict[str, dict[str, Any]] = {
    "hf": {
        "base_url": "https://router.huggingface.co/v1",
        "api_key_env": "HF_TOKEN",
        "brain": "Qwen/Qwen3.5-9B",
        "eyes": "Qwen/Qwen3-VL-8B-Instruct",
        "decider": "Qwen/Qwen3.5-9B",
    },
    "ollama": {
        "base_url": "https://ollama.com/v1",
        "api_key_env": "OLLAMA_API_KEY",
        "brain": "gemma4:31b",
        "eyes": "gemma4:31b",
        "decider": "gemma4:31b",
    },
}


def config_path() -> Path:
    return Path(user_config_dir("localdive")) / "config.toml"


@lru_cache(maxsize=1)
def _profile_data() -> dict[str, Any]:
    resource = files("localdive").joinpath("models.toml")
    with resource.open("rb") as handle:
        return tomllib.load(handle)


def available_profiles() -> dict[str, Any]:
    return {
        name: deepcopy(profile)
        for name, profile in _profile_data().items()
        if name not in {"deciders", "voice"}
    }


def available_deciders() -> dict[str, Any]:
    return deepcopy(_profile_data().get("deciders", {}))


COPILOT_POLICIES_URL = (
    "https://docs.github.com/en/copilot/how-tos/manage-your-account/manage-policies"
)


def _uses_copilot(config: dict[str, Any]) -> bool:
    if config.get("hosted") == "copilot":
        return True
    for role in ("brain", "eyes", "decider"):
        section = config.get(role)
        if isinstance(section, dict) and str(section.get("runtime") or "").strip() == "copilot":
            return True
    return False


def hosted_config(
    name: str, current_config: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Return the hosted test preset without reading or storing its API key."""
    if name == "copilot":
        config = (
            deepcopy(current_config)
            if current_config is not None
            else profile_config("balanced")
        )
        try:
            fallback_profile = profile_config(str(config.get("profile") or "balanced"))
        except ValueError:
            fallback_profile = profile_config("balanced")
        # Keep an explicit supported decider; otherwise use this profile's local default.
        if current_config is not None and current_config.get("decider"):
            local_decider = resolve_decider(current_config)
        else:
            local_decider = resolve_decider(fallback_profile)
        if local_decider.get("runtime") == "copilot":
            local_decider = resolve_decider(fallback_profile)
        config.update(hosted="copilot", hosted_consent=True)
        config["brain"] = {"runtime": "copilot", "model": "auto", "vision": True}
        config["eyes"] = {
            "runtime": "copilot",
            "model": "auto",
            "adapter": "generic-json",
            "vision": True,
        }
        config["decider"] = local_decider
        return config
    try:
        preset = _HOSTED[name]
    except KeyError as error:
        raise ValueError("hosted must be hf, ollama, or copilot") from error
    config = profile_config("balanced")
    shared = {
        "runtime": "openai",
        "base_url": preset["base_url"],
        "api_key_env": preset["api_key_env"],
    }
    config.update(hosted=name, hosted_consent=True)
    config["brain"] = {**shared, "model": preset["brain"], "vision": True}
    config["eyes"] = {
        **shared,
        "model": preset["eyes"],
        "adapter": "generic-json",
        "vision": True,
    }
    config["decider"] = {**shared, "model": preset["decider"]}
    if current_config is not None:
        for key, value in current_config.items():
            if key not in {"profile", "brain", "eyes", "decider", "hosted", "hosted_consent"}:
                config[key] = deepcopy(value)
    return config


def hosted_host(config: dict[str, Any]) -> str | None:
    """Return the remote host when the configuration is a hosted test preset."""
    if _uses_copilot(config):
        return "GitHub Copilot"
    if not config.get("hosted"):
        return None
    base_url = str(config.get("brain", {}).get("base_url") or "")
    return urlsplit(base_url).hostname or base_url or "the configured provider"


def hosted_consent_warning(config: dict[str, Any]) -> str:
    """Return the confirmation warning shown before saving a hosted preset."""
    host = hosted_host(config) or "the configured provider"
    if _uses_copilot(config):
        return (
            f"Hosted test mode sends screen captures and typed text to {host}. "
            "On personal plans, GitHub may train on what you send unless you turn that off "
            f"in your Copilot settings ({COPILOT_POLICIES_URL}). "
            "The aim of localdive is fully local. Continue?"
        )
    return (
        f"Hosted test mode sends screen captures and typed text to {host}. "
        "The aim of localdive is fully local. Continue?"
    )


def hosted_banner(config: dict[str, Any]) -> str | None:
    host = hosted_host(config)
    if host is None:
        return None
    if _uses_copilot(config):
        return (
            f"hosted test mode: screen captures go to {host} "
            "(on personal plans, review your GitHub Copilot data-use settings); "
            "the aim of localdive is fully local"
        )
    return f"hosted test mode: screen captures go to {host}; the aim of localdive is fully local"


def require_hosted_consent(config: dict[str, Any]) -> None:
    """Refuse hosted inference unless setup or the caller recorded explicit consent."""
    if not config.get("hosted") and not _uses_copilot(config):
        return
    saved = config.get("hosted_consent") is True
    environment = os.environ.get("LOCALDIVE_HOSTED_CONSENT") == "1"
    if not saved and not environment:
        if _uses_copilot(config):
            raise ValueError(
                "GitHub Copilot mode sends screenshots and typed text to GitHub (on personal "
                f"plans, GitHub may train on them unless turned off: {COPILOT_POLICIES_URL}). "
                "Consent is required. Fix: set LOCALDIVE_HOSTED_CONSENT=1 or run "
                "'localdive setup --hosted copilot --yes'."
            )
        hosted_name = str(config.get("hosted") or "hf")
        raise ValueError(
            "Hosted test mode needs consent. Fix: set LOCALDIVE_HOSTED_CONSENT=1 or run "
            f"'localdive setup --hosted {hosted_name} --yes'."
        )


def available_voice_presets() -> dict[str, Any]:
    return deepcopy(_profile_data().get("voice", {}))


def normalize_language(language: object) -> str:
    """Normalize a config language tag such as ``de-DE`` or ``tr_TR.UTF-8`` to its base code."""
    raw = str(language or "").strip()
    if not raw:
        return ""
    cleaned = raw.split(".", 1)[0].split("@", 1)[0].replace("_", "-").casefold()
    if cleaned in {"auto", "multi", "multilingual"}:
        return "auto"
    return cleaned.split("-", 1)[0]


def resolve_voice(config: dict[str, Any]) -> dict[str, str]:
    """Select the sherpa-onnx STT and TTS registry keys for ``language`` and explicit overrides.

    Empty or ``en`` keeps the fast English defaults. Any other language (or ``auto``) switches to
    multilingual models (light for the ``tiny`` profile and accurate for larger profiles) unless
    ``listen.model`` or ``reply.model`` overrides a role explicitly.
    """
    from localdive.voice import models as voice_models

    language = normalize_language(config.get("language"))
    listen = config.get("listen") or {}
    reply = config.get("reply") or {}
    presets = available_voice_presets()
    stt_presets = presets.get("stt", {})
    tts_presets = presets.get("tts", {})

    light_stt = str(
        stt_presets.get("light", {}).get("model", voice_models.DEFAULT_STT_MULTILINGUAL_LIGHT)
    )
    accurate_stt = str(
        stt_presets.get("accurate", {}).get("model", voice_models.DEFAULT_STT_MULTILINGUAL_ACCURATE)
    )
    fallback_stt = str(
        stt_presets.get("accurate", {}).get(
            "fallback", voice_models.DEFAULT_STT_MULTILINGUAL_FALLBACK
        )
    )
    multilingual_tts = str(
        tts_presets.get("multilingual", {}).get("model", voice_models.DEFAULT_TTS_MULTILINGUAL)
    )

    def _accurate_stt_for(lang: str) -> str:
        if lang in {"zh", "yue"}:
            return voice_models.DEFAULT_STT_MULTILINGUAL
        accurate_langs = set(voice_models.get(accurate_stt).languages.split())
        if lang in {"", "auto"} or lang in accurate_langs:
            return accurate_stt
        return fallback_stt

    explicit_stt = str(listen.get("model") or "").strip()
    if explicit_stt == "light":
        stt_key = light_stt
    elif explicit_stt == "accurate":
        stt_key = _accurate_stt_for(language)
    elif explicit_stt:
        stt_key = explicit_stt
    elif language in {"", "en"}:
        stt_key = voice_models.DEFAULT_STT
    elif str(config.get("profile") or "") == "tiny":
        stt_key = light_stt
    else:
        stt_key = _accurate_stt_for(language)

    explicit_tts = str(reply.get("model") or "").strip()
    if explicit_tts == "multilingual":
        tts_key = multilingual_tts
    elif explicit_tts == "light":
        tts_key = voice_models.DEFAULT_TTS_LIGHT
    elif explicit_tts:
        tts_key = explicit_tts
    elif language in {"", "en"}:
        tts_key = voice_models.DEFAULT_TTS
    else:
        tts_langs = set(voice_models.get(multilingual_tts).languages.split())
        tts_key = multilingual_tts if language in tts_langs else voice_models.DEFAULT_TTS

    return {"language": language, "stt": stt_key, "tts": tts_key}


def resolve_decider(config: dict[str, Any]) -> dict[str, Any]:
    """The decider's settings. Without its own it is the brain, so no second model is loaded."""
    selected = config.get("decider") or {}
    brain = config.get("brain", {})
    runtime = str(brain.get("runtime", "ollama"))
    if isinstance(selected, str):
        settings = available_deciders().get(selected, {"model": selected})
        if runtime != "ollama" and selected in available_deciders():
            settings["model"] = model_stem(settings["model"])
        settings["runtime"] = runtime
    else:
        catalog = available_deciders()
        model = selected.get("model")
        entry = catalog.get(model) or next(
            (settings for settings in catalog.values() if settings.get("model") == model), {}
        )
        settings = {**deepcopy(entry), **deepcopy(selected)}
        settings.setdefault("runtime", runtime)
    if settings["runtime"] == runtime:
        if not settings.get("model"):
            settings = {**_connection(brain), "vision": brain.get("vision", True), **settings}
            settings["model"] = brain.get("model")
        else:
            settings = {**_connection(brain), **settings}
    return settings


def _connection(settings: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "base_url",
        "api_key",
        "api_key_env",
        "prefer_ipv4",
        "timeout",
        "load_timeout",
        "context",
    )
    return {key: settings[key] for key in keys if key in settings}


def configured_secrets(config: dict[str, Any]) -> list[str]:
    """Collect literal api_key values and resolved api_key_env values from a configuration."""
    found: set[str] = set()

    def walk(node: Any) -> None:
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            if isinstance(value, dict):
                walk(value)
            elif key == "api_key" and isinstance(value, str) and value.strip():
                found.add(value.strip())
            elif key == "api_key_env" and isinstance(value, str) and value.strip():
                env_val = os.environ.get(value.strip(), "").strip()
                if env_val:
                    found.add(env_val)

    walk(config)
    return sorted(found, key=len, reverse=True)


def _percent_char_regex(ch: str) -> str:
    """Match the UTF-8 percent-encoded bytes of a single character case-insensitively."""
    encoded = quote(ch, safe="")
    parts: list[str] = []
    for i in range(0, len(encoded), 3):
        hex_pair = encoded[i + 1 : i + 3]
        pair = "".join(f"[{c.lower()}{c.upper()}]" if c.isalpha() else c for c in hex_pair)
        parts.append(f"%{pair}")
    return "".join(parts)


def _secret_pattern(secret: str) -> re.Pattern[str]:
    """Compile a whole-token pattern matching raw, JSON-escaped and percent-encoded secret forms."""
    pieces: list[str] = []
    for ch in secret:
        alts = [re.escape(ch)]
        if ch == "/":
            alts.append(re.escape(r"\/"))
        json_escaped = json.dumps(ch)[1:-1]
        if json_escaped != ch and re.escape(json_escaped) not in alts:
            alts.append(re.escape(json_escaped))
        if not (ch.isascii() and ch.isalnum()):
            alts.append(_percent_char_regex(ch))
            if ch == " ":
                alts.append(re.escape("+"))
        pieces.append(alts[0] if len(alts) == 1 else f"(?:{'|'.join(alts)})")
    left = r"(?<!\w)" if (secret[0].isalnum() or secret[0] == "_") else ""
    right = r"(?!\w)" if (secret[-1].isalnum() or secret[-1] == "_") else r"(?:(?<=[^\w])|(?!\w))"
    return re.compile(f"{left}{''.join(pieces)}{right}")


def redact_text(text: str, secrets: Iterable[str]) -> str:
    """Replace whole-token raw, JSON-escaped and percent-encoded secret occurrences with '***'."""
    ordered = sorted(
        {secret.strip() for secret in secrets if isinstance(secret, str) and secret.strip()},
        key=len,
        reverse=True,
    )
    for secret in ordered:
        text = _secret_pattern(secret).sub("***", text)
    return text


def redact_secrets(config: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of a configuration with literal API keys masked for display."""
    redacted: dict[str, Any] = {}
    for key, value in config.items():
        if isinstance(value, dict):
            redacted[key] = redact_secrets(value)
        elif key == "api_key" and isinstance(value, str) and value.strip():
            redacted[key] = "***"
        else:
            redacted[key] = deepcopy(value)
    return redacted


def resolve_model(config: dict[str, Any], role: str) -> dict[str, Any]:
    """Everything needed to call the model of a role: brain, eyes or decider.

    Roles that share a model share its context size too, because a server loads a model again
    when the size changes.
    """
    roles = {"brain": config.get("brain", {}), "decider": resolve_decider(config)}
    roles["eyes"] = config.get("eyes") or roles["brain"]
    sizes = {name: int(roles[name].get("context", CONTEXTS[name])) for name in roles}

    def identity(name: str) -> tuple[Any, ...]:
        settings = roles[name]
        runtime = settings.get("runtime", "ollama")
        return (runtime, settings.get("base_url"), settings.get("model"))

    shared = [sizes[name] for name in roles if identity(name) == identity(role)]
    return {**deepcopy(roles[role]), "context": max(shared)}


def model_stem(tag: str) -> str:
    """The name that stays the same on every runtime: mertkayacs/deixis-4b:q4_k_m is deixis-4b."""
    name, _, variant = tag.lower().rpartition("/")[2].partition(":")
    name = name.removesuffix(".gguf").removesuffix("-gguf")
    quantized = re.match(r"(i?q\d|bf16|f16|fp16|latest|$)", variant)
    return name if quantized else f"{name}-{variant}"


def find_model(tag: str, installed: list[str]) -> str | None:
    """The installed model that is the catalog's tag, whatever the runtime calls it."""
    if tag in installed or f"{tag}:latest" in installed:
        return tag
    stem = model_stem(tag)
    matches = [name for name in installed if model_stem(name).startswith(stem)]
    return min(matches, key=len, default=None)


def profile_config(
    name: str, runtime: str = "ollama", models: list[str] | None = None
) -> dict[str, Any]:
    """The settings of a profile. models are the names installed on a runtime other than Ollama."""
    profiles = available_profiles()
    if name not in profiles:
        choices = ", ".join(sorted(profiles))
        raise ValueError(f"Unknown profile {name}. Choose one of: {choices}")
    profile = profiles[name]
    config = deepcopy(_DEFAULTS)
    config["profile"] = name
    for section in ROLES:
        if section in profile:
            config[section] = profile[section]
            config[section].pop("replaces", None)
    if runtime != "ollama":
        for role in ("brain", "eyes"):
            _move(config[role], runtime, models or [])
        if decider := config.get("decider"):
            if models and not find_model(decider["model"], models):
                del config["decider"]
            else:
                _move(decider, runtime, models or [])
    return config


def _move(settings: dict[str, Any], runtime: str, models: list[str]) -> None:
    """Point a role at another runtime. A server with one model serves every role with it."""
    found = find_model(settings["model"], models)
    if found is None and len(models) == 1:
        found = models[0]
        if "adapter" in settings:
            settings["adapter"] = _adapter_of(found)
    settings["runtime"] = runtime
    settings["model"] = found or model_stem(settings["model"])
    settings.pop("verified", None)


def _adapter_of(model: str) -> str:
    stem = model_stem(model)
    families = {
        "deixis": "deixis",
        "holo": "holo",
        "ui-tars": "uitars",
        "qwen2.5-vl": "qwen2.5-vl",
        "os-atlas-base": "os-atlas",
    }
    return next((adapter for key, adapter in families.items() if key in stem), "generic-json")


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def clamp_input_gain_db(value: object, default: float = 0.0) -> float:
    """Clamp ``listen.input_gain_db`` to the supported decibel range."""
    if isinstance(value, bool):
        return default
    try:
        numeric = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    if not math.isfinite(numeric):
        return default
    low, high = INPUT_GAIN_DB_RANGE
    return max(low, min(high, numeric))


def clamp_vad_threshold(value: object, default: float = 0.5) -> float:
    """Clamp ``listen.vad_threshold`` to the supported Silero VAD range."""
    if isinstance(value, bool):
        return default
    try:
        numeric = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    if not math.isfinite(numeric):
        return default
    low, high = VAD_THRESHOLD_RANGE
    return max(low, min(high, numeric))


def _normalize_device_setting(value: object) -> int | str:
    """Normalize a configured PortAudio device identifier for TOML storage."""
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, int):
        return value
    return str(value).strip()


def normalize_favorite_models(value: object) -> list[str]:
    """Return deduplicated, trimmed favorite model names in user order."""
    if not isinstance(value, (list, tuple)):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for entry in value:
        if not isinstance(entry, str):
            continue
        cleaned = entry.strip()
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
    return result


def _normalize_audio_settings(config: dict[str, Any]) -> dict[str, Any]:
    """Validate and clamp ``[listen]``, ``[reply]``, and top-level list fields in place."""
    listen = config.get("listen")
    if isinstance(listen, dict):
        listen["input_device"] = _normalize_device_setting(listen.get("input_device", ""))
        listen["agc"] = bool(listen.get("agc", False))
        listen["input_gain_db"] = clamp_input_gain_db(listen.get("input_gain_db", 0.0))
        listen["vad_threshold"] = clamp_vad_threshold(listen.get("vad_threshold", 0.5))
        listen["echo_cancellation"] = bool(listen.get("echo_cancellation", True))
    reply = config.get("reply")
    if isinstance(reply, dict):
        reply["output_device"] = _normalize_device_setting(reply.get("output_device", ""))
    config["favorite_models"] = normalize_favorite_models(config.get("favorite_models", []))
    return config


def load_config(path: Path | None = None) -> dict[str, Any]:
    selected = path or config_path()
    stored: dict[str, Any] = {}
    if selected.exists():
        with selected.open("rb") as handle:
            stored = tomllib.load(handle)
    profile = str(stored.get("profile", _DEFAULTS["profile"]))
    defaults = profile_config(profile)
    return _normalize_audio_settings(_merge(defaults, _drop_old_defaults(stored, profile)))


_LOOPBACK_HOSTS = frozenset({"", "127.0.0.1", "localhost", "::1"})


def _is_remote_url(url: object) -> bool:
    raw = str(url or "").strip()
    if not raw:
        return False
    candidate = raw if "://" in raw else f"https://{raw}"
    try:
        host = (urlsplit(candidate).hostname or "").strip().lower()
    except ValueError:
        return False
    return bool(host) and host not in _LOOPBACK_HOSTS


def _brain_is_hosted(stored: dict[str, Any]) -> bool:
    if stored.get("hosted"):
        return True
    brain = stored.get("brain")
    if not isinstance(brain, dict):
        return False
    if str(brain.get("runtime") or "").strip() == "copilot":
        return True
    return _is_remote_url(brain.get("base_url"))


def _drop_old_defaults(stored: dict[str, Any], profile: str) -> dict[str, Any]:
    """Forget values that an earlier version wrote only because they were its defaults.

    localdive 0.1.0 saved every setting, so a better model in the catalog never reached its users.
    """
    kept = deepcopy(stored)
    catalog = available_profiles()[profile]
    hosted_brain = _brain_is_hosted(kept)
    for role in ROLES:
        section = kept.get(role)
        if not isinstance(section, dict):
            continue
        source = catalog.get(role, catalog["brain"])
        old = [*source.get("replaces", [])]
        runtime = section.get("runtime", "ollama")
        if role == "decider":
            if (
                hosted_brain
                and runtime != "copilot"
                and not _is_remote_url(section.get("base_url"))
            ):
                # Keep an explicit local decider when the brain uses a hosted provider.
                continue
            # The decider was saved as a copy of the brain.
            old += [source["model"], catalog["brain"]["model"]]
        if section.get("model") in old and runtime == source.get("runtime", "ollama"):
            for key in ("runtime", "model", "engine", "adapter", "voice", "vision", "verified"):
                section.pop(key, None)
    return kept


def _changes(config: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
    changed: dict[str, Any] = {}
    for key, value in config.items():
        default = defaults.get(key)
        if isinstance(value, dict) and isinstance(default, dict):
            if inner := _changes(value, default):
                changed[key] = inner
        elif value != default:
            changed[key] = value
    return changed


def _scrub_api_keys(node: Any, section: str, removed: list[str]) -> Any:
    """Drop literal api_key values so a saved file never holds a token."""
    if not isinstance(node, dict):
        return node
    scrubbed: dict[str, Any] = {}
    for key, value in node.items():
        if key == "api_key" and isinstance(value, str) and value.strip():
            removed.append(section)
        elif isinstance(value, dict):
            scrubbed[key] = _scrub_api_keys(value, key, removed)
        else:
            scrubbed[key] = value
    return scrubbed


def save_config(config: dict[str, Any], path: Path | None = None) -> Path:
    """Save the profile and what differs from it, so new defaults reach the user later."""
    selected = path or config_path()
    profile = str(config.get("profile", _DEFAULTS["profile"]))
    normalized = _normalize_audio_settings(deepcopy(config))
    stored = {"profile": profile, **_changes(normalized, profile_config(profile))}
    removed: list[str] = []
    stored = _scrub_api_keys(stored, "", removed)
    for section in removed:
        print(
            f"Note: the literal api_key in [{section}] was not saved. Set api_key_env instead.",
            file=sys.stderr,
        )
    selected.parent.mkdir(parents=True, exist_ok=True)
    temporary = selected.with_suffix(".tmp")
    temporary.write_text(tomli_w.dumps(stored), encoding="utf-8")
    temporary.replace(selected)
    return selected
