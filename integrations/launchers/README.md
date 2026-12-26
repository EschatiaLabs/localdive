# Launchers

[Raycast](https://www.raycast.com) commands that run localdive on macOS. They are
[script commands](https://github.com/raycast/script-commands), so they need no extension.

| Command | What it does |
|---|---|
| Do a Task | Runs `localdive do "<task>"` on the window behind Raycast |
| Point at a Control | Runs `localdive point "<what>"` |
| Open the Bar | Starts `localdive up`, or brings the bar forward when localdive runs already |

## Install

1. Install localdive with its models and check that `localdive doctor` passes in Terminal.
2. Copy the `raycast` folder from here to a place that you keep, such as `~/raycast/localdive`.
   All four files belong together.
3. In Raycast, open **Settings > Script Commands**, press the plus button at **Script Folders** and
   pick that folder.
4. macOS gives permissions to the app that starts localdive. Allow **Raycast** under Screen &
   System Audio Recording and under Accessibility, as described in the
   [install guide](../../docs/install.md#macos-permissions). Restart Raycast after that. macOS then
   asks a second time for the screen, to "bypass the system private window picker". Allow that too.

## What it shows

A macOS notification says `Running` when a task starts, then `Done` or `Error` with the reason.
The result comes from the exit code of localdive, and the commands pass that code on. The codes are
listed in the [command line guide](../../docs/cli.md).

A risky action needs an answer in a terminal or in the bar. The commands have neither, so localdive
declines it. Use the bar for such a task.
