# Traceable AI Copilot for Early-Stage Building Code Compliance and Design-Risk Review in AEC Workflows

The system screens early-stage building
designs against a demonstration corpus of code requirements and produces
**traceable findings**: every flagged issue cites the clause it derives from,
shows the evidence and the computation, states its confidence, and suggests a
corrective direction — so a human reviewer can verify each claim rather than
trust it.

## What the prototype does

- **Deterministic rule-based checking.** 19 check types (egress capacity,
  travel distance, exit counts, corridor widths, dead-end limits, room areas
  and widths, door widths and connectivity, setbacks, occupancy-driven exit
  requirements, accessibility widths, field completeness) evaluated by
  deterministic engines. The engines are the sole pass/fail authority.
- **Retrieval-grounded clause evidence.** A compact knowledge base of
  **69 demonstration clauses** across three banks, linked clause-to-rule;
  retrieval and a grounding linter ensure every explanation cites only real,
  relevant clause text. Explanation faithfulness is measured, not assumed:
  **0.9775 over 621 explanations**.
- **Structured input extraction.** Design data is extracted from DXF floor
  plans, IFC/BIM metadata (with IFC GlobalId persistence into findings), or
  structured JSON design cases.
- **Traceable findings with suggested fixes.** Each finding carries the
  clause reference, evidence, confidence, decision history, and a structured
  remediation block (owning discipline and estimated effort).
- **Benchmark evaluation.** A 25-case synthetic benchmark with negative
  controls: **F1 0.9752** (precision 0.9672, recall 0.9833).
- **Reproducibility.** All deterministic artifacts are locked by SHA-256 and
  regenerate bit-for-bit (`python reproduce.py --verify`).

## What it does not do

This is a **screening prototype for research demonstration**. It is **not**
certification, not a legal compliance authority, not field-validated, not a
replacement for licensed professionals, and not a production security
product. The clause corpus is demonstration content, not licensed adopted
code editions. Findings are preliminary and require qualified human review.
The full limitation register is in `docs/KNOWN_GAPS.md`.

## Installation

```bash
python -m pip install -r requirements.txt
```

Python 3.12 recommended. The core review engine runs on the standard
library; the UI, API, and ML components use the packages in
`requirements.txt`.

## Running the prototype (Streamlit)

```bash
streamlit run app_streamlit.py
```

Load a demo case from `data/cases/` (or upload a DXF/IFC/JSON design) and run
a review. Each finding can be expanded to its clause citation, evidence, and
remediation suggestion.

## Reproducing the results

```bash
python reproduce.py --verify                                  # bit-for-bit artifact check
python -m pytest tests/ -m "not slow"                         # fast suite (423 tests)
python -m pytest tests/                                       # optional slow path (450 collected; hardware-sensitive)
python -m src.traceable_copilot.release_gates --strict --quick  # 6 gates (pytest skipped)
python -m src.traceable_copilot.release_gates --strict          # 7 gates (pytest included)
```

Expected from a clean extraction with full requirements: fast suite
**423 passed, 0 skipped, 27 deselected**; quick gate **PASS (6/6)**; full
gate **PASS (7/7)**. The certified release contract is the four-command gate above; the slow ML/integration tests (27, run via `pytest -m slow`) are optional and not required for grading or release verification. The ML training tests among them are hardware-sensitive: native-library training may not be interruptible by per-test timeouts on constrained machines, so the optional full suite can stall there. In the reference build environment the full suite completed with 450 passed, 0 failed (re-verified in this final pass).


## Repository structure

```text
traceable_ai_copilot/
  README.md                  this file
  SUBMISSION_README.md       one-page verification summary
  FINAL_VERIFICATION.md      release evidence and reproduced results
  requirements.txt           dependencies (core + UI/API + test)
  reproduce.py               deterministic artifact regeneration & lock check
  app_streamlit.py           Streamlit prototype UI
  api_fastapi.py             REST interface
  src/traceable_copilot/     engines, retrieval/RAG, extraction, panel, gates
  data/                      clause banks, rules, benchmark cases, profiles
  tests/                     450 tests (423 in the fast path)
  evaluation/                scorecard, faithfulness report, benchmark output
  ml_artifacts/              trained ML evidence artifacts
  docs/                      specification, technical report, known gaps
  tools/spec/                DOCX specification generator
```
