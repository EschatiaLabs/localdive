# Roadmap

This roadmap records planned phases and dependencies. Items move only after their behavior is verified on the named platforms.

## Current foundation

- Local brain and grounding through OpenAI-compatible endpoints.
- Do and Show me modes with risk confirmation and dry-run previews.
- Windows, macOS and Linux X11 capture and input.
- Accessibility-tree perception through UI Automation on Windows, AX on macOS and AT-SPI on Linux, with screenshot grounding as the fallback.
- Task scopes for a selected app (`--app`), a time budget (`--max-seconds`) and an action budget (`--max-actions`).
- Local STT, TTS and VAD components, with always-listening as the default mode and push-to-talk as an option.
- MCP server and native Hermes Agent plugin.
- npm launcher, Homebrew tap and Scoop bucket, plus GitHub and local-wheel installers.

## Next: release and verification

- Verify the overlay, voice session and global hotkeys together on all three operating systems.
- Add the recorded README demonstration with OS, model, hardware and edit details.
- Publish clean-machine installation results and hardware-specific model measurements.
- Complete the Hermes catalog entry with its release SHA and version.
- Add signed platform artifacts and checksums where the release pipeline supports them.

## Next: desktop coverage

- Add native Wayland capture, and a ydotool backend for desktops without the XDG RemoteDesktop portal.
- Expand display testing for scaling, rotation, multiple monitors and keyboard layouts.
- Add more recorded integration workflows for standard and elevated Windows apps.
- Test reduced-motion behavior and additional accessibility configurations in the overlay.

## Later: interaction and agent capabilities

- Add an opt-in wake word mode. Always listening stays the default.
- Expand multilingual speech profiles and publish their model licenses and hardware results.
- Evaluate more local brain and grounding models with recorded task success, unintended actions and stop latency.
- Add task scopes for a selected window and a folder.

## Explicitly outside this release

- Mobile apps.
- A browser extension.
- Cloud accounts and telemetry.
- Claims of speed or task-quality superiority over OpenAI Skydive without matched public tests.

Propose changes through [GitHub Discussions](https://github.com/EschatiaLabs/localdive/discussions). For small, scoped work, see [good first issues](https://github.com/EschatiaLabs/localdive/labels/good%20first%20issue).
