# Grounding benchmark

`localdive benchmark grounding` scores the configured `eyes` model and grounding adapter against a folder of labeled screenshots.

## Run it

Run against the bundled synthetic Apache-2.0 screenshots:

```sh
localdive benchmark grounding
```

Point at a custom folder and destination JSON report:

```sh
localdive benchmark grounding --dataset path/to/screenshots --output grounding-benchmark.json
```

Each evaluated target prints `hit` or `miss` along with its elapsed latency in milliseconds, followed by the overall hit rate and median target latency.

> Note: Repeated runs against Ollama reuse a warm model cache in memory; unload the model between runs (`ollama stop <model>`) if measuring cold-start timing.

## Label format

Place one JSON sidecar next to each screenshot using the same stem (for example, `01_settings_dialog.png` and `01_settings_dialog.json`). Supported image extensions are `.png`, `.jpg`, `.jpeg`, `.webp` and `.bmp`.

Each JSON file holds a `targets` list of control prompts and pixel bounding boxes:

```json
{
  "targets": [
    {"target": "Save button", "box": [576, 384, 112, 42]},
    {"target": "Cancel button", "box": [452, 384, 108, 42]}
  ]
}
```

- `target`: The control prompt passed to `VLMLocator.locate` via the configured `eyes` adapter.
- `box`: `[x, y, width, height]` in screenshot pixels from the top-left corner, with positive `width` and `height`.

## Scoring rules

- An answer counts as a **hit** only when the model returns a point (`found = true`) that lies inside `[x, x + width] x [y, y + height]`.
- Points outside the box, unparseable answers, and explicit refusals (`not_found = true`) count as a **miss**.

## JSON output

The written report records:

- `model`: The configured `eyes` model tag.
- `adapter`: The resolved grounding adapter name.
- `localdive_version`: The running `localdive` version.
- `system`: Platform, CPU and installed package details (`os`, `os_version`, `architecture`, `processor`, `logical_cpus`, `packages`).
- `summary`: Overall `targets`, `hits`, `misses`, `hit_rate` and `median_ms`.
- `images`: Per-screenshot hit counts, hit rates and median milliseconds.
- `rows`: Per-target outcomes (`image`, `target`, `box`, `found`, `hit`, `point`, `ms`).
