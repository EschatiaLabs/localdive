# What these files are

| File | From | License |
|---|---|---|
| `dict.wrd.txt`, `spm_unigram1000.model` | [FLARE](https://github.com/jxzhanggg/FLARE), Jing-Xuan Zhang | MIT |
| `yunet.onnx` | [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), Shiqi Yu | MIT |
| `practice.tsv` | Written for localdive | Apache-2.0 |

The weights of FLARE are not here. `localdive models pull lips` gets them from its authors.

## Code that lip reading is built on

- `model.py` and `reader.py`: [FLARE](https://github.com/jxzhanggg/FLARE), [SkySilent](https://github.com/HS1CMU/SkySilent) and [ConvNeXt](https://github.com/facebookresearch/ConvNeXt), MIT. The way it learns one face comes from [lip-dictation](https://github.com/batanus/lip-dictation), MIT.
- `face.py`: [Lipflow](https://github.com/amywork777/lipflow), MIT, after [Auto-AVSR](https://github.com/mpc001/auto_avsr), Apache-2.0.

MIT License

Copyright (c) 2026 Jing-Xuan Zhang (FLARE)
Copyright (c) 2026 Heath Sun (SkySilent)
Copyright (c) 2026 Amy Zhou (Lipflow)
Copyright (c) Meta Platforms, Inc. and affiliates (ConvNeXt)
Copyright (c) 2026 lip-dictation contributors
Copyright (c) 2020 Shiqi Yu (YuNet)

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
