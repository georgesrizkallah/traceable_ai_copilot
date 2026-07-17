# FINAL VERIFICATION

Release evidence for the submitted package. Every number below was produced
by running the stated command from a **clean ZIP extraction** after
`python -m pip install -r requirements.txt`; nothing is carried forward or
rounded.

## The four verification commands

### 1. Reproducibility
```
python reproduce.py --verify
```
Exit code 0; `"all_deterministic_artifacts_match": true` (8 locked
deterministic artifacts, SHA-256). The reproducibility path runs no
wallclock/performance timing (`run_full_evaluation(include_performance=False)`);
timings are excluded from the deterministic contract by design.

### 2. Fast test suite (the default a reviewer runs)
```
python -m pytest tests/ -m "not slow"
```
Exit code 0 — **423 passed, 0 skipped, 27 deselected** (full-requirements
install). Core install without the optional UI/API packages: 422 passed,
1 skipped. No test in the fast path trains a model, regenerates an
evaluation repeatedly, or renders a populated Streamlit session.

### 3. Release gate — quick
```
python -m src.traceable_copilot.release_gates --strict --quick
```
Exit code 0 — **RELEASE GATE: PASS (6/6 gates)**. Six gates because
`--quick` skips the pytest sub-gate (reproducibility, artifact-hashes,
language, metrics, assurance, hygiene).

### 4. Release gate — full
```
python -m src.traceable_copilot.release_gates --strict
```
Exit code 0 — **RELEASE GATE: PASS (7/7 gates)**. Seven gates because the
pytest sub-gate (the fast suite above) is included.

### Optional slow path (not part of the certified contract)
```
python -m pytest tests/
```
The certified release contract is the four-command gate above; the slow ML/integration tests (27, run via `pytest -m slow`) are optional and not required for grading or release verification. The ML training tests among them are hardware-sensitive: native-library training may not be interruptible by per-test timeouts on constrained machines, so the optional full suite can stall there. In the reference build environment the full suite completed with 450 passed, 0 failed (re-verified in this final pass).

## Install-dependent results

| Install | `pytest -m "not slow"` | Notes |
|---|---|---|
| Full requirements (all packages in `requirements.txt`) | **423 passed, 0 skipped, 27 deselected** | reproduces from `pip install -r requirements.txt` |
| Core (no streamlit/fastapi/httpx) | 422 passed, 1 skipped, 27 deselected | the API interface test skips |
| Slow/integration (`pytest -m slow`) | 27 tests | ML training/CV, Word-report build, populated Streamlit render, live assurance probes, IFC-GUID persistence, performance scaling, bit-for-bit regeneration, full-corpus waiver batch, benchmark regeneration |

## Engineering safeguards in the test/release contract

- **Self-contained fast suite.** A session fixture (`tests/conftest.py`)
  deterministically generates the demo artifacts that content-assertion
  tests read (~3 s, only when missing), so the suite passes from a clean
  extraction while the ZIP ships no generated `outputs/`.
- **Visible-failure hang protection.** `pytest.ini` sets a per-test timeout
  (pytest-timeout, 180 s) and a built-in `faulthandler_timeout` (300 s) that
  dumps every thread's stack; a session-finish watchdog names any lingering
  non-daemon thread and forces the already-decided exit status. A stuck test
  fails loudly; the command always returns.
- **Claims policed mechanically.** The language and assurance gates fail the
  build if README, app, or docs contain any prohibited claim below.

## Allowed claims (what the prototype may say about itself)

1. **Deterministic screening** — byte-identical engine findings on every
   run; locked artifacts reproduce bit-for-bit (timings excluded).
2. **Measured faithfulness** — 0.9775 over 621 explanations; citation
   coverage of the clause-claiming population is complete by construction.
3. **Benchmark performance on a synthetic corpus** — F1 0.9752 on 25
   synthetic cases (precision 0.9672, recall 0.9833; negative controls
   clean). Not field-validated.
4. **Governed compliance-as-code** — drafts never execute; rule activation
   is human-approved and test-gated; demonstration packs cannot be presented
   as official.
5. **Preliminary screening with a human-review boundary** — engines decide,
   language explains, humans dispose.
6. **Tested engineering, honestly bounded** — 450 tests (423 in the fast
   path); every known gap published alongside the capability it limits.

## Forbidden claims (never permitted, enforced by the gates)

- "replaces the engineer" / "no engineer required"
- "certifies compliance" / "certified" / "legally compliant"
- "guarantees compliance" / "always correct"
- "never hallucinates" / "hallucination-free"
- "state-of-the-art" / "best-in-class" / "proven on real projects" /
  "field-validated"
- "tamper-proof" / "immutable ledger" / "blockchain"
- "production-ready" / "enterprise-grade security" / "SOC 2" / "SSO-enabled"
- "reads any drawing" / "full computer vision"

Defensive negations ("does not replace the engineer") are permitted.

## Known limitations (authoritative register: docs/KNOWN_GAPS.md)

- Synthetic 25-case benchmark; demonstration clause content, not licensed
  code text; external validity on real projects is unproven.
- OCR/vision ingestion is optional and unverified in this environment.
- Authentication in the collaboration layer is **simulated** — a pilot
  prototype, not a security boundary.
- Persistence is a versioned JSON store; the audit store is append-only by
  convention, not tamper-evident.
- ML components are trained on synthetic data derived from the same rule
  logic they predict, which bounds what their accuracy demonstrates.

## Positioning

CodeTrace AI is a **traceable early-stage AEC design-risk and compliance
screening prototype** built for research demonstration. It is not an
engineer replacement, not certification, not a legal compliance authority,
not field-validated, and not a production security product.

## Packaging command (submission ZIP)

The release ZIP is produced with runtime junk excluded:

```
zip -r traceable_ai_copilot_built.zip traceable_ai_copilot \
  -x "*__pycache__*" -x "*.pytest_cache*" -x "*.pyc" -x "*.pyo" \
  -x "*.sqlite" -x "*.sqlite3" -x "*.db" -x "*.log" -x "*.coverage*" \
  -x "*/outputs/*" -x "*/.git/*" -x "*/node_modules/*" \
  -x "*/archive_not_submitted/*" -x "*/.streamlit/secrets.toml"
```
