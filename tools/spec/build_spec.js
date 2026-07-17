// DESIGN_SPECIFICATION.docx — Traceable AI Copilot / CodeTrace AI
// Grounded exclusively in the verified build: 304 passed + 6 env-skipped tests
// (311 with streamlit/fastapi present), F1 0.9752, faithfulness 0.9775/617,
// 69 clauses, 5 jurisdiction profiles, 10 specialists + Lead Reviewer.
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType,
  Table, TableRow, TableCell, WidthType, BorderStyle, ShadingType,
  LevelFormat, PageBreak, TableOfContents, PageNumber, Footer, Header,
} = require("docx");
const fs = require("fs");

const INK = "1a1a1a", GRAY = "595959", ACCENT = "1f3864", LIGHT = "f2f2f2";

const r = (t, o = {}) => new TextRun({ text: t, size: o.size ?? 21, bold: o.bold, italics: o.italics, color: o.color ?? INK, font: "Calibri" });
const p = (children, o = {}) => new Paragraph({ children: Array.isArray(children) ? children : [r(children)], spacing: { after: o.after ?? 120, before: o.before ?? 0 }, alignment: o.align, ...o.extra });
const h1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore: true, spacing: { before: 320, after: 160 }, children: [new TextRun({ text: t, size: 30, bold: true, color: ACCENT, font: "Calibri" })] });
const h2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, spacing: { before: 260, after: 120 }, children: [new TextRun({ text: t, size: 25, bold: true, color: ACCENT, font: "Calibri" })] });
const h3 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_3, spacing: { before: 200, after: 100 }, children: [new TextRun({ text: t, size: 22, bold: true, color: INK, font: "Calibri" })] });
const bullet = (children) => new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 80 }, children: Array.isArray(children) ? children : [r(children)] });
const code = (t) => new Paragraph({ spacing: { after: 60 }, shading: { type: ShadingType.CLEAR, fill: LIGHT }, children: [new TextRun({ text: t, size: 18, font: "Consolas", color: INK })] });
// Section breaks are now driven by h1's pageBreakBefore property, which never
// produces a standalone blank page. The former explicit pageBreak() paragraphs
// caused blank pages when a section filled exactly to the page boundary, so
// pageBreak() now returns null and the null markers are filtered out of the
// document body before rendering (see build_spec4.js). Kept as a no-op for
// call-site compatibility across build_spec2/3/4.js.
const pageBreak = () => null;

function tbl(headers, rows, widths) {
  const total = widths.reduce((a, b) => a + b, 0);
  const mk = (text, isHead) => new TableCell({
    width: { size: 1, type: WidthType.DXA }, // overwritten below
    shading: isHead ? { type: ShadingType.CLEAR, fill: "dbe5f1" } : undefined,
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    children: [new Paragraph({ spacing: { after: 0 }, children: [new TextRun({ text, size: 18, bold: isHead, font: "Calibri", color: INK })] })],
  });
  const build = (cells, isHead) => new TableRow({ children: cells.map((c, i) => { const cell = mk(String(c), isHead); cell.options ??= {}; return new TableCell({ width: { size: widths[i], type: WidthType.DXA }, shading: isHead ? { type: ShadingType.CLEAR, fill: "dbe5f1" } : undefined, margins: { top: 60, bottom: 60, left: 100, right: 100 }, children: [new Paragraph({ spacing: { after: 0 }, children: [new TextRun({ text: String(c), size: 18, bold: isHead, font: "Calibri", color: INK })] })] }); }) });
  return new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths, rows: [build(headers, true), ...rows.map(row => build(row, false))] });
}

// Twelve-field AI-component template renderer
function componentSpec(fields) {
  const order = ["Purpose", "Inputs", "Outputs", "Internal reasoning process", "Data structures", "Interfaces", "Verification mechanisms", "Confidence estimation", "Failure modes", "Limitations", "Scalability", "Extensibility"];
  const out = [];
  for (const k of order) {
    out.push(p([r(k + ". ", { bold: true }), r(fields[k])]));
  }
  return out;
}

const doc = [];

// ============================ TITLE ============================
doc.push(
  new Paragraph({ spacing: { before: 2400, after: 200 }, alignment: AlignmentType.CENTER, children: [new TextRun({ text: "DESIGN SPECIFICATION", size: 52, bold: true, color: ACCENT, font: "Calibri" })] }),
  p([r("Traceable AI Copilot for Early-Stage Building Code Compliance and Design-Risk Review in AEC Workflows", { size: 28, bold: true })], { align: AlignmentType.CENTER, after: 300 }),
  p([r("A Multi-Specialist Engineering Review Platform with Deterministic Verification, Grounded Explanation, and Lead-Reviewer Consolidation", { size: 22, italics: true, color: GRAY })], { align: AlignmentType.CENTER, after: 500 }),
  p([r("Conceived by Georges Rizkallah", { size: 22 })], { align: AlignmentType.CENTER }),
  p([r("American University of Beirut", { size: 20, color: GRAY })], { align: AlignmentType.CENTER }),
  p([r("July 2026 — Final", { size: 20, color: GRAY })], { align: AlignmentType.CENTER, after: 600 }),
  p([r("Document status. ", { bold: true, size: 19 }), r("Every quantitative claim in this specification was re-verified against the shipped build immediately before issue (test suite re-executed; evaluation artifacts re-read; the multi-specialist panel specifications in Section 8 are extracted programmatically from the implementation, not transcribed from earlier drafts). Capabilities not verified in the build are confined to Section 13 and to the Known Gaps register, and are labelled as roadmap.", { size: 19, color: GRAY })], { align: AlignmentType.LEFT }),
  pageBreak(),
);

// ============================ TOC (static, real content) ============================
// A real, populated table of contents. The Word TableOfContents field object
// does not populate on generation (it needs an interactive field-update), which
// left page 2 nearly empty; this static list gives the Contents page genuine
// content that renders correctly in any viewer.
const _tocLine = (num, title) => new Paragraph({
  children: [new TextRun({ text: num + "  ", bold: true, size: 20 }),
             new TextRun({ text: title, size: 20 })],
  spacing: { after: 60 },
});
doc.push(
  h1("Contents"),
  _tocLine("1.", "Purpose, Scope, and Design Stance"),
  _tocLine("2.", "System Context and Architecture Overview"),
  _tocLine("3.", "Core Data Structures"),
  _tocLine("4.", "Deterministic Check Engines"),
  _tocLine("5.", "Retrieval and Grounding"),
  _tocLine("6.", "Explanation and Faithfulness Verification"),
  _tocLine("7.", "The Machine-Learning Suite"),
  _tocLine("8.", "The Multi-Specialist Review Panel"),
  _tocLine("9.", "The Lead Reviewer"),
  _tocLine("10.", "Audit and Traceability"),
  _tocLine("11.", "Jurisdiction Handling and Module Extension"),
  _tocLine("12.", "Verification and Evaluation Evidence"),
  _tocLine("13.", "Declared Limitations and Known Gaps"),
  _tocLine("14.", "Anticipated Critiques and Responses"),
  pageBreak(),
);

// ============================ 1. PURPOSE, SCOPE, DESIGN STANCE ============================
doc.push(
  h1("1. Purpose, Scope, and Design Stance"),
  h2("1.1 Problem statement"),
  p("Early-stage design review in architecture, engineering and construction is dominated by repetitive verification: checking room dimensions, egress provision, occupancy limits, setbacks, member capacities and schedule completeness against code requirements that are individually simple but numerous, jurisdiction-dependent, and unforgiving of omission. Reviews are performed manually, late, and inconsistently; the reviewer's citation trail is rarely reconstructible after the fact. The professional-liability structure of the industry means that any automated assistant must satisfy a constraint most AI applications do not face: every finding must be traceable to a governing clause, every explanation must be checkable against the computation that produced it, and the system must degrade by declaring what it cannot verify rather than by guessing."),
  h2("1.2 What this document specifies"),
  p("This document is the design specification of the platform as built and verified, together with the architectural rationale a multidisciplinary committee needs to critique it. It specifies: the layered pipeline from drawing or BIM input to consolidated report (Section 2); the data structures every layer shares (Section 3); the deterministic check engines (Section 4); the four AI components — retrieval and grounding, explanation with faithfulness verification, the machine-learning suite, and the multi-specialist review panel with its Lead Reviewer — each specified under a fixed twelve-field template covering purpose, inputs, outputs, internal reasoning, data structures, interfaces, verification, confidence estimation, failure modes, limitations, scalability and extensibility (Sections 5 through 9); the audit and traceability subsystem (Section 10); jurisdiction handling and the module extension pattern (Section 11); the verification and evaluation evidence (Section 12); and the platform's declared limitations and anticipated critiques (Sections 13 and 14)."),
  h2("1.3 The central design stance: determinism first, generation last"),
  p("The single decision from which most of the architecture follows is the allocation of authority among component classes. Engineering conclusions — pass, fail, warning, not-verifiable — are produced exclusively by deterministic rule engines executing closed-form code mechanics with hand-verified factors. Retrieval attaches evidence to conclusions already reached; it never reaches conclusions. Generative language models explain findings after the fact and are subject to a numeric-aware grounding gate that rejects explanations whose quantities or citations are not present in the finding they explain. Machine-learning components are advisory overlays (ranking, similarity, anomaly signals) that cannot create, suppress or modify a finding. This ordering is not a stylistic preference; it is what makes the traceability claim in the project title falsifiable. A reviewer can re-execute any finding from its recorded inputs and obtain the same result bit-for-bit — a property asserted by test, not by documentation."),
  p([r("The inverse architecture — an LLM that reads the drawing and writes the review, with rules as a patch layer — was considered and rejected on three grounds. ", {}), r("First", { italics: true }), r(", it makes determinism unrecoverable: two runs over the same design may disagree, which is disqualifying for an independent-check workflow whose output enters a professional record. "), r("Second", { italics: true }), r(", it inverts the verification burden: instead of verifying a small explanation against a computed finding (cheap, mechanical), one must verify a generated finding against the entire code corpus (expensive, open-ended). "), r("Third", { italics: true }), r(", it destroys the failure-mode asymmetry the platform relies on: a deterministic engine that lacks an input fails closed by emitting a missing-information finding; a generative reviewer that lacks an input fails open by inventing one.")]),
  h2("1.4 Scope boundaries"),
  p("The platform reviews early-stage (schematic) designs against a demonstration clause corpus spanning four code families — ACI 318, ASCE 7 and the IBC; the Eurocode suite EN 1990/1991/1992/1993 and EN 1997 — across eleven verified discipline areas, using structured inputs extracted from DXF drawings (geometry and text annotations), IFC metadata, or JSON design cases. It does not certify compliance, does not replace a licensed professional, and does not claim jurisdictional legal authority: shipped clause texts are demonstration content tagged as such, with jurisdiction profiles designed so that licensed adopted editions replace them as data, not as code (Section 11). Everything outside the verified capability set is enumerated in the Known Gaps register (Section 13) and is assumed absent unless a closing module ships with hand-verified mechanics and passing tests."),
  pageBreak(),
);

// ============================ 2. ARCHITECTURE OVERVIEW ============================
doc.push(
  h1("2. System Context and Architecture Overview"),
  h2("2.1 Layered pipeline"),
  p("The platform is organised as a strict pipeline of seven layers. Data flows forward; no layer reads the output of a later layer. This acyclicity is what permits the parallelism in the review panel (Section 8) and the replayability guarantee in the audit trail (Section 10)."),
  tbl(["Layer", "Responsibility", "Principal modules"], [
    ["L1 Ingestion", "Parse DXF/DWG geometry and text callouts, IFC metadata, or JSON cases into the canonical design model; record extraction warnings and an ingestion confidence grade", "drawing_ingest, ifc_extractor, floorplan_extractor, structural annotation parser"],
    ["L2 Design model", "Single normalised in-memory representation: rooms, doors, site, members, foundations (with soil), steel members, connections, project metadata", "loader, ontology, design_case.schema.json"],
    ["L3 Deterministic engines", "Execute discipline checks; emit findings with status, computed quantities, clause reference", "engineering_checks, geotech_analysis, steel engine, egress_graph, occupancy, coordination_checks, multidiscipline_checks"],
    ["L4 Evidence & grounding", "Attach clause text from the indexed banks; enforce the numeric-aware grounding gate on all explanatory text", "evidence, guardrails, clause banks (69 clauses)"],
    ["L5 Explanation", "Generate human-readable rationales; verify each against its finding before release", "llm_explainer, faithfulness_eval, explainability linter"],
    ["L6 Review panel", "Ten specialist reviewers over the findings in parallel; Lead Reviewer synthesis", "review_panel"],
    ["L7 Reporting & audit", "Reports (Markdown/PDF/dashboard), Merkle-sealed audit trail, evaluation artifacts", "audit_trail, dashboard_html, evaluate, benchmark_eval"],
  ], [1300, 4700, 3360]),
  h2("2.2 Control flow of one review"),
  p("A review proceeds as follows. (1) The input artifact is content-addressed by SHA-256 — the fix for a genuine cache-collision defect found in audit, in which fixed temporary filenames caused one upload's review to be served for another. (2) Ingestion produces the design model plus a warning list and a confidence grade in {high, medium, low}. (3) Every applicable deterministic engine runs; each emitted finding carries a stable rule identifier (e.g. GEO-BEARING, STL-*, EGRESS-*), the computed quantities, the governing clause identifier, and a status in {pass, warning, fail, info}. Checks whose required inputs are absent emit missing-information findings rather than passing silently. (4) The evidence layer attaches clause text and the grounding gate validates all numeric content. (5) The explainer produces rationales, each verified for faithfulness before release. (6) The panel's ten specialists partition the findings by an exclusive-and-total ownership map and report in a shared format; the Lead Reviewer consolidates. (7) The report bundle is emitted and the audit trail sealed."),
  h2("2.3 Why a pipeline and not a blackboard or agent swarm"),
  p("Two alternative architectures were evaluated. A blackboard architecture (shared workspace, opportunistic knowledge sources) offers flexibility the problem does not need — code checking has a known dependency order — at the cost of non-determinism in activation order, which would break bit-for-bit reproducibility. A free-form multi-agent conversation (LLM agents negotiating findings) fails the authority allocation of Section 1.3: agents that can talk each other into or out of findings cannot support an audit claim. The panel of Section 8 deliberately takes the organisational form of multi-agent review — independent specialists, declared scopes, a consolidating lead — while implementing each specialist as a pure deterministic function, so the architecture gains the review-quality benefits of role separation without importing conversational non-determinism."),
  pageBreak(),
);

// ============================ 3. DATA STRUCTURES ============================
doc.push(
  h1("3. Core Data Structures"),
  h2("3.1 The design model"),
  p("All engines and specialists read one canonical dictionary, validated against a published JSON Schema (design_case.schema.json). Its principal collections: rooms[] (id, use, area, dimensions, occupant load inputs), doors[] (width, swing, fire rating, connectivity), site (setbacks, plot geometry), members[] (concrete members with section geometry, reinforcement, and design actions Med/Ved/Ned), foundations[] (base geometry, loads, and a soil object {phi_deg, c_kpa, gamma_kN_m3, E_mpa}), steel_members[] (section designation, grade, lengths, restraint statement, actions), connections[] (bolt groups and welds with demands), and project metadata including the concrete grade and the active jurisdiction profile. The ingestion object records the source type, warnings, and the confidence grade that specialists later inherit (Section 8.3)."),
  p("The design model also carries the declared Design Basis of Review: jurisdiction, code family and year, occupancy, risk category, structural system, geotechnical approach and units, across seven field groups with entity-conditional criticality (geotechnical items required only when foundations exist, steel/concrete code declarations only when such members exist). The platform never substitutes an assumption for an undeclared basis item: each missing required item becomes a DB-MISSING-* finding of the explicit type not_reviewed_missing_design_basis (status info, a validity limit rather than a code violation, and structurally outside the compliance benchmark's scored population), owned by the QA/QC specialist, hashed into the review summary for the audit trail, reflected in a deterministic readiness score, and propagated into the affected specialists' confidence grades, which are dampened one grade when their own basis items are undeclared."),
  p("Its governance twin is the Engineering Scope Matrix: sixteen disciplines evaluated before the review runs — from the implemented rule packs, the design's entities, the declared basis and the gap register — into included / partially included / excluded (deselected) / roadmap / requires-uploaded-code statuses plus an orthogonal reviewable-now verdict, so a discipline the user selected without its required inputs is reported as selected-but-not-reviewable rather than silently dropped. The matrix is carried on the review, rendered in the dashboard and application, exported to the report with a scope-limitations section, and referenced by the Lead Reviewer's executive summary as governance metadata (never as findings), so that a clean report cannot be read as full multidisciplinary approval."),
  p("The third governance artifact is the Engineering Assumption Register: every default the platform relies on — rule-family demonstration factors (registered only for families that fired), extraction heuristics with the ingestion confidence, basis declarations and per-element engine assumptions such as beam restraint statements and groundwater treatment — is an entry with type, source, impact-if-wrong, severity-if-invalid and review status, under the rule that a default is registered or it does not exist. Findings link only to concretely relevant entries (rule-family and element scope; project-wide gaps stay at register level to avoid double-penalising what the design basis already dampens), and assumption effects on confidence are one-directional: weak or contested assumptions downgrade linked findings, a rejected assumption invalidates their certainty and forces human review without ever touching the deterministic engineering status, and human confirmation removes a downgrade without ever lifting confidence above the ingestion grade. Entries carry a content-hash version rather than a wallclock, preserving bit-for-bit replay."),
  p("Beneath all three sits the extraction confidence ledger — the trust keystone: the engines review the extracted model, so every extracted object carries a deterministic per-object confidence (structured input high by default; drawing extraction inherits the ingestion grade with downward-only completeness adjustments), a human confirm/reject/modify state keyed by a stable composite identifier, and links to the findings that ride on it (element-level or aggregate — an egress finding on the exits collection depends on every door). Findings are labelled by source reliability; low-confidence unconfirmed sources downgrade finding confidence under both confidence conventions; a rejected source invalidates dependent findings without touching engineering status; and a modified value patches the model before the engines run, so rules re-execute on the reviewer's corrected input rather than annotating a stale verdict. Confirmation state changes move the ledger's content-hash version and the sealed review manifest, making human review actions audit-visible without introducing clocks."),
  p("Above the whole stack sits the reviewer workflow: every finding carries a human lifecycle state beside its immutable machine status, starting open — no finding is final until a reviewer accepts or resolves it. Transitions are validated at decision time (rejection requires a reason, resolution a note, requires-information a link to a real gap on the finding), decision history is append-only by construction with a single writer, decisions are keyed by the stable rule-and-element composite so they survive re-runs, and every decision flows through the sealed manifest — the report's Review Action Register shows machine and human status side by side, and the Lead Reviewer states generated versus human-accepted counts."),
  p("Review iteration is closed by the revision delta: two review bundles are compared on the diff engine's stable rule-and-element identity (regenerated explanation text cannot break a match), persisting findings report field-level movement across severity, confidence, computed quantities, evidence, assumptions, extraction reliability and human review status, and a disappeared finding is never called resolved by default — it is classified as resolved by design change only when its element remains in the current model, as not verifiable when its inputs vanished (absence of a finding is absence of verification), or as not present when the rule scope changed. The Lead Reviewer states the delta including the not-verifiable count, and the report carries the Revision Delta section."),
  p("The Code Pack Factory closes the loop between the platform and the code content it checks against: uploaded sources become versioned packs with a hashed source document, licence status and supersession state; clauses are chunked with anchors and their thresholds extracted separately from prose as comparator, value and unit; rule candidates are born requiring professional review and cannot be activated by the compiler; a named reviewer with a written rationale must approve, generated executable tests (boundary, missing input, unit conversion, negative control) must pass, and only then does a rule execute — with its clause, pack and source hash on every finding. Pack version comparison yields changed clauses, affected rules and a re-review queue of prior projects, and every review records its active pack in the sealed manifest, the built-in demonstration banks included, under a permanent not-licensed banner."),
  p("The Design Risk Twin derives the review into an explicit evidence lattice: eighteen node types and thirteen typed edges, deterministically ordered under a content-hash version, on which run root-cause grouping (findings sharing a missing input, assumption, clause, source object or basis gap), blast-radius traversal (a changed clause to its rules and findings; a rejected extraction to everything it invalidates), the critical path of the five decisions blocking the most findings, a cross-discipline map built from shared causes, revision reasoning expressed in dependency-chain terms, and four named deterministic queries. The twin is an audit and reasoning structure with a tested boundary: it creates no findings and no relationship exists in the graph that does not exist in the data."),
  p("The Remediation Studio synthesizes bounded design options for supported finding families — dimensional deficits, egress capacity and exit count, footing bearing exceedance by bisection, concrete flexure strategies, steel section substitution from the demonstration catalog, and missing declarations — with each candidate re-verified by re-running its governing check on the modified design and discarded if it does not clear. Options carry before-and-after quantities, assumptions, source clause, disruption class, residual risks and ranking proxies explicitly labelled as not estimates; Pareto non-dominated sorting is deterministic; compatible fixes combine into a conflict-free package with same-variable conflicts flagged; unsupported families are refused with a reason; and no option is final without a named reviewer and rationale."),
  p("The External Validation Arena attacks the platform's own weakest claim by making it measurable: blinded cases whose reviewer-authored gold labels are structurally invisible to every pipeline path, four baselines on identical inputs including a raw-RAG pipeline that cites without computing and an offline generic-model baseline explicitly labelled as a deterministic mock rather than a measurement of any real model, eleven metrics spanning missing-information detection, fabricated citations, input-echo faithfulness and calibration, a nine-scenario red-team suite whose verdicts include exposed_failure and whose one current failure — the absence of a schedule-versus-member contradiction check — is kept visible, and an adjudication workflow through which gold can change only by independent approval. The external-validity caveat travels inside the scorecard payload."),
  p("The interoperability layer exchanges issues and model data with professional tools without faking any live integration: findings export to a BCF 2.1 ZIP with deterministic topic identity and viewpoints carrying the source IFC GlobalId; IFC GlobalIds persist into findings by construction and a property-completeness report inventories each entity class with honest not-extracted labels; IDS-like information requirements turn a missing required property into a missing-information finding under an explicit not-buildingSMART-conformance label; Speckle, Revit and Autodesk Platform Services are connector contracts with working local mocks whose live mode is refused with documented production requirements; and neutral CSV/JSON adapters import ETABS/SAP2000/Robot-style member forces into member actions and swept-path results as transport evidence that never auto-passes compliance."),
  p("Collaborative governance upgrades the single-reviewer lifecycle for an office pilot: five roles drive a capability matrix with discipline reviewers scoped to their own discipline and every denial audited; conflicting dispositions by two reviewers on one finding raise an explicit conflict for a lead to resolve; a decision is invalidated when the assumption or extraction it relied on is later rejected; waivers record reason, risk accepted, approver, expiry, affected disciplines and residual risk with all fields enforced; and the finalization gate refuses to mark a package complete while any critical finding is open, any evidence-invalidated decision stands, any design-basis blocker remains or any conflict is open, each clearable by disposition or waiver. Persistence is a versioned JSON store with no secrets, roles are simulated locally, and the SSO and server-side authorization a production deployment would require are documented explicitly."),
  h2("3.2 The finding"),
  p("The finding is the platform's unit of account; every downstream structure is a view over findings. Required fields:"),
  code('{ "rule_id": "GEO-BEARING", "element": "F1", "status": "fail",'),
  code('  "computed": { "q_ed_kpa": 412.3, "q_rd_kpa": 305.9, "utilisation": 1.35 },'),
  code('  "clause_reference": "EN 1997-1 §6.5.2", "explanation": "...", "remediation": "..." }'),
  p("Every finding is additionally normalised at the service boundary to a hardened per-finding contract — severity (derived from status and utilisation where the engine did not set it), confidence (inherited from the ingestion grade), required, available and missing inputs, standing assumptions from a rule-family registry (e.g. STL-LTB records C1 = 1.0 and the geometric torsion properties as assumptions), a recommended action, and a human-reviewer-required flag that is true for every fail, warning, or missing-input finding. The normalisation is fill-only: values an engine provides are never overwritten, so the architectural engine's richer native schema remains authoritative for its own findings. A validator enforces the contract over every finding of a full review in the test suite, which prevents a future engine from introducing a third schema generation unnoticed."),
  p("Three invariants are enforced by test rather than convention: (i) every finding's rule_id is owned by exactly one panel specialist (exclusivity) and every finding is owned by some specialist (totality, guaranteed by the QA/QC catch-all); (ii) every explanation's numeric content is a subset of the finding's computed quantities plus the clause thresholds (the grounding gate); (iii) the clause_reference attached to an explanation is the finding's own authoritative reference — a precedence rule introduced after an audit found a bolt-shear explanation quoting a look-alike ACI slab clause retrieved by similarity, which raised measured faithfulness from 0.9486 to 0.964 (now 0.9775 over the grown corpus)."),
  h2("3.3 The clause banks"),
  p("Sixty-nine clauses are indexed across three banks: the architectural/compliance bank (27 clauses: egress, dimensions, occupancy, setbacks, fire, accessibility, services), the structural bank (27 clauses: EN 1992 concrete mechanics, EN 1993 steel including lateral-torsional buckling, EN 1997 geotechnics), and the multi-discipline bank (15 clauses). Each clause record carries an identifier, source family, the normative text (demonstration content, tagged), the numeric thresholds as structured fields separate from the prose, and jurisdiction applicability. Storing thresholds structurally rather than only in prose is what makes the grounding gate numeric-aware — the gate compares quantities, not substrings — and closed a second audited defect in which incidental numbers inside newly added clause prose weakened the gate (the LOAD-R001 rewrite)."),
  h2("3.4 The specialist report and the consolidated report"),
  p("Every specialist emits one shared structure (Section 8.3): specialist name, scope statement, checklist, inputs required, failure modes detected, information available, information missing (each item with severity and note), owned findings, questions for other reviewers, assumptions, a confidence grade, and status counts. The Lead Reviewer's output (Section 9) contains the executive summary, the severity-ranked risk register, the cross-disciplinary interaction list, shared missing-information items, and revision priorities — with the structural property that it can contain no finding identifier absent from the specialist reports."),
  pageBreak(),
);

fs.writeFileSync("/home/claude/spec_part1.json", "placeholder"); // marker
module.exports = { doc, h1, h2, h3, p, r, bullet, tbl, code, pageBreak, componentSpec, Document, Packer, Paragraph, TextRun, LevelFormat, AlignmentType, HeadingLevel, Footer, PageNumber };
