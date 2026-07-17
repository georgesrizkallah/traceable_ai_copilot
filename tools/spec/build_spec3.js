// Sections 8–11: the review panel, Lead Reviewer, audit trail, jurisdictions
const { doc, h1, h2, h3, p, r, bullet, tbl, code, pageBreak, componentSpec } = require("./build_spec.js");
const fs = require("fs");
const SPECS = JSON.parse(fs.readFileSync("/home/claude/panel_specs.json", "utf8"));

// Interfaces & overlap notes per specialist (from the implementation's ownership map and scope strings)
const IFACE = {
  "Geotechnical Reviewer": {
    owns: "GEO-*", parallel: true,
    interfaces: "Questions to Foundation Reviewer on unfounded verticals; receives none (pure function). Foundation element presence and detailing are explicitly excluded — they belong to the Foundation Reviewer.",
    overlap: "The classical bearing/settlement overlap with foundations is split by resistance versus geometry: soil-side resistances here; element presence, geometry and depth in the Foundation scope.",
    outputs: "Geotechnical findings; missing information (soil parameters, groundwater, investigation report — each with severity); risks; assumptions (drained conditions stated, never silent); questions for the panel.",
  },
  "Structural Analysis Reviewer": {
    owns: "ST-COLUMN-SLENDER and action-coherence probes", parallel: true,
    interfaces: "Flags combination-statement absence for QA/QC custody; slenderness findings inform the Concrete Reviewer's compression context via the Lead's interaction pairing, never directly.",
    overlap: "Section capacity is explicitly excluded — it belongs to the Concrete and Steel Reviewers. This reviewer owns global coherence at schedule level: every member carries actions, load path traceable, second-order susceptibility flagged.",
    outputs: "Structural observations; modelling concerns; missing load cases; stability flags.",
  },
  "Foundation Reviewer": {
    owns: "FND-* (completeness/geometry)", parallel: true,
    interfaces: "Interfaces with Geotechnical (soil resistances, GEO-*) and Concrete (structural punching, ST-PUNCHING) by declared reference — it reviews their utilisations via the interface without owning or re-deriving them.",
    overlap: "Punching sits in both foundation and concrete practice; the split is explicit: structural punching capacity is Concrete-owned; the Foundation Reviewer confirms the check exists for every footing.",
    outputs: "Foundation review; critical foundation risks; missing checks (unfounded verticals, incomplete geometry, unstated founding depth).",
  },
  "Concrete Reviewer": {
    owns: "ST-* section mechanics (flexure, shear, compression, punching, rho, spacing-max, anchorage/laps)", parallel: true,
    interfaces: "Crack-control maximum spacing is owned here; congestion-side minimum spacing and physical layer fit belong to Constructability; exposure-driven cover belongs to Serviceability & Durability — the three-way cover/spacing split is stated in each scope string.",
    overlap: "Strength versus serviceability split: capacity here, long-term performance in Section 8's Serviceability scope.",
    outputs: "Concrete findings across the full checklist; over/under-reinforcement and non-yielding section flags; missing-grade findings.",
  },
  "Steel Reviewer": {
    owns: "STL-*", parallel: true,
    interfaces: "Questions to Drawing & Coordination on steel-to-concrete interfaces (base plates, embeds). Fire and corrosion protection statements are probed here as missing-information items.",
    overlap: "None by construction (only the steel engine emits STL-*). The LTB honesty boundary is the scope's defining rule, narrowed in this revision: an unrestrained beam with a stated unbraced length is verified against Mb,Rd (6.3.2.2); a beam with neither restraint nor length is High-severity missing information, never a pass.",
    outputs: "Steel findings (classification, bending, shear, flexural buckling, lateral-torsional buckling, N+M, bolts, welds); restraint-or-length/fire/corrosion gaps; connection risks.",
  },
  "Serviceability & Durability Reviewer": {
    owns: "SLS-*, DUR-*, WR-*", parallel: true,
    interfaces: "Consumes member spans and reinforcement the Concrete Reviewer also reads, but owns a disjoint finding family; settlement effects arrive as Geotechnical findings paired by the Lead, not re-derived here.",
    overlap: "Cover appears in three scopes and is split by driver: exposure-driven cover here; detailing cover in Concrete; buildability in Constructability.",
    outputs: "Deflection, span/depth, crack width, cover-versus-exposure, waterstop and water-retaining thickness findings; exposure-class gaps.",
  },
  "Constructability Reviewer": {
    owns: "CONGESTION-*, layer-fit", parallel: true,
    interfaces: "Physical-fit failures raise questions to the Concrete Reviewer via the panel (can the section be resized) rather than resolving them.",
    overlap: "Sequencing, temporary works, crane and inspection access are declared out of scope in this build and reported as such — the scope string states the boundary so that silence is not mistaken for review.",
    outputs: "Congestion findings (minimum clear spacing for placing and compaction); reinforcement layers that cannot physically fit in the section.",
  },
  "Drawing & Coordination Reviewer": {
    owns: "COORD-*, LAY-*, extraction warnings", parallel: true,
    interfaces: "The panel's cross-disciplinary geometric clearinghouse: door/egress coordination, duct/fire-damper, equipment loads on structure, sprinkler/water supply; receives steel-interface questions.",
    overlap: "Discipline-internal compliance is excluded — it belongs to the discipline reviewers; this scope owns cross-discipline geometry and drawing-extraction quality only.",
    outputs: "Clash and coordination findings; layout inconsistencies; ingestion warnings promoted to reviewable items.",
  },
  "Building Compliance & Services Reviewer": {
    owns: "EGRESS-*, ROOM-*, OCC-*, SETBACK-*, FIRE-*, ACC-*, MEP-*, and services families", parallel: true,
    interfaces: "Operates on the extracted plan (rooms, doors, site) under the active jurisdiction profile; egress-graph findings coordinate with Drawing & Coordination through the Lead.",
    overlap: "The tenth specialist beyond the nine mandated: architectural code compliance is the platform's original scope and is large enough to warrant exclusive ownership rather than dilution into QA/QC.",
    outputs: "Egress widths/counts/travel, room dimensions, occupancy, setbacks, fire provision, accessibility, ventilation/electrical/fixtures/daylight findings.",
  },
  "QA/QC Reviewer": {
    owns: "Documentation families plus custody of any finding no other specialist owns", parallel: true,
    interfaces: "The totality guarantee: the ownership map is exclusive by prefix and total because QA/QC is the catch-all; a test asserts no orphaned findings exist.",
    overlap: "None — it owns exactly what nothing else does, plus documentation completeness (required fields, unrecognised uses, unit statements).",
    outputs: "Missing-field, unrecognised-use and unit-consistency findings; the orphan check; documentation-quality observations.",
  },
};

doc.push(
  h1("8. The Multi-Specialist Review Panel"),
  h2("8.1 Architectural intent and the four load-bearing decisions"),
  p("The panel gives the platform the organisational structure of an independent design check as a consultancy performs one — specialists with declared scopes reviewing in parallel, then a Lead who synthesises — while preserving the determinism of Section 1.3. Four decisions carry the design:"),
  bullet([r("Specialists are deterministic adapters, not chat agents. ", { bold: true }), r("Each specialist is a pure function over (findings, design model). Reproducibility is inherited from the engines rather than re-argued, and parallelism is trivial because no specialist reads another's output — the panel runs its ten members concurrently in a thread pool.")]),
  bullet([r("Overlap is prevented by an ownership map, not by convention. ", { bold: true }), r("Every finding family (rule-identifier prefix) is owned by exactly one specialist; a test asserts the map is exclusive and total, with QA/QC as the totality-guaranteeing catch-all. Where classical scopes genuinely overlap — punching (foundation vs concrete), cover (detailing vs durability vs buildability), spacing (crack control vs congestion) — the split is made explicit in the scope strings themselves, so the boundary is documentation a committee can read and a test can enforce.")]),
  bullet([r("Interfaces are questions, not resolutions. ", { bold: true }), r("A specialist that sees a cross-disciplinary implication records a question for the panel; the Lead pairs questions with findings into interaction entries. Specialists never resolve issues outside their scope — the mechanism that keeps parallel review from degenerating into hidden sequential dependencies.")]),
  bullet([r("Missing information is a first-class output. ", { bold: true }), r("Every specialist probes the design for the inputs its scope requires and reports absences with a severity and a note, under the principle that silence is never compliance and the design is never assumed correct. A specialist with incomplete information continues through its entire checklist — it does not stop at the first gap.")]),
  h2("8.2 Divergences from the commissioning brief, with reasons"),
  p("The panel implements the nine mandated specialists and adds a tenth, the Building Compliance & Services Reviewer, because the platform's original scope — egress, dimensions, occupancy, setbacks — is a genuine discipline requiring exclusive ownership; folding it into QA/QC would have violated the single-scope principle the brief itself imposes. Second divergence: the brief's Constructability scope (sequencing, temporary works, crane access) is only partially implementable from schedule-level inputs; the implemented reviewer owns what the data supports (congestion, layer fit) and declares the remainder out of scope in its own scope string rather than emitting unverifiable observations — the register rule of Section 13 applied inside the panel."),
  h2("8.3 The shared reporting format"),
  p("Every specialist emits the identical structure, mapped to the brief's required fields as follows: scope reviewed (scope string), information available / information missing (with per-item severity and note), findings (each carrying severity via status, engineering rationale via the released explanation, potential consequences and recommended actions via remediation, and applicable code references via clause_reference), questions for other reviewers, assumptions, and a confidence level. Confidence is graded {high, medium, low, n/a} from two deterministic inputs: the ingestion confidence of the design model and the completeness of the specialist's required inputs — a specialist with missing required data cannot report high confidence, by construction rather than by prompt."),
);

// 8.4+ — the ten specialists, from the extracted implementation
doc.push(h2("8.4 Specialist specifications (extracted from the implementation)"));
let idx = 0;
for (const s of SPECS) {
  idx += 1;
  const meta = IFACE[s.name];
  doc.push(
    h3(`8.4.${idx} ${s.name}`),
    p([r("Scope. ", { bold: true }), r(s.scope)]),
    p([r("Checklist. ", { bold: true }), r(s.checklist.join("; ") + ".")]),
    p([r("Inputs required. ", { bold: true }), r(s.inputs.join("; ") + ".")]),
    p([r("Expected outputs. ", { bold: true }), r(meta.outputs)]),
    p([r("Common failure modes detected. ", { bold: true }), r(s.failure_modes.join("; ") + ".")]),
    p([r("Interfaces. ", { bold: true }), r(meta.interfaces)]),
    p([r("Overlap rule. ", { bold: true }), r(meta.overlap)]),
  );
}

doc.push(
  pageBreak(),
  h1("9. The Lead Reviewer"),
  ...componentSpec({
    "Purpose": "Synthesise the ten specialist reports into one professional design-review output: executive summary, severity-ranked risk register, cross-disciplinary interactions, shared missing information, and revision priorities — without performing a second review.",
    "Inputs": "The specialist reports only. By function signature the Lead receives neither the design model nor the raw findings list, so a second independent review is impossible by construction, not by instruction.",
    "Outputs": "Executive summary (counts, priorities, declared gaps); consolidated risk register ranked by severity then rule; interaction entries pairing specialist questions with related findings; shared missing-information items (absences reported by more than one specialist); the top revision priorities.",
    "Internal reasoning process": "Five deterministic passes: (1) collect and deduplicate observations across reports by finding identity; (2) rank by the severity ordering fail > warning > info > pass, stable within rank; (3) pair questions-for-other-reviewers with findings in the addressee's scope into interaction records; (4) intersect missing-information items across specialists to surface gaps affecting multiple disciplines; (5) compose the summary, appending an explicit declared-gap sentence for any specialist whose scope string carries a declared-gap marker, and closing with the sentence that the synthesis introduces no new engineering checks.",
    "Data structures": "The consolidated report of Section 3.4; the risk-register row {severity, rule, element, owner}.",
    "Interfaces": "Downstream only: report bundle, dashboard, audit trail.",
    "Verification mechanisms": "A test asserts the Lead introduces no finding identifiers of its own (synthesis-only); a determinism test requires bit-for-bit identical panel-plus-Lead output across repeated runs; routing tests assert findings appear under their owning specialist.",
    "Confidence estimation": "The Lead does not have its own confidence; it reports specialist confidences and lets shared missing information carry the uncertainty signal — a deliberate refusal to average incommensurable grades into a false scalar.",
    "Failure modes": "Interaction under-pairing (a question whose addressee has no related finding) degrades to listing the question unpaired — visible, not silent. Duplicate observations from imperfect deduplication inflate counts but cannot alter any finding's content.",
    "Limitations": "Conflict resolution is structural (pairing and surfacing), not judgmental: genuinely contradictory specialist conclusions are presented as interactions for a human reviewer, because adjudicating them would be a second review.",
    "Scalability": "Linear in findings; independent of design size.",
    "Extensibility": "A new specialist joins by registering its ownership prefixes and report function; the exclusivity/totality test forces the ownership map to be updated consciously.",
  }),
  pageBreak(),
  h1("10. Traceability and Audit Subsystem"),
  p("Every review appends to an audit trail whose entries are hash-chained and sealed with a Merkle root, so that any post-hoc alteration of a recorded review is detectable. Entries record the content address (SHA-256) of the input artifact, the clause-bank content hash, the engine and profile versions, and the emitted findings. Together with engine determinism this yields the platform's replay property: a third party holding the artifact and the build can regenerate the review and compare roots. The content-addressing choice is also the fix for the audited cache-collision defect (Section 2.2); the audit and caching layers share one identity scheme by design."),
  pageBreak(),
  h1("11. Jurisdiction Profiles and the Module Extension Pattern"),
  h2("11.1 Jurisdictions as data"),
  p("Five jurisdiction profiles ship (generic, Eurocode, IBC-based, US IBC/ASCE/ACI, MENA-Gulf demonstration). A profile selects clause applicability and threshold overlays; it contains no code. This is the licensing posture of Section 1.4 made architectural: when licensed adopted editions are procured, they replace demonstration content as data, and the profile overlay test — which asserts the active overlay is recorded in every review — guarantees the swap is visible in the audit trail."),
  h2("11.2 The proven module pattern"),
  p("Discipline growth follows one pattern, exercised twice at full depth (geotechnics, then steel): a deterministic engine with hand-verified mechanics; clause records with structured thresholds; ingestion of the discipline's schedule or annotation data from drawings; exclusive panel ownership registered in the map; explanations through the same gate; and tests at each layer. The Known Gaps register (Section 13) is the queue of candidate modules, and its maintenance rule — a gap leaves the register only when its closing module meets this bar — is the platform's growth governance."),
  pageBreak(),
);

module.exports = {};
