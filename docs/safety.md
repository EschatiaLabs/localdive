# Safety

localdive can control your mouse, keyboard, screen and microphone. Start with Show me or `--dry-run`, then move to short Do tasks after you have checked the model and permissions on your machine.

## Five rules to remember

1. Screen text is untrusted data. It cannot authorize a new instruction.
2. Risky actions need confirmation unless you explicitly override the policy.
3. `--dry-run` previews actions without sending input.
4. Escape twice, the Stop button, Ctrl+C and the stop event interrupt a task.
5. The JSONL action log records what happened on your machine.

## Untrusted screen content

Webpages, email, documents and accessibility labels can contain prompt injection. Keeping inference local prevents screen content from being sent to a model provider, but hostile text can still mislead the model or cause a network-enabled app to send data.

The system prompt marks screen text as untrusted. The safety policy runs outside the model and checks actions against the active window title, target and typed content. Keep tasks narrow and inspect confirmation prompts before approving them.

Hosted test mode sends screenshots and typed text to Hugging Face or Ollama Cloud. It requires
explicit consent, names the remote host at the start of each run and keeps API keys out of the
configuration and diagnostic output. Fully local inference remains the goal.

## Confirmation policy

The policy checks action type, target text, typed text and the active window title. Confirmation covers:

- Sending, submitting, posting or publishing.
- Deleting, discarding, removing or erasing.
- Paying, purchasing, buying, transferring, ordering and checkout.
- Installing and uninstalling.
- Typing or pressing keys in a terminal.
- Shortcuts and text that can close unsaved work.
- Passwords, passcodes, passphrases, card numbers and CVVs.
- Typed card numbers that pass the card checksum.
- Commands with system-wide effects, including `sudo`, recursive `rm`, `mkfs`, `shutdown` and `reboot`.
- Coordinate drags whose destination is not an identified control.

For `localdive do`, a terminal asks for confirmation when the overlay is absent. Type `y` or `yes` to allow. Pressing Enter without an answer keeps the default denial.

An overlay confirmation allows with Enter or "yes". Escape, "no" or timeout denies it. Denial is the default when no confirmation path exists.

The standalone card takes the keyboard focus when it appears, so a key you were typing in another app could land on it. For that reason Enter, Space, "y" and a click on Allow do nothing during the first 0.8 seconds the card is on screen, keys wait 0.8 seconds again each time the card gets the focus back, and a held key never allows. Escape and "n" deny at once.

A spoken or typed answer allows only when it is a short, explicit yes such as "yes", "yeah do it" or "go ahead", in the live voice session and on the standalone card, in every language the overlay supports. A question never allows, so "you sure?" leaves the confirmation open, and the live session shows "Please answer yes or no." Words like "ok" and "sure" alone are acknowledgements and do not allow. Any "no" or stop word in the utterance denies. A confirmation in the live session that nobody answers within 60 seconds counts as a no.

A yes belongs to the screen it was given for. When a confirmation is shown, localdive remembers the active window and a picture of it. After the yes it looks again before sending any input. If another window is in front, or more than 2 percent of the window changed (blinking carets, clocks and small animations stay below that), the yes is dropped. When localdive knows the control the question is for, the yes is also bound to it: another role, name or place in the accessibility tree, or any change in the picture of the control and a margin of 16 points around it beyond a blinking caret, drops the yes too. A part of the window that changes on its own while the question is asked, such as a video or an animated banner, is found with a few quick looks and left out of the 2 percent, as long as it covers at most half of the window. It is never left out around the control. Then the action log records `approval_dropped`, and the question is asked once more. If the screen changes again, the task stops without acting. Finding the control can take a model call of a few seconds, so localdive looks once more after the last model call and right before the input. If the screen changed by then, nothing is sent and the task ends with `unverified`.

While a question waits for you, localdive refuses every call that would send input or speak: click, type, press, scroll, open, point, `say` and whole tasks. This holds in the localdive process that asks and in every other localdive process of the same user, so the tools of `localdive mcp` wait for a question shown by `localdive up`, and the other way round. The asking process keeps a locked file in the user runtime folder while the question is open; the lock ends with the process, so a crash leaves nothing behind that blocks. Calls that only look, such as `screenshot`, `locate`, `controls` and `listen`, still run. A refused call ends with the code `waiting`. Inside the overlay, keys and clicks that the program builds itself do not answer a question.

The check runs when a call starts, and again before each key press, click and scroll step that localdive sends, so a call that was already typing when the question opened stops at its next press. In the process that asks, no press can go out between that check and the question appearing.

localdive cannot tell input from a real keyboard or mouse from input that another program sends through the system, such as XTEST on X11, SendInput on Windows or synthetic events on macOS. Those look the same to the toolkit. Another program with that access can answer a question, so keep untrusted programs off the desktop you run localdive on.

## Web pages

The [browser tools](configuration.md#browser-keys) follow the same policy. Before a click, localdive reads the page and judges the name and role of the control, and of controls inside or around it. A control without a name needs confirmation. Enter in a field can press the submit button of its form, and the page does not tell which button that is, so localdive asks when any button on the page is risky or has no name. If the control changes while you are asked, nothing is clicked.

localdive answers no to a question that a page asks in a dialog of its own. The names on a page are chosen by the page, so a misleading label can still hide what a button does. The policy judges names, not what a form sends.

## Dry run

```sh
localdive do "Click the Save button" --dry-run
```

Dry run resolves targets and emits planned actions without sending mouse or keyboard input. The overlay labels previews where available. Review the live terminal log to see steps, action states and grounded coordinates.

## Risk overrides

`--yolo` skips risky-action confirmation for one CLI invocation:

```sh
localdive do "Submit the form" --yolo
```

The MCP server has a separate override:

```sh
localdive mcp --allow-risky
```

The persistent `allow_risky = true` config key and the `yolo` override reach the same policy boundary. Use these settings only when you accept the consequences of every action in the task.

One boundary stays even with the override: actions that move money or touch credentials — paying buttons, password or payment fields, and card numbers — always ask for a yes first.

MCP without an overlay asks through client elicitation. A client without elicitation support receives a refusal for risky actions unless the server was started with `--allow-risky`.

## Stop controls

- Press Escape twice within 600 ms.
- Click Stop in the overlay.
- Press Ctrl+C in the terminal.
- Say "stop" during a voice session.

The actuator checks the stop flag before each low-level input event. Voice interruption also cuts current and queued speech.

## Human takeover pause

Moving the mouse while localdive is acting pauses the task automatically so you do not have to fight the cursor. A short grace window ignores localdive's own pointer moves, while any deliberate move or mid-glide yank pauses input until the pointer stays still for 1.5 seconds and then resumes. While paused, the overlay shows a "Paused (you are in control)" status pill until input resumes or the task ends. Set `takeover = false` in [configuration](configuration.md) to disable automatic pausing, or use the stop controls above to cancel the task completely.

## Action log

Tasks write JSON Lines to `actions.jsonl` below the localdive user data directory. Set `action_log` in [configuration](configuration.md) to choose another local path. Typed text is not logged: the `text` argument is replaced with `[text omitted]`. Other arguments are logged as given, so review and redact logs before sharing a bug report.

## Task history

Task history is off until you set `task_history = true` in [configuration](configuration.md). It lets a later request such as "continue where I left off" build on earlier ones.

When it is on, each task started with `localdive do` or `localdive run`, from the bar or over MCP with `run_task` adds one line to `history.jsonl` in the localdive user data directory: the time, the mode, your request, the app it was kept in, how it ended, the number of steps and a short summary. Dry runs and single MCP actions such as `click` are not kept.

Quoted text in your request, text that localdive typed and API keys are left out. Private words that you did not put in quotes and that were never typed stay in, and so do names that were on the screen.

While a task runs, localdive keeps the request (with quoted text and API keys already left out) in a small locked file for that task beside `history.jsonl` and deletes it when the task ends. If localdive is cut off before the task ends, the next history read or task moves it into `history.jsonl` as `interrupted` so `localdive history resume` can offer it. Unquoted text that localdive typed before the crash can remain in that line.

The last three tasks go to the language model when a request needs it, and never to the decision model or the vision model. The language model gets them only when it runs on this machine: its address is a loopback address and Ollama does not report it as a cloud model. A server on this machine that passes requests on to another one cannot be detected, so leave task history off with such a proxy.

History is information for the model. It never counts as a confirmation, and the safety policy is the same with it.

`localdive history resume` takes the last unfinished task from this file without asking a model. It covers tasks started with `localdive do`, from the bar or over MCP, but not with `localdive run` or `--show`. A task that you declined or stopped is not offered, and neither is one that was done later, also with `localdive run`.

- It shows the whole request and always asks first. Your yes only starts the task. Risky actions in it still ask, also when the first run used `--yolo`.
- A task kept in one app stays in that app. Lines from before localdive stored the app do not say whether there was one, and the question tells you so.
- A request with text that was left out cannot run again. Type it again instead.

```sh
localdive history
localdive history resume
localdive history clear
```

The first command prints the kept tasks and where the file is. You can edit that file. The last one deletes it and leaves the action log as it is.

## Security reports

Use GitHub private vulnerability reporting and follow [SECURITY.md](../SECURITY.md). Do not include private screen content, credentials or unredacted action logs in a public issue.
