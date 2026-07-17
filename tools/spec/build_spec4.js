// Sections 12–14 + document assembly
const { doc, h1, h2, h3, p, r, bullet, tbl, code, pageBreak,
        Document, Packer, Paragraph, TextRun, LevelFormat, AlignmentType, HeadingLevel, Footer, PageNumber } = require("./build_spec.js");
require("./build_spec2.js");
require("./build_spec3.js");
const fs = require("fs");

doc.push(
  h1("12. Verification and Evaluation Evidence"),
  h2("12.1 Test suite"),
  p("The suite comprises 450 tests. Under a full-requirements install (streamlit, fastapi, uvicorn, httpx, python-multipart, pytest-timeout, scikit-learn, matplotlib all present) the certified release contract is the four-command gate (reproducibility, the fast non-slow suite, and both strict-gate variants); the optional slow path (450 collected) completed at 450 passed, 0 failed in the reference environment but contains hardware-sensitive ML training tests and is not required for verification. The fast path `-m \"not slow\"` is 423 passed, 0 skipped, 27 deselected; the 27 deselected are the model-training, cross-validation, report-building, populated-Streamlit-render, bit-for-bit-reproducibility and full-corpus batch-review integration tests, held out of the default fast path so it completes quickly on any machine. Under a core install (standard library plus drawing/report dependencies only) the interface and training-dependent tests skip rather than run. The technical report's earlier figure of 311 predates the LTB, finding-contract, governance (design-basis, scope-matrix, assumption-register, extraction-confidence, reviewer-workflow) and screening-layer (structural, geotechnical, transportation) test suites added in this revision. The suite is layered to match the architecture: engine-mechanics tests against hand derivations; grounding-gate regression tests including the two audited gate defects; explainer schema-linter tests; panel structural tests (shared format emitted by every specialist; ownership exclusive and total; findings routed to the owning discipline; missing information first-class; Lead synthesis-only; bit-for-bit determinism of panel plus Lead; the steel LTB honesty boundary); end-to-end tests from DXF and IFC inputs to the full report bundle; and evaluation-harness tests asserting the published thresholds are met by recomputation."),
  h2("12.2 Benchmark"),
  p("The 25-case benchmark (synthetic designs with planted defects and three clean negative controls) reports precision 0.9672, recall 0.9833, F1 0.9752 — 59 true positives, 2 false positives, 1 false negative — with all three negative controls clean. The corpus deliberately includes revision pairs, data-quality gaps, and graph-topology defects (disconnected rooms, dead-ends) alongside dimensional violations. Its size and synthetic provenance are the platform's principal external-validity limitation, stated as such in Section 13 and in the register."),
  h2("12.3 Faithfulness"),
  p("Corpus faithfulness is 0.9775 over 621 explanations. The metric's trajectory across audit passes — 0.956, then 0.949 after new clauses and engines landed, then 0.964 after the authoritative-reference precedence and schema-linter fixes, and 0.9775 on the corpus grown by the governance and screening modules — is reported deliberately: a faithfulness score that never dips under change is a score that is not being recomputed."),
  h2("12.4 Determinism and audit"),
  p("Determinism is a tested property (Section 9); the audit trail's Merkle sealing and content addressing are exercised end-to-end in the suite. Together these support the specification's strongest claim: any finding in any recorded review can be independently replayed and byte-compared."),
  pageBreak(),

  h1("13. Failure Modes, Limitations, and the Known Gaps Register"),
  p("The platform's governing honesty rule: everything not in the verified capability set is assumed absent, and the register — a first-class engineering artifact shipped in the repository — names, scopes and severity-ranks each gap. The register's content at issue, condensed:"),
  tbl(["Area", "Gap (honest status)", "Phase"], [
    ["Steel", "LTB mechanics shipped this revision (6.3.2.2 general method, conservative geometric torsion properties, C1 = 1.0, hand-verified). Remaining: moment-gradient C1, the rolled-specific method of 6.3.2.3, base plates, connections beyond bolt/weld shear, AISC profiles. Beams with neither restraint nor length remain flagged (High), never passed.", "2"],
    ["Geotechnics", "Completeness and risk screening shipped (report/borehole/groundwater, parameters, recommendations, ten-category hazard register, retaining/excavation/pile basis, interface gaps — relevance-gated, adequacy deferred to professional judgment). Pile, retaining and excavation MECHANICS remain open: the screening flags missing basis, it computes nothing.", "2"],
    ["Structural analysis", "Global system screening shipped (STR-GLOBAL-*: declaration, gravity path, lateral concept, diaphragm, transfers, stability assumptions, torsion/soft-storey proxies, robustness). Numerical global analysis remains open: stiffness, combinations and second-order effects are declared or flagged, never computed.", "2"],
    ["Concrete", "Prestressing, strut-and-tie, detailed anchorage computation. Reinforced concrete only.", "2"],
    ["Revision control", "Finding-level revision delta shipped: stable rule-and-element identity, field-level change categories, and disappearance classified as resolved-by-design-change / not-verifiable-missing-current-data / not-present — absence is never read as resolution. Drawing-level geometric diff remains open.", "3"],
    ["Visual understanding", "Raster symbol recognition and OCR minimal; legacy scans out of scope.", "3"],
    ["Code content", "Demonstration clauses, not licensed adopted editions; profiles make the swap data-only.", "4"],
    ["Evaluation", "n=25 synthetic benchmark; no licensed real-project corpus. The strongest committee critique, conceded. ML circularity analysed and published.", "—"],
    ["Discipline breadth", "Eleven disciplines verified; every other discipline is roadmap on the proven module pattern.", "2–4"],
    ["Enterprise", "Single-user with password gate; multi-tenant, RBAC, SSO are roadmap. API exists.", "4"],
  ], [1500, 6100, 760]),
  p("System-level failure modes cut across the register. Fail-open behaviour is structurally excluded in the engines (missing inputs produce findings) but remains conceivable at ingestion: a drawing whose annotations parse plausibly but wrongly produces a wrong design model reviewed correctly. The mitigations are the ingestion confidence grade, extraction warnings promoted to reviewable findings, and the Drawing & Coordination scope; the residual risk is declared, not solved. The second cross-cutting mode is scope misunderstanding by the user — reading a clean report as certification. Every report carries the non-certification statement, and the Lead's summary enumerates declared gaps in-line."),
  pageBreak(),

  h1("14. Threats to Validity and Anticipated Critique"),
  p("This section pre-states the critiques a committee should raise, with the platform's position on each."),
  bullet([r("External validity of the evaluation. ", { bold: true }), r("Conceded fully: 25 synthetic cases cannot establish field performance. The claim actually defended is narrower — that the architecture's verification properties (determinism, grounding, ownership totality, synthesis-only consolidation) hold, which the tests establish independently of corpus size.")]),
  bullet([r("ML circularity. ", { bold: true }), r("Models trained on engine-labelled cases and evaluated against those engines measure method correctness, not independent compliance skill. The platform publishes this analysis and confines ML to advisory roles; nothing in the review path depends on the contested metrics.")]),
  bullet([r("Determinism versus generation. ", { bold: true }), r("The critique that a deterministic checker is 'not really AI' inverts the requirement: in a professional-liability domain, the contribution is precisely the architecture that lets generative components participate (explanation, fluency) without acquiring authority. The grounding gate and the faithfulness trajectory of Section 12.3 are the evidence that this boundary is enforced, not asserted.")]),
  bullet([r("Demonstration clauses. ", { bold: true }), r("The corpus is illustrative and tagged as such; the jurisdictional-data architecture (Section 11) is the answer, and the profile-overlay audit test makes the eventual swap verifiable.")]),
  bullet([r("Panel formalism. ", { bold: true }), r("A critic may ask what the panel adds over a flat findings list. The answer is measurable structure: exclusive-and-total ownership (tested), first-class missing information per discipline, question-based interfaces that surface cross-disciplinary interactions the flat list hides, and a consolidation whose inability to invent findings is a function-signature property. These are review-quality mechanisms borrowed from consultancy practice and made mechanically checkable.")]),
  p([r("Closing statement. ", { bold: true }), r("The specification claims exactly what the build verifies: a deterministic, traceable, multi-specialist review platform over a bounded but genuinely multi-discipline scope, with generative and learned components held behind enforced authority boundaries, and a governed path — the register and the module pattern — from the verified core to the platform ambition. Nothing here is offered on trust; every load-bearing property is a test.")]),
);

// ============================ ASSEMBLE ============================
const d = new Document({
  numbering: { config: [{ reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "\u2013", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 360, hanging: 240 } } } }] }] },
  styles: { default: { document: { run: { font: "Calibri", size: 21, color: "1a1a1a" } } } },
  features: { updateFields: true },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1200, bottom: 1200, left: 1350, right: 1350 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], size: 17, color: "808080", font: "Calibri" })] })] }) },
    children: doc.filter(Boolean),
  }],
});

Packer.toBuffer(d).then(buf => { fs.writeFileSync("DESIGN_SPECIFICATION.docx", buf); console.log("written", buf.length); });
