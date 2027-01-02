# Changelog

All notable changes to localdive are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- After you take over the mouse in `localdive omni`, the model can no longer resume by itself: a `control_task` resume that comes before you have spoken since the takeover is refused with "wait until the user asks you to continue". localdive hears your voice with its own speech detector on the sound it sends, and counts only sound recorded after the takeover, also sound its echo filter held back at the start of a reply.
- Showing a target, with `localdive do` or the `annotate_screen` tool of `localdive omni`, can point at plain text when no control has the name. A visible text that is the target, or starts with it as a word, will do: "the population" finds Population (31 December 2025). Else the shortest visible text with the target's words in a row, whole words with case and punctuation left out, will do, so "5.3 million residents" finds the lead paragraph of Ankara. On Linux the ring goes around those words through the text's accessibility interface, also when a longer text starts with them, such as a paragraph named by its opening words, elsewhere around the whole text, and two such texts of the same length are not chosen between. The result tells the sentence that holds the words and the next one, at most 240 characters of the page's text, so the model reads a figure from the page's own words. On Linux the whole text is read from the page. Elsewhere only the first 120 characters of a text are known, so a sentence that reaches that point ends in " ..." in place of its last word, which may be cut. `annotate_screen` tells the model to show first and then say what is there, and to read figures and names from that text when the result hands it back. A target that ends with a kind word, such as "the Save button" or "the second Edit link", looks only for a control. A number or a kind word elsewhere in the target, as in "the second largest city" or "the list of districts", is read as plain words. When a control with nearly the name and a text that holds the words among others both fit, such as Save draft and a sentence with "save" in it, localdive asks which one you mean. A text that is the target itself, such as a History heading beside a link to History of Konya, is taken without a question, and a link inside the text counts as a part of it. Clicks and typing still need a control.
- On Linux, a web page scrolled past the top of its page wrapper no longer loses what is in view from its accessibility tree. Chromium stops calling such a wrapper showing while the article inside it fills the view, and localdive read the whole article as off screen in the short pass for hidden parts, without its text. Parts in view are now read as shown, with their text, in a short pass of their own, so the parts below the view cannot crowd them out. The parts nearest to what is shown are read first, and no more than 50 questions about parts out of sight wait for the app at once, so what is in view is read the same beside 300 parts out of sight or 60 long sections.
- On Linux, what Chromium shows is placed at Chromium's own numbers when its window stands at the top left corner of the screen. localdive took the frame for a GTK 4 one and counted from the edge of the window inside its invisible shadow, so every box stood 4 pixels to the right, for `localdive do` and `localdive omni` alike, and a ring around a few words touched their first letter.
- `localdive omni` says at the start, in one line with the fix, when no eyes model is configured, its address is not valid, or the one on this computer refuses the connection. Targets are then found through the accessibility tree alone, and a target the tree does not have tells the model to scroll to look for it or ask you, with a short note that the eyes model is not answering.
- In `localdive omni`, a pause the model asks for itself with `control_task` no longer refuses its next action. The pause holds the actions that were waiting to run, and the next action ends it. A pause from a takeover still holds until the model calls resume.
- In `localdive omni`, typing right after a click on a text field goes into that field. A `type_text` with no target, or with the clicked target within 10 seconds, types there without a second lookup, which once found the browser's address bar, while the field the click focused still has the focus. Typing with Enter, any other tool, a takeover and a pause end it. The `type_text` tool tells the model to name the field every time, and the same one after a click; an empty target types at your cursor.
- `localdive omni` asks the model for the exact visible text or accessible name of a target, with any description in its own `description` field. A kind word steers the role before the eyes model is asked, so "search box" and the target of `type_text` find the Search Wikipedia field on Wikipedia. It takes a field inside the web page whose name starts with its words, never the browser's own bar in any language, and a button or link only by its exact name. On macOS and Windows, which do not tell yet what is inside the page, it takes exact names only. A described target such as "Go to Releases" is looked up by the name inside it, and a target that starts with a name, such as "Edit profile" next to an Edit button, is looked up whole. A target that is not found tells the model to scroll and try again when it may be further down.
- On Linux, text typed into a GTK3 field arrives whole when it has letters outside ASCII. localdive gave AT-SPI's `InsertText` the length of the text in characters, AT-SPI reads it in bytes, and the field kept only that many bytes, so " güneşli" arrived as "güneş" while the typing reported success.
- In `localdive omni`, a `type_text` with no target fails when the window lists text fields and none has your cursor, and tells the model to name the field it wants to type into. It used to click the browser's address bar, the only textbox on a page whose search box is a combobox, and type there. A window that lists no field or gives no accessibility tree, such as a terminal, still takes the text at the keyboard focus.
- In `localdive omni`, with the eyes model down, a target the accessibility tree does not name tells the model that localdive cannot find it by its name and cannot look at the screen, so it should scroll if the target may be further down, or ask you. It used to say the target was not on the screen, also for an icon in plain view.

## [0.4.0] - 2027-01-02

### Added

- `localdive omni` talks with MiniCPM-o 5.5 in one realtime session: the model hears the microphone, sees one screen frame per second, speaks and calls localdive's tools, which go through the same executor, safety policy, confirmation and takeover watcher as a typed request. `localdive omni check` tests the server, `localdive setup --omni local` and `localdive setup --omni hosted` save the `[omni]` section, and `localdive doctor` gets one line for it. The optional extra is `localdive[omni]`. See [omni engine](docs/omni.md).
- The release page gets a `SHA256SUMS` file with the SHA-256 sum of every file that is attached to it. [Check a download](docs/install.md#check-a-download) shows how to use it (#30).
- `localdive history resume` finds the last unfinished task, asks, and runs it again from the beginning. It keeps the task in the same app, and it refuses a request with text that was left out of the history. New history lines also store the app and the number of steps (#414).
- `localdive doctor --voice` and **Save and check** in the settings check the wake word. A word that the keyword spotter does not know is named with a `fix` line, where it used to stop the listener at the next `localdive up` (#495).
- Control web pages through the Playwright MCP server. With a `[browser]` section in `config.toml`, the MCP server and the `llm` planner get `browser_navigate`, `browser_click` and `browser_type`, which find controls by name in the page and follow the same safety policy. The browser profile is temporary by default (#24, thanks @nexxucc).
- On GNOME and KDE under Wayland, the mouse and the keyboard go through the RemoteDesktop portal, so clicks, dragging, typing and scrolling reach native windows. The desktop asks for consent once per session. `localdive doctor` shows which way input takes and why, and `input_backend` pins one. X11 sessions work as before. Tested on GNOME 50, and on KDE Plasma 6.6 only in a headless session (#17).

### Changed

- The first request after `localdive up` is routed in about 10 ms instead of half a second: the preload compiles the command parser and loads the capture libraries in the background. A capture on a single monitor skips the pointer lookup (#544).

### Fixed

- A scroll or a click that glides the pointer is no longer cancelled as a takeover while nobody touches the mouse. The takeover watcher reads the pointer on its own thread and could see a step of localdive's glide before the actuator had recorded it. The actuator now records each step before it moves the pointer, and the watcher accepts any place on the line of the glide. The watcher counts the steps, since two steps can carry the same timestamp on Windows before Python 3.13. Moving the mouse away during or right after a glide still pauses the task.
- `localdive do` in a terminal can click a control behind the empty part of the bar of a running `localdive up` (#430).
- The question card in the bar has room for questions with two or more lines (#446).
- `localdive mcp` and `localdive report` name the file and the fix when `config.toml` is broken. `mcp` used to blame `--http`, and `report` ended with a traceback.
- Rows in macOS System Settings are named by the text inside them, so localdive can click them (#461).
- A task that stays in one app with `--app` no longer switches to, closes or minimizes windows of other apps (#476).
- With `--app`, a dry run of `switch to`, `close` and `minimize` refuses a window of another app as the real run does, a window of the chosen app wins over a window of another app with the same title, and a window without a title is named by its app (#481).
- Moving the mouse before the first step of a task pauses the task. It no longer ends it with "The user took over".

## [0.3.0] - 2026-12-26

### Added

- Set `task_history = true` and localdive keeps a line per finished task in `history.jsonl`, so that a request such as "continue where I left off" can build on earlier ones. It is off by default, leaves out quoted and typed text and API keys, and sends the last three tasks only to a language model on this machine. `localdive history` prints them and `localdive history clear` deletes them (#78) (#266, thanks @RishiGoswami-code).
- LM Studio and MLX have ready-to-use presets, rapid-mlx is detected on port 8000, and Gemma 4 E4B and Qwen 3.5 9B are available as uncalibrated deciders (#156, thanks @GabryXn; #290, thanks @ap0calypse9; #313, thanks @raullenchai).
- `localdive setup --hosted hf|ollama --yes` adds an explicitly labelled API-key test route while keeping credentials in environment variables (#159).
- `localdive do` and `localdive run` accept `--max-steps` for one task, and `--max-seconds` sets or clears a one-run time limit. MCP tasks can use the same time limit (#230, thanks @loaff123; #246, thanks @onurtaskinn; #378, thanks @Abdullah-5603).
- Set `max_actions` in `config.toml`, or pass `--max-actions` to `localdive do` and `localdive run`, and localdive stops a task before the action after the limit. MCP `run_task` accepts `max_actions` too (#412, thanks @NAMAN-VERMA-02).
- `localdive do`, `localdive run` and MCP `run_task` accept `--app` or `app` to keep every step inside one application's windows (#276, thanks @dyagdi).
- Set `lookahead_steps = 2` to let the LLM planner prepare a second action that is checked against a fresh screen before it runs (#299, thanks @harvestingmoon).
- Grounded targets and accessibility snapshots are cached for an unchanged observation, and `localdive point` reports cache hits (#298, thanks @harvestingmoon).
- Model settings are available from the overlay and tray, with a Save and check action and a reproducible desktop benchmark (#264, thanks @Tretboot).
- The overlay can be dragged, shows when human takeover pauses a task, follows the system high-contrast setting, and has a Stop button and menu item (#265, thanks @harvestingmoon; #308, thanks @Tretboot; #345, thanks @Tretboot; #347, thanks @tejavision).
- Set `listen.wake_word = "hey computer"` and always-listening mode waits for the phrase before it starts a sentence. A local keyword spotter finds it, `localdive setup --yes` and `localdive models pull voice` download the model only when the key is set, and a wake word that nothing follows is logged without saving any audio (#310, thanks @arbsaad).
- The Audio & Microphone settings tab configures devices, software gain control, voice activity detection and echo cancellation. macOS also has an opt-in native echo cancellation path (#322, thanks @Tretboot; #355, thanks @DJL1n).
- Japanese, Simplified Chinese and Arabic desktop commands can take the instant path, and follow-ups such as `a little more` repeat the last instant command (#309, thanks @Pybsama; #351, thanks @SeraphimHuang; #365, thanks @Tretboot; #379, thanks @WhiteSailLabs).
- The MCP server has a read-only `controls` tool for the front window and a `last_run` tool for the latest redacted run report (#242, thanks @onurtaskinn; #369, thanks @Amaann190).
- `localdive doctor --voice` reports the reply model and validates the configured speaker. `localdive doctor --ping` tests provider credentials, and `--json` emits a machine-readable report (#233, thanks @kanalia7355; #260, thanks @askadityapandey; #363, thanks @Tretboot).
- Desktop benchmark rows record the localdive version, system details and model digests, and `localdive benchmark grounding` measures grounding against bundled cases (#234, thanks @pranaykhodade1922-dot; #331, thanks @anjalisrgi).
- Set `decision_log` in `config.toml` to a file path, and localdive records the probabilities of every decision there, without the goal, typed text or option texts. The desktop benchmark turns it on, and `tests/desktop/fit_temperatures.py` fits decider temperatures on the judged runs (#343, thanks @nexxucc).
- The latency ledger records task-stage timings in the action log, and `localdive report` summarizes them. Benchmark records now support checksums, fixed job sets and a reaction test (#391; #392).
- The Windows field-report form records system details, and `localdive logs --redact` removes usernames and home paths from logs prepared for a report (#394, thanks @Arxiel).
- On Linux, AT-SPI2 can execute accessible actions directly. Set `a11y_actions` to `auto`, `always`, `turbo` or `off` to choose when it is used (#398, thanks @Tretboot).

### Changed

- Screen capture, change clustering and decision option ranking use faster paths, and the CLI defers heavy imports until their commands need them (#311, thanks @Tretboot; #312, thanks @Tretboot).
- The install guide covers updates and removal for npm, Homebrew, Scoop, uv and pipx. German and Spanish install guides, an Italian README, and refreshed Turkish, Brazilian Portuguese and Arabic READMEs keep translated setup instructions current (#235, thanks @ununto; #243, thanks @princsh; #275, thanks @dyagdi; #307, thanks @Tretboot; #328, thanks @Torch4084; #338, thanks @tirasgo; #371).
- The MCP guides explain the pinned `npx` launcher and include configurations for Gemini CLI and Cline (#236, thanks @princsh; #318, thanks @priyaraut222).
- The model guides use the active top-level decider and voice settings, list the separate Hermes decider, and explain `decider.language` (#277, thanks @alarape64; #286, thanks @chenxiaokeng666-prog; #288, thanks @alarape64; #291, thanks @ajayraho).
- The roadmap, FAQ, overlay terminology, default voice description, troubleshooting checks, duplex event table and project comparison now match the implemented behavior (#240; #241; #319, thanks @thakurvarsha0109-tech; #344, thanks @SeraphimHuang; #390; #401, thanks @NAMAN-VERMA-02).
- Model-free tests now cover replayed model replies, multiple monitors and scaling, Windows and macOS desktops, Linux X11, push-to-talk, and real-input isolation. MCP port checks and overlay waits no longer depend on machine timing or a free real port (#245, thanks @onurtaskinn; #248, thanks @suirindo; #297, thanks @dantebo3010; #306, thanks @Tretboot; #323, thanks @ArtyomITA; #356, thanks @Tretboot; #372, thanks @Torch4084; #381, thanks @demirciberk; #405).

### Fixed

- GPU detection keeps valid NVIDIA memory when another card reports `N/A`, and reads AMD and Intel memory from Windows drivers or Linux amdgpu when `nvidia-smi` is unavailable (#188, thanks @ADAMAMZAR; #244, thanks @onurtaskinn).
- Linux app opening recognizes desktop-entry display names, translations and Unicode. macOS reports a missing app instead of waiting for a window that cannot open (#229, thanks @khushiYadav-01; #254, thanks @MarioZhang420; #263, thanks @jay23606; #278, thanks @gaffywakeel).
- X11 and macOS typing respects the active keyboard layout. Windows hotkeys include punctuation modifiers, shortcut parsing preserves punctuation keys, and Windows pointer moves and typed text arrive as complete native input (#237, thanks @jay23606; #257, thanks @aayushalayla; #334, thanks @SujailXD; #346, thanks @paulosouza9; #357, thanks @Tretboot).
- X11 loading falls back to the `libX11.so.6` soname on NixOS and other non-FHS systems (#397, thanks @Tretboot).
- A failed click on an elevated Windows target explains that localdive also needs administrator rights (#247, thanks @onurtaskinn).
- Selected tabs and rows are reported on Windows and macOS, screen-change thresholds account for display scaling, tasks capture the monitor with the active window, and zero-size macOS helper windows are ignored (#300, thanks @harvestingmoon; #304, thanks @Tretboot; #305, thanks @Tretboot; #380, thanks @JayChauhan2).
- The agent waits and checks again before stopping on a repeated call, gives vision checks enough answer tokens, and accepts typed text found in an accessible field after the image check misses it (#280, thanks @harvestingmoon; #281, thanks @harvestingmoon; #282, thanks @harvestingmoon).
- Named-control selection skips hidden and disabled duplicates, browser page search fields can be found by sight, repeated actions are detected across screen-shape changes, and the decider fills its remaining choices with ranked controls (#301, thanks @harvestingmoon; #302, thanks @harvestingmoon; #364, thanks @Tretboot; #404, thanks @acarva203).
- Missed or unclear targets are retried within a bound, partial instant commands do not repeat completed work, and `drag_between` uses the normal safety and verification path (#407).
- Starting a request clears a stop left by the preceding task (#279, thanks @harvestingmoon).
- Japanese voice commands accept decomposed kana, open commands preserve explicit URL schemes, and instant commands handle Google app names, Turkish in-app phrasing, curly apostrophes, tab switching, Turkish toggles and German negative requests (#324, thanks @y9772047-del; #329, thanks @y9772047-del; #384, thanks @demirciberk; #385, thanks @demirciberk; #386, thanks @demirciberk; #387, thanks @demirciberk; #388, thanks @demirciberk; #389, thanks @demirciberk).
- Bare `pt` and `zh` select the shipped Portuguese and Chinese overlays, voice answers close their confirmation cards, and session notices no longer replace the active task (#255, thanks @newgame812007-bit; #256, thanks @newgame812007-bit; #261, thanks @askadityapandey).
- Model settings no longer crash or hang during checks, Linux animation follows the GNOME setting, the pointer and highlight align on Retina displays and around controls, and empty overlay areas pass clicks through (#321, thanks @Tretboot; #330, thanks @demirciberk; #336, thanks @kellygold; #337, thanks @kellygold; #382, thanks @demirciberk).
- Voice diagnostics detect silent captures, Windows audio falls back from incompatible WASAPI rates and deduplicates WDM-KS devices, and macOS replies avoid crackling (#231, thanks @askadityapandey; #320, thanks @Tretboot; #339, thanks @kellygold).
- The MCP `point` error explains how to open the overlay (#192, thanks @A3GlS).
- Grounding rejects overflowing coordinates as a whole value instead of accepting a readable prefix (#370, thanks @sep-zxy).
- Desktop benchmark metadata reports Apple Silicon and unified memory, keeps configurations separate by fingerprint, and records voice and model timing from the correct clock (#303, thanks @ZedingZhang; #377, thanks @yuga-hashimoto; #396).

### Security

- Risk checks cover key aliases, carriage returns, Enter, open actions and forbidden dialogs across the decision, LLM and MCP paths (#184, thanks @Tretboot).
- System dialogs with localized Windows Security, UAC, polkit and installer titles stay under human control (#238, thanks @shivasync0).
- Risky file opens, right-clicks and launcher shortcuts require confirmation, API keys are scrubbed from errors, and provider authentication and authorization failures remain distinct (#289, thanks @Tretboot).
- Money transfers and credential entry always require confirmation, including under `--yolo` (#362, thanks @Tretboot).
- Spoken questions cannot approve an action, denials win over approvals, and approval is bound to the unchanged target and screen. An open confirmation also blocks input from other localdive processes and ignores stray initial input (#393; #395).

### Fixed

- `localdive logs` leaves typed text out of the request line again when the text was not in quotes.

## [0.2.5] - 2026-12-19

### Added

- Set `language` in `config.toml`, for example `language = "de"`, and localdive uses matching local speech models: Parakeet TDT 0.6B v3, SenseVoice or Whisper to listen, and Supertonic 3 to reply in 31 languages. Run `localdive models pull voice` to download them. Empty or `en` keeps the English models, and `language = "auto"` keeps the English reply voice unless `reply.model = "multilingual"` (#128, thanks @Tretboot).
- An OpenAI-compatible model can read its key from an environment variable with `api_key_env`. `localdive config show`, error messages and `localdive logs` mask the key (#133, thanks @Tretboot).
- Grounding adapters for Qwen2.5-VL and OS-Atlas-Base. A grounding model whose name contains `qwen2.5-vl` or `os-atlas-base` uses the matching adapter, and `docs/models.md` lists both (#157, thanks @zt90nqm).

### Changed

- The LM Studio model probe now runs only for servers on the local machine (#133, thanks @Tretboot).
- `docs/safety.md` explains the human takeover pause (#171, thanks @Tretboot).
- The decision agent can use `open` or `switch` when the goal belongs to an app other than the one in front (#194, thanks @Tretboot).
- The German README matches the English one again (#172, thanks @Tretboot).
- The configuration guide shows the editor each platform falls back to and the real partial transcript default, and documents the top-level `instructions` setting (#186, thanks @rajvveer).

### Fixed

- On Windows, an App Paths entry that points to a folder is skipped when opening an app, and new tests cover uninstaller shortcuts and App Paths lookups (#170, thanks @Tretboot).
- `run_task` over MCP uses `max_steps` from the configuration when the client leaves it out. A value sent by the client still wins (#187, thanks @yyh9527J).
- A click or typing step with an empty target fails at once instead of sending an empty target to the vision model, and the decision agent no longer offers to type the whole task into the window in front (#194, thanks @Tretboot).
- When `config.toml` is invalid or names an unknown profile, `config show`, `up`, `do`, `run`, `point`, `models pull voice` and `benchmark duplex --real` print the file path, the error and the fix, and exit with status 1 (#183, thanks @loaff123).
- The `screenshot` MCP tool rejects a monitor number below 1, and its schema says which monitor it uses when none is given (#191, thanks @A3GlS).
- The Hermes Agent command in the MCP client guide installs localdive from GitHub with `--from` (#227, thanks @Song-d-s).

## [0.2.4] - 2026-12-19

### Changed

- On a Wayland session, `localdive doctor` names the compositor and shows which capture and input paths a task uses. `scripts/wayland_probe.py` is an opt-in check of native portal input and capture on one monitor (#167, thanks @suirindo).
- The Hindi README reads naturally and matches the English one (#166, thanks @RishiGoswami-code).

### Fixed

- Saying `stop` or pressing the cancel shortcut now discards the rest of that utterance, so a late final transcript cannot start a new task, and cancellation still finishes when the speaker fails to stop (#168, thanks @suirindo).
- After a click through the vision model, the step summary says `Clicked where the vision model pointed for the goal.` Before, it named the whole request as the clicked control (#145, thanks @zt90nqm).
- A click on a window's close button, such as a target named `close button` or `Close window` in any supported language, now asks first, the same way the close shortcut does (#148, thanks @zt90nqm).
- A plain `Close` click asks first when the accessibility tree shows it is the window's own title-bar button, on Windows, Linux and macOS. A `Close` button inside a dialog still clicks without asking (#149, thanks @webinstudio-plugins).

## [0.2.3] - 2026-12-17

### Added

- `localdive benchmark duplex` times a duplex session with in-memory components, so CI can check its timing. Add `--real` for a guided run with your own models and microphone (#77, thanks @bferanmi806-sketch).
- `monitor = N` pins screen capture and grounding to display N on a setup with several monitors. The default `0` follows the display under the cursor as before (#124, thanks @Tretboot).
- localdive pauses a task when you move the mouse and resumes once the mouse rests. Set `takeover = false` to turn this off (#130, thanks @Tretboot).
- An optional second grounding model in `[eyes.advisor]` retries a target the first model missed (`mode = "fallback"`), or checks every target in parallel and, when the two disagree, shows both points to a model that picks one (`mode = "parallel"`) (#134, thanks @Tretboot).
- `prefer_ipv4 = true` on an OpenAI-compatible model connects over IPv4, which avoids slow first connections when a server's IPv6 route drops packets (#135, thanks @Tretboot).

### Changed

- The MCP server uses the MCP Python SDK 2.x (`mcp>=2.3,<3`) (#57, thanks @kanalia7355).
- The overlay follows the `language` setting. Unset or `auto` keeps the system locale (#129, thanks @Tretboot).

### Fixed

- The decision planner works with windows whose controls are not accessible. It offers the vision model when no accessible control is named in the goal, clicks for the goal when the language model repeats the vision choice, and an unsure decider passes its ranking to the language model. Before, such a task could end without a click, or with a click on the window's own close button (#81).
- Ghost cursor glides requested from a worker thread now run on the overlay's Qt timer, which fixes `Signal source has been deleted` errors when a session closes during a glide (#131, thanks @Tretboot).
- On Windows, opening an app by name also finds it through its Start Menu shortcut, the App Paths registry or a built-in alias, and skips uninstaller shortcuts (#132, thanks @Tretboot).

## [0.2.2] - 2026-12-17

### Added

- On X11, `localdive doctor` reports whether a compositor is running and suggests picom or xcompmgr when none is (#63, thanks @kanalia7355).
- Ollama roles accept an optional `num_gpu` setting, which splits a model between CPU and GPU when graphics memory is short. Without it, Ollama keeps its default (#123, thanks @Tretboot).

### Changed

- The ghost cursor glides to the target before localdive clicks, types or points, and the action starts when it arrives. With reduced motion the cursor jumps as before.
- On Windows, the accessibility tree of a window is read with one cached call. If that call fails, localdive walks the tree as before (#123, thanks @Tretboot).
- Screenshots sent to the models use faster PNG compression and stay lossless (#123, thanks @Tretboot).
- After typing, the vision check looks only at the part of the window that changed when that part is small (#121, thanks @Tretboot).
- After an action opens a menu, a popover or a dialog, grounding looks in that region first. When the target is not there, it searches the window and then the whole screen (#121, thanks @Tretboot).

### Fixed

- The overlay no longer crashes when Python collects garbage while the ghost cursor paints. The ghost polygon is now built when the cursor moves.
- On X11 without a compositor, the pointer draws in a shaped window. Before, it painted the whole screen black (#63, thanks @kanalia7355).
- A calibration file with a zero, negative, `NaN` or infinite temperature is rejected with an error, and such a value is skipped when a temperature is looked up (#116, thanks @inanitynoupcase).
- On Windows, screen captures in `localdive up` no longer fail with a BitBlt error after the first turn. Each capture opens its own screen session (#125, thanks @Tretboot).
- On Windows, a microphone or speaker name that appears under several audio APIs resolves to one device and prefers WASAPI. Before, it failed with `Multiple input devices found` (#119, thanks @Tretboot).
- `localdive doctor --voice` measures the microphone set in `listen.input_device`. Before, it always measured the default microphone (#119, thanks @Tretboot).
- On Windows, `localdive config edit` opens Notepad when `EDITOR` is unset and keeps quoted paths with spaces intact. A missing editor ends with an error message and exit code `1` (#118, thanks @Tretboot).

### Tests

- New tests cover display scaling, rotated monitors and monitors to the left of the primary display (#117, thanks @Tretboot).

## [0.2.1] - 2026-12-17

### Added

- GigaAM v4 can recognize Russian and English speech. Set `listen.model` to `stt-gigaam-v4` to use it (#109, thanks @MikhailSagalaev).

### Fixed

- A server address without `http://` in front, such as `localhost:1234`, works for every runtime.
- A `NaN` or `Infinity` coordinate in a vision model's answer counts as no position instead of raising an error (#102, thanks @inanitynoupcase).
- Two rare crashes on macOS that our test runs hit: one when the overlay closed while global shortcuts were still starting, and one when the temporary pointer of `localdive do`, `run` or `point` closed.

### Tests

- The test suite works in temporary folders with a fake screen and window list, so a run no longer writes to your localdive folders or captures your screen.
- Overlay and pointer tests wait for the state they check or step the animation themselves, so they pass on slow macOS runners.

## [0.2.0] - 2026-12-17

### Added

- `localdive doctor` uses every part the way a task does and tells `OK`, `FIX`, `NOTE` and `NOT CHECKED` apart. It asks each model a real question, reads the front window, moves the mouse by a pixel, names the app that needs a macOS permission, and shows how long the models take to load and to answer. `--quick` leaves the models out.
- `localdive setup --yes` and `localdive models pull` download only what is missing, show the progress, and prove at the end that the models work.
- `localdive models pull voice` downloads the speech models.
- `--verbose` shows every decision, how a control was found and the seconds per model call. `localdive logs` prints the last run for a bug report.
- MCP tools describe every argument, report progress, can be cancelled, and answer errors with a reason and a fix.
- Plain desktop commands in seven languages can run without a language model and verify each action.
- Voice sessions listen, act and reply together, accept follow-ups, and support stop, clear, restart, yes and no in every overlay language.
- Global shortcuts register with Windows, macOS and X11 and move to a free default when another application has claimed one.
- Window discovery can list, choose and activate windows on Windows, macOS and X11.

### Changed

- Failed commands end with an exit code that tells the reason, from `3` for a target that was not found to `130` for a stop. See [the list](docs/cli.md#when-something-fails).
- `localdive doctor` ends with exit code `1` when something needs a fix.
- Changing the profile keeps your hotkeys and other settings. Before, the whole file was replaced.
- A computer with 16 GB of memory gets the `balanced` profile, and a graphics card with 24 GB gets `max`. Systems report slightly less than that, so both got a smaller one.
- The Hermes plugin starts the MCP server in place of native tools and needs Hermes Agent 1.0.0 or newer. Its tools are now called `mcp__localdive__click` and so on.
- `localdive mcp --http` accepts only `127.0.0.1`, `localhost` and `::1`.
- A risky action over MCP needs an explicit yes from the person. An accepted but empty answer counts as no.
- The voice extra needs sherpa-onnx 2.0.4 or newer.
- Decision models use the selected brain runtime and now work with Ollama, LM Studio, llama.cpp, mlx-vlm, vLLM and custom endpoints.
- Model discovery asks servers concurrently and distinguishes llama.cpp from mlx-vlm.
- Visual grounding starts with the active window and uses a larger image when the window is small.
- The overlay and tray show the global text shortcut that is actually active.

### Fixed

- Intel Macs install a ready-made cryptography package and need no Rust compiler.
- `localdive up --no-voice` starts without the speech models (#59).
- The npm launcher runs on systems with an older Python, names the command that installs uv on your system, and passes Ctrl+C on only once.
- The decision planner rechecks completion after a successful action before asking another question (#81).
- Both planners verify completed actions and preserve the reason when an action fails (#82).
- Typed characters and shortcuts reach X11 applications through the X server, including with Caps Lock (#83).
- The text shortcut opens a folded overlay instead of hiding it on the first press (#84).
- Windows accessibility initializes UI Automation correctly and reads the active window (#61).
- Empty model answers are reported instead of being treated as valid replies.
- Model loops can be interrupted without leaving a request or confirmation running.
- Voice echo filtering learns the first spoken reply without dropping new speech.
- On macOS, typed text and shortcuts reach the front app (#95).
- On macOS, a key press with no visible effect is reported as unverified, so a run no longer claims a result it could not see (#96).
- On macOS, a control that is missing from accessibility is found with the vision model (#97).
- On macOS, a combo box change counts as done once the new state shows (#98).
- Close shortcuts written with aliases such as control or option, or with spaces around a key, now ask for confirmation (#99).
- Closing and minimizing windows use native system actions and preserve control state.
- llama.cpp startup reports that its model is still loading instead of reporting a missing server.
- Dict-form deciders inherit the matching catalog prompt and calibration while keeping explicit overrides.

## [0.1.1] - 2026-12-17

### Added

- The desktop overlay follows the system language for controls, status text and confirmations, and mirrors its layout for right-to-left languages.
- `localdive doctor --voice` marks the default microphone (#73, thanks @luckey8031).
- The install guide explains how to uninstall localdive and which files stay behind (#65, thanks @luckey8031).
- The architecture guide has a worked example of grounding coordinates (#64, thanks @kanalia7355).

### Changed

- `localdive up --no-voice` also leaves the microphone off unless `--listen` is given, so it starts without the speech models (#74, thanks @luckey8031).
- The error for an unknown scroll direction names the four that work (#68, thanks @luckey8031).
- The Japanese README explains the voice controls and local audio privacy more clearly (#53, thanks @suirindo).

### Fixed

- The overlay keeps the bar, the reply card and the orb in one fixed window and cross-fades between them in place, so it no longer jumps or resizes in two steps (#86).
- The overlay no longer repaints while nothing changes (#86).
- Clicks pass through the pointer on every X11 window manager, including openbox and xfwm4 (#86).
- Typed keys and Enter in the bar are no longer lost when the idle timer folds it into the orb (#60).
- The npm launcher installs the release wheel with all extras, including the voice and overlay dependencies.
- A `click` with an empty or missing target now returns a tool error before grounding or input (#51, thanks @Pybsama).
- The language-model planner takes a fresh screenshot after each typing attempt, so a repeated `type_text` no longer enters the text twice (#40, thanks @Erfouni).

### Tests

- New tests cover provider deduplication on a shared port, vLLM discovery, incomplete grounding JSON and Holo box mapping (#52, #54, thanks @Pybsama), and the HTTP server's loopback check, the card checksum boundary, event unsubscribe, the config path and the MCP status tool's response fields (#66, #67, #69, #70, #71, thanks @luckey8031).

## [0.1.0] - 2026-12-15

### Added

- Cross-platform CLI for setup, diagnostics, model selection, configuration, tasks, pointing and MCP.
- Do and Show me agent modes with local brain and grounding runtimes.
- Resident duplex sessions with always-listening voice, typed input, on-screen replies, optional spoken replies, interruption and correction.
- A floating overlay, pointer, confirmation prompts, tray controls and start-at-login support.
- Decision loop with one forward pass per action, first-token probabilities, optional fitted calibration and a confidence gate that acts or asks.
- OS accessibility snapshots through UI Automation, AX and AT-SPI, with Deixis as the visual target fallback.
- `localdive run` request routing across `act`, `show`, `answer` and `ask`.
- `--planner decision|llm`, with the older language-model tool-call loop available through `llm`.
- Deixis, Holo, UI-TARS and generic JSON grounding adapters.
- Ollama, LM Studio, llama.cpp, mlx-vlm, vLLM and custom OpenAI-compatible endpoint support.
- Tiny, balanced, max and Hermes model profiles.
- Screen, click, type, keyboard, scroll, app opening, pointing, speech, listening, task and status tools through MCP.
- Native Hermes Agent plugin with 12 tools and a catalog draft.
- sherpa-onnx speech recognition, speech synthesis, VAD, push-to-talk and interruption support.
- SHA-256 checked voice model downloads in the platform cache.
- Risk confirmation, dry-run previews, stop controls and JSONL action logging.
- Homebrew, Scoop, uv and pipx installation paths.
- User documentation, integration presets, contribution guidance and CI checks.

### Fixed

- `point` and Show me tasks open a temporary pointer when `localdive up` is absent. Headless runs print the coordinates, target box and a hint about starting the overlay.
- Qt import and startup failures print one warning with an install hint. `do` and `point` continue without the overlay, `up` exits cleanly, and `doctor` reports the failure.

[Unreleased]: https://github.com/EschatiaLabs/localdive/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/EschatiaLabs/localdive/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/EschatiaLabs/localdive/compare/v0.2.5...v0.3.0
[0.2.5]: https://github.com/EschatiaLabs/localdive/compare/v0.2.4...v0.2.5
[0.2.4]: https://github.com/EschatiaLabs/localdive/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/EschatiaLabs/localdive/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/EschatiaLabs/localdive/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/EschatiaLabs/localdive/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/EschatiaLabs/localdive/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/EschatiaLabs/localdive/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/EschatiaLabs/localdive/releases/tag/v0.1.0
