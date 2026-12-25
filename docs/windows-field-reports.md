# Windows field reports and platform matrix

localdive relies on reproducible reports from real Windows machines to verify display scaling, multi-monitor coordinates, audio devices and User Interface Privilege Isolation (UIPI) boundaries. Use the [Windows field report issue form](https://github.com/EschatiaLabs/localdive/issues/new?template=windows-field-report.yml) or the Markdown template below to record passing and failing checks.

## What to check

Run `localdive doctor` (and `localdive doctor --voice` when testing audio) before recording interactive checks:

1. **Opening the bar:** start `localdive up`, verify the resident bar appears without clipping, fold it to the idle orb and reopen the text input with `Ctrl+Alt+L`.
2. **Pointer alignment:** run `localdive point` and `localdive do ... --show` on controls near window edges and across monitors with different DPI scale factors (`100%`, `125%`, `150%`, `175%`, `200%`).
3. **Click and type accuracy:** run a short `localdive do` task that clicks a named button and enters non-private sample text into an input field.
4. **Escape twice:** press `Escape` twice within 600 ms during an active task or reply and confirm input and speech stop immediately.
5. **Tray actions:** verify `Show localdive` (`Ctrl+Alt+L` toggles show/hide), `Settings / Models`, muting/unmuting the microphone, toggling spoken replies, `Start at login` and quitting from the Windows notification area icon.
6. **Start at login:** run `localdive autostart enable`, confirm `localdive autostart status` prints `enabled` (HKCU `Run` entry without administrator rights) and clean up with `localdive autostart disable` if undesired.
7. **Microphone mute:** mute and unmute from both the tray menu and `Ctrl+Alt+Space`, confirming VAD levels and transcription stop while muted.
8. **Interruption during speech:** with headphones connected and `reply.voice = true`, speak `stop` or a correction while TTS is playing and verify playback stops (`reason = "interrupted"`).

## Remove private data before sharing evidence

Close private windows, messaging apps, password managers and browser tabs before starting a field check:

- **Event and run logs:** run `localdive logs --redact` to print `last-run.log` with configured API keys, typed text, usernames and home directory paths replaced. When capturing duplex events via `localdive up --headless` or inspecting `actions.jsonl` (on Windows, `platformdirs.user_data_dir("localdive")` and `user_config_dir("localdive")` resolve to the same `%LOCALAPPDATA%\localdive\localdive` directory shown by `localdive config path`), delete or mask window titles, spoken transcripts, usernames (`C:\Users\<user>`) and local paths before uploading.
- **Doctor and config output:** review `localdive doctor --voice` and `localdive config show` output and replace any personal device labels, hostnames, custom URLs or unselected local model tags you do not want public.
- **Screen captures:** prefer text logs and deterministic apps (`Notepad`, `Calculator`, Windows `Settings`, or `tests/desktop/practice_app.py`) over desktop screenshots. Crop or omit screenshots that show personal files, account names, notifications or paths.

## Reusable field-report template

Use the [GitHub issue form](https://github.com/EschatiaLabs/localdive/issues/new?template=windows-field-report.yml) (`.github/ISSUE_TEMPLATE/windows-field-report.yml`) or copy this template into a pull request or issue comment:

````markdown
### Windows field report

- **Windows build:** Windows 11 24H2 (10.0.26100.xxxx)
- **Monitors and display scale:**
  - Monitor 1 (primary): 2560x1440 @ 150%, landscape, origin (0, 0)
  - Monitor 2 (secondary): 1920x1080 @ 100%, left of primary, origin (-1920, 0)
  - `monitor` setting: `0`
- **GPU and microphone device:**
  - GPU: <GPU model and VRAM>
  - Microphone: <device name and host API, e.g. USB Mic (WASAPI)>
  - Output: <wired headphones / speakers (WASAPI)>
- **Target app and privilege level:**
  - App: <app name> (`standard` or `elevated`)
  - localdive process: `standard` or `elevated`
- **localdive version, profile and voice setting:**
  - Version: localdive 0.2.5 on Ollama 0.12.11
  - Profile: `balanced` (`decision` planner)
  - Voice: `listen.mode = "always"`, `reply.voice = true`, `listen.barge_in = "auto"`, `language = "en"`

### Checks

| Check | Result (`pass` / `fail` / `not tested`) | Notes |
|---|---|---|
| Opening the bar (`localdive up`, `Ctrl+Alt+L`) | | |
| Pointer alignment (`localdive point`, `--show`) | | |
| Click and type accuracy (`localdive do`) | | |
| Escape twice (`escape escape`) | | |
| Tray actions (`Show localdive`, `Settings / Models`, mute mic, toggle voice replies, `Start at login`, quit; `Ctrl+Alt+L` toggles show/hide) | | |
| Start at login (`localdive autostart status`) | | |
| Microphone mute (tray and `Ctrl+Alt+Space`) | | |
| Interruption during speech (barge-in / `stop`) | | |

### Smallest reproduction steps

1. ...
2. ...
3. ...

### Redacted event log

```text
<Paste redacted `localdive doctor --voice` and `localdive logs --redact` or headless JSONL events>
```

### Focused defect issues

- <Link one bug report per confirmed defect, or write "None">
````

## Windows platform matrix

The matrix below records verified passes, confirmed failures and open Windows 11 configurations that still need contributor field reports. Keep failed rows visible until a fix is verified on matching hardware.

### Recorded Windows results

| ID | Windows build | Monitors and scale | GPU and audio | Target app and privilege | Profile and voice | Scope checked | Result | Notes and defect reference |
|---|---|---|---|---|---|---|---|---|
| `win-ci-desktop` | Windows Server / `windows-latest` CI runner | Single display @ `100%` | Runner virtual GPU; no microphone (`off`) | `Practice App` (`standard`); localdive `standard` | Deterministic harness (no LLM), `QT_QPA_PLATFORM=windows` | Window focus, UI Automation controls, click, Unicode typing, `Ctrl+N`, click-through pointer overlay, physical/input unit match (`tests/desktop/test_real.py`) | `pass` | Runs automatically in CI on every PR |
| `win10-field-negative-origin` | Windows 10 `10.0.19045` | Dual display @ `100%` (`2560x1440` at `(0, 0)` + `1920x1080` at `(-1920, 161)`) | NVIDIA GTX 1080 (8 GB VRAM); CLI / desktop checks | Standard desktop windows; localdive `standard` | Ollama local profiles | Negative-origin left-of-primary multi-monitor coordinate mapping and desktop capture | `pass` | Reported by `@Tretboot` in `#47` |
| `win10-pilot-tiny-core` | Windows 10 `10.0.19045` | Dual display @ `100%` (`2560x1440` at `(0, 0)` + `1920x1080` at `(-1920, 161)`) | NVIDIA GTX 1080 (8 GB VRAM); CLI text (`listen.mode = "off"`) | `Practice App` (`standard`); localdive `standard` | `tiny` (`qwen3.5:2b` + `deixis-0.8b`), Ollama, `decision` planner | Click, toggle, combo box, typing, list select, double-click, shortcut, canvas button, multi-step navigation, Show me pointer, missing-button refusal | `pass` (`57/57` expanded, `51/51` patch) | Median 6.8–6.9 s/task on `windows10-x5670-24gb-gtx1080-8gb`; see [desktop benchmark](benchmark.md#initial-windows-pilot) |
| `win10-pilot-balanced-core` | Windows 10 `10.0.19045` | Dual display @ `100%` (`2560x1440` at `(0, 0)` + `1920x1080` at `(-1920, 161)`) | NVIDIA GTX 1080 (8 GB VRAM); CLI text (`listen.mode = "off"`) | `Practice App` (`standard`); localdive `standard` | `balanced` (`qwen3.5:4b` + `deixis-4b`), Ollama, `decision` planner | 16 of 17 core tasks + 3 visual picture-click tasks (`photo_open`, `photo_map`, `photo_market`) | `pass` (`48/51` core, `9/9` picture click) | Core action, typing and visual click tasks passed; `ask_picture` failed below |
| `win10-defect-ask-picture` | Windows 10 `10.0.19045` | Dual display @ `100%` (`2560x1440` at `(0, 0)` + `1920x1080` at `(-1920, 161)`) | NVIDIA GTX 1080 (8 GB VRAM); CLI text (`listen.mode = "off"`) | `Practice App` (`standard`); localdive `standard` | `balanced` (`qwen3.5:4b` + `deixis-4b`), Ollama, `decision` planner | Read-only list question (`ask_picture`) | `fail` (`0/3`) | Clicked `Photo.png` instead of answering without changing selection; see defect reproduction below |
| `win10-defect-ask-photo-text` | Windows 10 `10.0.19045` | Dual display @ `100%` (`2560x1440` at `(0, 0)` + `1920x1080` at `(-1920, 161)`) | NVIDIA GTX 1080 (8 GB VRAM); CLI text (`listen.mode = "off"`) | `Practice App` (`standard`); localdive `standard` | `tiny` and `balanced`, Ollama, `decision` planner | Read-only visual sign text question (`ask_photo_text`) | `fail` (`0/3` both profiles) | Routed `run` to click `OPEN` in the image instead of returning a text-only answer; see defect reproduction below |
| `win11-field-26100` | Windows 11 `10.0.26100.9711` | Windows 11 desktop | Local desktop / voice setup | Desktop apps (`standard`); localdive `standard` | Local runtime | Initial Windows 11 field run (UI Automation active-window init and runtime checks) | `fail` (defects split) | Reported by `@6vfa154-rgb` in `#47`; defects split into `#59`, `#60` and `#61` |
| `win11-field-26300-dual` | Windows 11 Pro (`26300`) | Dual `2560x1440` @ `100%` | NVIDIA RTX 3090; USB headset | Desktop apps (`standard`); localdive `standard` | Local runtime + voice | Real-hardware Windows 11 dual-QHD and USB headset field report | `reported` (`#350`) | Reported by `@oceanmasterza` in `#350` |
| `win-uipi-mismatch` | Windows 10 / Windows 11 | Any DPI scale | Any GPU; voice or text | Elevated target (`Task Manager` / admin app) with `standard` localdive | Any profile | Click and keyboard input into an elevated window from a non-elevated localdive session | `fail` (OS boundary) | Windows UIPI drops synthetic input to higher-integrity windows; `localdive doctor` emits a `Windows input` note and [troubleshooting](troubleshooting.md#windows-input-fails-for-one-app) documents running elevated only when required |

### Open Windows 11 target matrix (help wanted)

Submit a field report to fill or verify any row below on real Windows 11 hardware:

| Target slot | Windows build | Display scaling and monitors | Audio device | Privilege pair (localdive -> app) | Priority checks | Status |
|---|---|---|---|---|---|---|
| `win11-single-100` | Windows 11 23H2 / 24H2 | 1 monitor @ `100%` | Built-in or USB mic (WASAPI) + headphones | `standard` -> `standard` (`Settings`, `Notepad`) | Bar open, pointer alignment, click/type, Escape twice, tray, autostart, mute, speech barge-in | Needs field report |
| `win11-single-125-150` | Windows 11 23H2 / 24H2 | 1 monitor @ `125%` or `150%` | Built-in array or USB mic (WASAPI) + headphones | `standard` -> `standard` (`Notepad`, browser, `Calculator`) | High-DPI pill placement, ghost-cursor/ring alignment, click/type accuracy, Escape twice | Needs field report |
| `win11-single-200` | Windows 11 23H2 / 24H2 | 1 monitor @ `200%` (4K / Surface) | Built-in mic + speakers / headphones | `standard` -> `standard` | Overlay text legibility, target box bounds, `max_side` downscale click accuracy | Needs field report |
| `win11-dual-mixed-dpi` | Windows 11 23H2 / 24H2 | 2+ monitors with mixed scaling (for example `150%` primary + `100%` left/secondary) | USB or headset mic (WASAPI) | `standard` -> `standard` across both displays (`monitor = 0` and `monitor = 2`) | Negative-origin coordinate mapping, cross-monitor pointer layer, window focus | Needs field report |
| `win11-audio-bluetooth` | Windows 11 23H2 / 24H2 | Any scaling | Bluetooth headset (hands-free mic + playback) vs. wired WASAPI | `standard` -> `standard` | `localdive doctor --voice` latency, tray/`Ctrl+Alt+Space` mute, TTS barge-in (`stop` and correction) | Needs field report |
| `win11-elevated-pair` | Windows 11 23H2 / 24H2 | `125%` or `150%` | Optional (`--no-voice` or WASAPI mic) | `standard` -> `elevated` (verify clear failure note) and `elevated` -> `elevated` | UIPI failure message when standard, accurate click/type and Escape twice when elevated | Needs field report |

## Turn confirmed defects into focused issues

A field report records the whole machine run, while bugs are fixed one cause at a time. Whenever a check fails reproducibly:

1. Re-run the smallest command that triggers the failure (for example `localdive point "..." --verbose` or `localdive do "..." --verbose`) and collect `localdive logs --redact`.
2. Open a separate [bug report](https://github.com/EschatiaLabs/localdive/issues/new?template=bug.yml) for each distinct defect instead of bundling unrelated DPI, audio and privilege bugs into one issue.
3. Include the exact Windows build, per-monitor scale and layout, privilege level of both processes, model profile, minimal reproduction steps, expected vs. actual result and redacted log lines, then link the new bug number from the matrix row.

### Confirmed defect reproductions from recorded runs

- **`ask_picture` clicks instead of answering (`balanced`, Windows `10.0.19045`):**
  1. Start the practice file-list screen (`uv run python tests/desktop/run.py --only core` task `ask_picture`, where `Report.txt` starts selected and `Photo.png` is listed).
  2. Run `localdive run "Which file in the list is a picture?" --profile balanced`.
  3. **Expected:** `run` routes to `answer` and names `Photo.png` without changing the list selection.
  4. **Actual:** `run` clicks `Photo.png`, mutating the app selection (`0/3` pass on `balanced`; `3/3` pass on `tiny`).

- **`ask_photo_text` clicks embedded artwork text instead of answering (`tiny` and `balanced`, Windows `10.0.19045`):**
  1. Open the visual sign fixture (`tests/desktop/run.py --only visual` task `ask_photo_text`).
  2. Run `localdive run "Read the word printed on the sign in the picture." --profile tiny` (or `--profile balanced`).
  3. **Expected:** `run` answers `OPEN` with zero mouse clicks (`events == []`).
  4. **Actual:** `run` routes to an action and clicks the word `OPEN` in the picture (`events == ['photo:open']`, `0/3` pass).

- **Previously isolated and resolved Windows field defects (reference examples):** field-report defects split from `#47` including UI Automation initialization on active windows (`#59`, `#60`, `#61`), `localdive config edit` Notepad path quoting (`#118`), duplicate microphone names across Windows audio APIs (`#119`), multi-turn `BitBlt` capture errors in `localdive up` (`#125`), and Start Menu / `App Paths` folder entries when opening apps (`#132`, `#170`).
