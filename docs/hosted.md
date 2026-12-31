# Hosted test mode

Hosted test mode lets you try localdive with an API key when local inference is unavailable. It
sends screenshots and typed text to the selected provider. Fully local inference remains the goal.

## Hugging Face

Set `HF_TOKEN` in the environment, then save the preset:

```sh
localdive setup --hosted hf --yes
```

The preset uses `https://router.huggingface.co/v1`. The configuration stores `HF_TOKEN`, the
variable name. The token value stays in the environment.

## Ollama Cloud

Set `OLLAMA_API_KEY` in the environment, then save the preset:

```sh
localdive setup --hosted ollama --yes
```

The preset uses `https://ollama.com/v1`. The configuration stores `OLLAMA_API_KEY`, the variable
name. The key value stays in the environment.

Without `--yes`, setup asks before saving either preset. Each run prints the remote host. MCP and
Hermes runs can record consent with `LOCALDIVE_HOSTED_CONSENT=1`.

## Google Gemini

Create an API key in [Google AI Studio](https://aistudio.google.com/apikey), set `GEMINI_API_KEY`
in the environment, then save the preset:

```sh
localdive setup --hosted gemini --yes
```

In the overlay, choose **Google Gemini** under **Settings > Models > API & provider endpoints**.

| Role | Model | What it does |
| --- | --- | --- |
| Brain and eyes | [`gemini-3.5-flash-lite`](https://ai.google.dev/gemini-api/docs/models) | Writes replies and finds controls in the screenshot |
| Decider | [`gemini-decision-2`](https://aistudio.google.com/docs/decisions-api) | Picks each action and returns a probability for every option |

Gemini chat models return no logprobs, so the decider uses Google's Decisions API at the same
address with the same key. It is a beta API. It receives the task, the window title, the names of
the controls and the recent steps as text, never the screenshot.

**Before you use it:**

- On the free tier, Google may use what you send to improve its products, and human reviewers may
  read it. Google asks you not to send sensitive, confidential or personal information there. Use a
  test account or a clean desktop, or a paid key. See the
  [Gemini API terms](https://ai.google.dev/gemini-api/terms), which also set a minimum age of 18
  and separate rules for the European Economic Area, Switzerland and the United Kingdom.
- The free tier has request limits per minute and per day, and one step can need several requests.
  localdive says so when a limit is reached. Your limits are in
  [Google AI Studio](https://aistudio.google.com/rate-limit).

localdive is not affiliated with Google.

## Other OpenAI-compatible providers

Any OpenAI-compatible endpoint can be configured directly in `config.toml` by setting
`runtime = "openai"`, `base_url`, and `api_key_env` on `[brain]`, `[eyes]`, or `[decider]` (see
[configuration](configuration.md)). Keep API keys in environment variables, never in `config.toml`.

The `decider` role uses token logprobs. If a hosted model does not return logprobs, keep `[decider]`
on a local runtime (such as Ollama) while using the hosted endpoint for `[brain]` and `[eyes]`.

- **OpenRouter** (`https://openrouter.ai/api/v1`, `OPENROUTER_API_KEY`): aggregates many providers
  and includes free-tier text and vision models. Availability, vision support, and logprobs depend
  on the selected model; pick a fixed, named vision model for `[eyes]` (avoid dynamic routers such
  as `openrouter/auto`, because different models return click coordinates in different formats).
  Review your OpenRouter account's data-logging and provider-routing settings before sending
  screenshots.

Example hybrid `config.toml` using a fixed, named vision model on OpenRouter for `brain` and
`eyes` while keeping `decider` local on Ollama:

```toml
profile = "balanced"

[brain]
runtime = "openai"
base_url = "https://openrouter.ai/api/v1"
api_key_env = "OPENROUTER_API_KEY"
model = "qwen/qwen2.5-vl-72b-instruct"
vision = true

[eyes]
runtime = "openai"
base_url = "https://openrouter.ai/api/v1"
api_key_env = "OPENROUTER_API_KEY"
model = "qwen/qwen2.5-vl-72b-instruct"
adapter = "qwen2.5-vl"
vision = true

[decider]
runtime = "ollama"
model = "qwen3.5:4b"
```

## Live verification

The probe used a generated 1280 x 800 settings window with six labelled buttons. A grounding hit
required the returned point to be inside the requested button. The same run asked the text model
to call a synthetic `record_probe` tool and asked the decision model whether to apply or cancel
pending synthetic settings.

| Provider | Model | Tool call | Decision | Targets hit | Median grounding latency | Date |
| --- | --- | --- | --- | ---: | ---: | --- |
| Hugging Face | `Qwen/Qwen3.5-9B` (text), `Qwen/Qwen3-VL-8B-Instruct` (vision) | Blocked by HTTP 402 | Blocked by HTTP 402 | 0/6 | 0.142 s to rejection | 2026-12-26 |
| Ollama Cloud | `gemma4:31b` | Pass | `apply` | 6/6 | 0.466 s | 2026-12-26 |
| Google Gemini, through OpenRouter | `gemini-3.5-flash-lite` | Pass | Not tested | 6/6 | 1.07 s | 2026-12-27 |

Both `GET /v1/models` calls succeeded and advertised the model IDs above. Ollama Cloud returned the
requested tool call, selected `apply` and placed all six points inside their targets. The Hugging
Face preset remains unproven: all eight inference attempts were rejected during the client's load
request with HTTP 402 before the tool, decision or image payload could run.

The Gemini row used a similar generated window with six buttons and the `click` tool of localdive.
The model ran through OpenRouter, not at Google's own address. `gemini-decision-2` and the Google
address are covered by tests with simulated answers, not by a live run yet.

## Privacy

Hosted test mode and custom hosted endpoints send screen captures and typed text to the selected
provider. Review that provider's data terms before using private material. Use a standard local
profile when screen data must stay on your computer.
