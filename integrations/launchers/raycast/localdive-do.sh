#!/bin/bash

# @raycast.schemaVersion 1
# @raycast.title Do a Task
# @raycast.mode silent
# @raycast.packageName localdive
# @raycast.icon 🖱️
# @raycast.description Carry out a task on the screen with localdive
# @raycast.argument1 { "type": "text", "placeholder": "Click the Save button" }

# Silent mode closes Raycast first, so localdive works on the window behind it.
set -u
source "$(dirname "$0")/_run.sh"
run_localdive do "$1"
