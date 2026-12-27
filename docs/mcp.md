# MCP server

localdive runs a local [Model Context Protocol](https://modelcontextprotocol.io/) server. Other agents can use its screen, input and voice tools on the same machine. Stdio is the default transport.

## Start the server

To run the localdive release pinned by the npm package, use `npx`. You need Node.js 18 or newer and either `uv` or `pipx` on `PATH`.

```sh
npx -y localdive mcp
```

The `uvx` command runs localdive from the repository's `main` branch.

```sh
uvx --from "localdive @ git+https://github.com/EschatiaLabs/localdive" localdive mcp
```

If localdive is already on your `PATH`, you can run that installed version directly.

```sh
localdive mcp
```

Prepare the models and permissions on the same machine first:

```sh
localdive setup
localdive setup --yes
localdive doctor
```

## Tools

| Tool | Arguments | Result |
|---|---|---|
| `screenshot` | `monitor=None` (1 or higher when set), `max_side=1280` | PNG from the specified monitor, the configured monitor, or the monitor under the pointer, in that order. Also returns width, height and monitor. |
| `controls` | None | `app`, `window`, `source` and `note` of the front window, and `controls`: each control's `id`, `role`, `name`, `state` and `box`, without field values. An empty list with a `note` means the window shows no controls to other programs, so use `screenshot` |
| `locate` | `target` | Coordinates, found state, optional box and note |
| `click` | `target=None`, `x=None`, `y=None`, `button="left"`, `double=False` | Click by description or global coordinates |
| `type_text` | `text`, `target=None`, `enter=False` | Type into focus or a target |
| `press_keys` | `keys` | Press a list of key names together |
| `scroll` | `direction`, `amount=5`, `target=None` | Scroll up, down, left or right |
| `open` | `what` | Open an app, URL or path |
| `point` | `target`, `note=""` | Requires the overlay. The standalone `localdive mcp` server draws nothing. Run `localdive point "<target>"` in a terminal. |
| `say` | `text` | Speak through the attached local voice |
| `listen` | `seconds=8` | Record and transcribe the microphone |
| `run_task` | `goal`, `mode="do"`, `max_steps` (defaults to configured `max_steps`), `max_seconds` (defaults to configured `max_seconds`, `0` for no time limit), `max_actions` (defaults to configured `max_actions`, `0` for no limit), `app` (optional) | Run the decision loop; modes are `do`, `show` and `auto`. With `app`, every step stays in the windows of that app |
| `status` | None | `ok` (bool), `version` (str), `profile` (str or null), `stopped` (bool), `overlay` (bool), `voice` (bool) |
| `last_run` | None | `log`: the last run as `localdive logs` prints it, without typed text and API keys. The request and the names on the screen are in it. An empty `log` with a `note` means nothing has been run yet |

With a [`[browser]` section](configuration.md#browser-keys) in the configuration, the server also has tools for web pages in a separate automated browser:

| Tool | Arguments | Result |
|---|---|---|
| `browser_navigate` | `url` | Open an `http` or `https` page |
| `browser_click` | `target` | Click a control by its name or ref |
| `browser_type` | `text`, `target`, `enter=False` | Replace the text of a field, and press Enter after it when `enter` is set |

Each of them returns the `url` and `title` of the page and up to 60 `controls` with their ref, role and name, without field values. When several controls have the same name, give the ref.

Give `click` either a target or both coordinates. Use `mode="show"` to remove input actions from the decision options. Use `mode="auto"` to make one routing decision among `act`, `show`, `answer` and `ask` before localdive follows that route.

## Client configuration

Claude Desktop, Cursor, LM Studio and similar clients use this JSON shape:

```json
{
  "mcpServers": {
    "localdive": {
      "command": "uvx",
      "args": ["--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
    }
  }
}
```

OpenCode takes one command array:

```json
{
  "mcp": {
    "servers": {
      "localdive": {
        "type": "local",
        "command": ["uvx", "--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
      }
    }
  }
}
```

Ready-to-paste files and client-specific locations are indexed in [docs/integrations](integrations/README.md). For Hermes there is also a [plugin](hermes.md) that does this.

## Risk confirmation

Risky actions use the overlay when it is attached. Without an overlay, the server asks through MCP elicitation when the client supports it. If neither confirmation path is available, the action is refused.

`--allow-risky` removes this refusal and elicitation boundary for actions accepted by the policy:

```sh
localdive mcp --allow-risky
```

Use it only for a client and task you trust. The safety policy still evaluates actions and dry-run behavior still applies.

## Loopback HTTP

Stdio is recommended for local clients. For a client that needs streamable HTTP, bind an explicit loopback address and port:

```sh
localdive mcp --http 127.0.0.1:8765
```

The server rejects wildcard and non-loopback addresses. Keep the endpoint on your machine.

## Data boundary

localdive executes tools and runs its configured models locally. The MCP client receives tool arguments and results, including screenshots and transcripts when those tools are called. A hosted client can send that content to its provider. Review the client's data policy before granting screen or microphone access.

localdive itself has no telemetry, hosted relay or account requirement.
