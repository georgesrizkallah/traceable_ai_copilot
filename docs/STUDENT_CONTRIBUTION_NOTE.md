# Student Contribution Note

*Georges B. Rizkallah — MEng Electrical and Computer Engineering (AI/ML),
American University of Beirut.*

**Why I built this.** In my work as a structural and BIM engineer on
infrastructure projects, a large share of early-stage design review is
repetitive: checking room areas, egress paths, door widths, and setbacks
against code requirements that rarely change between projects. Generic AI
chatbots are unusable for this because their answers cannot be verified
against the code text. I wanted to test a specific hypothesis: that an AI
review assistant becomes useful in engineering practice only when every
claim it makes is *traceable* — cited, evidenced, and auditable — and when
pass/fail authority stays with deterministic logic rather than a language
model.

**What the contribution is.** The prototype's central design decision is the
separation of authority: deterministic rule engines are the sole pass/fail
arbiters; retrieval grounds every explanation in a specific clause; the
optional LLM layer is advisory only and its output passes the same grounding
linter as the deterministic explainer. Faithfulness is measured (0.9775
over 621 explanations) rather than assumed, and the benchmark (25 synthetic
cases, F1 0.9752, clean negative controls) is published with its limits
stated: it is synthetic, and external validity on real project data is
unproven.

**What I implemented and evaluated.** The compliance knowledge base
(69 demonstration clauses, 19 rule types), structured extraction from
DXF/IFC/JSON, the hybrid retrieval-plus-rules pipeline, the multi-specialist
review panel, the evaluation harness, the reproducibility lock, and the
release gates that mechanically enforce the project's own claims (including
a language gate that fails the build if the documentation overclaims).

**Tools used.** Python 3.12, Streamlit, FastAPI, scikit-learn, ezdxf,
ifcopenshell, and pytest. In line with university policy on the disclosure
of AI assistance: AI coding assistants (Anthropic's Claude) served as a
primary implementation tool throughout this project — for code generation,
documentation drafting, test scaffolding, and debugging — working under my
direction. The architecture and its governing constraints (deterministic
pass/fail authority, fail-closed behavior, measured rather than assumed
faithfulness), the verification protocol, and the review of all generated
material are my own work, and I take responsibility for the full content of
this submission.

**Limitations.** The clause corpus is demonstration content, not licensed
code editions; the benchmark is synthetic; OCR/vision ingestion is optional
and unverified; authentication in the collaboration layer is simulated; and
the ML components are trained on synthetic data derived from the same rule
logic they predict, which limits what their accuracy demonstrates. The full
register is in `docs/KNOWN_GAPS.md`.

**How the package was verified.** From a clean ZIP extraction after
`pip install -r requirements.txt`: `python reproduce.py --verify` confirms
all locked artifacts regenerate bit-for-bit; the fast test suite passes
423/423 (27 slow tests deselected; the optional slow path is hardware-
sensitive and not part of the certified contract); and the
strict release gate passes 7/7 (6/6 in the quick variant, which skips the
pytest sub-gate).
