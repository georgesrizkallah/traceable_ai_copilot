"""Critical discussion, design rationale and reflective commentary.

This module recasts the project's hardest defensible points as flowing scholarly
commentary rather than an explicit question-and-answer list. Each section is a
short dissertation on one consequential design decision: what was done, how it was
implemented, why it was chosen over the alternatives, and what its limitations are.
The voice is reflective and analytical throughout, so that a reader sees the
author's command of every aspect of the work — its motivations, its mechanics and
its honest boundaries — without the scaffolding of posed questions. Consumed by
``build_word_report.py`` (and the PDF builder) and rendered as its own part.

Block kinds: ("part",t) ("h1",t) ("h2",t) ("p",t) ("formula",t) ("table",rows,header).
"""

from __future__ import annotations


def _disc_part1() -> list[tuple]:
    B: list[tuple] = []
    P = lambda t: B.append(("p", t))
    H1 = lambda t: B.append(("h1", t))
    F = lambda t: B.append(("formula", t))

    B.append(("part", "Part III — Critical Discussion, Design Rationale and Reflective Commentary"))

    P("This part is a critical discussion of the decisions that shape CodeTrace AI. Where the "
      "earlier parts describe what the system is and how its components work, this part explains "
      "why each consequential choice was made, how it was implemented, what alternatives were "
      "weighed, and where the honest limits lie. It is written reflectively, as a graduate author "
      "accounting for the work, because the strength of a project of this kind rests not only on "
      "what was built but on the clarity of reasoning behind it. The discussion is organised into "
      "four strands: the central thesis and architecture; the machine-learning and deep-learning "
      "methods; the evaluation and its honesty; and the engineering, scholarship and the boundaries "
      "of what is claimed. Throughout, limitations are named and reasoned through rather than "
      "minimised, on the principle that an account which confronts its own weaknesses is more "
      "credible than one that conceals them.")

    # ---------------- Strand A: thesis & architecture ----------------
    B.append(("part", "Strand A — The Central Thesis and Architecture"))

    H1("On the circularity of rule-derived labels and where the contribution actually lies")
    P("The most serious challenge to the project's machine-learning claims is one I raised against "
      "the work myself, because confronting it directly is the only honest way to establish what the "
      "contribution is and is not. The supervised models are trained on labels that the "
      "deterministic engine generates, so there is a circularity: a model that perfectly reproduced "
      "those labels would have discovered nothing the rules did not already encode. I do not hide "
      "this. The circularity analysis in the critical-appraisal chapter shows that a simple linear "
      "model already attains an area under the ROC curve of roughly 0.945 on the classification "
      "task, precisely because the decision boundary is close to linear when the labels come from "
      "threshold rules. I report that finding as a limitation, not a triumph.")
    P("The contribution therefore deliberately does not rest on the predictive accuracy of the "
      "rule-derived classifiers. It rests on three things the circularity does not touch. The first "
      "is the architecture itself: the demonstration that a compliance system can confine all "
      "decisions to deterministic engines and still gain explanatory and triage value from learning, "
      "with measurable guarantees of determinism, citation integrity and auditability that neither a "
      "pure rule system nor a generative one provides. The second is the methodological honesty: the "
      "project builds the very tests — label-shuffle, circularity, distribution-shift — that expose "
      "the circularity, which is itself a contribution to how such systems should be evaluated. The "
      "third is the set of components where no circularity exists at all: the retrieval ranker learns "
      "from finding-to-clause relevance rather than rule labels; the faithfulness measure evaluates "
      "generated text against evidence; and the graph neural network learns a relational property — "
      "exit-reachability — that the per-room rules do not express in the node features. My claim is "
      "about trustworthy integration, not about beating the rules at their own game, and stating that "
      "boundary precisely is part of the claim.")

    H1("Why a neural network is included even though a linear model suffices on the tabular task")
    P("It would be easy to present the from-scratch neural network as the source of the project's "
      "accuracy, and it would be dishonest, so I am explicit that on the tabular classification task "
      "it is very nearly superfluous. The network reaches an area under the ROC curve around 0.998, "
      "a marginal gain over the linear baseline that does not justify the added complexity on that "
      "task alone. I include it for two reasons that have nothing to do with squeezing out accuracy. "
      "The first is assurance and understanding: the network is implemented entirely from first "
      "principles in NumPy, with hand-derived back-propagation verified by a gradient check to a "
      "relative error near 1e-9, which demonstrates that I understand the mathematics I use rather "
      "than importing it as a black box.")
    P("The second reason is that deep learning is applied where it is genuinely warranted elsewhere "
      "in the system. The graph neural network addresses a relational problem that no linear or "
      "tabular model can represent, and there the depth is not superfluous but necessary. The "
      "principle I follow throughout is to use the simplest model the data permits and to reserve "
      "sophistication for the structure that demands it; including a neural network on the linear "
      "task and reporting honestly that it barely helps is an expression of that principle, not a "
      "contradiction of it. A reader should take more assurance from a project that knows when its "
      "complexity is unnecessary than from one that claims benefit everywhere.")

    H1("Why triage and prioritisation do not make the model a decision-maker")
    P("A fair objection to the claim that the model never decides is that triage shapes what a "
      "reviewer sees first, and attention is consequential. I take the objection seriously, and the "
      "design answers it through a distinction with real teeth: between influencing attention and "
      "determining outcome. The triage agent changes the order in which findings are presented; it "
      "cannot create, suppress, alter or downgrade a finding. Every finding the deterministic engine "
      "produces is present in the output, with its full evidence, regardless of how the agent ranks "
      "it. A reviewer who reads to the bottom of the list sees exactly what they would have seen "
      "under any other ordering, so the agent affects efficiency, not the set of issues that exist.")
    P("The residual worry — that a tired reviewer might miss a low-ranked but important finding — is "
      "addressed by the reward design and bounded by the architecture. The reward surfaces "
      "high-severity findings early, so the agent's incentive is aligned with not burying serious "
      "issues; and because the judgment of whether something is a violation is never the agent's to "
      "make, a mis-ranking degrades convenience rather than correctness. This is precisely why I "
      "insisted on the separation: it bounds the worst case of every learned component to a loss of "
      "efficiency, never a loss of soundness. The verdict, the cited clause and the computed values "
      "are fixed before the agent runs at all.")

    H1("Why determinism, not flexibility, is the binding constraint in this domain")
    P("A reasonable person might ask why I privilege determinism when a probabilistic system would be "
      "more flexible and, in some respects, more capable. My answer turns on what compliance review "
      "is for. An engineer who stamps a design is accountable for it, and accountability requires "
      "that the basis of a judgment be inspectable and stable. A probabilistic system that returns a "
      "slightly different answer on each run, or whose reasoning is an opaque weight matrix, cannot "
      "supply that basis: it cannot be audited, it cannot be reproduced in a dispute, and it cannot "
      "be defended clause by clause. In this domain flexibility is not the binding constraint; "
      "trustworthiness is.")
    P("My resolution is not to reject probabilistic methods but to place them where their flexibility "
      "is an asset and their unpredictability is harmless. Learning triages, estimates, flags "
      "anomalies and ranks evidence — tasks where an occasionally imperfect answer costs only "
      "efficiency. Deterministic computation decides — where an answer that varied or could not be "
      "explained would be unacceptable. The result is a system more capable than a pure rule engine, "
      "because it adds the learned conveniences, and more trustworthy than a pure probabilistic "
      "system, because it never lets a probabilistic component determine an outcome. The flexibility "
      "one might want is present; I simply keep it out of the decision.")

    # ---------------- Strand B: ML/DL methods ----------------
    B.append(("part", "Strand B — The Machine-Learning and Deep-Learning Methods"))

    H1("On the graph network's near-perfect score and why it is expected rather than suspicious")
    P("A test area under the ROC curve of 1.0 should make any careful reader suspicious of "
      "overfitting or leakage, and I share that instinct, which is why I report the result only "
      "alongside the evidence that explains it. The task is deliberately constructed to be perfectly "
      "solvable by a model that can propagate information along the graph: a room is labelled at risk "
      "exactly when it cannot reach the exit within two hops. For a two-layer graph convolutional "
      "network, two-hop reachability is precisely the quantity the two propagation steps compute, so "
      "a correctly-trained network should solve it essentially perfectly. A score near 1.0 is the "
      "expected outcome of a model matched to the structure of the task, not a symptom of leakage.")
    P("My proof that it is not leakage or mere capacity is the ablation. An identical-capacity model "
      "with the graph removed — the normalised adjacency replaced by the identity, so each node sees "
      "only itself — reaches only about 0.77 on the same data. If the perfect score came from leaked "
      "features or excess parameters, the graph-removed model would score similarly; it does not, and "
      "the 0.23 gap localises the signal precisely in the message passing. I am careful to frame this "
      "as a controlled demonstration on a constructed relational task, intended to isolate and prove "
      "the value of graph structure, not as a claim that real-world egress checking is solved at 1.0 "
      "accuracy. Framed that way, the perfect score is informative rather than suspicious.")

    H1("Why the controlled relational experiment is sound rather than rigged")
    P("Because I designed both the relational label and the distractor features, it is fair to ask "
      "whether the experiment is rigged so the graph model must win. My answer is that the design is "
      "the point of a controlled experiment, not a flaw in it. To answer the scientific question — "
      "does graph structure carry signal a non-graph model cannot capture? — one must construct a "
      "setting where the answer is knowable, which means a label whose information lives in the "
      "topology and features that do not encode it. This is the standard logic of an ablation: hold "
      "capacity, optimiser, data and training fixed, vary only the factor under test, and measure the "
      "effect. The design ensures the question is answerable, not that the answer is predetermined.")
    P("What would make it rigged is if the conclusion did not generalise beyond the constructed case, "
      "so I am careful to scope the claim correctly. The experiment proves a specific, true "
      "proposition: when a compliance property is genuinely relational, a graph model can represent "
      "it and a per-node model cannot, by a large and measurable margin. It does not claim that every "
      "compliance task is relational, nor that the graph network would dominate on the tabular tasks; "
      "indeed I show the opposite there, where a linear model suffices. The controlled experiment "
      "establishes that the method is justified for the relational sub-problem that genuinely arises "
      "in egress and connectivity, which is exactly the bounded claim I make for it.")

    H1("The correctness of the from-scratch back-propagation, and how it was verified")
    P("Because I implemented the neural network's learning by hand, I should be able to account for "
      "its gradients in full. The network has one hidden layer: an input is multiplied by the first "
      "weight matrix and bias to give a pre-activation, a rectified-linear activation is applied, the "
      "result is multiplied by the second weight matrix and bias, and a sigmoid produces a "
      "probability. Training minimises the binary cross-entropy loss by gradient descent, and "
      "back-propagation computes the gradient of that loss with respect to every weight by the chain "
      "rule. Two identities make the derivation clean: for a sigmoid output with cross-entropy loss "
      "the gradient at the output pre-activation is the prediction minus the label, and the "
      "rectified-linear unit passes gradient through where its input was positive and blocks it "
      "elsewhere.")
    F("dL/dz2 = a2 - y   ;   dL/dW2 = a1^T (a2 - y)   ;   dL/dz1 = [W2 (a2 - y)] * 1[z1 > 0]")
    P("I do not ask the reader to trust the derivation because it looks right, because a subtle "
      "transposition or a misplaced activation derivative can corrupt one gradient while the network "
      "still trains tolerably. The assurance comes from the gradient check. Each analytic gradient is "
      "compared against a numerical estimate obtained by perturbing the corresponding weight up and "
      "down and measuring the change in loss; agreement to a relative error on the order of 1e-9 — "
      "effectively floating-point exact — confirms that the hand-derived gradients match the true "
      "ones. That check runs as part of the test suite, so the correctness of the learning "
      "mathematics is verified mechanically on every run rather than asserted once.")

    H1("Why reinforcement learning is used when a greedy heuristic is near-optimal")
    P("On the triage task a greedy sort-by-risk is already near-optimal, and I state plainly that the "
      "learned agent does not beat it; if the only goal were a good ordering, one would write the "
      "heuristic and stop. The reinforcement-learning formulation answers a more general question: "
      "whether a good policy can be learned from a scalar reward alone, with no rule encoding that "
      "risk should come first. The agent recovers a near-oracle ordering — about 0.99 of the optimal "
      "discounted return against roughly 0.77 for random — purely from reward, which shows the "
      "approach would still work where the optimal ordering is unknown in advance and no clean "
      "heuristic exists.")
    P("Two further points carry the methodological value. Because the optimum here is known, the "
      "learned policy can be validated against an oracle, which is exactly why this task is a sound "
      "test-bed: I can confirm the learning works before trusting it where the optimum is unknown. "
      "And the advance from vanilla policy gradient to an advantage actor-critic is itself the "
      "capability being demonstrated — the learned value baseline reduces the gradient variance by "
      "about seventy per cent, the standard and measurable reason actor-critic is preferred over "
      "vanilla REINFORCE. The honest summary is that the greedy heuristic wins on this particular "
      "problem, which I say, while the reinforcement-learning method shows a capability that "
      "generalises beyond it.")

    H1("The conformal coverage guarantee and the assumption it rests on")
    P("When I attach distribution-free confidence to predictions, I should be able to say exactly "
      "what that guarantee is and what it assumes. Conformal prediction converts a model's scores "
      "into prediction sets that carry a guarantee: for a chosen error level alpha, the true label "
      "lies in the predicted set at least 1 minus alpha of the time, on average, without assuming the "
      "data follow any particular distribution. The mechanism scores how unusual each calibration "
      "example is under the model, takes the appropriate quantile of those nonconformity scores, and "
      "builds the prediction set for a new input from every label whose score falls below that "
      "threshold; larger sets honestly signal greater uncertainty.")
    P("The guarantee rests on one assumption — exchangeability, meaning the joint distribution of the "
      "calibration and test scores is invariant to their ordering, a weaker condition than "
      "independence from a known distribution. In my evaluation, where calibration and test cases are "
      "drawn from the same generated population, exchangeability holds and the empirical coverage "
      "matches the requested level, which the system verifies. The honest caveat is the one that "
      "applies to the whole project: under a genuine shift to real-world drawings that differ "
      "systematically from the calibration set, exchangeability would be violated and the guarantee "
      "would weaken, which is exactly why I also run an explicit distribution-shift test and report "
      "the resulting degradation rather than presenting the conformal guarantee as unconditional.")

    H1("How the faithfulness metric differs from accuracy and resists gaming")
    P("It is worth being precise about what the faithfulness metric measures, because it is easily "
      "confused with accuracy. Accuracy asks whether the compliance verdict is correct; faithfulness "
      "asks whether the explanation of that verdict is fully supported by the cited evidence — "
      "whether every clause referenced resolves to a real provision and every number in the "
      "explanation traces to the finding's evidence or the cited clause. A system can be perfectly "
      "accurate and unfaithful if it justifies a correct verdict with a fabricated citation, which is "
      "the failure mode that makes generative explanations dangerous here, so the two metrics are "
      "complementary and both are necessary.")
    P("The obvious way to game such a metric is to say very little, and I guard against it with the "
      "adversarial control. A deliberately fabricated explanation, citing a non-existent clause and "
      "inventing a numeric requirement, is fed to the checker, which must reject it, while a genuine "
      "explanation must pass; both outcomes hold, which shows the metric has teeth rather than "
      "rewarding silence. I acknowledge that faithfulness alone would not penalise an unhelpfully "
      "sparse explanation, which is exactly why I report it beside accuracy and coverage rather than "
      "as a sole figure of merit: together they reward explanations that are correct, complete and "
      "grounded, and no one of them can be satisfied by gaming the others.")

    H1("Why classical retrieval was chosen over learned neural embeddings")
    P("My retrieval layer uses BM25 with a character-trigram Jaccard proxy rather than learned neural "
      "embeddings, and I chose this deliberately on grounds that matter more here than fashion. BM25 "
      "with a lightweight semantic proxy is transparent, deterministic and dependency-light: every "
      "score can be explained term by term, the same query returns the same ranking every time, and "
      "the system carries no large model whose behaviour is opaque. In a project whose whole thesis "
      "is traceability and determinism, a retrieval layer whose decisions can be inspected and "
      "reproduced is consistent with the design, whereas a heavy neural retriever would import "
      "exactly the opacity I am trying to avoid.")
    P("I do not claim neural retrieval is inferior in general; on large, paraphrase-heavy corpora "
      "dense embeddings typically retrieve better, and the honest position is that a production "
      "deployment with a large licensed corpus would likely benefit from a hybrid that adds a dense "
      "retriever. The mean reciprocal rank of about 0.96 on my corpus shows the lexical-plus-proxy "
      "approach is strong enough for the demonstration, and I deliberately isolated retrieval behind "
      "an interface so the ranker can be upgraded without disturbing the determinism guarantees "
      "elsewhere. The method is chosen for transparency now, with a clear and honest upgrade path "
      "later.")
    return B


def _disc_part2() -> list[tuple]:
    B: list[tuple] = []
    P = lambda t: B.append(("p", t))
    H1 = lambda t: B.append(("h1", t))
    F = lambda t: B.append(("formula", t))

    # ---------------- Strand C: evaluation & honesty ----------------
    B.append(("part", "Strand C — The Evaluation and Its Honesty"))

    H1("On the size of the benchmark and what it can and cannot establish")
    P("My benchmark contains twenty-five cases, and I am careful not to overstate what so small a "
      "sample supports; treating it as if it yielded tight confidence intervals would be dishonest. "
      "What the benchmark is designed to do is different. It is a stratified, expert-authored test "
      "set covering easy, medium and hard cases across disciplines, with negative controls — fully "
      "compliant designs that must yield no findings — so that precision is measured honestly rather "
      "than inflated by a system that flags everything. Its value is as a controlled, inspectable "
      "specification of expected behaviour, not as a population sample for statistical inference.")
    P("Several design choices compensate for the size. The negative controls directly test the most "
      "dangerous failure mode, false alarms on clean designs, and the system passes all of them. The "
      "faithfulness evaluation runs over several hundred individual explanations, a much larger unit "
      "of analysis than the case count suggests. The machine-learning metrics are cross-validated "
      "over far larger synthetic datasets. And every result is reproducible, so the benchmark "
      "functions as a regression specification that anyone can re-run. My honest framing is that it "
      "demonstrates correct behaviour on a carefully chosen range of cases and guards against "
      "regressions, and that establishing statistical performance at scale would require the labelled "
      "real-world dataset I identify as the project's principal future requirement.")

    H1("On training and evaluating with synthetic data, and the transfer question")
    P("The most significant limitation on the external validity of my results is that the learned "
      "components were trained and evaluated largely on synthetic data, and I treat this as the "
      "central caveat rather than a detail. The deterministic engines do not depend on training data "
      "and operate identically on any conforming input, real or synthetic, so the compliance logic "
      "itself is not a transfer risk; the transfer question concerns the learned components and the "
      "ingestion of messy real-world files. I chose synthetic data deliberately, because "
      "professionally-reviewed drawings paired with licensed code text are not openly available, and "
      "I grounded it mechanically — its labels come from the verified engines, not from arbitrary "
      "assignment.")
    P("The honest answer is that full transfer is not yet demonstrated and cannot be without real "
      "data, but I do three things to bound the risk. I run a distribution-shift test that evaluates "
      "the models on a deliberately altered distribution and report the realistic degradation, so "
      "sensitivity to shift is quantified rather than ignored. I confine the learned components to "
      "advisory roles, so a transfer failure degrades convenience, not correctness — the "
      "deterministic decision is unaffected. And I identify, as the central item of future work, the "
      "acquisition of licensed code text and reviewer-labelled drawings, which I frame throughout as "
      "the real remaining barrier to production use. The contribution is the architecture and its "
      "guarantees, which are demonstrated to hold; the claim about real-world predictive performance "
      "I deliberately leave open.")

    H1("Data leakage, and the evidence that the results are not an artefact of it")
    P("Strong reported numbers ought to raise the suspicion of data leakage, so I built the means to "
      "test for it rather than asking to be taken on trust. Leakage occurs when a feature available "
      "at training time encodes information that would not legitimately be available when the model "
      "is applied — most often because the feature is a proxy for the label itself — producing "
      "excellent numbers that collapse in deployment. The way I demonstrate its absence is the "
      "label-shuffle test. I randomly permute the labels, which destroys any genuine relationship "
      "between features and outcome while leaving any leaked structure intact, and retrain.")
    P("If performance held up under shuffling, a leaked shortcut would be implicated; instead it "
      "collapses from an area under the ROC curve around 0.96 on real labels to about 0.50 — chance — "
      "on shuffled labels. That collapse is the signature of a model learning genuine signal rather "
      "than exploiting a leak, because when the real relationship is destroyed there is nothing left "
      "for it to exploit. I include this test in the appraisal precisely so that the strong numbers "
      "can be trusted on evidence rather than on assertion, which is the standard I hold the whole "
      "evaluation to.")

    H1("Why the faithfulness score is reported below one, and what the residual failures are")
    P("My faithfulness score is 0.964 rather than 1.0, and I prefer to report and explain the "
      "shortfall than to tune it away. On inspection, the roughly four per cent of explanations not "
      "scored as fully grounded are cases where the explanation surfaces a genuinely-computed value "
      "that is correct but is not stored in that particular finding's own evidence field — a "
      "traceability gap in where the value is recorded, not a fabrication. No fabricated clause or "
      "invented requirement passes the checker, which the adversarial control confirms by "
      "construction.")
    P("Whether this should worry a reader depends on distinguishing the two kinds of imperfection, "
      "and that distinction is the reassuring part. A hallucination — an unsupported or invented "
      "claim — is the dangerous failure, and its measured rate is effectively zero because the "
      "adversarial control demonstrates the checker rejects it. The residual few per cent is a "
      "reporting-completeness issue: a true value whose provenance the system did not attach to the "
      "right finding. I report the imperfect score honestly because a perfect faithfulness figure "
      "would itself invite the question of whether the metric was real; 0.964 with a working "
      "adversarial control is more credible than a frictionless perfect score, and the nature of the "
      "residual failures means the safety-relevant property — no fabrications — holds.")

    H1("A first-principles derivation of the Eurocode 2 flexural capacity")
    P("The structural verdict is the part of the system where I must be able to show that I "
      "understand the mechanics rather than merely having coded a formula, so I set out the flexural "
      "derivation from first principles. Consider a singly-reinforced rectangular section in bending "
      "at the ultimate limit state. The design assumes the concrete reaches its design compressive "
      "strength over a simplified rectangular stress block and the tension steel yields. Force "
      "equilibrium requires the compressive force in the concrete to balance the tensile force in the "
      "steel: the concrete compressive force is the design concrete strength times the width times "
      "the depth of the stress block, and the steel tensile force is the steel design strength times "
      "the area of reinforcement. Equating them gives the depth of the stress block.")
    F("F_c = eta f_cd b (lambda x) ;  F_s = f_yd A_s ;  equate -> lambda x = (f_yd A_s)/(eta f_cd b)")
    P("The moment of resistance is then the tensile force multiplied by the lever arm between the "
      "centroids of the compressive and tensile forces, which is the effective depth minus half the "
      "stress-block depth. Substituting yields the resisting moment, compared against the design "
      "moment to obtain the utilisation ratio.")
    F("M_Rd = f_yd A_s (d - (lambda x)/2)   ;   utilisation = M_Ed / M_Rd")
    P("My engine implements exactly this reasoning with the Eurocode 2 partial factors and "
      "stress-block parameters, and the worked result for the demonstration section — a resisting "
      "moment of approximately 247.6 kNm — was checked by independent hand calculation and matches. "
      "Being able to derive it here matters because it shows the structural verdict is not a learned "
      "estimate or an opaque library call but a transparent mechanics computation whose every step "
      "can be reproduced on paper, which is what makes it defensible as the basis of a compliance "
      "decision.")

    H1("How the structural engine was validated, and against what")
    P("Having a structural engine produce numbers is not the same as knowing they are right, so it "
      "is worth setting out how I validated it. I computed a set of representative cases — flexure, "
      "shear, deflection, crack width, anchorage, column and punching checks — both by the engine and "
      "by independent hand calculation following the Eurocode 2 procedures, and confirmed the numbers "
      "agree to within rounding. The flexural case is documented end to end so the agreement can be "
      "inspected: the engine's resisting moment matches the hand-derived value of about 247.6 kNm. "
      "The calculations are also encoded as automated tests, so any future change that broke the "
      "agreement would fail the suite immediately.")
    P("The deeper question — how I know the engine, and not the hand check, is correct — is answered "
      "by the structure of the evidence. The hand calculation follows the standard's stated procedure "
      "step by step and is reproducible by any reviewer who knows Eurocode 2, so it is not a private "
      "oracle but a public method. Agreement between an independent application of the published "
      "procedure and the engine is strong evidence that both implement the standard correctly, "
      "because two independent derivations agreeing on a non-trivial number is unlikely unless both "
      "are right. The honest limit is that this validates conformance to the engine's implemented "
      "subset of Eurocode 2, not the entire standard, which is consistent with the scope I set.")

    # ---------------- Strand D: engineering, scholarship, claims ----------------
    B.append(("part", "Strand D — Engineering, Scholarship and the Boundaries of the Claims"))

    H1("How the approach differs from recent language-model compliance systems")
    P("The recent literature on language-model-driven compliance checking is more advanced than my "
      "work in one specific dimension — those systems use large language models to interpret "
      "unstructured regulatory text directly, which I deliberately do not attempt — and I credit them "
      "for it. The material difference lies in where the language model sits relative to the "
      "decision. In the systems I cite, the model is in the decision path: it interprets requirements "
      "and contributes to the compliance judgment, which is what makes them flexible but also what "
      "exposes them to hallucination in the verdict itself. Their mitigations, such as retrieval "
      "augmentation and self-checking, reduce hallucination but cannot eliminate it or make the "
      "system deterministic.")
    P("My work inverts the relationship: the language model is removed from the decision entirely and "
      "confined to restating evidence that deterministic engines and retrieval have already "
      "established, behind a grounding gate. The consequence is a different and complementary set of "
      "properties — determinism, citation integrity, reproducibility and a cryptographic audit trail "
      "— that those systems do not provide and, given their architecture, cannot. So the honest "
      "comparison is not that one approach is uniformly superior: the language-model-driven systems "
      "are stronger at interpreting raw code text, and mine is stronger at guaranteeing that its "
      "output is trustworthy. My contribution is to occupy the trustworthiness corner of that "
      "trade-off that the recent literature has largely left open.")

    H1("Why a cryptographic audit trail belongs in a design-review tool")
    P("A cryptographic audit trail might look like over-engineering for a design-review tool, so it "
      "is worth explaining the concrete question it answers: can one prove, after the fact, that a "
      "particular finding was part of a particular review and has not been altered since? A Merkle "
      "tree provides this efficiently. Each finding is hashed, the hashes are combined pairwise up to "
      "a single root hash, and that root is signed. Any later change to any finding changes its hash "
      "and therefore the root, so tampering is detectable; and the tree structure lets a single "
      "finding's membership be proven with a short inclusion proof rather than by rehashing the "
      "entire review.")
    P("Whether this is worthwhile depends on whether integrity matters in the workflow, and in "
      "regulated design review it does. A compliance record may be revisited in a dispute, an "
      "insurance claim or a post-incident investigation, where the ability to demonstrate that the "
      "record is exactly what was produced at review time — neither edited nor selectively presented "
      "— has real value. The mechanism is standard cryptographic practice, not novelty for its own "
      "sake, and it is cheap to compute. I include it because it completes the project's central "
      "claim: a review that is not only correct and explained but also verifiable, a property "
      "generative compliance tools cannot offer and that a serious deployment in a liability-bearing "
      "context would eventually require.")

    H1("The system's greatest weakness, stated plainly")
    P("If asked for the single greatest weakness of the system, I would not reach for a flattering "
      "one. It is external validity: the system has been built and evaluated without licensed code "
      "text or professionally-reviewed real-world drawings, so its compliance scope uses illustrative "
      "demonstration thresholds rather than adopted provisions, and its learned components have not "
      "been validated against the messy, varied reality of production drawings. Every other "
      "limitation is secondary to this one. It is why I call the project a research prototype, and "
      "why its central item of future work is data acquisition rather than further algorithms.")
    P("This weakness does not undermine the work because I scoped the contribution to what can be "
      "demonstrated without that data. The architecture, the guarantees of determinism and "
      "auditability, the faithfulness methodology, the critical appraisal of machine learning and the "
      "structural mechanics all hold regardless of the code corpus used; swapping demonstration "
      "thresholds for licensed provisions changes the numbers the engine checks against, not the "
      "architecture that checks them. I therefore make a bounded, defensible claim about how to build "
      "a trustworthy compliance system, and I am explicit that demonstrating real-world predictive "
      "performance is the next phase, not a claim I already make.")

    H1("The research contribution as distinct from the engineering effort")
    P("A capstone is judged on a contribution, not merely on effort, so I should distinguish the two "
      "clearly. The engineering here is substantial, but the contribution I claim is conceptual and "
      "methodological. Conceptually, I contribute an architecture for trustworthy AI in a "
      "safety-relevant workflow: the strict subordination of all learned and generative components to "
      "deterministic decision-making, combined with grounded explanation, measured faithfulness and "
      "cryptographic auditability. This is a specific, defensible answer to a question the compliance "
      "literature has largely left open — how to gain the explanatory benefits of modern AI without "
      "surrendering the determinism and verifiability a regulated decision requires.")
    P("Methodologically, I contribute a template for the honest evaluation of machine learning in "
      "such systems: label-shuffle leakage tests, circularity analysis, distribution-shift stress "
      "tests, an ablation that isolates the contribution of a sophisticated model, and an adversarial "
      "control for an anti-hallucination metric. These techniques are not individually novel, but "
      "their assembly into a disciplined appraisal that actively seeks to falsify the system's own "
      "claims is itself a contribution, and one transferable to other applications of AI in "
      "engineering. The contribution, in short, is not a new algorithm but a principled and "
      "critically-evaluated way to integrate existing ones where trust is the binding constraint.")

    H1("Why demonstration thresholds do not reduce the system to a toy")
    P("It is tempting to dismiss a system whose thresholds are illustrative as a toy, and I want to "
      "explain why that inference does not follow. The thresholds are parameters; the system is the "
      "machinery that ingests a design, applies parameterised checks, retrieves and cites the "
      "governing provision, computes verified structural capacity, coordinates across disciplines, "
      "explains each finding faithfully, and seals the result into an auditable record. None of that "
      "machinery depends on the particular numerical values used, and I externalised the rule "
      "definitions in data precisely so that adopted provisions can replace the demonstration values "
      "without touching the engine.")
    P("Labelling the thresholds as illustrative is therefore an act of integrity, not a confession of "
      "triviality. Presenting demonstration values as if they were adopted legal provisions would be "
      "the genuinely unsafe choice, because a user might rely on them. I instead demonstrate the "
      "complete architecture on representative values and state plainly that production use requires "
      "licensing the real provisions. The analogy is to a structural-analysis framework demonstrated "
      "on example load cases: the example loads are not the contribution, the analysis framework is, "
      "and no one calls such a framework a toy because its demonstration uses illustrative inputs.")

    H1("How the architecture would scale to real codes across jurisdictions")
    P("Scaling to a real code with thousands of provisions across jurisdictions has a computational "
      "dimension and a content dimension, and I separate them honestly. Computationally, the "
      "architecture is built to scale: rules are data-driven and externalised, the rule profiles "
      "already demonstrate multiple jurisdictions selecting different provision sets, the retrieval "
      "index is engineered for sub-millisecond lookups with near-linear growth, and an incremental, "
      "content-addressed cache means that editing one part of a design re-checks only the affected "
      "portion. My measured performance work — including a profiled speed-up that left output "
      "byte-identical — shows the engine handles growth in findings and corpus size gracefully.")
    P("The content dimension is the real challenge, and it is not primarily technical. Encoding "
      "thousands of provisions accurately, keeping them current as codes are revised, and managing "
      "the differences and conflicts between jurisdictions is a substantial, ongoing expert "
      "undertaking — the same bottleneck the literature identifies for all rule-based systems. My "
      "response is architectural: a rule domain-specific language and lifecycle tooling so that "
      "provisions can be authored, validated and versioned systematically rather than hard-coded. "
      "This does not make the content problem disappear, but it makes it tractable and auditable, and "
      "I am candid that scaling the content is a programme of work requiring licensed sources and "
      "domain experts, not something the prototype claims to have solved.")

    H1("What a further two years of work would and would not pursue")
    P("If I had another two years and full resources, my priorities would follow directly from the "
      "stated weaknesses, and notably none of them is to add more models. The first and dominant "
      "priority would be data: license real code provisions for one or more jurisdictions and "
      "assemble a corpus of professionally-reviewed drawings with expert compliance labels, which "
      "would convert the system from a demonstrated architecture into a validated product and replace "
      "every demonstration threshold with an adopted one. The second would be real-drawing ingestion, "
      "including robust handling of raster and inconsistent inputs, which is currently out of scope. "
      "The third would be a formal user study with practising reviewers to measure whether the "
      "explanations and triage genuinely improve review speed and error-catching, since usefulness to "
      "a human is ultimately an empirical question.")
    P("Only after those would further modelling be warranted, and then only where evaluation showed "
      "it justified — a dense neural retriever once a large licensed corpus existed, perhaps, or an "
      "expanded graph model if real layouts exhibited the relational structure my controlled "
      "experiment anticipates. Setting the priorities this way is itself part of my account of the "
      "work: my judgment is that the remaining gaps are matters of data, validation and "
      "human-factors evidence, not of algorithmic sophistication, and a credible research plan "
      "reflects that ordering rather than reaching reflexively for more complex models.")

    H1("What 'trustworthy AI' means here, and the extent to which it is achieved")
    P("I use the phrase trustworthy AI in a specific, testable sense rather than as a slogan, and I "
      "should be held to that sense. A system is trustworthy to the degree that its outputs are "
      "reliable, explainable, verifiable and honest about their own limits — that the same input "
      "yields the same output, that every conclusion can be traced to evidence a human can check, "
      "that the record can be proven intact after the fact, and that the system does not assert more "
      "than it can support. Each of these is operationalised in the project: determinism is verified "
      "by a bit-for-bit reproducibility lock; explainability by cited clauses and transparent "
      "computations; verifiability by the cryptographic audit trail; and honesty by the faithfulness "
      "metric with its adversarial control and by the critical appraisal that publishes the system's "
      "own weaknesses.")
    P("Whether I have achieved it must be answered at the right scope. Within the demonstrated "
      "system, the trustworthiness properties hold and are measured: the review is deterministic, "
      "grounded, auditable and appraised. What I have not achieved, and do not claim, is "
      "trustworthiness in deployment against real codes and drawings, which awaits the data and "
      "validation described above. My defensible claim is therefore precise: I demonstrate an "
      "architecture that makes trustworthiness measurable and achieve it on the prototype, and I "
      "identify exactly what remains to extend that achievement to production. Claiming more would "
      "violate the very honesty the system is built to embody, and claiming less would understate "
      "what the architecture and its evaluation have actually established.")
    return B


def critical_discussion_blocks() -> list[tuple]:
    """The full critical discussion / design-rationale commentary."""
    return _disc_part1() + _disc_part2()
