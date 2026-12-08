# Third-Party Notices

This document lists the third-party software components used by DataWave,
their licenses, and the obligations that apply when distributing DataWave.

## Direct Dependencies

| Dependency | Version | License | Source |
|---|---|---|---|
| PySide6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (commercial alternative available) | https://pypi.org/pypi/PySide6/ |
| polars | 2.2.0 | MIT License | https://pypi.org/pypi/polars/ |

## Transitive Dependencies

| Dependency | Version | License | Required by |
|---|---|---|---|
| PySide6-Essentials | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | PySide6 |
| PySide6-Addons | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | PySide6 |
| PySide6-WebEngine | 6.12.1.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | PySide6 |
| PySide6-Pdf | 6.12.1.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | PySide6 |
| shiboken6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | PySide6 |
| polars-runtime-32 | 2.2.0 | MIT License | polars |

## License Texts

### MIT License (polars, polars-runtime-32)

```
MIT License

Copyright (c) 2025 Ritchie Vink
Copyright (c) 2024 (Some portions) NVIDIA CORPORATION & AFFILIATES. All rights reserved.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### LGPL-3.0-only / GPL-2.0-only / GPL-3.0-only (PySide6 and sub-packages)

PySide6, PySide6-Essentials, PySide6-Addons, PySide6-WebEngine, PySide6-Pdf,
and shiboken6 are distributed under the license expression:

> LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only

They are also available under a commercial license from The Qt Company.

The full license texts are available at:
- https://www.gnu.org/licenses/lgpl-3.0.txt
- https://www.gnu.org/licenses/gpl-2.0.txt
- https://www.gnu.org/licenses/gpl-3.0.txt

Qt licensing information: https://www.qt.io/licensing/

PySide6 documentation: https://doc.qt.io/qtforpython/

## PySide6 / Qt LGPL Compliance Notes

DataWave uses PySide6 via standard Python imports (dynamic linking). The Qt
shared libraries are loaded at runtime, not statically linked into DataWave's
code. This satisfies the LGPL's dynamic-linking preference.

When distributing DataWave (including as a frozen/standalone executable), the
following LGPL obligations apply:

1. Include a copy of the LGPL-3.0 license with the distribution.
2. Reproduce Qt copyright notices.
3. Allow users to modify the Qt libraries and reverse engineer for debugging.
4. Provide object code or source for the LGPL libraries, or a written offer
   to provide source.
5. Enable users to replace or relink the Qt libraries with a modified version.
6. State prominently that DataWave uses PySide6/Qt licensed under LGPL-3.0.

If DataWave is distributed under a proprietary or closed-source model, a
commercial Qt license may be required instead.

## Application Icon

| Asset | Path | License | Attribution |
|---|---|---|---|
| Application icon | resources/icon.png | MIT License | Hadi Faheem Farooqi |

The application icon at `resources/icon.png` is an original work created by
Hadi Faheem Farooqi and is licensed under the MIT License. You are free to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies
of it, subject to the MIT License terms (the copyright notice and permission
notice must be included in all copies or substantial portions).

## DataWave's Own Source Code

DataWave's own source code (all files under `csv_inspector/` and `main.py`)
is original work by the project author and is licensed under the MIT License
(see `LICENSE`). It contains no copied third-party code, no embedded license
headers, and no conflicting copyright notices.
