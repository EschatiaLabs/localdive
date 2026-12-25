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

For `localdive do`, a terminal asks for confirmation when the overlay is absent. Type `y` or `yes` to allow. Pressing Enter without an answer keeps the default denial.

An overlay confirmation allows with Enter or "yes". Escape, "no" or timeout denies it. Denial is the default when no confirmation path exists.

A spoken or typed answer allows only when it is a short, explicit yes such as "yes", "yeah do it" or "go ahead", in the live voice session and on the standalone card, in every language the overlay supports. A question never allows, so "you sure?" leaves the confirmation open. Words like "ok" and "sure" alone are acknowledgements and do not allow. Any "no" or stop word in the utterance denies.

A yes belongs to the screen it was given for. When a confirmation is shown, localdive remembers the active window and a picture of it. After the yes it looks again before sending any input. If another window is in front, or more than 2 percent of the window changed (blinking carets, clocks and small animations stay below that), the yes is dropped, the action log records `approval_dropped`, and the question is asked once more. If the screen changes again, the task stops without acting.

While a question waits for you, every other call that would send input, including MCP tool calls, is refused. No MCP tool can answer a question. Inside the overlay, keys and clicks that the program builds itself do not answer a question.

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

Moving the mouse while localdive is acting pauses the task automatically so you do not have to fight the cursor. A short grace window ignores localdive's own pointer moves, while any deliberate move or mid-glide yank pauses input until the pointer stays still for 1.5 seconds and then resumes. Set `takeover = false` in [configuration](configuration.md) to disable automatic pausing, or use the stop controls above to cancel the task completely.

## Action log

Tasks write JSON Lines to `actions.jsonl` below the localdive user data directory. Set `action_log` in [configuration](configuration.md) to choose another local path. Typed text is not logged: the `text` argument is replaced with `[text omitted]`. Other arguments are logged as given, so review and redact logs before sharing a bug report.

## Security reports

Use GitHub private vulnerability reporting and follow [SECURITY.md](../SECURITY.md). Do not include private screen content, credentials or unredacted action logs in a public issue.
