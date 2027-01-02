# Install localdive

localdive supports Windows, macOS and Linux. Python 3.11 or newer is required. The default profiles also need [Ollama](https://ollama.com) running on the same machine.

## Install

### Any OS with npm

The easiest start on any OS. It needs Node.js 18 or newer and either uv or pipx on `PATH`.

```sh
npx localdive
npm install -g localdive
```

### macOS and Linux

```sh
brew install eschatialabs/tap/localdive
```

### Arch Linux (PKGBUILD)

Install the build tools and clone the repository:

```sh
sudo pacman -S --needed base-devel git
git clone https://github.com/EschatiaLabs/localdive.git
cd localdive/packaging/aur
makepkg -si
```

The package installs the pinned GitHub release wheel and runs it through uv with the `all` extra. The first run downloads the Python dependencies and requires an internet connection.

### Windows

```powershell
scoop bucket add eschatialabs https://github.com/EschatiaLabs/scoop-bucket
scoop install localdive
```

### Any OS with uv

```sh
uv tool install "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

### Any OS with pipx

```sh
pipx install "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

The npm launcher runs the pinned GitHub release wheel with the `all` extra.

The `all` extra includes the PySide6 overlay, sherpa-onnx voice support, sounddevice and the platform frameworks. The base package includes the CLI, MCP server, local runtime clients, screen capture, actions and agent loop.

## Check a download

From the first release after 0.3.0, the [release page](https://github.com/EschatiaLabs/localdive/releases) has a `SHA256SUMS` file with the SHA-256 sum of every other file that is attached there. It shows whether a file you downloaded by hand is the one on that page. It is not a signature, so it does not prove who built the file.

Download `SHA256SUMS` into the same directory as the file, and run this there. Every line has to end in `OK`.

Linux:

```sh
sha256sum --check --ignore-missing SHA256SUMS
```

macOS:

```sh
shasum -a 256 --check --ignore-missing SHA256SUMS
```

On Windows, print the sum of the file in PowerShell and compare it with its line in `SHA256SUMS`. Upper and lower case do not matter:

```powershell
Get-FileHash .\localdive-*.whl -Algorithm SHA256
Get-Content .\SHA256SUMS
```

The sums are only for the files on the release page. PyPI gets its own build, so a file from there can have another sum.

## Update

Check the installed version with:

```sh
localdive --version
```

### Any OS with npm

```sh
npm update -g localdive
```

Or for a one-off run of the latest:

```sh
npx localdive@latest
```

### macOS and Linux with Homebrew

```sh
brew update
brew upgrade localdive
```

### Arch Linux (PKGBUILD)

From the root of your existing localdive repository checkout:

```sh
git pull
cd packaging/aur
makepkg -si
```

### Windows with Scoop

```powershell
scoop update localdive
```

### Any OS with uv

```sh
uv tool upgrade localdive
```

### Any OS with pipx

When localdive was installed from a git URL, `pipx upgrade` does not check for a newer commit. Reinstall with the same command, or install by package name if you want index upgrades later:

```sh
pipx install --force "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

If you installed from PyPI instead:

```sh
pipx upgrade localdive
```

## Uninstall

Before uninstalling, disable start at login if you enabled it, then stop any
running localdive session. Run these commands while localdive is still installed.

```sh
localdive autostart disable
localdive stop
```

### Any OS with npm

```sh
npm uninstall -g localdive
```

### macOS and Linux with Homebrew

```sh
brew uninstall localdive
```

### Arch Linux (PKGBUILD)

```sh
sudo pacman -R localdive
```

### Windows with Scoop

```powershell
scoop uninstall localdive
```

### Any OS with uv

```sh
uv tool uninstall localdive
```

### Any OS with pipx

```sh
pipx uninstall localdive
```

Uninstalling the tool may leave your local files behind. If you want to remove them too, check the user config directory for `config.toml`, the user data directory for `actions.jsonl` (the default action log), and the platformdirs cache under `localdive/models` for downloaded voice models. Run `localdive config path` **before uninstalling** to find the exact config location on your system. See [Local files](architecture.md#local-files) for what each directory contains. Delete only the files you no longer need.

## Set up models

Start Ollama. Then let localdive look at your computer and choose a profile:

```sh
localdive setup
```

This changes nothing. It prints the profile that fits your memory and the models that are missing. The next command downloads them, saves the profile and checks every part of localdive:

```sh
localdive setup --yes
```

An interrupted download goes on where it stopped when you run the command again. Your hotkeys and other settings are kept. The speech models are separate, because you can also type:

```sh
localdive models pull voice
```

You can choose another profile yourself:

```sh
localdive models list
localdive models pull balanced
```

Start localdive once. It stays running in the background and keeps listening. Mute it any time. Enable start at login if you want it ready after a restart:

```sh
localdive up
localdive autostart enable
```

## macOS permissions

macOS gives permissions to the app that starts localdive: Terminal or iTerm when you type the command, your agent or MCP client when it starts the server. `localdive doctor` names that app. Each app needs its own permissions, so a green doctor in Terminal does not cover an MCP client.

1. **System Settings > Privacy & Security > Screen & System Audio Recording** lets localdive see the screen. macOS 13 and older call it **Screen Recording**.
2. **System Settings > Privacy & Security > Accessibility** lets localdive control the pointer, keyboard and global hotkeys.
3. **System Settings > Privacy & Security > Microphone** lets localdive record spoken requests. You can skip this permission for text-only use.

Quit and reopen that app after a change. Then run `localdive doctor`, and `localdive doctor --voice` for the microphone.

## Windows permissions and elevated apps

Use a standard PowerShell window for ordinary work. Windows blocks input to an elevated app from a process with standard permissions. If the target app runs as administrator, start localdive from an elevated PowerShell window too.

`localdive doctor` shows a `Windows input` note when localdive runs with standard permissions. Run it elevated only when the target app needs it. To record DPI, multi-monitor, audio or privilege results on Windows, see [Windows field reports](windows-field-reports.md).

## Linux display sessions

X11 is fully supported. Make sure `DISPLAY` is set and run localdive inside the graphical session.

In a Wayland session, the mouse and the keyboard go through the RemoteDesktop portal of the desktop, which GNOME and KDE have. So far this has been tested on GNOME 50, and on KDE Plasma 6.6 only in a headless session. Screenshots and the window list still show only X11 programs that run through XWayland. `localdive doctor` shows both as `Display` and `Input`. An X11 session has none of these limits, if your desktop still offers one.

### Input on Wayland

Before the first action, the desktop asks whether localdive may control it. Choose every monitor that localdive should use, switch on **Allow Remote Interaction** (the name differs between desktops) and confirm. Without your consent nothing is clicked or typed.

- The consent counts until localdive exits. `localdive up` and the MCP server ask once, and every `localdive do` asks again.
- The dialog mentions sharing the screen because a pointer position belongs to a shared monitor. localdive does not open that picture.
- End the session from the indicator of the desktop and the task stops.
- On GNOME, only characters of the active keyboard layout can be typed. localdive refuses a text with any other character before it types the first one.
- With several keyboard layouts, localdive may not notice which one is active and then types nothing or refuses the text. Put the layout you need first in the keyboard settings and switch to it.
- Moving the mouse does not pause a task, and Escape twice does not stop it. Use the Stop button, Ctrl+C, `localdive stop` or the indicator of the desktop.

It needs no root access and no system service. To go back to the X11 way through XWayland, set `input_backend = "x11"` in the [configuration](configuration.md).

On a headless machine, the doctor reports `No display detected`. Install and configure a desktop session before using screen or input tools.

## Next steps

- Try `localdive do "Open https://github.com/EschatiaLabs/localdive in my browser"`.
- Read [models](models.md) to select hardware-appropriate tags.
- Review [safety](safety.md) before allowing autonomous actions.
- Use [troubleshooting](troubleshooting.md) when the doctor reports `FIX`.
