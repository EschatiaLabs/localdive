# Troubleshooting

Start with the checks that match your problem:

```sh
localdive doctor
localdive doctor --voice
localdive version
localdive models list
localdive config show
```

Include your OS, display server, Python version, model runtime and redacted doctor output when asking for help.

## Doctor output

The doctor uses every part the way a task does: it takes a screenshot, reads the controls of the front window, moves the mouse by one pixel and back, and asks each model a real question. Open any app first, so there is a window to read.

| Line starts with | Meaning |
|---|---|
| `OK` | This part was used just now and worked |
| `FIX` | This part does not work. The `Fix:` line says what to do |
| `NOTE` | localdive works, with a limit you should know |
| `NOT CHECKED` | This part was not tried, so nothing is known about it |

The last line sums it up. The exit code is `1` when there is something to fix.

| Check | What it proves, and what to do |
|---|---|
| `System` | Your system, Python and localdive version. Put this line in a bug report. |
| `Display` | Linux only. On Wayland, localdive sees only X11 programs that run through XWayland. |
| `Input` | Linux only. The way of the mouse and the keyboard, and why it was chosen. A `NOTE` means that native Wayland windows get no input. See [input on Wayland](install.md#input-on-wayland). |
| `X11 compositor` | Linux/X11 only. Install and start a compositing manager such as `picom` or `xcompmgr` for translucent overlay windows. |
| `Model of the brain`, `Model of the eyes`, `Model of the decider` | With `--quick`, a missing model is not installed. Run `localdive models pull <profile>` to install the configured profile. |
| `Voice` | Only checked with `--voice`. Run `localdive doctor --voice` to check voice models and microphone. |
| `Windows input` | Windows only. Apps that run as administrator ignore localdive unless it runs as administrator too. |
| `Overlay` | Qt starts. The fix names the missing package or system library. |
| `Configuration` | The config file cannot be read. Correct the line it names, or run `localdive setup --yes`. Your old file is kept next to the new one. |
| `Runtime ...` | A model server answered with this list of models. |
| `Accessibility permission`, `Screen & System Audio Recording permission` | macOS only. The line names the app that needs the permission. Switch it on, quit that app and open it again. |
| `Screenshot` | A picture of the screen arrived. One single color means that the screen is locked or asleep. |
| `Controls of the front window` | localdive can read buttons and fields by name. A `NOTE` means that this app shows none, and the vision model takes over there. |
| `Mouse` | The pointer moved and came back. Wayland does not tell where the pointer is, so it is `NOT CHECKED` there. |
| `Language model` | The model answered with a tool call. |
| `Decision model` | The model gave probabilities and chose the right one of two actions. |
| `Vision model` | The model found a button in a test picture. A `FIX` here with a model of your own often means that `eyes.adapter` does not fit it. |
| `Memory` | Ollama keeps all models loaded together. A `NOTE` explains why each step is slow on your computer. |
| `Speech models`, `Reply voice`, `Microphone`, `Speaker`, `Echo cancellation`, `Audio devices` | Use `--voice` to check without recording. Add `--audio-latency` to record 50 ms for the `Audio latency` check. `Reply voice` names the language and TTS model used for spoken replies; a `NOTE` means a non-English language falls back to the English voice. |

"Loaded in" is the time a model needs once, "answered in" the time of every answer after that.

## `localdive` is not found

Open a new shell after installation. Check that uv's tool bin directory is on `PATH`, usually `$HOME/.local/bin` on macOS and Linux or `$env:USERPROFILE\.local\bin` on Windows.

Reinstall from GitHub if the tool is missing:

```sh
uv tool install "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

## Setup does not download models

`localdive setup` only recommends a profile and prints the pulls. Approve them with:

```sh
localdive setup --yes
```

To select a profile manually, run `localdive models pull balanced` or another name from `localdive models list`. A download that was interrupted goes on where it stopped.

"Ollama is installed but not running" needs `ollama serve` on Linux, or the Ollama app on Windows and macOS.

"needs more memory than this computer has" is a warning. The profile is installed anyway. Use the smaller one it names when answers are slow.

## No local runtime is detected

Check the expected loopback endpoint:

- Ollama: port `11434`.
- LM Studio: port `1234`.
- llama.cpp or mlx-vlm: port `8080`.
- vLLM or Rapid-MLX: port `8000`.

Only one runtime can be detected at a shared port. For a server on another port, set `brain.base_url` and `eyes.base_url` in the configuration. Confirm that each model identifier matches the server exactly.

## macOS permission failures

macOS gives permissions to the app that starts localdive. Run `localdive doctor` from the same app you use for your tasks: it names the app and the pane under **System Settings > Privacy & Security**. Quit and reopen the app after a change.

Without the permission for screen recording, macOS still gives localdive a picture, but the windows are missing in it. localdive then looks at your wallpaper and finds nothing.

## Windows input fails for one app

Check whether that app runs as administrator. A standard localdive process cannot control an elevated target. When a click in such an app changes nothing, localdive says that the app runs with administrator rights. Use an elevated PowerShell window for localdive only when the target requires it.

## Linux display problems

For X11, confirm that `DISPLAY` is set inside the desktop session. A headless SSH session has no screen or input desktop by default. Native Wayland capture remains on the roadmap.

### No click or text arrives on Wayland

Run `localdive doctor` and read the `Input` line. With the RemoteDesktop portal:

- "localdive may not use the mouse and the keyboard" means that the dialog of the desktop was closed, or that the screen was shared without **Allow Remote Interaction**. Run the task again.
- "is on a monitor that is not shared with localdive" means that you chose fewer monitors than the task needs. Restart localdive and share all of them.
- "The keyboard layout has no key for" names the characters that GNOME cannot type with the active layout. Switch the layout or paste the text yourself.
- Nothing is typed although the task goes on: with several keyboard layouts, localdive may take the wrong one for the active one. Put the layout you need first in the keyboard settings and switch to it.

### NixOS

NixOS does not ship `/etc/ld.so.cache` or FHS paths like `/usr/bin/python3`. Enable AT-SPI2 in your system configuration (`services.gnome.at-spi2-core.enable = true;`), and if you install localdive outside Nixpkgs (for example with `uv` or `pip`), expose `libX11` (and `libGL` / `libEGL` for the Qt overlay) via `programs.nix-ld.libraries` or `LD_LIBRARY_PATH` so XKB key mapping and X11 compositor detection can load `libX11.so.6`.

## Overlay or voice dependencies are missing

The full installer includes both extras. Reinstall with:

```sh
uv tool install "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

A base installation can add the relevant extra through its package manager. Use `ui` for PySide6 and `voice` for sherpa-onnx plus sounddevice.

### Pointing without `localdive up`

`localdive point` and `localdive do ... --show` open a temporary pointer when Qt and a display are available. The final pointer remains visible for three seconds. In a headless session, these commands print the target coordinates and target box when available. They also print ``Run `localdive up` to see the pointer on screen.``

### Qt system library failures

A warning that names `libEGL.so.1` means PySide6 is installed and its Linux system libraries are incomplete. On Debian and Ubuntu, install the missing library with:

```sh
apt install libegl1
```

For another Qt library or platform plugin error, install the Qt system libraries for your OS and check the display settings in the warning. `localdive do` and `localdive point` continue without the overlay after the warning. `localdive up` exits with the same warning because it needs Qt. `localdive doctor` reports the error and its fix on the `Overlay` line.

## Messages of a task

| Message | What to do |
|---|---|
| `Cannot find ...` | Bring the window with the target to the front and use the name that is on the screen. |
| `I am 45% sure. [y/N]` | The decision model was unsure. Answer `y` to go on. `act_min_confidence` in the [configuration](configuration.md) sets the limit. |
| `No terminal is connected to answer this question` | The command ran in a script or a pipe. Run it in a terminal. `--yolo` allows risky actions without a question. |
| `You said no, so nothing was done.` | Run it again and answer `y` if you want it after all. |
| `Cannot connect to Ollama at ...` | Start Ollama. `localdive doctor` shows which server is used. |
| `Ollama took longer than ... seconds while ...` | The computer is too slow for this model, or short of memory. Use a smaller profile, or raise `brain.timeout`. |
| `The model server returned HTTP ...` | The text after it comes from the server. `localdive doctor` asks each model on its own. |
| `The keyboard layout in use has no key for ...` | Use a key of your layout, or switch the layout. |
| "localdive cannot find your desktop" | Linux. The program that started localdive did not pass `DISPLAY` on. Add it to the `env` of localdive in that program's settings. |
| `The speech models are missing: ...` | Run `localdive models pull voice`. Typing works without them. |
| "localdive cannot use the microphone: ..." | Connect a microphone and allow it in the system settings. |

`localdive logs` prints the last run with every step.

## Audio errors

Run `localdive doctor --voice`. Check that the microphone has input channels, the host app has permission and PortAudio is available to sounddevice. On macOS, restart the host after granting Microphone access. Typed tasks do not need a microphone.

## MCP actions are refused

A risky action needs an overlay confirmation, MCP elicitation or an explicit risk override. Upgrade or configure the client to support elicitation. Use `localdive mcp --allow-risky` only when you accept every action allowed by the task.

`point` needs `localdive up`. `say` and `listen` need the voice extra and the speech models, see `localdive doctor --voice`.

## Get more help

Use [GitHub Discussions](https://github.com/EschatiaLabs/localdive/discussions) for setup questions. Open a bug report with reproduction steps and redacted diagnostics (`localdive logs --redact`), or submit a [Windows field report](windows-field-reports.md) to record scaling, multi-monitor, audio and privilege checks. Use private vulnerability reporting for security issues, following [SECURITY.md](../SECURITY.md).

### Check a native Wayland session from a source checkout

On a disposable single-monitor GNOME or KDE session, close private windows, release all keys and run
`/usr/bin/python3 scripts/wayland_probe.py` with the desktop's Python 3.11+, PyGObject, GTK 3,
GStreamer 1.0 introspection, video converters and the PipeWire source plugin installed.
Share only the test monitor and allow pointer and keyboard access in the desktop prompt.
Do not switch windows or type during the test. If the test window loses focus, end the test.
The portal grants control of the desktop during the check. Deny the prompt to cancel.

The probe checks a fullscreen test field, clicks it and types eight random hexadecimal characters
through RemoteDesktop. Only an exact match changes the colour checked in a fresh PipeWire frame.
No frames are saved. There is no automatic retry. Report the desktop, input and capture results
without sharing a screenshot. A pass applies only to this probe. Normal tasks use the backends shown by
`localdive doctor`.
