# Configuration

localdive reads TOML from the platform-specific user config directory. Print the exact path on your system:

```sh
localdive config path
```

Inspect the effective configuration after profile defaults and your overrides are merged:

```sh
localdive config show
```

If the TOML is invalid or the profile is unknown, `localdive config show` prints the file path and the error on stderr and exits with status 1. The same message appears when `up`, `do`, `run`, `point`, `models pull voice` or `benchmark duplex --real` loads the file. Correct the file or run `localdive setup --yes` to write a new one.

Create or edit the file with:

```sh
localdive config edit
```

The edit command uses `EDITOR`, splitting its value into a command and arguments. If unset, it uses `notepad` on Windows and `vi` elsewhere.

With the desktop UI installed, open **Settings** from the pill's menu button or the system-tray menu. The **Models** tab lets you choose a profile, models for the language, screen/game and decision roles (with type-to-filter substring search, role-aware natural sorting, and a star button to pin favorites to the top), the grounding adapter (with hover tooltips explaining each role and option), and collapsible **API & provider endpoints** (`base_url` and `api_key_env`; literal API keys are never written to `config.toml`). The dialog lists models reported by each role's current local runtime and flags model tags it cannot find. The **Audio & Microphone** tab lets you pick input and output devices, test the microphone with a live level meter, test the speaker with a chime, configure listening mode, wake word, push-to-talk hotkey (with key recording), barge-in, spoken replies, software AGC, input gain, VAD sensitivity and echo cancellation. The **General** tab exposes interface/voice language, custom instructions, task history, the show-bar hotkey, action confidence, cursor speed, step/action limits, mouse-takeover pause, dry-run mode and risky-action policy. **Save and check** saves the selection, then checks each configured model once and reports answer timing and memory placement without capturing or controlling the desktop. It is a quick diagnostic, not a task-success benchmark. Install a selected model in that runtime before using it; after saving from a running overlay, you can choose **Restart now** to apply changes immediately.

## Example

This example selects the balanced profile and shows its shipped model values. You can keep only the keys you want to override. Missing profile sections and values come from `src/localdive/models.toml` and `src/localdive/config.py`.

```toml
profile = "balanced"
planner = "decision"
lookahead_steps = 1
act_min_confidence = 0.6
max_side = 1280
max_steps = 25
cursor_speed = 0.2
dry_run = false
allow_risky = false

[listen]
mode = "always"
barge_in = "auto"
partial_transcripts = true
partial_interval = 0.6
input_device = ""
agc = false
input_gain_db = 0.0
vad_threshold = 0.5
echo_cancellation = true

[reply]
voice = true
output_device = ""

[brain]
runtime = "ollama"
model = "qwen3.5:4b"
vision = true

[eyes]
runtime = "ollama"
model = "mertkayacs/deixis-4b:q4_k_m"
adapter = "deixis"
vision = true

[stt]
engine = "sherpa-onnx"
model = "csukuangfj/sherpa-onnx-moonshine-base-en-int8"

[tts]
engine = "sherpa-onnx"
model = "csukuangfj/kokoro-int8-multi-lang-v1_1"
voice = "af_heart"

[hotkeys]
push_to_talk = "ctrl+alt+space"
text_box = "ctrl+alt+l"
stop = "escape escape"
```

## General keys

| Key | Type and default | Meaning |
|---|---|---|
| `profile` | String, `balanced` | Selects `tiny`, `balanced`, `max` or `hermes` for Ollama, or `lmstudio-*` and `mlx-*` for those runtimes. See [models](models.md#hardware-profiles) |
| `instructions` | String, `""` | Adds your preferences for language, wording and choices to every plan and answer. |
| `favorite_models` | List of strings, `[]` | Pinned model names shown in the **Favorites** group at the top of Settings model dropdowns. |
| `language` | String, `""` | Language code (for example `de`, `tr`, `fr`, `es`, `auto`); sets the overlay interface language (bar, tray and RTL layout) and selects matching multilingual STT and TTS models (empty or `en` keeps English voice defaults) |
| `planner` | String, `decision` | Use the decision loop, or `llm` for the older language-model tool-call loop |
| `lookahead_steps` | Integer, `1` | Maximum actions the `llm` planner may return in one response. Each queued action runs after a fresh screenshot; `1` disables lookahead |
| `act_min_confidence` | Float, `0.6` | Act at or above this decision probability; ask below it |
| `max_side` | Integer, `1280` | Longest screenshot side sent to a model, in pixels |
| `max_steps` | Integer, `25` | Maximum agent steps for `localdive do`, and for MCP `run_task` when the client omits `max_steps` |
| `max_seconds` | Number, `0` | Seconds a task may run. No step starts after that, and the task ends with the code `limit` (exit code `8`). `0` sets no time limit. Applies to `localdive do` and `localdive run` when `--max-seconds` is not given, and to MCP `run_task` when the client omits `max_seconds` |
| `max_actions` | Integer, `0` | Actions a task may do: clicks, typing, key presses, scrolling, dragging, and opening, switching or closing a window. The next one is refused, and the task ends with the code `limit` (exit code `8`). An action that fails counts too, typing and then pressing Enter are two, and waiting and pointing are free. Unlike `max_steps`, it also counts commands that run without a model. `0` sets no limit. Applies to `localdive do` and `localdive run` when `--max-actions` is not given, and to MCP `run_task` when the client omits `max_actions` |
| `cursor_speed` | Float, `0.2` | Seconds the mouse pointer takes to its target. `0` moves it at once |
| `monitor` | Integer, `0` | Display used for screenshots and grounding. `0` follows the display under the cursor; `1` to `N` pins that display |
| `takeover` | Boolean, `true` | Pause the task automatically when you move the mouse and resume once still |
| `a11y_actions` | String, `"auto"` | Direct accessibility control execution (`AT-SPI2` `DoAction`, `EditableText`, `Value` on Linux, always gated by pre-send visual occlusion checks, `SafetyPolicy` and post-action verification): `"auto"` (prefer on Wayland and fall back when pointer/keyboard input fails), `"always"` (try direct accessibility actions first everywhere with standard settle/proof waits and pointer/keyboard fallback), `"turbo"` (hybrid fast path: skip pointer glide and hover-settle on direct accessibility actions with immediate verification and automatic pointer/keyboard fallback for unsupported controls), or `"off"` |
| `dry_run` | Boolean, `false` | Plan actions without sending mouse or keyboard input |
| `allow_risky` | Boolean, `false` | Allow actions that would otherwise need confirmation |
| `show_thoughts` | Boolean, `false` | Also show the language model's own reasoning line next to the pointer ring (by default only the plan step or decision is shown, which omits typed text). Off by default because model thoughts can repeat private text from requests or the screen |
| `yolo` | Boolean, unset | Additional risk override used by the CLI and policy |
| `action_log` | String, platform data path | Overrides the JSONL action log location |
| `task_history` | Boolean, `false` | Keep a line per finished task and send the last three to a language model on this machine. See [task history](safety.md#task-history) |
| `ledger` | Boolean, `true` | Time every stage of a task and write the spans to the action log. See [latency ledger](latency.md) |
| `decision_log` | String, unset | Appends every decision of the decision model to this JSONL file: option IDs with their probabilities before calibration, without the goal, typed text or option texts |

Use `allow_risky` for a persistent configuration choice. The CLI sets `yolo` for the current invocation when you pass `--yolo`. Both are false by default. See [safety](safety.md) before enabling either one.

The default action log is `actions.jsonl` below the `localdive` directory in the platformdirs user data directory. It stays on your machine.

## Duplex keys

| Key | Type and default | Meaning |
|---|---|---|
| `listen.mode` | String, `always` | `always`, `push_to_talk` or `off` |
| `listen.wake_word` | String, empty | Phrase that starts a sentence in always-listening mode, for example `"hey computer"`. Empty turns it off. See [voice](voice.md#wake-word) |
| `listen.barge_in` | String, `auto` | `auto`, `always` or `off` interruption behavior during TTS |
| `listen.partial_transcripts` | Boolean, `true` | Run interim STT while speech is active |
| `listen.partial_interval` | Float, `0.6` | Minimum seconds between interim STT passes |
| `listen.model` | String, voice registry default | Optional STT registry key, or `"light"` / `"accurate"` for multilingual presets |
| `listen.macos_voice_processing` | Boolean, `false` | Use native echo cancellation on macOS with the system default microphone and speaker |
| `listen.input_device` | String or integer, `""` (system default) | PortAudio input device name or index; empty uses the system default microphone |
| `listen.agc` | Boolean, `false` | Enable software automatic gain control to boost quiet voices while keeping silence unamplified |
| `listen.input_gain_db` | Float, `0.0` | Static microphone gain in decibels (`-12.0` to `24.0`), applied before VAD and STT |
| `listen.vad_threshold` | Float, `0.5` | Silero VAD speech threshold (`0.05` to `0.95`); lower values are more sensitive, higher values reduce false triggers |
| `listen.echo_cancellation` | Boolean, `true` | Enable software or native acoustic echo cancellation to remove spoken replies from microphone input |
| `reply.voice` | Boolean, `true` | Speak replies when the voice extra and cached TTS model are available |
| `reply.model` | String, voice registry default | Optional TTS registry key, or `"light"` / `"multilingual"` |
| `reply.voice_name` | String, model default | Optional TTS speaker name |
| `reply.output_device` | String or integer, `""` (system default) | PortAudio output device name or index; empty uses the system default speaker |

The CLI flags `localdive up --listen`, `--voice` and `--no-voice` override these values for one process. `--no-voice` disables both speech output and microphone input unless `--listen` is given; text replies remain enabled. See [duplex sessions](duplex.md) for interruption, echo handling and the event contract.

## Decider keys

In `config.toml`, use a top-level `[decider]` table to override the active profile's decider. Profile tables such as `[balanced.decider]` belong in the packaged `models.toml`. `tiny`, `balanced` and `max` reuse their brain model for decisions. The `hermes` profile needs a separate download of `qwen3.5:4b` to choose actions. This example selects the trained Deem-4B model and its built-in calibration:

```toml
[decider]
runtime = "ollama"
model = "mertkayacs/deem-4b"
calibration = "builtin:deem-4b"
```

| Key | Type and default | Meaning |
|---|---|---|
| `decider.runtime` | String, `ollama` in shipped profiles | Decision runtime: `ollama` or `openai` |
| `decider.model` | String, `qwen3.5:4b` for `hermes`, otherwise the profile brain model | Model that scores the labeled action options |
| `decider.calibration` | String, unset | Optional calibration JSON path or `builtin:deem-4b` |
| `decider.language` | String, `en` | Language of the decisions: `en`, `tr` or `de`. Sets the language of the "not enough information" option in the prompt and picks the calibration temperatures for that language. Set `tr` for Karar-4B and `de` for Wähler-4B. The speech `language` key does not reach the decider, and the `decider = "name"` string and `--decider` keep `en` |
| `decider.base_url` | String, runtime default | Optional decision endpoint override |
| `decider.api_key_env` | String, unset | Environment variable name holding the Bearer token (inherited from `brain` when sharing the runtime; a literal `api_key` takes precedence over `api_key_env`) |
| `decider.prefer_ipv4` | Boolean, `false` | Bind outbound HTTP sockets to IPv4 (`0.0.0.0`, inherited from `brain` when sharing the runtime) |
| `decider.context` | Integer, `8192` | Requested context window in tokens; larger values need more model memory |

Ollama 0.12.11 or newer is required because the decider reads first-token logprobs. Scores are calibrated only when a fitted temperature is applied. See [models](models.md) for Deem-4B's fitting data and calibration scope.

## Brain keys

The `brain` section configures the language client. With the default decision planner, it writes answers, generated text to type and spoken status lines. With `planner = "llm"`, it also runs the older tool-call loop.

| Key | Type and default | Meaning |
|---|---|---|
| `brain.runtime` | String, `ollama` | Runtime name used to select a loopback endpoint |
| `brain.model` | String, profile value | Model identifier supplied to the server |
| `brain.context` | Integer, `8192` | Requested context window in tokens |
| `brain.vision` | Boolean, profile value | Whether screenshot image parts are sent to the language client |
| `brain.base_url` | String, runtime default | OpenAI-compatible `/v1` base URL override |
| `brain.api_key` | String, unset | Optional literal Bearer token (takes precedence over `api_key_env`; masked in `config show`, provider errors and `localdive logs`). It is read from the file but dropped when the configuration is re-saved, so prefer `api_key_env` |
| `brain.api_key_env` | String, unset | Environment variable name holding the Bearer token (preferred over storing `api_key` in TOML; also masked in provider errors and `localdive logs`) |
| `brain.prefer_ipv4` | Boolean, `false` | Bind outbound HTTP sockets to IPv4 (`0.0.0.0`) to avoid IPv6 connect-timeout stalls on dual-stack hosts with unreachable AAAA records |
| `brain.timeout` | Float, `60.0` | Request timeout in seconds |

Known runtime names are `ollama`, `lmstudio`, `llama.cpp`, `mlx-vlm`, `vllm` and `rapid-mlx`. A custom runtime requires `base_url`.

## Eyes keys

| Key | Type and default | Meaning |
|---|---|---|
| `eyes.runtime` | String, `ollama` | Runtime used by the grounding model |
| `eyes.model` | String, profile value | Grounding model identifier |
| `eyes.context` | Integer, `4096` | Requested context window in tokens |
| `eyes.adapter` | String, `deixis` in shipped profiles | Output parser: `deixis`, `holo`, `uitars`, `qwen2.5-vl`, `os-atlas` (OS-Atlas-Base) or `generic-json` |
| `eyes.vision` | Boolean, `true` in shipped profiles | Enables image input for the eyes |
| `eyes.base_url` | String, runtime default | OpenAI-compatible `/v1` base URL override |
| `eyes.api_key` | String, unset | Optional literal Bearer token (takes precedence over `api_key_env`; dropped when the configuration is re-saved, so prefer `api_key_env`) |
| `eyes.api_key_env` | String, unset | Environment variable name holding the Bearer token |
| `eyes.prefer_ipv4` | Boolean, `false` | Bind outbound HTTP sockets to IPv4 (`0.0.0.0`) |
| `eyes.timeout` | Float, `60.0` | Request timeout in seconds |
| `eyes.advisor.mode` | String, unset (`fallback` or `parallel`) | Optional second grounding model (`[eyes.advisor]`) that rescues misses (`fallback`) or cross-checks in parallel with visual A/B arbitration (`parallel`); omits `model` to reuse `[brain]` |
| `eyes.advisor.agree_px` | Float, `64.0` | Pixel radius within which primary and advisor clicks count as consensus in `parallel` mode |

See [models](models.md) for a custom server example. The runtime API can also reuse the brain with `generic-json` when it receives an empty eyes mapping directly.

The context window is the maximum token budget for one model request, not long-term memory. These are localdive's requested defaults; the model and runtime must also support the requested size, and larger contexts use more memory.

Ollama's global context setting does not replace these request-specific values. To use 4K for every role, set `context = 4096` in the relevant `[brain]`, `[eyes]` and `[decider]` sections. The settings quick check uses the saved per-role values.

## Profile verification metadata

The `verified` key appears inside `brain`, `eyes`, `stt` and `tts` in shipped profiles. It is a boolean source-verification marker from `models.toml`. Each section also preserves this value in the effective configuration. It does not change runtime behavior.

## Browser keys

With a `[browser]` section, localdive controls web pages through the [Playwright MCP server](https://github.com/microsoft/playwright-mcp) and finds controls by name in the page instead of on a screenshot. It needs Node.js 20 or newer and an installed browser, and uses no extra model. Without the section, the browser tools do not exist.

```toml
[browser]
command = "npx"
args = ["-y", "@playwright/mcp@latest"]
```

| Key | Type and default | Meaning |
|---|---|---|
| `browser.command` | String, unset | Program that starts the Playwright MCP server on stdio. Setting it turns the browser tools on |
| `browser.args` | List of strings, `[]` | Its arguments, for example `--headless`, `--browser=firefox` or `--executable-path=/usr/bin/chromium`. Use absolute paths, because the server runs in a temporary folder |

The browser starts with the first page and closes when localdive exits. Its profile is temporary: localdive adds `--isolated`, so cookies and logins are not kept. To use another profile or a running browser, pass `--user-data-dir`, `--cdp-endpoint`, `--extension` or `--endpoint` in `args`. localdive then acts with the logins of that browser.

The tools are available to [MCP clients](mcp.md) and to tasks with `planner = "llm"`. The default `decision` planner does not use them.

## Voice keys

With the default `sherpa-onnx` engine, localdive resolves speech models from `language`, `listen.model`, `reply.model`, and `reply.voice_name`.

| Key | Type and default | Meaning |
|---|---|---|
| `listen.model` | String, unset | Explicit sherpa-onnx STT registry key (for example `stt-moonshine-tiny-en` or `stt-gigaam-v4`) or preset (`light`, `accurate`). When unset, `resolve_voice` picks `stt-moonshine-tiny-en` for an empty `language` or `en`, `stt-whisper-tiny` for `tiny` on other languages, and `stt-parakeet-tdt-0.6b-v3` (or `stt-sense-voice` for `zh`/`yue`, `stt-whisper-base` fallback) for other profiles. |
| `listen.server` | String, empty | Address of a speech server on this computer, for example `http://127.0.0.1:8080`. It replaces the sherpa-onnx STT model. Only loopback addresses are accepted. See [Voice](voice.md#speech-server). |
| `listen.server_api` | String, `openai` | `openai` for servers with `/v1/audio/transcriptions`, `fluidvoice` for the local API of FluidVoice. |
| `listen.server_model` | String, empty | Model name sent to an `openai` server. Empty sends `whisper-1`. |
| `reply.model` | String, unset | Explicit sherpa-onnx TTS registry key (for example `tts-kokoro-en` or `tts-supertonic-3`) or preset (`light`, `multilingual`). When unset, `resolve_voice` picks `tts-kokoro-en` for an empty `language` or `en`, and `tts-supertonic-3` for supported non-English languages such as `de`. |
| `reply.voice_name` | String, unset | Speaker or voice name for the active sherpa-onnx TTS model (for example `M1` or `F2` on Supertonic 3). |
| `stt.engine` | String, `sherpa-onnx` | Speech recognition engine |
| `stt.model` | String, profile value | Profile metadata only; ignored at runtime by `sherpa-onnx` (use `listen.model` instead). |
| `tts.engine` | String, `sherpa-onnx` | Speech synthesis engine (`sherpa-onnx` or `voxcpm`) |
| `tts.model` | String, profile value | Used only when `tts.engine = "voxcpm"` (defaults to `openbmb/VoxCPM2`); ignored by `sherpa-onnx` (use `reply.model` instead). |
| `tts.voice` | String, profile value | Profile metadata only; ignored at runtime by `sherpa-onnx` (use `reply.voice_name`) and by VoxCPM (use `tts.prompt_wav`, `tts.prompt_text`, and `tts.reference_wav`). |

When `tts.engine = "voxcpm"`, VoxCPM reads `tts.model` along with `tts.prompt_wav`, `tts.prompt_text`, `tts.reference_wav`, `tts.cfg_value`, `tts.inference_timesteps`, `tts.min_len`, `tts.max_len`, `tts.normalize`, `tts.denoise`, `tts.retry_badcase`, `tts.retry_badcase_max_times`, `tts.retry_badcase_ratio_threshold`, `tts.device`, and `tts.optimize`.

See [voice](voice.md) for registry behavior and [models](models.md) for the resolved voice defaults by profile and language.

## Hotkey keys

| Key | Shipped value | Meaning |
|---|---|---|
| `hotkeys.push_to_talk` | `ctrl+alt+space` | Talk key in push-to-talk mode; mute control in always-listening mode |
| `hotkeys.text_box` | `ctrl+alt+l` | Open the overlay text box |
| `hotkeys.stop` | `escape escape` | Stop with a double Escape press |

On macOS, the voice session names the push-to-talk chord `ctrl+option+space`. The listener treats Option as Alt. Stop uses a 600 ms double-tap window.

Hotkey modifiers are `ctrl`, `alt`, `shift` and `cmd`. Common aliases such as `control`, `option`, `command`, `win`, `return` and `escape` are normalized by the listener.
