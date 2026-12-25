#!/usr/bin/env bash
# Start an X11 desktop with a window manager, a compositor and accessibility. Source this file.
export DISPLAY="${DISPLAY:-:99}" XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp/xdg}" QT_ACCESSIBILITY=1
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR" 2>/dev/null
_display_num="${DISPLAY#:}"
_display_num="${_display_num%%.*}"
if ! xdpyinfo >/dev/null 2>&1; then
  rm -f "/tmp/.X${_display_num}-lock" "/tmp/.X11-unix/X${_display_num}" 2>/dev/null || true
  Xvfb "$DISPLAY" -screen 0 "${SCREEN:-1920x1080x24}" +extension RANDR +extension Composite >/dev/null 2>&1 &
  for _ in $(seq 1 50); do xdpyinfo >/dev/null 2>&1 && break; sleep 0.1; done
fi
eval "$(dbus-launch --sh-syntax)"
openbox >/dev/null 2>&1 &
sleep 0.5
picom --backend xrender >/dev/null 2>&1 &
_atspi_launcher="$(command -v at-spi-bus-launcher 2>/dev/null || true)"
if [ -z "$_atspi_launcher" ]; then
  for _candidate in \
    /usr/libexec/at-spi-bus-launcher \
    /usr/lib/at-spi2-core/at-spi-bus-launcher \
    /run/current-system/sw/libexec/at-spi-bus-launcher; do
    if [ -x "$_candidate" ]; then
      _atspi_launcher="$_candidate"
      break
    fi
  done
fi
if [ -n "$_atspi_launcher" ]; then
  "$_atspi_launcher" --launch-immediately >/dev/null 2>&1 &
fi
sleep 1
