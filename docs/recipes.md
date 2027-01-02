# Desktop recipes

## 1. Open the localdive repository

- **OS:** Windows 11, build 26300
- **Profile:** `balanced` with Ollama
- **localdive version:** 0.3.0

The first desktop run used the command from the [README](../README.md#first-run):

```powershell
uv run localdive do "Open https://github.com/EschatiaLabs/localdive in my browser"
```

**Result:** The browser received `https://github.com/EschatiaLabs/localdive%20in%20my%20browser`. The words `in my browser` became part of the URL, and localdive reported a timeout after 15 seconds while waiting for a window. The CLI printed `Step 1/1` and marked the open action as failed.

Retry with the URL alone.

```powershell
uv run localdive do "Open https://github.com/EschatiaLabs/localdive"
```

**Retry result:** Chrome showed the repository page after the run. The last-run log still reported `unverified` after **1 step** because localdive timed out waiting for a matching browser window. The repository page was verified separately by checking the Chrome window title.

Redacted log excerpt from the URL-only retry:

```text
0.1  Request: Open https://github.com/EschatiaLabs/localdive
2.1  Step 1/1
2.1  open: planned (https://github.com/EschatiaLabs/localdive)
17.6  open: failed (https://github.com/EschatiaLabs/localdive)
17.7    Result after 1 steps: unverified. I opened https://github.com/EschatiaLabs/localdive, but no window of it came up within 15 seconds.; It may still be loading, or it runs in the background.
```

## 2. Find the wallpaper setting

- **OS:** Windows 11, build 26300
- **Profile:** `balanced` with Ollama
- **localdive version:** 0.3.0

Open **Windows Settings → Personalization** and bring that page to the foreground so the **Background** control is visible. This run used an `eyes.timeout` override of 180 seconds.

```powershell
uv run localdive do "Show me the Background setting" --show
```

**Result:** localdive pointed at **Background** and replied, “Background is here.” The last-run log reported `done` after **1 step**.

The redacted log from `uv run localdive logs --redact` shows the matched control and the outcome.

```text
0.4  localdive 0.3.0, Windows-11-10.0.26300-SP0, Python 3.13.7
0.4  brain: qwen3.5:4b on ollama
0.4  eyes: mertkayacs/deixis-4b:q4_k_m on ollama
0.4  planner: decision, profile: balanced
0.4  Request: Show me the Background setting
2.5  Plan 1: point at Background setting
2.6  Step 1/1
2.6  point: planned (Background setting)
3.4  Grounded Background at 1147,236
3.4  Target box: (519, 192, 1256, 88)
5.2  point: done (Background setting)
5.2    found by name, 2.6 s
5.2    Result after 1 steps: done. Background is here.
```

### Earlier attempts

The README example asks for the wallpaper setting without using the label displayed in Windows Settings.

```powershell
uv run localdive do "Show me where to change the wallpaper" --show
```

**First result:** localdive planned to point at the wallpaper setting. The action failed when Ollama took longer than 60 seconds to return a result from `mertkayacs/deixis-4b:q4_k_m`. The last-run log reported one step with the status `model_error`.

**Retry:** With Settings in the foreground and `eyes.timeout` raised to 180 seconds, the same command finished after about 118 seconds. The reported controls included **Personalization**. The log recorded one step with the status `not_found`.

## 3. Fill and submit a practice web form

- **OS:** Windows 11, build 26300
- **Profile:** `balanced` with Ollama
- **localdive version:** 0.3.0

I open the practice shop and brought the browser to the foreground while localdive works. The page displays **Thank you** when **Subscribe** is clicked.

### Command line

```powershell
uv run localdive do "Enter recipe@example.com in the Email field and click Subscribe"
```

**Result:** localdive filled the Email field and clicked **Subscribe**. The last-run log reported `done` after **2 steps**. The CLI run used an `eyes.timeout` override of 180 seconds.

The redacted log shows the completed typing and click steps.

```text
0.2  localdive 0.3.0, Windows-11-10.0.26300-SP0, Python 3.13.7
0.2  brain: qwen3.5:4b on ollama
0.2  eyes: mertkayacs/deixis-4b:q4_k_m on ollama
0.2  planner: decision, profile: balanced
0.2  Request: Enter [text omitted] in the Email field and click Subscribe
2.2  Plan 1: type "[text omitted]" into Email field
2.2  Plan 2: click Subscribe
2.3  Step 1/2
2.3  type_text: planned (Email field)
2.9  Grounded Email at 321,340
2.9  Target box: (109, 313, 425, 54)
7.1  type_text: done (Email field)
7.1    found by name, 4.9 s
7.1  Step 2/2
7.1  click: planned (Subscribe)
7.3  Grounded Subscribe at 612,340
7.3  Target box: (539, 313, 146, 54)
9.0  click: done (Subscribe)
9.0    found by name, 1.9 s
9.0    Result after 2 steps: done. Typed "[text omitted]" into Email. Clicked Subscribe.
```

### Desktop bar

```powershell
uv run localdive up
```

Enter the same request in the desktop bar.

```text
Enter recipe@example.com in the Email field and click Subscribe
```

**Result:** The form submission also succeeded from the bar. The action log recorded the completed **Subscribe** click at **step 2**.

## 4. Turn on Do not disturb

- **OS:** Windows 11, build 26300
- **Profile:** `balanced` with Ollama
- **localdive version:** 0.3.0

Open **Windows Settings → System → Notifications**, with **Do not disturb** off, and keep Settings in the foreground. The run used an `eyes.timeout` override of 180 seconds.

```powershell
uv run localdive do "Turn on Do not disturb in Windows Settings"
```

**Result:** The toggle changed from **Off** to **On**. The last-run log reported `done` after **1 step**.

Redacted log result excerpt:

```text
Result after 1 steps: done.
```

## 5. Rename a file in File Explorer

- **OS:** Windows 11, build 26300
- **Profile:** `balanced` with Ollama
- **localdive version:** 0.3.0

Create `recipe-draft.txt` in a scratch folder, then select that file in File Explorer. Keep the folder in the foreground. Explorer selects the base name when you press **F2**, so the request types `recipe-final` and leaves the `.txt` extension in place. The run used an `eyes.timeout` override of 180 seconds.

```powershell
uv run localdive do "Press F2, then type recipe-final, then press Enter"
```

**Result:** The log reported `done` after **3 steps**. A filesystem check confirmed that `recipe-final.txt` existed, `recipe-draft.txt` was gone, and the file contents matched the original.

Redacted log excerpt:

```text
0.3  Request: Press F2, then type [text omitted], then press Enter
5.0  Plan 1: press f2
5.0  Plan 2: type "[text omitted]"
5.0  Plan 3: press enter
5.0  Step 1/3
6.8  Step 2/3
11.2  Step 3/3
13.2    Result after 3 steps: done. Pressed F2. Typed "[text omitted]" into recipe-draft. Pressed Enter.
```

The earlier request `Rename recipe-draft.txt to recipe-final.txt in this File Explorer window` selected the draft and ended after one step with `unverified`. The filename stayed the same.

## 6. Save a Notepad file through MCP

- **OS:** Windows 11, build 26300
- **Profile:** `balanced` with Ollama
- **localdive version:** 0.3.0

Open a Notepad document containing `MCP recipe test`. Open **Save As**, type the full path to a new `mcp-recipe.txt` in a scratch folder, and leave the dialog in the foreground. The test used the [repo’s Python MCP client](../tests/desktop/drivers.py), which starts `localdive mcp` over stdio. The run used an `eyes.timeout` override of 180 seconds.

Run this from the repo root and switch back to the dialog during the pause.

```powershell
Start-Sleep -Seconds 5
@'
import sys
sys.path.insert(0, "tests/desktop")

from drivers import through_mcp

through_mcp({
    "approve": False,
    "call": ["run_task", {
        "goal": "Click the Save button in the open Notepad Save As dialog",
        "mode": "do",
    }],
})
'@ | uv run python -
```

**Result:** The MCP client returned `ok: true`, `code: done`, and `steps: 1`. The localdive log confirmed that it clicked **Save** in **1 step**. A filesystem check found `mcp-recipe.txt` in the scratch folder with the expected text.

Redacted log excerpt:

```text
0.2  Request: Click the Save button in the open Notepad Save As dialog
2.8  Step 1/1
3.2  Grounded Save at 873,992
4.5  click: done (Save button in the open Notepad Save As dialog)
4.5    Result after 1 steps: done. Clicked Save.
```
