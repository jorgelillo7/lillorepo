# Third-party code and models of the label reader

| What | Where | Licence |
|---|---|---|
| onnxruntime-web 1.31.1, Copyright (c) Microsoft Corporation | this folder; `ort-wasm-simd-threaded.wasm` in the bucket | MIT, text below |
| PP-OCRv5 mobile detection and Latin recognition, PaddleOCR authors | `find.onnx`, `read.onnx` in the bucket; `../letters.json` | Apache-2.0, <https://www.apache.org/licenses/LICENSE-2.0> |
| U²-Net p, Xuebin Qin et al. | `bottle.onnx` in the bucket | Apache-2.0, <https://www.apache.org/licenses/LICENSE-2.0> |

The models are converted to ONNX and otherwise unchanged.

## MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to use,
copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the
Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS
FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN
AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
