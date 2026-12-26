#!/bin/bash

# @raycast.schemaVersion 1
# @raycast.title Open the Bar
# @raycast.mode silent
# @raycast.packageName localdive
# @raycast.icon 💬
# @raycast.description Start localdive, or bring its bar forward when it runs already

set -u
source "$(dirname "$0")/_run.sh"
need_localdive

# `localdive up` ends at once when an instance runs already, and else runs until it is stopped.
log="$(mktemp -t localdive.XXXXXX)"
nohup localdive up </dev/null >"$log" 2>&1 &
process=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do
  sleep 0.5
  if ! kill -0 "$process" 2>/dev/null; then
    wait "$process"
    code=$?
    message="$(sed '/^[[:space:]]*$/d' "$log" | tail -n 1)"
    rm -f "$log"
    [ "$code" -eq 0 ] || message="Error: $message"
    echo "$message"
    exit "$code"
  fi
done
rm -f "$log"
echo "localdive is running."
