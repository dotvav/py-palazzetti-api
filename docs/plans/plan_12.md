# Implementation Plan: Issue #12 — Add PEP 561 Strict Typing Support (`py.typed`)

- **Issue**: [#12 — Add PEP 561 strict typing support (`py.typed`)](https://github.com/dotvav/py-palazzetti-api/issues/12)
- **Target Repo**: `py-palazzetti-api` (`main`, currently tagged `v0.2.0`)
- **Python Support**: `>=3.10` (`3.10`, `3.11`, `3.12`, `3.13` in CI)

---

## 1. Current Baseline & Diagnostic Findings

| Check | Current Result | Notes |
| --- | --- | --- |
| `uv run mypy --strict pypalazzetti` | **FAIL (10 errors in 1 file)** | All 10 errors are in `pypalazzetti/state.py` (`_compare_versions` missing return type + 9 `no-any-return` errors); identical across `--python-version` `3.10`–`3.13`. |
| `uv run mypy .` | PASS (non-strict) | `pyproject.toml` only sets `ignore_missing_imports = true`. |
| `uv run mypy --strict .` | **FAIL (62 errors in 3 files)** | 10 in `pypalazzetti/state.py`, 2 in `example.py`, 50 in `tests/test_client.py` (untyped test functions + 4 `unused-ignore` comments at lines 566, 568, 570, 572). |
| `uv run ruff check .` / `ruff format --check .` | PASS | 16 files formatted cleanly. |
| `uv run pytest ./tests/` | PASS | 25 tests, 12 snapshots passing. |
| `uv build` inspection | **Missing `py.typed`** | `pypalazzetti/py.typed` does not exist; `setup.py` sets `include_package_data=True` with no `MANIFEST.in` and no `package_data`. |

### Exact `mypy --strict pypalazzetti` Errors (`pypalazzetti/state.py`)
1. `state.py:91` (`[no-untyped-def]`): `def _compare_versions(self, v1: str, v2: str):` is missing `-> int`.
2. `state.py:105`, `109` (`[no-any-return]`): `self._compare_versions(...) > 0` evaluates as `Any` because `_compare_versions` lacked `-> int`. Fixed automatically by (1).
3. `state.py:101`, `156`, `160`, `176`, `180`, `211`, `215` (`[no-any-return]`): `==` / `!=` on `Any` values from `_device_info` (`dict[str, Any]`) returns `Any` in mypy strict mode (`has_power_regulation`, `has_fan_mode_high`, `has_fan_mode_prop`, `has_leveltronic_pellet_sensor`, `has_capacitive_pellet_sensor`, `has_door_control`, `has_light_control`).

---

## 2. Trade-Off Decisions (YAGNI / Minimal)

### A. Packaging Strategy (`py.typed` in both `.whl` and `.tar.gz`)
- **Selected — Option 1: `package_data={"pypalazzetti": ["py.typed"]}` and remove `include_package_data=True` in `setup.py` (no `MANIFEST.in`)**:
  - `setup.py` currently sets `include_package_data=True` with **no `MANIFEST.in`** and **no VCS plugin** (`setuptools-scm`). Historically in `setuptools`, `include_package_data=True` causes `build_py` to read `egg_info/SOURCES.txt` instead of `package_data`, which can exclude `package_data` files in wheels or behave inconsistently across `setuptools` versions and `sdist` vs direct `bdist_wheel` builds.
  - Removing `include_package_data=True` (default `False`) and setting `package_data={"pypalazzetti": ["py.typed"]}` makes both `sdist` (`_add_defaults_data_files`) and `bdist_wheel` (`build_py.find_data_files`) include `pypalazzetti/py.typed` deterministically with zero extra config files (no other non-`.py` runtime assets exist in `pypalazzetti/`).
- **Rejected — Option 2: Keep `include_package_data=True` + create `MANIFEST.in`**:
  - Adds a new root file (`include pypalazzetti/py.typed`) solely for one marker file.
- **Rejected — Option 3: Migrate `setup.py` / `setup.cfg` to PEP 621 `pyproject.toml` `[project]`**:
  - Would clean up `setup.cfg`'s `description-file` deprecation warning, but is out of scope for Issue #12.

### B. `pyproject.toml` Mypy Strict Scoping
Verified against `mypy 2.4.1`:
- Putting `strict = true` inside `[[tool.mypy.overrides]]` **leaks globally** to `tests/` and `example.py` (62 errors).
- Putting individual strict flags inside `[[tool.mypy.overrides]]` triggers warnings because `warn_redundant_casts` and `warn_unused_configs` are global-only options.
- **Selected**: Enable `strict = true` and `python_version = "3.10"` globally under `[tool.mypy]`, and relax only the untyped-test/example rules in `[[tool.mypy.overrides]]` for `["tests.*", "example"]`:
  ```toml
  [tool.mypy]
  python_version = "3.10"
  ignore_missing_imports = true
  strict = true

  [[tool.mypy.overrides]]
  module = ["tests.*", "example"]
  disallow_untyped_defs = false
  disallow_incomplete_defs = false
  disallow_untyped_calls = false
  warn_unused_ignores = false
  ```
  *(Note: `warn_unused_ignores = false` is required for `tests.*` because `mock_ready_client()` lacks a return annotation and returns `Any`, making the `# type: ignore[call-arg]` comments at `tests/test_client.py:566-572` appear unused when `disallow_untyped_defs = false`.)*

### C. CI Workflow Scope
- Keep `.github/workflows/publish.yml` triggered on `release: types: [created]` (do **not** add `push`/`pull_request` triggers to `publish.yml`, as `deploy` publishes to PyPI).
- Add `mypy` to `requirements-test.txt` and add a strict mypy step to `publish.yml`'s `test` job (which already installs `requirements.txt` containing `aiohttp`, ensuring full dependency type checking across Python `3.10`–`3.13`), plus a wheel/sdist `py.typed` presence check in `deploy` after `python -m build`.

---

## 3. Atomic Implementation Phases

### Phase 1 — PEP 561 Marker, Packaging, Strict Typing & CI (Parallelizable)
Tasks **1A**, **1B**, **1C**, and **1D** touch disjoint files and can execute **in parallel**.

#### Task 1A — Add `py.typed` Marker & Update `setup.py`
- **Model**: `flash_lite`
- **Parallelizable with**: Tasks 1B, 1C, 1D
- **Files**:
  - `pypalazzetti/py.typed` (new, empty 0-byte file)
  - `setup.py`
- **Changes**:
  1. Create empty 0-byte `pypalazzetti/py.typed`.
  2. In `setup.py`, replace `include_package_data=True,` with:
     ```diff
     -    include_package_data=True,
     +    package_data={"pypalazzetti": ["py.typed"]},
     ```

#### Task 1B — Fix All 10 `mypy --strict` Errors in `pypalazzetti/state.py`
- **Model**: `flash`
- **Parallelizable with**: Tasks 1A, 1C, 1D
- **Files**: `pypalazzetti/state.py`
- **Changes** (preserving 100% identical runtime behavior):
  1. Line 91: Annotate `_compare_versions` return type:
     ```python
     def _compare_versions(self, v1: str, v2: str) -> int:
     ```
     *(Resolves line 91 `no-untyped-def` and lines 105, 109 `no-any-return`.)*
  2. Wrap the 7 `Any` equality/inequality returns in `bool(...)` (consistent with existing `bool(...)` usage at lines 20, 144, 365):
     - Line 101 (`has_power_regulation`): `return bool(self._device_info["STOVETYPE"] != 8)`
     - Line 156 (`has_fan_mode_high`): `return bool(self._device_info.get("FAN2MODE", 0) == 3)`
     - Line 160 (`has_fan_mode_prop`): `return bool(self._device_info.get("FAN2MODE", 0) == 4)`
     - Line 176 (`has_leveltronic_pellet_sensor`): `return bool(self._device_info.get("PSENSTYPE", 0) == 1)`
     - Line 180 (`has_capacitive_pellet_sensor`): `return bool(self._device_info.get("PSENSTYPE", 0) == 2)`
     - Line 211 (`has_door_control`): `return bool(self._device_info.get("DOORMOTOR", 0) == 1)`
     - Line 215 (`has_light_control`): `return bool(self._device_info.get("LIGHTCONT", 0) == 1)`

#### Task 1C — Configure Strict Mypy in `pyproject.toml`
- **Model**: `flash`
- **Parallelizable with**: Tasks 1A, 1B, 1D
- **Files**: `pyproject.toml`
- **Changes**:
  Replace `[tool.mypy]` section with:
  ```toml
  [tool.mypy]
  python_version = "3.10"
  ignore_missing_imports = true
  strict = true

  [[tool.mypy.overrides]]
  module = ["tests.*", "example"]
  disallow_untyped_defs = false
  disallow_incomplete_defs = false
  disallow_untyped_calls = false
  warn_unused_ignores = false
  ```

#### Task 1D — Add Strict Mypy & Artifact Verification to CI
- **Model**: `flash_lite`
- **Parallelizable with**: Tasks 1A, 1B, 1C
- **Files**:
  - `requirements-test.txt`
  - `.github/workflows/publish.yml`
- **Changes**:
  1. Append `mypy` to `requirements-test.txt`.
  2. In `.github/workflows/publish.yml` `test` job (after `Install dependencies`, before `Run tests`), add:
     ```yaml
     - name: Type check with mypy
       run: |
         mypy --strict pypalazzetti
         mypy .
     ```
  3. In `.github/workflows/publish.yml` `deploy` job (after `Build`, before `Publish`), add:
     ```yaml
     - name: Verify py.typed in built artifacts
       run: |
         tar -tzf dist/*.tar.gz | grep -F 'pypalazzetti/py.typed'
         python -m zipfile -l dist/*.whl | grep -F 'pypalazzetti/py.typed'
     ```

---

### Phase 2 — Full Verification & Artifact Packaging Audit (Sequential after Phase 1)

#### Task 2A — Run Static Analysis, Cross-Version Mypy & Unit Tests
- **Model**: `flash`
- **Depends on**: Phase 1 (1A–1D)
- **Verification Commands**:
  ```bash
  uv run ruff check .
  uv run ruff format --check .
  uv run mypy --strict pypalazzetti
  uv run mypy .
  for pyv in 3.10 3.11 3.12 3.13; do
    uv run mypy --strict --python-version "$pyv" pypalazzetti
  done
  uv run pytest ./tests/
  ```
- **Acceptance Criteria**:
  - `ruff check .` and `ruff format --check .` pass with 0 issues.
  - `mypy --strict pypalazzetti` and `mypy .` report `Success: no issues found in ...` with 0 errors across Python `3.10`–`3.13`.
  - All 25 pytest tests and 12 syrupy snapshots pass without modification.

#### Task 2B — Build Wheel + Sdist & Verify PEP 561 Downstream Discovery
- **Model**: `flash`
- **Depends on**: Task 2A
- **Verification Commands** (builds to `/tmp` so working tree stays clean):
  ```bash
  rm -rf /tmp/pypalazzetti-dist && uv build --out-dir /tmp/pypalazzetti-dist
  tar -tzf /tmp/pypalazzetti-dist/*.tar.gz
  tar -tzf /tmp/pypalazzetti-dist/*.tar.gz | grep -F 'pypalazzetti/py.typed'
  python3 -m zipfile -l /tmp/pypalazzetti-dist/*.whl
  python3 -m zipfile -l /tmp/pypalazzetti-dist/*.whl | grep -F 'pypalazzetti/py.typed'
  ```
- **Downstream PEP 561 Consumer Verification** (run from `/tmp` so mypy inspects `site-packages`, not local `./pypalazzetti/`):
  ```bash
  (cd /tmp && uv run --isolated --no-project --with /tmp/pypalazzetti-dist/*.whl --with mypy \
    mypy --strict -c 'from pypalazzetti.client import PalazzettiClient; c = PalazzettiClient("127.0.0.1"); x: bool = c.is_on')
  ```
- **Cleanup**:
  ```bash
  rm -rf /tmp/pypalazzetti-dist pypalazzetti.egg-info
  git status
  ```
- **Acceptance Criteria**:
  - `pypalazzetti/py.typed` appears in **both** `pypalazzetti-*.tar.gz` and `pypalazzetti-*-py3-none-any.whl`.
  - Isolated consumer `mypy --strict` check passes with exit code `0` and **no** `import-untyped` error.
  - No leftover `dist/`, `build/`, or `*.egg-info/` untracked files in git working tree.

---

### Phase 3 — Release Prep & Human Approval Gate (Sequential after Phase 2)

#### Task 3A — PR Presentation & `0.2.1` Release Checklist (Requires Human Confirmation)
- **Model**: `flash_lite` (handoff / human gate)
- **Depends on**: Phase 2 (2A–2B)
- **Rules**:
  - **Do NOT** commit, push, tag, create a GitHub Release, or publish to PyPI without explicit user approval.
  - Keep Issue #12 changes clean for PR review. Once approved for cutting release `0.2.1`:
    1. Update version `"0.2.0"` → `"0.2.1"` in `setup.py` (`version="0.2.1"`) and `pypalazzetti/__init__.py` (`__version__ = "0.2.1"`).
    2. Add `## 0.2.1` entry to `CHANGELOG.md` (PEP 561 `py.typed` marker + strict mypy compliance).
    3. Merge to `main`, create annotated tag `v0.2.1`, and create GitHub Release `v0.2.1` (which triggers `.github/workflows/publish.yml` to build and publish to PyPI).
