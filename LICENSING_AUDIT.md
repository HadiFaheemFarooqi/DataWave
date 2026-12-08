# DataWave Open-Source Licensing Audit

**Repository:** https://github.com/HadiFaheemFarooqi/DataWave  
**Audit date:** 2026-12-08  
**Audited by:** Cline (AI coding agent)  
**Intended project license:** MIT License  
**Status:** Audit complete — report only, no changes to source code or dependencies

---

## A. Executive Summary

**Classification: MIT-compatible subject to specified conditions.**

DataWave's own source code contains no third-party code, no embedded license headers, and no copyright notices that conflict with the MIT License. All first-party code is original and can be licensed under MIT.

The project's dependencies are a mix of MIT-licensed and LGPL/GPL-licensed packages:

- **Polars** and its transitive dependencies (polars-runtime-32, narwhals, rpds-py) are all **MIT-licensed**, which is fully compatible with MIT.
## B. Dependency License Table

### Direct Dependencies (declared in `requirements.txt`)

| Dependency | Version | License | OSI-approved | MIT compatibility | Obligations |
|---|---|---|---|---|---|
| PySide6 | >=6.6.0 (installed: 6.12.1) | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (also commercial) | Yes (LGPL-3.0) | Yes, with conditions | Include LGPL license text; allow modification/reverse engineering for debugging; provide object code or means to relink; dynamic linking |
| polars | >=1.0.0 (installed: 2.2.0) | MIT License | Yes | Yes | Include copyright notice and license text in copies/substantial portions |

### Transitive Dependencies (pulled in by direct dependencies)

| Dependency | Version | License | OSI-approved | MIT compatibility | Obligations | Source |
|---|---|---|---|---|---|---|
| PySide6-Essentials | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | Yes | Yes, with conditions | Same as PySide6 | PyPI METADATA |
| PySide6-Addons | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | Yes | Yes, with conditions | Same as PySide6 | PyPI METADATA |
| PySide6-WebEngine | 6.12.1.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | Yes | Yes, with conditions | Same as PySide6 | PyPI METADATA (requires-dist) |
| PySide6-Pdf | 6.12.1.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | Yes | Yes, with conditions | Same as PySide6 | PyPI METADATA (requires-dist) |
| shiboken6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | Yes | Yes, with conditions | Same as PySide6 | PyPI JSON `license_expression` |
| polars-runtime-32 | 2.2.0 | MIT License | Yes | Yes | Include copyright notice and license text | PyPI METADATA + LICENSE file |
| narwhals | 2.24.0 | MIT License | Yes | Yes | Include copyright notice and license text | PyPI METADATA `License-Expression: MIT` + LICENSE.md |
| rpds-py | 2026.9.1 | MIT License | Yes | Yes | Include copyright notice and license text | Installed LICENSE file |

**Notes on transitive dependency identification:**
- `PySide6` METADATA declares `Requires-Dist: PySide6_Essentials==6.12.1`, `PySide6_Addons==6.12.1`, `PySide6_WebEngine==6.12.1.140`, `PySide6_Pdf==6.12.1.140`. All four are installed in the environment.
- `shiboken6` is a build/runtime dependency of PySide6 (the Python/C++ bindings generator). It is installed at version 6.12.1.
- `polars` METADATA declares `Requires-Dist: polars-runtime-32==2.2.0`. This is installed.
- `narwhals` (2.24.0) and `rpds-py` (2026.9.1) appear in the environment but are not declared as direct requires of the installed `polars` 2.2.0 METADATA reviewed. They may be present from the broader Python installation rather than as DataWave dependencies. They are listed here out of caution; their MIT licenses are compatible regardless.

**Packages in the environment that are NOT DataWave dependencies:** PyQt6, PyQt6-Qt6, PyQt6_sip, torch, scikit-learn, jupyter, pandas, numpy, matplotlib, and many others are installed in the global Python environment but are not imported or required by DataWave source code. They are excluded from this audit.

**Verification sources:**
- PyPI JSON metadata: https://pypi.org/pypi/{package}/json
- Installed package METADATA files in `site-packages/*-dist-info/METADATA`
- Installed package LICENSE files in `site-packages/*-dist-info/licenses/`
- Official Qt licensing: https://www.qt.io/licensing/

- **PySide6** and its sub-packages (PySide6-Essentials, PySide6-Addons, PySide6-WebEngine, PySide6-Pdf) and shiboken6 are licensed under **LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only** (dual-licensed with a commercial alternative). LGPL-3.0 is OSI-approved and is compatible with MIT **subject to LGPL compliance obligations** (see section D).

DataWave can be distributed under the MIT License for its own source code, provided that:
1. The LGPL obligations for PySide6/Qt components are met (section D),
2. Required copyright and license notices are included (section E),
3. The distinction between DataWave's MIT-licensed code and the separately-licensed Qt/PySide6 components is clearly documented.

No LICENSE file has been added and no license has been changed, per audit scope.

---
## C. Third-Party Assets and Code

### Source code audit results

All 12 Python source files were inspected. Results:

| File | Copyright notices | License headers | Third-party code snippets | External assets |
|---|---|---|---|---|
| `main.py` | None | None | None | None |
| `csv_inspector/__init__.py` | None | None | None | None |
| `csv_inspector/core/__init__.py` | None | None | None | None |
| `csv_inspector/app.py` | None | None | None | Loads `resources/icon.png` |
| `csv_inspector/window.py` | None | None | None | None |
| `csv_inspector/column_statistics_panel.py` | None | None | None | None |
| `csv_inspector/dataset_info_panel.py` | None | None | None | None |
| `csv_inspector/core/column_statistics.py` | None | None | None | None |
| `csv_inspector/core/csv_loader.py` | None | None | None | None |
| `csv_inspector/core/dataframe_model.py` | None | None | None | None |
| `readme.md` | None | None | None | None |

- **No** copied or adapted third-party code was found in any source file.
- **No** copyright notices or license headers exist in any source file.
- **No** remaining PyQt6 references were found (migration to PySide6 is complete).
- The code uses only standard PySide6 API calls; no framework-specific licensing inheritance applies (using a framework does not cause application code to inherit the framework's license).

### Third-party assets

| Asset | Path | License | Attribution required | Source verified |
|---|---|---|---|---|
| Application icon | `resources/icon.png` | **Unknown** | Unknown | No — file was user-provided; origin and license cannot be verified from repository materials |

**The icon.png file is an unresolved item.** Its origin, author, and license are unknown. If it was obtained from a third party, it may carry attribution requirements or usage restrictions that are incompatible with MIT distribution. Recommendation: replace with a self-created or openly licensed icon, or obtain and document the icon's license before distribution.

### Git submodules

None found (`git submodule status` returned empty).

### Build/packaging configuration

None found. No `setup.py`, `setup.cfg`, `pyproject.toml`, `MANIFEST.in`, or `.spec` files exist in the repository. The project is a pure Python source distribution.

## D. PySide6 Compliance

### Actual licensing terms

PySide6 6.12.1 (and its sub-packages PySide6-Essentials, PySide6-Addons, PySide6-WebEngine, PySide6-Pdf, and shiboken6 6.12.1) are distributed under the license expression:

> **LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only**

This is confirmed by:
- PyPI METADATA `License-Expression` field for `PySide6` 6.12.1
- PyPI JSON `license_expression` field for `shiboken6` 6.12.1
- Official PySide6 documentation stating: "PySide6 is available under both Open Source (LGPLv3 or GPLv2 or GPLv3) and commercial license" (https://pypi.org/pypi/PySide6/json, documentation section)

### What this means for DataWave

Using PySide6 does **not** automatically make DataWave's source code LGPL or GPL. DataWave's own code remains separate and can be licensed under MIT. However, the PySide6/Qt libraries themselves remain under LGPL/GPL, and distributing them alongside DataWave creates LGPL compliance obligations.

### LGPL-3.0 obligations (applicable if distributing PySide6 with DataWave)

If DataWave is distributed in a form that includes or bundles the PySide6/Qt libraries (e.g., as a pip-installable package with PySide6 as a dependency, or as a frozen/standalone executable), the following LGPL-3.0 obligations apply:

1. **Include the LGPL license text** — A copy of the LGPL-3.0 license must be included with the distribution.
2. **Include copyright notices** — Qt copyright notices must be reproduced.
3. **Allow modification and reverse engineering** — Users must be allowed to modify the Qt libraries and reverse engineer for debugging purposes.
4. **Provide object code or source** — Either the source code of the LGPL libraries must be provided, or object code plus a written offer to provide source.
5. **Enable relinking/replacement** — Users must be able to replace or relink the LGPL libraries with a modified version. This is easiest when dynamic linking is used (the default for Python imports of PySide6).
6. **State that the application uses LGPL libraries** — Prominent notice that PySide6/Qt is used and is licensed under LGPL.

### Dynamic linking status

DataWave imports PySide6 as a standard Python module (`from PySide6.QtWidgets import ...`). This is dynamic linking at the Python level — the Qt shared libraries (.dll on Windows) are loaded at runtime, not statically linked into DataWave's code. This satisfies the LGPL dynamic-linking preference and makes relinking/replacement feasible for end users.

### Static linking / frozen builds

No PyInstaller, cx_Freeze, or other bundler is configured in the repository. If the project is later packaged as a standalone Windows executable using a bundler that statically links PySide6, additional LGPL obligations arise:
- The LGPL explicitly addresses static linking: you must provide object files or source so users can relink the application with a modified LGPL library.
- Providing a mechanism for users to replace the Qt libraries becomes more complex.

**Recommendation:** If frozen/standalone distribution is planned, document the relinking mechanism or provide object files/source for the Qt libraries.

### Commercial Qt alternative

Qt offers a commercial license that avoids LGPL obligations. If DataWave is distributed under a proprietary or closed-source model, a commercial Qt license may be required. This is outside the scope of MIT distribution.

## E. Required Changes

### Mandatory (required for MIT distribution with LGPL compliance)

| # | Item | Description | Reference |
|---|---|---|---|
| 1 | Add `LICENSE` file for DataWave | MIT License text for DataWave's own source code | Section A |
| 2 | Add `THIRD_PARTY_NOTICES.md` or `NOTICE` file | List PySide6/Qt (LGPL), polars (MIT), narwhals (MIT), rpds-py (MIT), shiboken6 (LGPL) with their full license texts and copyright notices | Sections B, D |
| 3 | Document PySide6/LGPL usage in README | Prominent notice that DataWave uses PySide6 under LGPL-3.0, with a copy of the license and instructions for obtaining Qt source/object code | Section D |
| 4 | Document icon.png license or replace icon | The icon at `resources/icon.png` has unknown provenance. Either obtain its license and attribute it, or replace it with a self-created or openly licensed icon. | Section C |
| 5 | Include LGPL-3.0 license text with any distributed bundle | If distributing as a package or frozen executable, include the full LGPL-3.0 license text | Section D |

### Recommended (best practices, not strictly mandatory)

| # | Item | Description |
|---|---|---|
| 6 | Add SPDX license identifiers to source files | Optional; add `# SPDX-License-Identifier: MIT` to each Python file header |
| 7 | Add `pyproject.toml` or `setup.cfg` | Formalize packaging metadata including license field and dependency declarations |
| 8 | Pin dependency versions in `requirements.txt` | Consider `PySide6==6.12.1` and `polars==2.2.0` for reproducible builds |
| 9 | Document dynamic linking | Note in documentation that PySide6 is dynamically linked (satisfies LGPL relinking requirement) |

## F. Final Recommendation

**DataWave can reasonably be distributed under the MIT License, subject to the conditions listed above.**

### Basis for this conclusion

1. **DataWave's own source code** is entirely original, contains no third-party code, no copyright headers, and no conflicting license notices. It is suitable for MIT licensing.

2. **Polars and its transitive dependencies** (polars-runtime-32, narwhals, rpds-py) are all MIT-licensed, which is fully compatible with MIT. Their obligation (include copyright + license text) is straightforward to satisfy.

3. **PySide6 and its sub-packages** are LGPL-3.0-or-GPL-licensed. LGPL is a permissive copyleft license that is compatible with MIT for the application's own code, but imposes obligations on the distribution of the Qt libraries themselves. These obligations are manageable:
   - DataWave uses dynamic linking (standard Python imports), which satisfies the LGPL's preference.
   - End users can replace or relink the Qt libraries.
   - The required notices and license texts can be included in a `NOTICE` or `THIRD_PARTY_NOTICES.md` file.

### Items that must be resolved before MIT distribution

1. **Create a LICENSE file** with the MIT License text for DataWave's own code.
2. **Create a THIRD_PARTY_NOTICES.md** (or equivalent) documenting PySide6/Qt LGPL usage and including all required license texts.
3. **Resolve the icon.png license** — either document its license with proper attribution, or replace it with an icon of known/owned origin.
4. **Update readme.md** to mention PySide6/LGPL usage and where to find license notices.

### Items that remain unverified

- **icon.png origin and license** — file was user-provided; no provenance information available in the repository.
- **narwhals and rpds-py as transitive dependencies** — present in the environment but not explicitly declared in the reviewed polars 2.2.0 METADATA; may be part of the broader Python installation rather than DataWave dependencies. Listed out of caution; both are MIT-licensed and compatible regardless.
- **Future frozen/standalone distribution** — no bundler is currently configured; if one is introduced, static linking implications for LGPL must be re-evaluated.

---

## Sources

| Dependency | Source URL | Information verified |
|---|---|---|
| PySide6 | https://pypi.org/pypi/PySide6/json | License-Expression: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; Requires-Dist for sub-packages |
| PySide6-Essentials | https://pypi.org/pypi/PySide6-Essentials/json | Same license expression; installed LICENSE file |
| PySide6-Addons | https://pypi.org/pypi/PySide6-Addons/json | Same license expression; installed LICENSE file |
| shiboken6 | https://pypi.org/pypi/shiboken6/json | license_expression: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| Polars | https://pypi.org/pypi/polars/json | Classifier: License :: OSI Approved :: MIT License; LICENSE file (MIT) |
| polars-runtime-32 | Installed METADATA | Classifier: License :: OSI Approved :: MIT License |
| narwhals | https://pypi.org/pypi/narwhals/json | License-Expression: MIT; LICENSE.md (MIT) |
| rpds-py | Installed LICENSE file | MIT License text |
| Qt Licensing | https://www.qt.io/licensing/ | Dual LGPL/commercial licensing model |
| Qt for Python | https://doc.qt.io/qtforpython/ | Official PySide6 documentation |

---

**Audit scope note:** This audit covers the repository at commit `e67c06c97314f7f09295b55067bcd2fa6450bf11` (branch `main`). No application code, dependencies, or licensing files were modified during this audit. The report documents findings only.
