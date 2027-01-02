# Omni engine (MiniCPM-o 5.5)

`localdive omni` holds one realtime session with [MiniCPM-o 5.5](https://huggingface.co/openbmb/MiniCPM-o-5_5). The model hears your microphone, sees one frame of your screen per second, answers with its own voice and calls localdive's tools to act on the desktop. You can talk while it works, talk over it to stop its voice, and take over the mouse at any time.

localdive runs no omni weights itself. It connects to a server that does: `minicpmo-serve` on a computer with a large GPU, or the hosted API of ModelBest. The `localdive[all]` installation includes what the omni engine needs, the `websockets` package. A smaller installation needs the `localdive[omni]` extra.

## How a session works

The classic voice path of localdive chains separate models. Speech recognition writes down what you said, the brain model plans from that text and a screenshot, and speech output reads the reply aloud. Each step waits for the one before it, and the brain only gets the words of the transcript.

The omni engine sends the sound itself. Every second localdive sends one unit: one second of microphone audio (16 kHz mono, float32) and, in omni mode, one JPEG frame of the screen (long side 1024 pixels, quality 0.78). The model decides when to listen and when to speak, and it sends back 24 kHz speech, the text of that speech and tool calls. No speech recognition or speech output model runs on your computer.

Silence goes out too, one unit per second. localdive never waits for the model to finish a unit before it sends the next.

## Run the server

Install the server on the GPU computer with the command of the model card:

```sh
pip install "transformers>=5.27.0" accelerate torch torchaudio "minicpmo-utils[all]>=2.0.5"
```

The optional `causal-conv1d` and `flash-linear-attention` kernels speed up the language model. Start the server on the loopback address, with a key:

```sh
minicpmo-serve --model-path openbmb/MiniCPM-o-5_5 --host 127.0.0.1 --port 8000 --device cuda --dtype bfloat16 --api-key "$MINICPMO_API_KEY"
```

`--enable-accel` captures CUDA graphs. In our test it cut the decode time per token from 32 or 33 ms to 19 ms and used about 10 GiB more GPU memory.

When the GPU is on another computer, forward the port over SSH and keep the URL local:

```sh
ssh -N -L 8000:127.0.0.1:8000 gpu-box
```

Then set up localdive and test the server:

```sh
localdive setup --omni local
localdive omni check
```

`setup --omni local` saves the `[omni]` section and prints the start command with the `minicpmo-serve` variants of `models.toml`. It also downloads the two reference voices of the model repository (`assets/ref_audio_en.wav` and `assets/ref_audio_zh.wav`, Apache-2.0) into the localdive data folder. The model speaks in that voice. localdive picks the Chinese one when the `language` setting, or the system language when that setting is empty, is Chinese. For another voice, set `[omni] voice` to a WAV file of your own, and localdive converts it to 16 kHz mono.

If the server has a key, put the key in an environment variable and name the variable in `config.toml`. The configuration stores only the name of the variable:

```toml
[omni]
api_key_env = "MINICPMO_API_KEY"
```

Run `localdive omni check` once right after the server starts. The first session after a start is slow: in our test the handshake took 40 s without `--enable-accel`, and with it the first tool call came after 15 s. The check warms the server up with the same prompt and tools a real session uses. Later sessions opened in about 2.2 s in omni mode and about 7 s in audio mode, and the spoken answer started 0.5 to 1.0 s after the end of speech.

By default `minicpmo-serve` takes one session at a time (`--max-active-sessions 1`, a second one gets `worker_busy`) and ends a session after 900 s (`--max-session-seconds`). When the server ends a session while you still talk, localdive opens a new one with the same prompt and goes on. The new session starts without the history of the old one, and the event log records it.

## Hardware

| Variant | Weights | Memory | Status |
|---|---|---|---|
| BF16, `openbmb/MiniCPM-o-5_5` | 67.7 GiB | 72,649 MiB after load, 83,227 MiB with `--enable-accel`, measured on an RTX PRO 6000 with 96 GB | reference |
| W4A16: `-AWQ`, `-GPTQ`, `-int4` | 23.8 GiB each | a 40 GB GPU if the server keeps the weights in 4 bits | unverified in `minicpmo-serve` |
| GGUF Q4_K_M through llama.cpp-omni | 19.7 GiB | a Mac with 32 GB | untested with localdive |
| GGUF Q8_0 through llama.cpp-omni | 34.4 GiB | not measured | untested with localdive |

An 80 GB card should hold BF16 without `--enable-accel`, but we have not run it on one. With `--enable-accel` it needs more than 80 GB.

llama.cpp-omni probably speaks the same protocol at `ws://127.0.0.1:8066/v1/realtime`. We have not checked that, and localdive has not been tested against it. Its guide says that on a 32 GB Apple M5, tool calls need about 1.25 s of compute per 1 s unit, so speech stutters there. vLLM-Omni and SGLang-Omni use other protocols, and localdive does not support them.

## Hosted API

```sh
localdive setup --omni hosted
```

The hosted API of ModelBest at `api.modelbest.ai` runs the same protocol. Setup asks before it saves anything. While a session runs, these leave your computer:

- your microphone audio, every second, silence included
- in omni mode, one JPEG frame of your screen per second
- the result of each localdive action as a short JSON text, and a short note when you take over or when an action waits for your answer
- the system prompt, the tool list and the reference voice

Put the key in the `MODELBEST_API_KEY` environment variable. The configuration stores only its name. Setup records your consent as the host name in `[omni] consent`. localdive refuses a server on another computer until you agree to its host, so another host needs a new yes. `LOCALDIVE_HOSTED_CONSENT=1` agrees for one run, for example in scripts. For the mainland China endpoint, set `[omni] url = "wss://api.modelbest.cn/v1/realtime"` and `[omni] consent = "api.modelbest.cn"`.

The hosted API also ends a session after a maximum length that its documentation does not state, and localdive opens a new one the same way. ModelBest's price list has no entry for MiniCPM-o 5.5 yet. Check the price in the ModelBest console before you use it.

## Use it

| Command | What it does |
|---|---|
| `localdive omni` | Microphone, speakers, screen and tools |
| `localdive omni --mode audio` | Audio only. The model gets no screen frames |
| `localdive omni --observe` | No tools: the model only listens, looks and talks |
| `localdive omni --no-voice-out` | The model answers in text only, printed in the terminal |
| `localdive omni --audio-file request.wav --save-audio reply.wav` | Sends a WAV file of any rate instead of the microphone and writes the model's voice to a file |
| `localdive omni --events-jsonl events.jsonl` | Logs every unit sent and every event received |
| `localdive omni --max-seconds 120` | Ends the session after two minutes |
| `localdive omni check` | Opens a session, sends one silent unit, closes it, and prints the time of each step. Exit code `0` when it works |

Both commands take `--url` to use another server for one run.

The model gets these tools: `annotate_screen`, `click`, `double_click`, `right_click`, `type_text`, `press_keys`, `scroll`, `open_app`, `open_url`, `wait` and `control_task`. It names a target by its exact visible text or accessible name, such as "Releases", and can describe it in a separate `description` field, such as "link in the top navigation bar". localdive finds the target the way it finds every other one: through accessibility first, then the eyes model of your profile. Before it asks the eyes model, a kind word in the target picks the role: "search box", "search field" and the target of `type_text` mean a text field, so on Wikipedia they find Search Wikipedia, while "Search button" finds the button. A kind word takes a text field inside the web page whose name starts with its words, and a button or a link only by its exact name, so the browser's own bar is never taken this way, in any language. On macOS and Windows, which do not tell yet what is inside the page, a kind word takes exact names only. Any other target goes on to the eyes model. A described target such as "Go to Releases" is looked up by the quoted or capitalised name inside it. A target that starts with that name is looked up whole, so "Edit profile" stays Edit profile next to an Edit button. `annotate_screen` can also mark plain text when no control has the name: "population" finds the visible text Population (31 December 2025). When no text is or starts with the target, the shortest visible text that holds its words in a row is marked, such as the lead paragraph for "5.3 million residents". On Linux the ring goes around those words, also in a longer text that starts with them, such as a paragraph named by its opening words, elsewhere around the whole text, and two such texts of the same length are not chosen between. A marked text comes back to the model with the sentence that holds the words and the next one, at most 240 characters of the page's own text, so the model reads a figure such as 2,330,024 from the page's own words. The words of links are missing from that text, and the result says so. On Linux the whole text is read from the page. Elsewhere only the first 120 characters of a text are known, so a sentence that reaches that point ends in " ..." in place of its last word, which may be cut. A target that ends with a kind word, such as "the Save button" or "the second Edit link", looks only for a control. A number or a kind word elsewhere in the target, as in "the second largest city" or "the list of districts", is read as plain words. When a control with nearly the name and a text that holds the words among others both fit, such as a Save draft button and a sentence with "save" in it, the result asks which one is meant. A text that is the target itself, such as a History heading beside a link to History of Konya, is taken without a question, and a link inside the text counts as a part of it. Clicks and typing still need a control. Browsers leave controls far from the view out of the accessibility tree, so a target that is not found may be further down: the model is told to scroll and try again. Every action goes through the same executor, safety policy and confirmation as a typed request.

When no eyes model is configured, its address is not valid, or the one on this computer refuses the connection, `localdive omni` says so in one line at the start, with the fix. Targets are then found through the accessibility tree alone, and `annotate_screen` still marks a box the model sends. A target the tree does not have tells the model that localdive cannot find it by its name and the eyes model is not answering, so localdive cannot look at the screen, and to scroll if the target may be further down or ask you.

The model is told to name the field it types into every time, the same name after a click on it, and to leave the target empty only to type where your cursor already is. After a click on a text field, a `type_text` with no target, or with the same target within 10 seconds, types into that field without a second lookup, as long as that field still has the focus. A second lookup of "search field" once found the browser's address bar. Typing with Enter, any other tool, a takeover and a pause end this, so the next typing looks its field up again.

Deleting, sending, paying and the other risky actions that [safety](safety.md) lists ask in the terminal first. The model learns that the action waits for you, and your no reaches it as declined.

The prompt tells the model to answer "where is" and "show me" with `annotate_screen`, which draws the pointer ring and a label over the target and clicks nothing. The tool tells the model to show first and then say what is there, and to read figures and names from the text when the result hands one back.

If you move the mouse while localdive acts, it cancels the pending actions and tells the model, then stays paused until you ask it to go on. Until you have spoken since you took over, localdive refuses a resume from the model and answers that it should wait until you ask it to continue. Only sound recorded after the takeover counts, so words you say as you grab the mouse do not. A pause the model asks for itself with `control_task` holds only the actions that were waiting to run: its next action ends the pause and runs. When you speak while the model talks, its voice stops.

`[omni] click_boxes` lets the model give a box as the last way to find a click target when localdive finds none. It is off: in our test on a 1280 x 800 frame, MiniCPM-o 5.5 placed its point 75 to 80 pixels above a Download button in 3 of 4 runs. `annotate_screen` keeps its boxes, since a mark in the wrong place clicks nothing.

## Configuration

| Key | Default | Meaning |
|---|---|---|
| `url` | `ws://127.0.0.1:8000/v1/realtime` | The realtime server |
| `model` | `MiniCPM-o-5.5` | The model name. The hosted API needs this one, `minicpmo-serve` takes any |
| `mode` | `omni` | `omni` sends audio and the screen, `audio` only audio |
| `api_key_env` | empty | The variable that holds the key of the server |
| `consent` | empty | The host off this computer that you agreed to send audio and frames to |
| `voice` | empty | A WAV file the model speaks like. Empty: the voice of the model repository |
| `frame_long_side` | `1024` | Pixels of the long side of each frame |
| `frame_quality` | `0.78` | JPEG quality of each frame |
| `max_spoken_tokens` | `0` | The `max_spoken_tokens` value of `session.init`. `0` leaves it out, so the server default applies |
| `click_boxes` | `false` | See above |

## Event log

`--events-jsonl` writes one JSON object per line. `t` counts seconds since the log opened, `mono` is the monotonic clock of the computer, `dir` is `send`, `recv` or `local`, and `type` names the message. Audio, frames and the voice appear only as sizes or flags, and API keys never appear. Lines such as `session.reopen`, `playback.stopped`, `takeover` and `tool.finished` record what localdive did between messages.

## Limits

- The bar and reply card of `localdive up` do not show omni sessions yet. The words print in the terminal.
- The pointer ring needs Qt and a display. On X11, Qt 6.5 and later also need `libxcb-cursor0`, and without it the ring stays off.
- In audio mode the model has no screen. In our test it named a place for a button anyway ("top right").
- The model often acts before you finish the sentence. In all four omni runs of our test, the tool call began before the last unit of speech went out.
- Because of that, say "do not" first when you only want to see a thing ("Do not click, just show me the Download button"), or start with `--observe`.
- Speakers can make the model hear itself. localdive removes the echo of the voice it plays. Headphones still work best.
- The model may speak a figure it read from the screen image before the result of a show, which carries the exact text, comes back.
