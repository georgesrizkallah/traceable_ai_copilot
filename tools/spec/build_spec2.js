// Sections 4–7: deterministic engines; retrieval/grounding; explainer; ML suite
const { doc, h1, h2, h3, p, r, bullet, tbl, code, pageBreak, componentSpec } = require("./build_spec.js");

// ============================ 4. DETERMINISTIC ENGINES ============================
doc.push(
  h1("4. Deterministic Check Engines"),
  p("The engines are ordinary code implementing code mechanics whose factors were verified by hand derivation before shipping — the project's standing rule that no check exists unless its mechanics can be reproduced on paper. They are specified here briefly because their design is conventional; what is architectural about them is the contract they satisfy: pure functions of the design model, stable rule identifiers, structured computed quantities, fail-closed behaviour on missing inputs, and exclusive clause references."),
  tbl(["Engine area", "Checks (verified mechanics)", "Fail-closed behaviour"], [
    ["Egress & architecture", "Egress widths, counts, travel distance and dead-ends over a room-connectivity graph; room dimensions; occupancy loads from profile tables; setbacks; fire provision; accessibility; services thresholds", "Unlabelled or disconnected rooms emit warnings; graph disconnection is itself a finding"],
    ["Concrete (EN 1992)", "Flexure, shear with links, compression, structural punching, reinforcement ratio limits, crack-control maximum spacing, anchorage and laps where scheduled", "Missing concrete grade or actions → missing-information finding"],
    ["Steel (EN 1993)", "Cross-section classification; plastic bending and shear (class 1/2); minor-axis flexural buckling; lateral-torsional buckling (6.3.2.2 general method: Mcr with geometric torsion properties — Iw within ~1% of published tables, thin-walled It 20–30% under, hence conservative — and C1 = 1.0 uniform-moment lower bound; hand-verified IPE300 S355 @ 6 m: Mb,Rd = 71.3 kNm vs Mpl,Rd = 223.1 kNm); conservative N+M interaction; bolt-group shear; fillet-weld resistance", "A beam with neither a restraint statement nor an unbraced length cannot have Mcr computed and is reported not-verified at High severity, never passed"],
    ["Geotechnics (EN 1997 + basis screening)", "Bearing capacity, sliding, settlement for shallow pads (hand-verified factors), plus completeness screening: report/borehole/groundwater availability, parameter and recommendation completeness, ten-category hazard register, retaining/excavation/pile basis, structural and durability interface gaps — relevance-gated, adequacy judgments deferred", "Missing phi/gamma → bearing not verifiable (High); missing report with foundations proceeding → Critical; absence of a hazard statement is a gap, never absence of the hazard; screening computes nothing"],
    ["Transportation & site access (screening)", "Site access definition by type; driveway/junction and sight-distance declarations; internal circulation completeness; parking/loading/drop-off basis; pedestrian-vehicle conflict via 2-D segment intersection where polylines exist; fire/emergency access basis; TIS requirement screening; construction logistics", "No traffic engineering — trip generation, capacity and simulation are out of scope; absent profile thresholds yield requires-review, never compliance; no transport context → not screened"],
    ["Coordination & layout", "Door/egress coordination, duct/fire-damper, equipment loads on structure, sprinkler/water supply, layout coherence", "Extraction warnings surface as reviewable items"],
    ["Structural analysis (schedule + global screening)", "Global system screening (STR-GLOBAL-*): system declaration, gravity-path continuity to foundations, lateral concept in both principal directions, diaphragm statement, transfer risk, action/combination completeness, stability assumptions, torsion and soft-storey proxies, robustness basis; plus per-member action coherence and slenderness flags", "Screening emits only info/warning with mandatory human review — it can never fail or pass a building; numerical global analysis remains a declared gap, flagged rather than simulated"],
  ], [1800, 4800, 2760]),
  p([r("Determinism is asserted, not assumed: a dedicated test executes the full panel twice over the same input and requires bit-for-bit identical output, and the engines contain no clock, randomness, or network dependence. This is the property the phrase ", {}), r("traceable", { italics: true }), r(" in the project title cashes out to: any finding can be replayed from its recorded inputs by a third party.")]),
  pageBreak(),
);

// ============================ 5. RETRIEVAL & GROUNDING ============================
doc.push(
  h1("5. Retrieval and Grounding Subsystem"),
  p("This is the first of four AI components specified under the fixed twelve-field template."),
  ...componentSpec({
    "Purpose": "Attach the governing clause text and thresholds to each finding, and police all explanatory language through a numeric-aware grounding gate, so that no released text contains a quantity or citation that cannot be located in the finding it accompanies.",
    "Inputs": "Findings from L3 (each already carrying its authoritative clause_reference); the three indexed clause banks (69 clauses with structured thresholds); the active jurisdiction profile.",
    "Outputs": "Evidence-annotated findings (clause identifier, normative text, structured thresholds, source-family tag, demonstration-content tag); a pass/reject decision per candidate explanation string.",
    "Internal reasoning process": "Retrieval is exact-first: the finding's own clause_reference resolves directly against the bank index — the authoritative-reference precedence rule of Section 3.2. Similarity retrieval over the banks exists only to surface related clauses, and is barred from overriding the authoritative reference. The grounding gate then tokenises candidate explanatory text, extracts its numeric quantities with units, and requires each to match either a computed quantity in the finding or a structured threshold of the attached clause within unit-aware tolerance; citations must equal the attached clause identifier.",
    "Data structures": "Clause records as in Section 3.3; an inverted index over clause identifiers and terms; a quantity table (value, unit, provenance) per finding built once and reused by both the gate and the faithfulness evaluator.",
    "Interfaces": "Consumed by the explainer (L5) as a hard gate; consumed by the panel (L6) read-only for the code-reference field of the shared report; exposed to the audit trail with the clause bank's content hash.",
    "Verification mechanisms": "Tests assert (i) exact resolution of every clause_reference emitted by every engine — no dangling references; (ii) gate rejection of explanations containing foreign quantities, including the regression case in which incidental numbers inside newly added clause prose weakened the gate; (iii) the bolt-shear regression: a finding whose similarity neighbourhood contains a look-alike clause must still cite its own.",
    "Confidence estimation": "Retrieval is exact and therefore reports no similarity confidence for the authoritative path; where similarity results are surfaced as related material they carry their score and are labelled non-authoritative.",
    "Failure modes": "A clause bank edit that changes a threshold silently would desynchronise engine constants and bank content — mitigated by tests that read thresholds from the bank rather than duplicating them, and by the bank content hash in the audit trail. A malformed clause record fails loading, not review.",
    "Limitations": "Demonstration clause corpus (69 clauses), not licensed adopted editions; single-language; no clause-graph reasoning across cross-references (roadmap in the knowledge-graph module).",
    "Scalability": "The bank index is in-memory and O(1) per authoritative lookup; corpus growth to licensed scale (thousands of clauses) changes index construction cost only, and the jurisdiction profile mechanism already partitions applicability.",
    "Extensibility": "New code families enter as data (bank records plus profile rows). The register rule applies: thresholds must be structured, prose tagged, and a resolution test added.",
  }),
  pageBreak(),
);

// ============================ 6. EXPLANATION SUBSYSTEM ============================
doc.push(
  h1("6. Explanation Subsystem: Generator plus Faithfulness Verifier"),
  ...componentSpec({
    "Purpose": "Produce human-readable engineering rationales and remediation suggestions for each finding — the copilot's communicative surface — under the constraint that an explanation is released only if it is faithful to the finding it explains.",
    "Inputs": "One evidence-annotated finding at a time (computed quantities, status, clause text and thresholds); a deterministic template library; optionally a language model for fluency, with a template-only fallback path.",
    "Outputs": "An explanation string and a remediation string per finding, each carrying a verifier verdict; the corpus-level faithfulness score published in the evaluation artifacts (currently 0.9775 over 621 explanations).",
    "Internal reasoning process": "Generation is finding-local: the generator sees one finding and its clause, never the whole design, which structurally prevents cross-finding confabulation. The verifier then re-derives the explanation's quantity table and citation and checks them against the finding via the Section 5 gate; explanations also pass an explainability linter enforcing the schema's calculation field — introduced after an audit found new engine explanations writing to an ad-hoc details field invisible to the verifier, a defect class (verifier blind spots) the linter now closes.",
    "Data structures": "Explanation records {finding_id, text, quantities[], citation, verdict}; the shared quantity table of Section 5; the faithfulness report JSON with per-explanation grounding outcomes.",
    "Interfaces": "Reads from L4 only; writes to the report bundle and the faithfulness evaluator; the panel embeds released explanations verbatim inside owned findings (specialists never rewrite them).",
    "Verification mechanisms": "Per-explanation: gate plus linter. Corpus-level: the faithfulness evaluator recomputes grounding over all explanations on every evaluation run; the published score moved 0.956 → 0.949 → 0.964 → 0.9775 across the audit passes precisely because it is recomputed, not quoted — the dip exposed the two defects described above.",
    "Confidence estimation": "Binary per explanation (grounded / not released), which is deliberate: a graded confidence on explanatory prose would invite releasing partially grounded text. Uncertainty belongs upstream, in the finding's own status and the specialist's confidence grade.",
    "Failure modes": "Verifier blind spots (new fields the gate does not read) — mitigated by the schema linter; template staleness after clause edits — caught by recomputing faithfulness; over-terse fallback text when the fluency path is unavailable — accepted, since fidelity outranks fluency.",
    "Limitations": "Explanations justify checks that ran; they cannot compensate for checks that do not exist (Section 13). No multilingual output. Remediation suggestions are advisory and conservative.",
    "Scalability": "Linear in findings; explanations are cacheable by (finding hash, clause hash).",
    "Extensibility": "A new engine's explanations join the corpus automatically and are subject to the same gate; the linter makes schema conformance a shipping requirement.",
  }),
  pageBreak(),
);

// ============================ 7. ML SUITE ============================
doc.push(
  h1("7. Machine-Learning Suite (Advisory Overlay)"),
  ...componentSpec({
    "Purpose": "Provide advisory signal — finding prioritisation, case similarity, anomaly and risk indications, and a research-grade demonstration of learning methods on the platform's own structures — without authority over findings.",
    "Inputs": "The design model graph (rooms/doors connectivity), finding sets, benchmark case corpus, and engineered features derived from both.",
    "Outputs": "Rankings, similarity scores, anomaly flags and demonstration metrics, published in the scorecard and model card; never a finding.",
    "Internal reasoning process": "Eleven methods are implemented, including a from-scratch graph convolutional network over the room-connectivity graph and an advantage actor-critic used for review-ordering policy demonstration, alongside classical baselines. Each method's role is bounded to ordering or flagging; the deterministic engines remain the sole source of pass/fail.",
    "Data structures": "Feature matrices and adjacency structures derived from the design model; serialized artifacts under ml_artifacts/ with a model card documenting data provenance and intended use.",
    "Interfaces": "Read-only over findings and the design model; outputs surface in dashboards and ordering, marked advisory.",
    "Verification mechanisms": "Unit tests over each method's mechanics; the scorecard records metrics per method; the ML-circularity threat (models trained on cases the rule engines label, then evaluated against those same engines) is analysed and published rather than hidden — the honest resolution is that ML metrics here demonstrate method correctness, not independent compliance skill.",
    "Confidence estimation": "Per-method native scores (probabilities, distances) reported as-is with the advisory label; no calibration claim is made beyond what the model card states.",
    "Failure modes": "Silent authority creep — an ML signal being treated as a verdict — is the governing risk; it is blocked structurally (no write path to findings) and by test (panel ownership covers only rule-engine identifiers).",
    "Limitations": "Trained on synthetic and benchmark cases (n=25 benchmark; no licensed real-project corpus); the circularity analysis above bounds what the metrics can claim.",
    "Scalability": "All methods run on commodity hardware at prototype scale; nothing in the review path depends on them, so ML scaling is decoupled from review latency.",
    "Extensibility": "New methods join behind the same read-only interface; the model card and scorecard entries are shipping requirements.",
  }),
  pageBreak(),
);

module.exports = {};
