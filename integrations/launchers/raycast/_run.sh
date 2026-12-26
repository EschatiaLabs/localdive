# Shared by the Raycast commands next to it. Raycast skips this file, it has no metadata.

# Raycast does not read the shell profile, so the usual install folders are added here.
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

notify() {
  # The text is an argument, so a quote in a task cannot become AppleScript.
  if command -v osascript >/dev/null; then
    osascript -e 'on run argv' \
      -e 'display notification (item 1 of argv) with title "localdive"' \
      -e 'end run' "$1" >/dev/null 2>&1 || true
  fi
}

need_localdive() {
  if ! command -v localdive >/dev/null; then
    notify "Error: localdive was not found"
    echo "Error: localdive was not found. Install it first."
    exit 127
  fi
}

# Run "localdive <command> <text>" and tell running, done or error by its exit code.
run_localdive() {
  local output code message
  need_localdive
  notify "Running: $2"
  # Without a terminal nobody can approve a risky action, so localdive declines it.
  # The -- keeps a text such as "--help" from being read as an option.
  if output="$(localdive "$1" -- "$2" </dev/null 2>&1)"; then
    notify "Done: $2"
    echo "Done: $2"
    return 0
  else
    code=$?
  fi
  message="$(printf '%s\n' "$output" | sed -n 's/^Failed: //p' | tail -n 1)"
  if [ -z "$message" ]; then
    message="$(printf '%s\n' "$output" | sed '/^[[:space:]]*$/d' | tail -n 1)"
  fi
  notify "Error: $message"
  echo "Error: $message"
  return "$code"
}
