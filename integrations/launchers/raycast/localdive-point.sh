#!/bin/bash

# @raycast.schemaVersion 1
# @raycast.title Point at a Control
# @raycast.mode silent
# @raycast.packageName localdive
# @raycast.icon 👉
# @raycast.description Show where a control is without clicking it
# @raycast.argument1 { "type": "text", "placeholder": "Save button" }

# Silent mode closes Raycast first, so localdive looks at the window behind it.
set -u
source "$(dirname "$0")/_run.sh"
run_localdive point "$1"
