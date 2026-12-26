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

## Live verification

The probe used a generated 1280 x 800 settings window with six labelled buttons. A grounding hit
required the returned point to be inside the requested button. The same run asked the text model
to call a synthetic `record_probe` tool and asked the decision model whether to apply or cancel
pending synthetic settings.

| Provider | Model | Tool call | Decision | Targets hit | Median grounding latency | Date |
| --- | --- | --- | --- | ---: | ---: | --- |
| Hugging Face | `Qwen/Qwen3.5-9B` (text), `Qwen/Qwen3-VL-8B-Instruct` (vision) | Blocked by HTTP 402 | Blocked by HTTP 402 | 0/6 | 0.142 s to rejection | 2026-12-26 |
| Ollama Cloud | `gemma4:31b` | Pass | `apply` | 6/6 | 0.466 s | 2026-12-26 |

Both `GET /v1/models` calls succeeded and advertised the model IDs above. Ollama Cloud returned the
requested tool call, selected `apply` and placed all six points inside their targets. The Hugging
Face preset remains unproven: all eight inference attempts were rejected during the client's load
request with HTTP 402 before the tool, decision or image payload could run.

## Privacy

Hosted test mode sends screen captures and typed text to Hugging Face or Ollama Cloud. Review the
provider's data terms before using private material. Use a standard local profile when screen data
must stay on your computer.
