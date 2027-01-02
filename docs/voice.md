# Voice

localdive uses [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) for speech recognition, voice activity detection and speech synthesis. By default, [sounddevice](https://python-sounddevice.readthedocs.io/) handles microphone input and playback through PortAudio. Processing runs on your machine.

The `localdive[all]` installation includes the voice extra. The manual extra is `localdive[voice]` when you build a smaller installation.

## Listening modes

Always-listening mode is the default. Silero VAD segments complete utterances while the microphone stays open, including while localdive acts or speaks. Push-to-talk and microphone-off modes are available through configuration or `localdive up --listen`.

| Action | Windows and Linux | macOS |
|---|---|---|
| Talk or mute control | Ctrl+Alt+Space | Ctrl+Option+Space |
| Open the text box | Ctrl+Alt+L | Ctrl+Alt+L |
| Stop | Escape twice within 600 ms | Escape twice within 600 ms |

In push-to-talk mode, hold the talk key, speak, then release it. The default recorder captures mono float32 audio at 16 kHz.

Start the desktop interface with:

```sh
localdive up
```

## Wake word

By default localdive starts a sentence whenever it hears someone speak. Set a wake word and it ignores the microphone until you say the phrase:

```toml
[listen]
wake_word = "hey computer"
```

Say the phrase, then give your request. A short pause in between helps, above all before a single word such as "stop". One sentence can start within 8 seconds of the phrase, and then localdive goes back to waiting for the phrase. A cough or another noise does not end the wait. Losing the microphone or putting the computer to sleep does. The wake word applies to always-listening mode. The talk key, push-to-talk mode and the MCP `listen` tool work without it. Answering a confirmation by voice needs the phrase first, so that a stray "yes" in the room approves nothing; the buttons work without it.

Every word of the phrase has to be in the English lexicon of the model. If one is missing, localdive says which, and the modes that need no phrase go on working. `localdive doctor --voice` and **Save and check** in the settings look the phrase up as well, so you find out before the next start. The lookup reads the lexicon of the downloaded model and starts no speech model. With a wake word set, saying "stop" during a reply also needs the phrase first.

The phrase is spotted on your machine by the sherpa-onnx keyword spotter, and audio never leaves it. The model is `kws-zipformer-zh-en` (Zipformer keyword spotter, English and Chinese, 31 MB, checksum-verified). Its author publishes it under Apache-2.0 on the [model card](https://www.modelscope.cn/models/pkufool/icefall-kws-zipformer-zh-en-3M-2025-12-20), and a sherpa-onnx collaborator [confirmed that this covers the whole model folder](https://github.com/k2-fsa/sherpa-onnx/issues/3802#issuecomment-7663255872). The release archive itself has no license file, and the training data is not stated. `localdive setup --yes` and `localdive models pull voice` download it only when `listen.wake_word` is set and `listen.mode` is `always`.

When the phrase is heard and no sentence follows, localdive writes one warning to the log with the reason. The 4 seconds of sound that end with the phrase are kept in memory for the session, for the last 5 of these, and are never saved.

## Speech recognition

The voice registry includes these STT choices:

| Registry key | Model | Size | Languages | License |
|---|---|---|---|---|
| `stt-moonshine-tiny-en` | Moonshine tiny, quantized | 28 MB | English (default) | MIT |
| `stt-whisper-tiny` | Whisper tiny, int8 (light multilingual) | 111 MB | 99 languages | MIT |
| `stt-whisper-base` | Whisper base, int8 (accurate 99-language fallback) | 198 MB | 99 languages | MIT |
| `stt-parakeet-tdt-0.6b-v3` | Parakeet TDT 0.6B v3, int8 (accurate European) | 466 MB | 25 European languages | CC-BY-4.0 |
| `stt-gigaam-v4` | GigaAM v4 transducer, int8 | 159 MB | Russian and English | MIT |
| `stt-sense-voice` | SenseVoice small, int8 | 155 MB | Chinese, English, Japanese, Korean and Cantonese | Custom; see the FunAudioLLM/SenseVoiceSmall model card |

Setting the single `language` key in `config.toml` (for example `language = "de"`, `language = "tr"` or `language = "fr"`) selects matching multilingual speech models automatically:

- **Light (`tiny` profile or `listen.model = "light"`):** `stt-whisper-tiny` (111 MB, MIT, 99 languages).
- **Accurate (`balanced`/`max`/`hermes` or `listen.model = "accurate"`):** `stt-parakeet-tdt-0.6b-v3` (466 MB, CC-BY-4.0) for the 25 European languages it covers, `stt-sense-voice` for Chinese/Cantonese, and `stt-whisper-base` (198 MB, MIT) for all other languages such as Turkish, Arabic or Hindi.

When `language` is empty or `en`, localdive keeps the fast English default (`stt-moonshine-tiny-en`). You can always override it with any explicit registry key in `listen.model` (for example `stt-gigaam-v4`). Partial results decode the accumulated audio again.

Profile metadata in `src/localdive/models.toml` also records the multilingual preset defaults and the exact profile tags listed in [models](models.md).

### Speech server

If another program on the same computer already runs a speech to text model, localdive can use it instead of loading its own:

```toml
[listen]
server = "http://127.0.0.1:8080"
server_api = "openai"
server_model = ""
```

- `openai` is any server with the `/v1/audio/transcriptions` endpoint.
- `fluidvoice` is the local API of FluidVoice, a dictation app for macOS. Turn the API on in FluidVoice and set `server = "http://127.0.0.1:47733"`. The speech model selected there is used.

The audio is only sent to this computer: other addresses are refused, and redirects are not followed. What the server does with it is up to that server. localdive does not download its own STT model then, but still uses the VAD model to notice speech. If the server stops while you speak, localdive says so, drops that whole sentence and tries again with the next one.

## Spoken replies

| Registry key | Model | Size | Languages | License |
|---|---|---|---|---|
| `tts-kokoro-en` | Kokoro v0.19, int8, 11 voices | 98 MB | English (default) | Apache-2.0 |
| `tts-piper-amy` | Piper amy, low quality, int8 | 20 MB | English (light) | MIT (package); see model card for dataset |
| `tts-supertonic-3` | Supertonic 3, int8, 10 voices (`F1`–`F5`, `M1`–`M5`) | 123 MB | 31 languages (matching multilingual default) | OpenRAIL-M |

When `language` is set to a non-English language supported by Supertonic 3 (including German, Turkish, French, Spanish, Italian, Portuguese, Dutch, Polish, Russian, Arabic, Hindi, Japanese and Korean), localdive selects `tts-supertonic-3` automatically without needing external phonemizers or lexicons. With `language = "auto"`, localdive keeps English Kokoro TTS unless you set `reply.model = "multilingual"` explicitly. Note that while Supertonic-3's sample code is MIT, the model weights are licensed under BigScience Open RAIL-M (which carries use restrictions; see the model card's `LICENSE`). Set `reply.model` (or `reply.voice_name`, such as `"M1"` or `"F2"`) to override the voice explicitly.

Sherpa-onnx speech synthesis starts playback as chunks arrive. A stop interrupts the current sentence and clears queued speech.

## VoxCPM

OpenBMB's [VoxCPM](https://github.com/OpenBMB/VoxCPM) is an Apache-2.0 speech engine with multilingual synthesis and voice cloning. It needs PyTorch and runs best on a GPU or Apple Silicon. The default model is `openbmb/VoxCPM2`.

Install the voice and VoxCPM extras:

```sh
uv tool install "localdive[voice,voxcpm] @ git+https://github.com/EschatiaLabs/localdive"
```

Select VoxCPM in `config.toml`:

```toml
[tts]
engine = "voxcpm"
model = "openbmb/VoxCPM2"
cfg_value = 2.0
inference_timesteps = 10
normalize = false
```

For continuation-style voice cloning, add `prompt_wav = "/path/to/speaker.wav"` and the exact `prompt_text` transcript. VoxCPM2 also accepts `reference_wav` for reference-only cloning. The other generation settings are `min_len`, `max_len`, `denoise`, `retry_badcase`, `retry_badcase_max_times` and `retry_badcase_ratio_threshold`. Set `denoise = true` to load and use the denoiser for prompt or reference audio.

The first use downloads the model weights. VoxCPM generates a complete waveform before playback, and stop interrupts playback.

## Interruption and echo handling

Speech can interrupt reply audio while the microphone stays open. A stop word cancels the current task. Any other utterance cancels it and starts a correction with the previous request as context.

While a confirmation is open, only a short, explicit yes such as "yes" or "go ahead" allows. "ok" or "sure" alone does not, a question such as "you sure?" leaves it open, and any "no" denies. Words that often only agree, such as 그래, 对 or ええ, do not allow alone either, and "si" allows only with its accent, as in "sí" or "sì". A yes said as a question comes through speech recognition without a question mark, so a spoken "yes" meaning "what?" still allows: answer "no" or "stop" when in doubt.

By default, `EchoFilter` uses the audio sent to the speaker to estimate and subtract the reply picked up by the microphone. The partitioned frequency-domain filter covers a 0.4 second tail. Its quality has not been measured.

On macOS 10.15 or later, you can let the system cancel echo. Add this setting to the existing `[listen]` section of your configuration and restart localdive.

```toml
[listen]
macos_voice_processing = true
```

While listening, localdive captures the microphone and plays replies through the same `AVAudioEngine`. Use the system default microphone and speaker. Selecting `listen.input_device` or `reply.output_device`, disabling `macos_voice_processing`, or failing to start the native engine puts localdive back on PortAudio and `EchoFilter`. Setting `echo_cancellation = false` disables both paths. If a device change stops the microphone, localdive reopens the audio devices.

You can still speak over a reply. During native playback, automatic interruption ignores very quiet speech onsets to reduce false triggers. If quiet speech goes unnoticed, move closer to the microphone or use push-to-talk. Headphones help with loud speakers, rooms with a long echo, or repeated false interruptions. See [duplex sessions](duplex.md) for interruption settings and events.

You can adjust microphone sensitivity and gain in `config.toml` or from the **Audio & Microphone** tab in the desktop settings dialog: `listen.vad_threshold` tunes Silero VAD sensitivity (`0.05` to `0.95`), `listen.input_gain_db` applies static gain (`-12.0` to `+24.0` dB), and `listen.agc = true` enables software automatic gain control with a noise-floor gate so quiet voices are boosted without amplifying background silence. See [configuration](configuration.md) for all settings.

## Model downloads and cache

Download the speech models before the first use:

```sh
localdive models pull voice
```

The command downloads only what is missing for the configured voices. Archives and data files are checked against published SHA-256 values before use. Models are stored below the `localdive/models` directory in the platformdirs user cache.

The registry includes the English lexicon and text normalization data required by Kokoro and Piper. Downloads resume from partial files where possible, and a checksum mismatch rejects the asset.

## Check audio support

```sh
localdive doctor --voice
```

The voice checks list models, audio devices and the selected echo path without recording. The native check verifies software support. The device is tested when listening starts. To measure latency and check for silence, run `localdive doctor --audio-latency`, which records 50 ms of microphone input.

On macOS, grant **System Settings > Privacy & Security > Microphone** to the host app. On other systems, check the selected microphone and PortAudio installation when the doctor reports an audio-device error.

No microphone permission is needed for typed tasks. The MCP tools `say` and `listen` need the voice extra and the speech models on the same machine.
