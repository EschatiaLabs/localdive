# Latency ledger

localdive times every stage of a task with one monotonic clock and keeps the result in the action log. Nothing about how the agent works changes. The numbers are the base that every later speed change is measured against.

Set `ledger = false` in [configuration](configuration.md) to record and write nothing. The default is `true`. No network call is made and nothing leaves your machine.

## Read it

```sh
localdive report
localdive report --last 10
localdive report --json
localdive report --log path/to/actions.jsonl
```

The command prints, for each of the last tasks (`--last`, default 3, `0` for all) and then over all tasks in the log, the count, p50 and p95 of every stage in milliseconds. A task also shows these numbers:

| Number | Meaning |
|---|---|
| `speech_end_to_first_command` | Clock zero until the pointer starts to move or the first input is sent |
| `speech_end_to_proven_click` | Clock zero until a click whose effect was proved |
| `captures_per_action` | Captures divided by inputs sent |
| `decider_calls` | Calls of the decision model, with every tag |
| `non_model_share` | Share of the task that is not time in the decision or the vision model |

Time that you took to answer a question is left out of all of them.

## Clock zero

For a spoken request, zero is the end of your speech. For a typed or API request, zero is the moment the request arrived. `task_total` runs from zero to the end of the task.

## Stages

| Stage | What it times | Extra fields |
|---|---|---|
| `speech_end` | A point at clock zero, spoken requests only | |
| `endpoint_wait` | Silence until the sentence was closed | |
| `stt_final` | The last speech recognition pass. It can lie inside `endpoint_wait` | |
| `route` | Deciding between act, show, answer and ask | |
| `capture` | One screenshot | |
| `a11y_read` | One read of the accessibility tree | |
| `ground` | One call of the vision model or another grounder | Model timing, see below |
| `decide` | One call of the decision model | `tag`: `action`, `goal_check` or `route`. Model timing |
| `confirm_wait` | The time you took to answer | |
| `pointer_glide` | The pointer moving to its target | `via`: `ghost` (overlay) or `cursor` |
| `input_dispatch` | One input sent to the system | `input`: `click`, `type_text`, `press_keys`, `scroll` or `drag` |
| `settle_wait` | Waiting for the screen to be still before an action | |
| `proof_wait` | Waiting for the screen to show the effect | `act`, `ok` |
| `task_total` | The whole task | `origin`: `spoken`, `typed` or `api` |

Stages inside other stages are counted on their own. A `decide` with the tag `route` lies inside `route`, and the captures of a `proof_wait` lie inside it.

Where a model server reports timing, the numbers are added to the `decide` or `ground` span. Ollama: `prompt_eval_count`, `prompt_eval_duration`, `eval_duration` and `load_duration` (durations in nanoseconds, as Ollama writes them). OpenAI-compatible servers: `usage` and `timings` as the server wrote them, when it sends them.

## Log format

The action log (`actions.jsonl`, see [configuration](configuration.md)) holds one JSON object per line. Every record has `v`, the schema version (`1`), and `kind`.

An action record has `kind: "action"`, as before. A span record is written when its task ends:

```json
{"v": 1, "kind": "span", "task": "20261225T101500-4242-1", "name": "capture", "t": 0.482, "dur": 0.031, "n": 2}
```

| Field | Meaning |
|---|---|
| `task` | The task: UTC start time, process id and a counter. Every span of one task has the same value |
| `name` | The stage |
| `t` | Seconds from clock zero to the start of the stage |
| `dur` | Seconds the stage took |
| `n` | The number of this stage within the task, from 1 |
| other fields | Per stage, as in the table above |

Records are written in the order the stages end. Sort by `t` for the order they began. A log from before the ledger has no `v` and no spans, and `localdive report` reads it without complaint. A span with a newer `v` than this version knows is skipped.
