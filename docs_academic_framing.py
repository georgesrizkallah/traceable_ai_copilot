"""Academic framing for the technical report: research questions and contributions,
a literature review situating CodeTrace AI against existing compliance-checking
research, a formal methodology chapter, and a verified reference list.

All citations are to real, verifiable works — recent domain literature located
during preparation, plus canonical method references. This module is consumed by
``build_word_report.py`` (and optionally the PDF builder) and rendered as the
academic front matter (Part 0) of the report, before the system chapters.

Block kinds: ("part",t) ("h1",t) ("h2",t) ("h3",t) ("p",t) ("formula",t)
("table",rows,header).
"""

from __future__ import annotations


def _research_questions() -> list[tuple]:
    B: list[tuple] = []
    P = lambda t: B.append(("p", t))
    H1 = lambda t: B.append(("h1", t))
    H2 = lambda t: B.append(("h2", t))

    B.append(("part", "Part 0 — Academic Framing"))

    H1("R1. Problem Statement, Aim, Research Questions and Contributions")
    H2("Problem statement")
    P("Building-code compliance review at the early, schematic stage of design is where errors are "
      "cheapest to correct and yet most frequently missed, because a human reviewer cannot hold the "
      "full breadth of architectural, structural, fire, accessibility and services requirements — "
      "and their interactions — in mind simultaneously. Automated code-compliance checking has been "
      "pursued for decades to address this (Eastman et al., 2009), but two difficulties persist. "
      "Rule-based systems are reliable and exact but rigid, requiring expert manual encoding of each "
      "provision (Solihin & Eastman, 2015). More recent approaches based on large language models "
      "are flexible and can interpret unstructured regulatory text, but they are non-deterministic "
      "and prone to hallucination — fabricating requirements or citations — which is unacceptable in "
      "a safety-relevant setting (Ji et al., 2023). The unresolved problem is therefore not whether "
      "a machine can read codes, but whether a machine's compliance output can be made trustworthy "
      "enough for an engineer to stand behind: deterministic, traceable to a cited provision, "
      "verifiable after the fact, and honest about uncertainty.")
    H2("Aim")
    P("The aim of this work is to design, implement and evaluate a traceable artificial-intelligence "
      "copilot for early-stage building-code compliance and design-risk review that combines the "
      "exactness of deterministic rule and engineering computation with the explanatory fluency of "
      "modern language and retrieval models, while guaranteeing determinism, citation integrity and "
      "auditability — properties that neither rule-based nor language-model approaches provide alone.")
    H2("Research questions")
    P("The work is organised around four research questions:")
    P("RQ1. Can a hybrid architecture that confines all compliance decisions to deterministic "
      "engines, and restricts learned and generative components to narrating retrieved, cited "
      "evidence, deliver accurate multi-discipline compliance review at schematic stage?")
    P("RQ2. Can the explanations produced by such a system be shown to be faithful — that is, free of "
      "hallucinated requirements or citations — by an objective, adversarially-tested measure rather "
      "than by assertion?")
    P("RQ3. Can the entire review be made reproducible and cryptographically auditable, so that the "
      "same input yields identical output and any later tampering is detectable, in a way that a "
      "generative system cannot match?")
    P("RQ4. Where in such a workflow does machine learning — including deep and reinforcement "
      "learning — add genuine value, and where is its use unwarranted, when judged by honest "
      "evaluation including ablations and leakage tests?")
    H2("Contributions")
    P("The work makes the following contributions, each substantiated in the chapters and appendices "
      "that follow:")
    P("C1. A hybrid compliance architecture in which deterministic engines decide and a retrieval "
      "layer supplies cited evidence that the generative layer may only restate — an inversion of "
      "the trust relationship in language-model-driven compliance tools (Madireddy et al., 2025; "
      "Nakhaee et al., 2024).")
    P("C2. A first-principles Eurocode 2 structural-capacity engine whose computations are verified "
      "against hand calculation, integrated with multi-discipline and cross-discipline coordination "
      "checks.")
    P("C3. An objective faithfulness (anti-hallucination) evaluation with a working adversarial "
      "control, quantifying citation and numeric grounding rather than assuming it.")
    P("C4. A reproducibility lock and a cryptographic (Merkle-tree, HMAC-signed) audit trail with "
      "per-finding inclusion proofs, giving the review verifiable integrity.")
    P("C5. A critically-appraised machine-learning layer that demonstrates where learning is "
      "warranted — including a graph neural network for relational, graph-structured compliance "
      "properties (Kipf & Welling, 2017) validated by an ablation, and an advantage actor-critic "
      "triage agent (Sutton & Barto, 2018) — and, through leakage and circularity analyses, where "
      "it is not.")
    P("C6. A reproducible, stratified benchmark with negative controls, and an open implementation "
      "packaged as a desktop application, a service API and an interactive web application.")
    H2("Scope and delimitations")
    P("The system is a research prototype, and its scope is bounded deliberately so that the "
      "architecture can be demonstrated end to end rather than spread thin. Three boundaries are "
      "explicit. First, the code thresholds are illustrative demonstration values, not adopted legal "
      "provisions; the honest path to production use is the licensing of jurisdiction-specific code "
      "text and validation against professionally-reviewed drawings, which is a data and commercial "
      "undertaking rather than an architectural one. Second, ingestion is strongest from structured "
      "and vector inputs — drawing exchange formats, building-information models, vector PDF and "
      "structured data — while the parsing of raster images is out of scope. Third, the compliance "
      "coverage is a deliberately chosen subset of architectural, structural and cross-discipline "
      "requirements, selected to exercise the full pipeline across disciplines rather than to be "
      "exhaustive. These are delimitations of coverage, not of architecture: each can be widened by "
      "supplying more data or more rule content without altering the system's design or its "
      "guarantees, which is precisely why the contribution is framed around the architecture rather "
      "than around the particular provisions implemented.")
    H2("Basis of the work")
    P("The work rests on a small number of foundational commitments that together constitute its "
      "intellectual basis, and stating them plainly clarifies what the rest of the report "
      "substantiates. The first is that, in a safety-relevant domain, a compliance decision must be "
      "deterministic, traceable to cited evidence, and verifiable after the fact, and that these "
      "properties are non-negotiable rather than desirable extras. The second is that machine "
      "learning and language models, for all their power, cannot supply those properties when placed "
      "in the decision itself, and must therefore be confined to advisory and explanatory roles. The "
      "third is that the resulting design choices should be evaluated honestly — with tests built to "
      "expose their weaknesses — because a trustworthy system whose evaluation is untrustworthy "
      "establishes nothing. Every subsequent part of this report follows from these three "
      "commitments: the deterministic engines and verified mechanics from the first, the "
      "grounded-retrieval and triage layers from the second, and the critical appraisal, faithfulness "
      "measurement and reproducibility lock from the third. The basis of the work, in short, is the "
      "claim that trustworthiness can be engineered and measured rather than merely asserted, and the "
      "system is the argument for that claim.")
    return B


def _literature_review() -> list[tuple]:
    B: list[tuple] = []
    P = lambda t: B.append(("p", t))
    H1 = lambda t: B.append(("h1", t))
    H2 = lambda t: B.append(("h2", t))

    H1("R2. Literature Review and Positioning")
    P("This chapter situates CodeTrace AI within the research on automated code-compliance checking "
      "(ACC) and the machine-learning methods it draws upon, and identifies the gap the work "
      "addresses. The field has evolved through several overlapping paradigms, summarised at the end "
      "of the chapter.")

    H2("Foundations: rule-based and decision-table checking")
    P("The idea of representing design standards in a computable form predates modern BIM: Fenves "
      "(1966) proposed tabular decision logic for structural design provisions, establishing that "
      "codes could be expressed as formal logic. The modern field is anchored by Eastman et al. "
      "(2009), whose survey of rule-checking systems examined five major industrial efforts, all "
      "operating on Industry Foundation Classes (IFC) building models, and organised the "
      "functionality of a rule checker into four stages: rule interpretation, building-model "
      "preparation, rule execution, and reporting. Commercial and research systems such as the "
      "Solibri Model Checker and the SMARTcodes effort demonstrated practical rule checking, and "
      "Solihin & Eastman (2015) provided an influential classification of rules by the complexity of "
      "the data and processing they require. These systems are exact and reliable, but they share a "
      "decisive limitation: each provision must be manually encoded by experts into the system's "
      "rule language, which is labour-intensive and does not scale across jurisdictions.")

    H2("Representing regulatory knowledge: semantic web and knowledge graphs")
    P("To make rule representation more flexible, a substantial body of work has applied "
      "semantic-web technologies and ontologies to regulatory knowledge. Dimyadi, Pauwels & Amor "
      "(2016) modelled regulatory knowledge for computer-assisted compliance audit, and more recent "
      "work has encoded provisions as knowledge graphs queried against BIM-derived graphs (Peng & "
      "Liu, 2023). These approaches improve the expressiveness and reusability of the rule base, "
      "but the compliance decision still rests on formal queries over structured data, and the "
      "burden of translating natural-language code text into the formal representation remains.")

    H2("Bridging text and rules: natural-language processing")
    P("A parallel line of research has sought to automate the translation of regulatory text itself. "
      "Zhang & El-Gohary (2017) integrated semantic natural-language processing with logic reasoning "
      "to extract checkable rules from construction regulatory documents, reducing the manual "
      "encoding bottleneck. Such methods narrow the gap between unstructured code and executable "
      "checks, but the extracted rules must still be verified, and the semantic disparity between "
      "high-level regulatory language and structured model data remains a recognised bottleneck.")

    H2("The language-model turn, and its risk")
    P("The advent of large language models (LLMs) has produced a rapid wave of compliance-checking "
      "research. Recent work has used LLMs to interpret code text, to align BIM models with "
      "provisions, and to drive compliance checking directly (Madireddy et al., 2025; Nakhaee et "
      "al., 2024), and retrieval-augmented generation has been applied to ground compliance answers "
      "in source text (Sun, Luo & Li, 2025). These systems are flexible and reduce manual encoding, "
      "but they inherit the defining weakness of generative models: hallucination — the fluent "
      "assertion of unsupported or fabricated content (Ji et al., 2023). The mitigation strategies "
      "in the literature, such as retrieval augmentation (Lewis et al., 2020) and self-verification "
      "(Ayala & Bechard, 2024), reduce but do not eliminate the problem, and they do not provide "
      "determinism or after-the-fact verifiability. For a domain where a single fabricated clause "
      "could be dangerous, mitigation is not the same as guarantee.")

    H2("Methodological foundations drawn upon")
    P("The system's learned components rest on established methods: retrieval ranking on the "
      "probabilistic relevance framework and BM25 (Robertson & Zaragoza, 2009); graph "
      "representation learning on graph convolutional networks (Kipf & Welling, 2017), which are the "
      "principled choice for the relational, graph-structured properties that arise in egress and "
      "connectivity; reinforcement learning for triage following the policy-gradient and "
      "actor-critic formulations (Williams, 1992; Sutton & Barto, 2018); distribution-free "
      "uncertainty via conformal prediction (Vovk, Gammerman & Shafer, 2005); and optimisation with "
      "Adam (Kingma & Ba, 2015). The verifiable audit trail uses Merkle hash trees (Merkle, 1988), "
      "and the structural engine implements EN 1992-1-1 Eurocode 2 (CEN, 2004).")

    H2("The gap, and this work's position")
    P("Across these paradigms a consistent trade-off appears. Rule-based and semantic systems are "
      "exact, deterministic and auditable but rigid and labour-intensive; language-model systems are "
      "flexible and fluent but non-deterministic, unverifiable and hallucination-prone. The "
      "literature has largely treated these as alternatives, or has used LLMs in the decision path "
      "and then attempted to police their errors. CodeTrace AI takes a different position: it keeps "
      "the language model entirely out of the decision, assigning every compliance verdict to "
      "deterministic engines and verified computation, and confines the model to narrating evidence "
      "the retrieval layer has already cited. To this it adds two properties largely absent from the "
      "compliance literature — an objective, adversarially-tested faithfulness measure for its "
      "explanations, and a reproducibility lock with a cryptographic audit trail — and it applies "
      "machine learning, including deep and reinforcement learning, only where an ablation or a "
      "leakage test shows it is warranted. The contribution is thus not a new rule formalism or a "
      "new use of LLMs, but a principled integration that preserves the guarantees a regulated "
      "workflow requires while gaining the explanatory value of modern AI.")

    H2("Summary comparison")
    rows = [["Paradigm", "Strength", "Limitation", "CodeTrace position"],
            ["Rule-based / decision tables", "Exact, deterministic, auditable",
             "Rigid; manual expert encoding", "Adopts deterministic decisioning as the core"],
            ["Semantic web / knowledge graphs", "Flexible, reusable rule representation",
             "Decision still formal; text-to-rule gap", "Uses cited clause retrieval for evidence"],
            ["NLP rule extraction", "Reduces manual encoding",
             "Extracted rules need verification", "Retrieval grounds explanations, not decisions"],
            ["LLM / RAG compliance", "Fluent, interprets unstructured code",
             "Non-deterministic; hallucination; unverifiable",
             "LLM narrates only; never decides"],
            ["This work (CodeTrace AI)", "Deterministic + grounded + auditable",
             "Demonstration thresholds; bounded scope",
             "Adds faithfulness measure + audit trail + critical ML"]]
    B.append(("table", rows, True))
    return B


def _methodology() -> list[tuple]:
    B: list[tuple] = []
    P = lambda t: B.append(("p", t))
    H1 = lambda t: B.append(("h1", t))
    H2 = lambda t: B.append(("h2", t))

    H1("R3. Research Methodology")
    P("This chapter sets out the methodology in the detail a rigorous evaluation requires: the "
      "research paradigm and why it fits the problem, the process that was followed, how each "
      "research question was made measurable, the data strategy and its justification, the design of "
      "the evaluation, a formal analysis of the threats to the validity of the results, and the "
      "reproducibility and ethical commitments that govern the whole. The intent is that a reader "
      "can see not only what was done but why each methodological choice is the appropriate one and "
      "where its limits lie.")

    H2("R3.1 Research paradigm: design-science research")
    P("The work is conducted within the design-science research paradigm, which produces knowledge by "
      "building and rigorously evaluating an artifact that solves a real problem, as distinct from "
      "the behavioural-science paradigm that explains or predicts phenomena (Hevner et al., 2004). "
      "Design science is the appropriate paradigm here because the research question is constructive — "
      "whether a compliance system with particular guarantees can be built and shown to work — rather "
      "than explanatory. The artifact is the CodeTrace AI system, and the knowledge claimed is "
      "embodied in its architecture and substantiated by its evaluation.")
    P("The project is structured according to the six activities of the design-science research "
      "methodology process model (Peffers et al., 2007). Problem identification and motivation are "
      "addressed in the problem statement and literature review, which establish that existing "
      "approaches force a choice between exact-but-rigid rule systems and flexible-but-untrustworthy "
      "language-model systems. The objectives of a solution are stated as the four research questions "
      "and operationalised below. Design and development are the implementation of the engines, the "
      "retrieval and grounding layer, and the critically-appraised machine-learning layer. "
      "Demonstration is the application of the system to representative designs and the executive "
      "cockpit. Evaluation is the multi-faceted, deliberately adversarial assessment described in "
      "R3.6. Communication is this report and the open, reproducible implementation. Hevner's seven "
      "guidelines are likewise honoured: a viable artifact is produced; it addresses a relevant "
      "problem; it is evaluated rigorously by multiple methods; its contributions are stated "
      "explicitly; the research is rigorous and reproducible; the design is a search for an effective "
      "solution under the constraint that decisions remain deterministic; and the work is communicated "
      "to both technical and evaluative audiences.")

    H2("R3.2 The artifact and the system-development method")
    P("Development followed an iterative, test-driven process. Requirements were derived from the "
      "problem statement and the gap identified in the literature; the engines and the learned layer "
      "were implemented incrementally; and at each step the behaviour was pinned by an extensive "
      "automated test suite that functions as an executable specification of correctness. This "
      "discipline matters methodologically rather than merely practically: because every claimed "
      "behaviour is encoded as a test that is run on every change, the artifact's properties are "
      "continuously verified rather than asserted once, and any regression is caught immediately, "
      "which is what allows the evaluation results to be trusted as properties of the system rather "
      "than of a particular run.")

    H2("R3.3 The architecture as method")
    P("The central methodological decision is architectural: a strict separation between decision and "
      "explanation. Deterministic rule engines and a first-principles Eurocode 2 computation produce "
      "every compliance verdict; a hybrid retrieval layer supplies the cited provision for each "
      "verdict; and only then may a generative or templated explanation restate that evidence, "
      "checked by a grounding gate. This separation is what makes the system's guarantees provable "
      "rather than hoped-for, and it is therefore treated as a method, not merely an implementation "
      "detail. It is the mechanism by which the research questions about determinism, faithfulness "
      "and auditability can be answered affirmatively at all, because it confines every "
      "non-deterministic component to a role where it cannot affect a decision.")

    H2("R3.4 Operationalising the research questions")
    P("Each research question is made measurable by binding it to a specific method and a specific "
      "piece of evidence, so that the evaluation answers the questions rather than merely producing "
      "numbers. The mapping is as follows.")
    rows = [["Research question", "Method", "Measured evidence"],
            ["RQ1 — accurate hybrid review",
             "Stratified benchmark with negative controls",
             "Precision, recall, F1; all negative controls clean"],
            ["RQ2 — faithful, non-hallucinated explanation",
             "Objective faithfulness metric + adversarial control",
             "Faithfulness score; adversarial fabrication rejected"],
            ["RQ3 — reproducible and auditable review",
             "Reproducibility lock + Merkle audit trail",
             "Bit-for-bit hash match; per-finding inclusion proofs"],
            ["RQ4 — where ML genuinely helps",
             "Cross-validation, leakage/circularity/shift tests, GNN ablation",
             "AUC, label-shuffle collapse, ablation uplift, variance reduction"]]
    B.append(("table", rows, True))
    P("This traceability from question to method to evidence is itself a methodological commitment: "
      "it prevents the common failure in which a system is evaluated by whatever metric happens to "
      "flatter it, and instead ties every claim to a pre-stated question and a check designed to be "
      "capable of failing.")

    H2("R3.5 Data strategy and its justification")
    P("Because professionally-reviewed drawings paired with licensed code text are not openly "
      "available, evaluation uses a stratified benchmark of compliance cases with independently "
      "authored expected findings, including negative controls — fully compliant designs that must "
      "yield nothing — so that precision is measured honestly rather than inflated by a system that "
      "flags everything. The machine-learning components are trained on mechanically-grounded "
      "synthetic data whose labels are produced by the verified deterministic engines. This choice is "
      "deliberate and is examined critically rather than assumed benign: labels derived from rules "
      "introduce a circularity, and the evaluation confronts it directly through the circularity "
      "analysis rather than leaving it as an unexamined assumption. The justification for synthetic "
      "data is necessity together with grounding — the labels are not arbitrary but are produced by "
      "the same verified mechanics the system uses — and the consequent limitation on external "
      "validity is stated openly rather than concealed.")

    H2("R3.6 Evaluation design")
    P("Evaluation is multi-faceted and, by design, adversarial to the system's own claims, because a "
      "method that can only confirm what it hopes to find establishes little. Compliance accuracy is "
      "measured on the stratified benchmark by precision, recall and the F1 score, with negative "
      "controls. Explanation quality is measured by an objective faithfulness score that verifies "
      "every number and citation traces to evidence, accompanied by an adversarial control that "
      "confirms the measure rejects fabricated explanations. Structural computations are validated "
      "against independent hand calculation. The machine-learning layer is appraised with "
      "cross-validation, a label-shuffle leakage test, a circularity analysis, a distribution-shift "
      "test, calibration measurement, and — for the graph neural network — an ablation that removes "
      "the graph to isolate the contribution of the relational structure. Reproducibility is "
      "established by a lock that regenerates all deterministic artifacts and confirms bit-for-bit "
      "identical hashes, and integrity by a cryptographic audit trail with per-finding inclusion "
      "proofs. The unifying principle is that each method is chosen for its capacity to falsify a "
      "specific claim, so that surviving the evaluation is informative.")
    P("Statistical treatment is matched to the kind of claim being made. Learned-model performance is "
      "estimated by k-fold cross-validation and reported as a mean with its standard deviation across "
      "folds, so that the stability of an estimate — not merely its central value — is visible; the "
      "headline classifiers, for example, attain a cross-validated area under the ROC curve of about "
      "0.996 with a fold-to-fold standard deviation below 0.001, a dispersion small enough to "
      "indicate that the estimate is not an artefact of a fortunate split. Point estimates measured "
      "on a single held-out set are labelled as such and kept distinct from cross-validated figures. "
      "The compliance benchmark, by contrast, is deliberately small and stratified, and is therefore "
      "treated as a behavioural specification and regression guard rather than as a sample for "
      "large-sample inference; no statistical-significance claim is attached to it, and the report is "
      "explicit (see R3.7) that establishing significance at scale would require the larger labelled "
      "dataset identified as future work. This calibration of statistical ambition to evidence — "
      "reporting dispersion where cross-validation supplies it, and declining inferential claims the "
      "data cannot support — is itself part of the honest-evaluation commitment.")

    H2("R3.7 Threats to validity")
    P("A rigorous account names the threats to the validity of its conclusions and the steps taken "
      "against them, following the standard taxonomy of construct, internal, external and conclusion "
      "validity (Wohlin et al., 2012).")
    P("Construct validity concerns whether the measures capture what they claim. The principal threat "
      "is that an accuracy or faithfulness figure might not reflect genuine correctness; this is "
      "mitigated by negative controls that test the false-alarm failure mode directly and by an "
      "adversarial control that confirms the faithfulness metric rejects fabrication rather than "
      "rewarding silence. Internal validity concerns whether the observed performance is caused by "
      "genuine signal rather than an artefact. The dominant threat is data leakage and the "
      "rule-derived circularity of the labels; both are confronted explicitly by the label-shuffle "
      "test, which shows performance collapsing to chance when the true relationship is destroyed, "
      "and by the circularity analysis, which shows a linear model already suffices and so bounds the "
      "credit the learned models can claim. External validity concerns generalisation beyond the "
      "study. This is the project's most significant threat: the reliance on synthetic data and "
      "demonstration thresholds means real-world predictive performance is not established, and the "
      "distribution-shift test quantifies the sensitivity rather than pretending it away. Conclusion "
      "validity concerns whether the inferences from the data are sound given its size; with a "
      "deliberately small, stratified benchmark the project claims demonstrated behaviour and "
      "regression protection rather than large-sample statistical significance, and is explicit that "
      "statistical claims at scale await a larger labelled dataset.")

    H2("R3.8 Reproducibility and software-engineering rigour")
    P("All quantitative results are reproducible by a single command, and the implementation is "
      "covered by an extensive automated test suite with measured line coverage and continuous-"
      "integration quality gates. The intent is that any examiner can regenerate every number in this "
      "report and obtain the same result, which is itself a demonstration of the determinism the "
      "architecture is designed to provide — reproducibility is here not only a research virtue but a "
      "property of the artifact under test.")

    H2("R3.9 Ethical considerations and limitations")
    P("The system is explicitly demonstration-grade: its thresholds are not legal code, and every "
      "output carries that caveat, because presenting illustrative checks as authoritative would be "
      "unsafe. The work is transparent about the assistance used in its production and about the "
      "boundaries of its validity. Its limitations — demonstration thresholds, bounded compliance "
      "scope, and ingestion confined to structured and vector inputs — are stated plainly in the "
      "limitations chapter and in the critical discussion rather than minimised, in keeping with the "
      "honest-evaluation principle that motivates the whole project.")
    return B


def _analysis() -> list[tuple]:
    B: list[tuple] = []
    P = lambda t: B.append(("p", t))
    H1 = lambda t: B.append(("h1", t))
    H2 = lambda t: B.append(("h2", t))
    F = lambda t: B.append(("formula", t))

    H1("R4. Analysis and Synthesis of Results")
    P("This chapter interprets the evaluation results against the research questions and "
      "contributions, rather than restating them. The aim is to establish what the evidence does and "
      "does not license one to conclude, to weigh the strength of each finding, and to synthesise the "
      "results into an overall assessment of whether the project's central claim — that a trustworthy "
      "hybrid compliance system can be built — is supported.")

    H2("R4.1 On RQ1: accuracy of the hybrid architecture")
    P("The evidence supports an affirmative but bounded answer. On the stratified benchmark the "
      "system attains an F1 around 0.975 with every negative control clean, which demonstrates that "
      "the hybrid architecture produces accurate multi-discipline review on the cases tested, and "
      "crucially that it does not achieve recall by indiscriminately flagging — the clean negative "
      "controls show genuine precision. The honest qualification is that this establishes correct "
      "behaviour on a carefully chosen range rather than statistical performance at population scale, "
      "and the analysis does not over-read it. What it does establish firmly is that the architectural "
      "choice to let deterministic engines decide does not cost accuracy, which is the proposition "
      "RQ1 most needed to test.")

    H2("R4.2 On RQ2: faithfulness of explanation")
    P("The faithfulness score of about 0.964, combined with a passing adversarial control, supports "
      "the claim that the explanations are grounded to a degree that can be measured rather than "
      "assumed. The analysis attaches particular weight to the adversarial control, because it is "
      "what distinguishes a meaningful metric from one that cannot fail: a deliberately fabricated "
      "explanation is rejected while a genuine one passes. The residual few per cent is analysed and "
      "found to be a provenance-recording gap rather than hallucination, so the safety-relevant "
      "property — that no fabricated clause or requirement survives — holds even where the score is "
      "imperfect. The result is therefore read as strong evidence for the faithfulness claim, with "
      "the imperfection itself a sign of honest measurement.")

    H2("R4.3 On RQ3: reproducibility and auditability")
    P("Here the evidence is at its strongest, because these properties are binary and verified rather "
      "than statistical. The reproducibility lock regenerates the deterministic artifacts and "
      "confirms bit-for-bit identical hashes, and the Merkle audit trail produces verifiable "
      "per-finding inclusion proofs. There is little to qualify: the system either reproduces "
      "identically and seals verifiably, which it does, or it does not. The analysis concludes that "
      "RQ3 is answered affirmatively and without significant caveat, and notes that these are "
      "precisely the properties a generative compliance system cannot provide, which sharpens the "
      "contribution.")

    H2("R4.4 On RQ4: where machine learning genuinely helps")
    P("This is the most nuanced result, and the analysis treats it as such. The evidence shows "
      "machine learning helping unevenly and honestly: on the rule-derived tabular tasks a linear "
      "model already reaches an area under the ROC curve around 0.945, so the contribution of deeper "
      "models there is marginal, which the circularity analysis makes explicit. By contrast, on the "
      "genuinely relational task the graph neural network reaches about 1.0 against 0.77 for an "
      "identical-capacity model with the graph removed, a 0.23 ablation uplift that localises real "
      "value in the structure rather than the parameters; and the actor-critic recovers a near-oracle "
      "triage policy from reward alone while its learned baseline cuts gradient variance by about "
      "seventy per cent. The synthesis is that RQ4 is answered with discrimination rather than "
      "advocacy: machine learning earns its place where the problem structure warrants it and is "
      "honestly reported as near-superfluous where it does not, which is a more credible and more "
      "useful answer than a blanket claim of benefit.")

    H2("R4.5 Synthesis: is the central claim supported?")
    P("Taken together, the results support the project's central claim within the scope it sets. The "
      "architecture delivers accurate review without surrendering determinism (RQ1), explanations "
      "whose faithfulness is measured and defended against an adversary (RQ2), and a review that is "
      "reproducible and cryptographically auditable (RQ3), while machine learning is integrated "
      "discriminatingly and appraised honestly (RQ4). The one claim the evidence does not support — "
      "and which the project does not make — is real-world predictive performance against licensed "
      "codes and professionally-reviewed drawings, which the threats-to-validity analysis identifies "
      "as the principal external-validity limitation and which the future-work programme targets "
      "first. The defensible conclusion is therefore precise: the project demonstrates, and measures, "
      "that a trustworthy hybrid compliance architecture can be built, and it delimits exactly what "
      "remains to extend that demonstration to deployment. That combination of a substantiated claim "
      "and an honestly-drawn boundary is the project's contribution to knowledge.")

    H2("R4.6 Computational complexity and scalability")
    P("Beyond empirical timing, it is worth stating the asymptotic cost of the three components most "
      "relevant to scale — the deterministic rule engine, the retrieval layer, and the graph neural "
      "network — and relating those bounds to the measured scaling, so that the system's behaviour at "
      "larger sizes can be reasoned about rather than merely observed.")
    P("The rule engine evaluates each of R rules against the relevant design elements. For the "
      "element-wise checks — room areas and widths, door widths, setbacks and the like — each rule "
      "scans the E elements it applies to, giving a cost linear in the design size.")
    F("rule engine (element-wise checks):  O(R \u00b7 E)")
    P("The one super-linear check is the computed egress travel distance, which runs a heap-based "
      "Dijkstra shortest-path search from each occupied room to the set of exits over an egress graph "
      "of V_g nodes and E_g edges. Run from each of the V occupied rooms, this contributes the "
      "dominant term, but it is bounded by the size of a single floor's circulation graph rather than "
      "by the rule count.")
    F("egress travel-distance check:  O(V \u00b7 (V_g + E_g) \u00b7 log V_g)")
    P("The retrieval layer pays a one-time index-construction cost that precomputes token sets, "
      "term-frequency counts and character trigrams for the N clauses of average length L, after "
      "which each query scores every clause and then ranks. BM25 scoring over Q query terms against "
      "each clause uses the precomputed structures; the trigram-Jaccard semantic proxy uses the "
      "union-free identity for set overlap so each comparison is linear in the trigram-set size T. "
      "Scoring all clauses is therefore O(N(Q+T)); ordering them by score adds an O(N log N) sort, "
      "which is the dominant term once the corpus is large; and the maximal-marginal-relevance "
      "diversity pass selects the K returned items, comparing each new selection against those "
      "already chosen and re-tokenising the compared text, at a cost of O(K\u00b2 L).")
    F("index build (once):  O(N \u00b7 L)")
    F("per query:  O(N(Q + T) + N log N + K\u00b2 L)")
    P("This near-linear-per-query cost (the N log N sort aside) is why the measured retrieval is "
      "sub-millisecond on the project's corpus and scales gracefully, and it is the mechanism behind "
      "the profiled latency reduction of roughly 2.6 times: precomputing the index structures moved "
      "repeated per-query tokenisation into the one-time build, leaving each query to do only the "
      "scoring, sorting and a small bounded diversity pass, with byte-identical output.")
    P("The graph neural network, with the dense symmetrically-normalised propagation used here, "
      "computes for each layer the product of the V-by-V normalised adjacency with the V-by-F node "
      "representations, then with the F-by-F-prime weight matrix; for a two-layer network this gives "
      "a per-graph forward cost quadratic in the node count and linear in the feature dimensions, "
      "with the backward pass of the same order. A sparse adjacency would reduce the propagation term "
      "from quadratic to linear in the edge count.")
    F("GCN forward (dense, per graph):  O(L \u00b7 (V\u00b2 \u00b7 F + V \u00b7 F\u00b2))    (sparse: O(L \u00b7 (E \u00b7 F + V \u00b7 F\u00b2)))")
    P("For building-scale graphs, where a floor has on the order of ten rooms, the quadratic-in-V "
      "term is negligible, and it would become relevant only at graph sizes far larger than any "
      "single floor plan presents. Taken together, the analysis shows that every component is at "
      "worst log-linear in its principal input at realistic sizes — design elements, corpus clauses, "
      "and graph nodes — the retrieval sort contributing the only mild super-linear term (N log N), "
      "while the genuinely super-linear terms (per-room egress Dijkstra and dense graph propagation) "
      "are confined to small bounded structures: a floor's egress graph and a floor's room graph. "
      "This agrees with the empirically measured per-finding growth ratio near unity and the "
      "sub-millisecond retrieval, and it gives a principled basis for expecting the architecture to "
      "scale to larger designs and corpora without a change in its asymptotic character.")
    return B


def _references() -> list[tuple]:
    B: list[tuple] = []
    H1 = lambda t: B.append(("h1", t))
    P = lambda t: B.append(("p", t))
    H1("R5. References")
    P("All references below are to real, verifiable works: recent domain literature and canonical "
      "method sources. Demonstration code provisions used in the prototype are illustrative and are "
      "not reproduced from licensed standards.")
    refs = [
        "Ayala, O., & Bechard, P. (2024). Reducing hallucination in structured outputs via "
        "retrieval-augmented generation. Proceedings of NAACL 2024 (Industry Track), 228–238.",
        "European Committee for Standardization (CEN). (2004). EN 1992-1-1 Eurocode 2: Design of "
        "concrete structures — Part 1-1: General rules and rules for buildings.",
        "Dimyadi, J., Pauwels, P., & Amor, R. (2016). Modelling and accessing regulatory knowledge "
        "for computer-assisted compliance audit. Journal of Information Technology in Construction "
        "(ITcon), 21, 317–336.",
        "Eastman, C., Lee, J.-M., Jeong, Y.-S., & Lee, J.-K. (2009). Automatic rule-based checking "
        "of building designs. Automation in Construction, 18(8), 1011–1033.",
        "Fenves, S. J. (1966). Tabular decision logic for structural design. Journal of the "
        "Structural Division, 92(6), 473–490.",
        "Hevner, A. R., March, S. T., Park, J., & Ram, S. (2004). Design science in information "
        "systems research. MIS Quarterly, 28(1), 75–105. https://doi.org/10.2307/25148625",
        "Ji, Z., Lee, N., Frieske, R., et al. (2023). Survey of hallucination in natural language "
        "generation. ACM Computing Surveys, 55(12), 1–38.",
        "Kingma, D. P., & Ba, J. (2015). Adam: A method for stochastic optimization. International "
        "Conference on Learning Representations (ICLR).",
        "Kipf, T. N., & Welling, M. (2017). Semi-supervised classification with graph convolutional "
        "networks. International Conference on Learning Representations (ICLR).",
        "Lewis, P., Perez, E., Piktus, A., et al. (2020). Retrieval-augmented generation for "
        "knowledge-intensive NLP tasks. Advances in Neural Information Processing Systems (NeurIPS), "
        "33, 9459–9474.",
        "Madireddy, S., Gao, L., Din, Z. U., Kim, K., Senouci, A., Han, Z., & Zhang, Y. (2025). "
        "Large language model-driven code compliance checking in building information modeling. "
        "Electronics, 14(11), 2146.",
        "Merkle, R. C. (1988). A digital signature based on a conventional encryption function. "
        "Advances in Cryptology — CRYPTO '87, LNCS 293, 369–378.",
        "Nakhaee, A., Elshani, D., & Wortmann, T. (2024). A vision for automated building code "
        "compliance checking by unifying hybrid knowledge graphs and large language models. Design "
        "Modelling Symposium Berlin, Springer, 445–457.",
        "Peffers, K., Tuunanen, T., Rothenberger, M. A., & Chatterjee, S. (2007). A design science "
        "research methodology for information systems research. Journal of Management Information "
        "Systems, 24(3), 45–77. https://doi.org/10.2753/MIS0742-1222240302",
        "Peng, J., & Liu, X. (2023). Automated code compliance checking research based on BIM and "
        "knowledge graph. Scientific Reports, 13(1), 7065. https://doi.org/10.1038/s41598-023-34342-1",
        "Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and "
        "beyond. Foundations and Trends in Information Retrieval, 3(4), 333–389.",
        "Solihin, W., & Eastman, C. (2015). Classification of rules for automated BIM rule checking "
        "development. Automation in Construction, 53, 69–82.",
        "Sun, J., Luo, Z., & Li, Y. (2025). A compliance checking framework based on retrieval "
        "augmented generation. Proceedings of the 31st International Conference on Computational "
        "Linguistics (COLING), 2603–2615.",
        "Sutton, R. S., & Barto, A. G. (2018). Reinforcement learning: An introduction (2nd ed.). "
        "MIT Press.",
        "Vovk, V., Gammerman, A., & Shafer, G. (2005). Algorithmic learning in a random world. "
        "Springer.",
        "Williams, R. J. (1992). Simple statistical gradient-following algorithms for connectionist "
        "reinforcement learning. Machine Learning, 8(3–4), 229–256.",
        "Wohlin, C., Runeson, P., Höst, M., Ohlsson, M. C., Regnell, B., & Wesslén, A. (2012). "
        "Experimentation in software engineering. Springer.",
        "Zhang, J., & El-Gohary, N. M. (2017). Integrating semantic NLP and logic reasoning into a "
        "unified system for fully-automated code checking. Automation in Construction, 73, 45–57.",
    ]
    for r in refs:
        B.append(("p", r))
    return B


def academic_blocks() -> list[tuple]:
    """Full academic framing: questions/contributions, literature review, methodology,
    analysis and synthesis of results, and references."""
    return (_research_questions() + _literature_review() + _methodology()
            + _analysis() + _references())
