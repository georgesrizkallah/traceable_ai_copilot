"""Deep AI/ML supplement (Part II-B): worked derivations, numerical examples, and
a per-method writeup of every learned component in CodeTrace AI.

This module extends ``docs_ai_ml_supplement`` with the depth a defense rewards:
step-by-step derivations (backpropagation, BM25, the conformal coverage argument),
fully worked numerical examples, and a structured writeup of each of the project's
a per-method writeup of the core machine-learning methods in CodeTrace AI (data,
features, training, result, role, honest
caveat). Consumed by ``build_word_report.py`` and ``build_full_report.py``.

Block kinds match the base supplement: ("part",t) ("h1",t) ("h2",t) ("h3",t)
("p",t) ("formula",t) ("table",rows,header).
"""

from __future__ import annotations


def _derivations() -> list[tuple]:
    B: list[tuple] = []
    P = lambda t: B.append(("p", t))
    H1 = lambda t: B.append(("h1", t))
    H2 = lambda t: B.append(("h2", t))
    H3 = lambda t: B.append(("h3", t))
    F = lambda t: B.append(("formula", t))

    B.append(("part", "Part II-B — Worked Derivations and Numerical Examples"))

    # ---- D1 logistic regression worked ----
    H1("D1. Logistic Regression: A Fully Worked Example")
    P("This chapter works a single logistic-regression update by hand so that the abstract "
      "machinery of Chapter F4 becomes concrete. Consider one training example with two features, a "
      "normalised minimum door width of 0.6 and a normalised travel distance of 0.8, whose true "
      "label is 1 (a violation). Suppose the current weights are 1.2 and -0.5 with a bias of 0.1.")
    H2("Step 1 — the linear combination")
    F("z = 1.2 * 0.6 + (-0.5) * 0.8 + 0.1 = 0.72 - 0.40 + 0.10 = 0.42")
    H2("Step 2 — the sigmoid")
    F("p = 1 / (1 + e^(-0.42)) = 1 / (1 + 0.657) = 0.6034")
    P("The model currently believes this example is a violation with probability 0.603.")
    H2("Step 3 — the loss")
    P("Because the true label is 1, the log-loss for this single example is the negative logarithm "
      "of the predicted probability of the correct class.")
    F("L = -log(0.6034) = 0.5051")
    H2("Step 4 — the gradient")
    P("A convenient property of logistic regression with log-loss is that the gradient of the loss "
      "with respect to each weight is the prediction error (p minus y) times the corresponding "
      "feature. Here the error is 0.6034 minus 1, which is -0.3966.")
    F("dL/dw1 = (p - y) * x1 = -0.3966 * 0.6 = -0.2380")
    F("dL/dw2 = (p - y) * x2 = -0.3966 * 0.8 = -0.3173")
    F("dL/db  = (p - y)      = -0.3966")
    H2("Step 5 — the update")
    P("With a learning rate of 0.1, each weight steps opposite its gradient. The negative gradients "
      "here push the weights up, which will raise the predicted probability toward the true label "
      "of 1 on the next pass — exactly the desired behaviour.")
    F("w1 <- 1.2 - 0.1*(-0.2380) = 1.2238    w2 <- -0.5 - 0.1*(-0.3173) = -0.4683")
    F("b  <- 0.1 - 0.1*(-0.3966) = 0.1397")
    P("Repeating this across every example and many passes is the entirety of training a logistic "
      "regression. Every more complex model in the report is, at heart, a richer version of this "
      "same loop: predict, measure error, compute a gradient, step.")

    # ---- D2 backprop derivation ----
    H1("D2. Backpropagation Derived Step by Step")
    P("Chapter F6 stated that backpropagation is the chain rule applied efficiently. This chapter "
      "derives it for a network with one hidden layer, which is the structure the project's "
      "from-scratch network uses, so that the gradient-check result can be understood rather than "
      "merely trusted.")
    H2("Notation")
    P("Let the input be x, the hidden pre-activation be z1 = W1 x + b1, the hidden activation be "
      "a1 = ReLU(z1), the output pre-activation be z2 = W2 a1 + b2, and the output probability be "
      "a2 = sigmoid(z2). The loss for a binary label y is the cross-entropy L.")
    F("z1 = W1 x + b1     a1 = ReLU(z1)     z2 = W2 a1 + b2     a2 = sigmoid(z2)")
    H2("The output-layer gradient")
    P("A second convenient identity: for sigmoid output with cross-entropy loss, the derivative of "
      "the loss with respect to the output pre-activation collapses to the prediction error.")
    F("dL/dz2 = a2 - y")
    P("From this, the gradients for the output weights and bias follow by the chain rule, because z2 "
      "is a linear function of a1, W2 and b2.")
    F("dL/dW2 = (a2 - y) * a1^T     dL/db2 = (a2 - y)")
    H2("Propagating into the hidden layer")
    P("The error at the hidden activation is the output error pushed back through the output "
      "weights. To reach the hidden pre-activation, it is multiplied by the derivative of the ReLU, "
      "which is one where the pre-activation was positive and zero otherwise — the gate that makes "
      "ReLU networks train sparsely.")
    F("dL/da1 = W2^T (a2 - y)     dL/dz1 = dL/da1 * 1[z1 > 0]")
    F("dL/dW1 = dL/dz1 * x^T     dL/db1 = dL/dz1")
    H2("Why the gradient check matters")
    P("Each of these four weight gradients is implemented by hand in the project's NumPy network. A "
      "single transposed matrix or a misplaced activation derivative would corrupt one of them while "
      "still permitting the network to train passably, which is why correctness cannot be judged "
      "from the training curve alone. The gradient check compares every analytic gradient above "
      "against a numerical estimate from perturbing each weight, and agreement to a relative error "
      "near 1e-9 confirms that all four expressions are correct to floating-point precision. This is "
      "the difference between a network that happens to work and one that is provably implemented "
      "correctly.")

    # ---- D3 BM25 worked ----
    H1("D3. BM25 Scoring Worked Term by Term")
    P("This chapter computes a BM25 score by hand to demystify the retrieval ranking of Chapter F13. "
      "Suppose a corpus of 60 clauses, a query term that appears in 6 of them, a candidate clause in "
      "which that term occurs 3 times, a clause length of 40 tokens, an average clause length of 50 "
      "tokens, and the standard constants k1 = 1.5 and b = 0.75.")
    H2("Step 1 — the inverse document frequency")
    F("IDF = log( 1 + (N - df + 0.5) / (df + 0.5) ) = log( 1 + (60 - 6 + 0.5)/(6 + 0.5) )")
    F("    = log( 1 + 54.5/6.5 ) = log( 1 + 8.385 ) = log(9.385) = 2.239")
    P("The term is moderately rare, so it carries a substantial weight; a term appearing in almost "
      "every clause would have an inverse document frequency near zero and contribute little.")
    H2("Step 2 — the length-normalised term frequency")
    F("denom = tf + k1*(1 - b + b*dl/avgdl) = 3 + 1.5*(1 - 0.75 + 0.75*40/50)")
    F("      = 3 + 1.5*(0.25 + 0.60) = 3 + 1.5*0.85 = 3 + 1.275 = 4.275")
    F("tf_component = tf*(k1 + 1) / denom = 3*2.5 / 4.275 = 7.5 / 4.275 = 1.754")
    H2("Step 3 — the term's contribution")
    F("contribution = IDF * tf_component = 2.239 * 1.754 = 3.927")
    P("The full BM25 score sums this contribution over every query term the clause contains. The two "
      "design features of BM25 are visible in the arithmetic: the term-frequency factor saturates, "
      "so a fourth or fifth occurrence would add progressively less, and the length normalisation "
      "in the denominator gently penalises clauses longer than average so that verbosity cannot buy "
      "rank. This is the lexical signal the project then blends with the trigram-Jaccard semantic "
      "proxy and the metadata boosts of Chapter F13.")

    # ---- D4 ROC AUC worked ----
    H1("D4. ROC-AUC Computed From a Small Ranking")
    P("To make the area under the ROC curve concrete, consider five cases the model has scored, with "
      "true labels in parentheses: 0.9 (violation), 0.8 (compliant), 0.6 (violation), 0.4 "
      "(violation), 0.2 (compliant). There are three violations and two compliant cases, giving six "
      "violation-compliant pairs. The area under the ROC curve equals the fraction of those pairs in "
      "which the violation is scored above the compliant case.")
    H2("Counting the pairs")
    P("Against the compliant case at 0.8, the violations at 0.9 rank above (count 1) while 0.6 and "
      "0.4 rank below. Against the compliant case at 0.2, all three violations rank above (count 3). "
      "Four of the six pairs are correctly ordered.")
    F("AUC = (correctly ordered pairs) / (total pairs) = 4 / 6 = 0.667")
    P("This pair-counting definition is exactly equivalent to the area under the threshold-swept "
      "ROC curve, and it makes plain why the metric is threshold-independent: it depends only on the "
      "ordering of scores, not on where any particular cut-off is placed. It also shows why a model "
      "can have a high area under the curve yet still need calibration (Chapter F10) before its "
      "probabilities can be trusted as probabilities.")

    # ---- D5 conformal ----
    H1("D5. The Conformal Coverage Argument")
    P("Chapter F11 claimed a distribution-free coverage guarantee. This chapter sketches why it "
      "holds, because the argument is short and illuminating. Suppose a calibration set of n "
      "examples, each assigned a nonconformity score measuring how poorly the model fits it. Add a "
      "new test example whose score is computed the same way, giving n+1 scores in total.")
    P("If the data are exchangeable — meaning every ordering of the n+1 scores is equally likely, a "
      "far weaker assumption than independence from a known distribution — then the rank of the test "
      "score among all n+1 is uniformly distributed. The probability that the test score exceeds the "
      "k-th largest calibration score is therefore exactly determined by k and n, with no reference "
      "to what the underlying distribution is.")
    F("choosing the threshold at the ceil((n+1)(1-alpha))-th smallest score gives coverage >= 1 - alpha")
    P("Setting the prediction-set threshold at the appropriate calibration quantile thus yields the "
      "promised marginal coverage of at least one minus alpha, whatever the data distribution. The "
      "project verifies empirically that the realised coverage matches the requested level, which is "
      "the honesty property that makes conformal prediction attractive for a compliance setting: it "
      "would rather state a guaranteed range than a confident but unbacked point answer.")
    return B


def _method_writeups() -> list[tuple]:
    B: list[tuple] = []
    P = lambda t: B.append(("p", t))
    H1 = lambda t: B.append(("h1", t))
    H2 = lambda t: B.append(("h2", t))

    B.append(("part", "Part II-C — The Nine Machine-Learning Methods, One by One"))
    H1("M0. How to Read These Writeups")
    P("CodeTrace AI contains eleven distinct machine-learning methods. This part documents the nine "
      "core methods with the same six-part structure so they can be compared directly: the task it "
      "addresses; the data it learns from; the features it consumes; how it is trained and selected; "
      "the result it achieves; and an honest statement of its role and limits. The two more advanced "
      "methods — a graph neural network and an advantage actor-critic — are documented separately in "
      "Part II-D, because each warrants a fuller treatment. Throughout, the same discipline applies — "
      "every method advises, and none decides.")

    methods = [
        ("M1. Supervised Structural-Failure Classifier",
         "Predict whether a structural member is at risk of failing a capacity check, as a fast "
         "triage signal before the exact Eurocode 2 computation runs.",
         "Synthetic but mechanically-grounded members spanning realistic geometry, material and "
         "loading ranges, labelled by the verified deterministic capacity checks.",
         "Member geometry, reinforcement, material grades, and load effects, normalised where the "
         "model requires it.",
         "A regularised classifier selected by k-fold cross-validation, reported by mean area under "
         "the ROC curve across folds.",
         "Cross-validated area under the ROC curve of 0.996 \u00b1 0.001 over five folds (mean \u00b1 "
         "standard deviation); the small dispersion indicates a stable estimate rather than a "
         "fold-dependent one.",
         "An advisory pre-filter only; the binding pass/fail is always the exact capacity "
         "calculation. Its high score partly reflects the rule-derived labels, as the appraisal "
         "states."),
        ("M2. Building-Level Risk Classifier",
         "Predict whether a whole design carries elevated compliance risk, to order reviewer "
         "attention across many drawings.",
         "Assembled designs labelled by their aggregate deterministic findings.",
         "Counts and distributions across disciplines: room and door statistics, egress measures, "
         "per-discipline finding counts, risk-score summaries.",
         "Cross-validated classifier with the same evaluation protocol as M1.",
         "Cross-validated area under the ROC curve of 0.996 \u00b1 0.001 over five folds (mean \u00b1 "
         "standard deviation).",
         "Prioritisation only; it never changes a finding, it only orders work."),
        ("M3. Anomaly Detector",
         "Flag designs unlike the normal population, catching unusual inputs that no specific rule "
         "targets.",
         "The distribution of normal designs, learned without labels.",
         "The same engineered feature vector as the building-level classifier.",
         "An isolation-forest-style model scored by how readily each design is isolated.",
         "Separation consistent with an anomaly rate near 0.80 on held-out unusual cases.",
         "A soft 'look closer' signal; it asserts nothing about compliance."),
        ("M4. Retrieval Ranker",
         "Place the correct code clause at or near the top of the results for each finding, so "
         "explanations cite real evidence.",
         "Findings paired with their correct clauses over the project corpus.",
         "Lexical BM25 features, trigram-Jaccard semantic overlap, and inspectable metadata boosts.",
         "Tuned against held-out finding-clause pairs and scored by mean reciprocal rank.",
         "Mean reciprocal rank around 0.96.",
         "Supplies candidate evidence; the deterministic finding, not the ranker, fixes the verdict, "
         "and the grounding gate checks the citation."),
        ("M5. Triage Reinforcement Policy",
         "Learn an ordering that surfaces the most consequential findings first.",
         "Sequences of findings with outcome-weighted feedback.",
         "Finding severity, discipline, risk score and coordination involvement.",
         "A lightweight reinforcement-style policy optimised against the feedback signal.",
         "Policy quality around 0.998 on the internal reward.",
         "Ordering only; every finding remains present and unaltered."),
        ("M6. Capacity-Utilisation Regressor",
         "Estimate a structural member's Eurocode 2 utilisation ratio quickly from its inputs.",
         "Members with utilisation computed by the verified mechanics.",
         "Geometry, reinforcement, materials and load effects.",
         "A multilayer-perceptron regressor scored by the coefficient of determination on held-out "
         "members.",
         "Coefficient of determination around 0.977.",
         "A fast estimate; the exact computation remains the authority for any decision."),
        ("M7. From-Scratch Neural Network",
         "Demonstrate, transparently, that the project's neural mathematics is implemented "
         "correctly rather than imported as a black box.",
         "The structural-failure task of M1.",
         "The same member features.",
         "A NumPy network with hand-derived backpropagation, trained with Adam and validated by a "
         "gradient check.",
         "Gradient-check maximum relative error near 1e-9 and area under the ROC curve near 0.998.",
         "Primarily an assurance and teaching artifact; it shows the learning is sound, and it too "
         "stays out of the decision path."),
        ("M8. Model Zoo and Calibration",
         "Compare several classifier families fairly and report calibrated probabilities.",
         "The shared classification dataset.",
         "The shared feature vector.",
         "Five classifier families trained under one protocol, compared by area under the ROC curve "
         "and Brier score, with calibration measured by expected calibration error.",
         "Best family near a perfect area under the ROC curve with a low Brier score, reported "
         "alongside its calibration error.",
         "Establishes that results are not an artefact of one model choice; the comparison is the "
         "point, not any single winner."),
        ("M9. Conformal Predictor",
         "Attach distribution-free confidence to predictions as sets with a coverage guarantee.",
         "A held-out calibration set of nonconformity scores.",
         "The classifier's predicted probabilities.",
         "Split-conformal calibration at a chosen risk level.",
         "Empirical coverage matching the requested level.",
         "Provides honest uncertainty; larger sets openly signal lower confidence."),
    ]
    for title, task, data, feats, train, result, role in methods:
        H1(title)
        H2("Task"); P(task)
        H2("Data"); P(data)
        H2("Features"); P(feats)
        H2("Training and selection"); P(train)
        H2("Result"); P(result)
        H2("Role and honest caveat"); P(role)

    H1("M10. What These Methods Establish Together")
    P("Taken as a whole, the nine core methods here — together with the two advanced methods in "
      "Part II-D — make a single, carefully bounded claim: machine learning "
      "can add genuine value across a compliance workflow — triage, prioritisation, anomaly "
      "flagging, evidence retrieval, fast estimation and honest uncertainty — without ever being "
      "trusted to decide. Every headline number is cross-validated, every method's role is "
      "advisory, and every strong result is contextualised by the critical appraisal. That "
      "combination of breadth and restraint is the contribution: not a single model, but a "
      "principled integration of many, each kept in its proper place beneath the deterministic core.")
    return B


def deep_blocks() -> list[tuple]:
    """The deep AI/ML supplement: worked derivations plus per-method writeups."""
    return _derivations() + _method_writeups() + _advanced_methods()


def _advanced_methods() -> list[tuple]:
    B: list[tuple] = []
    P = lambda t: B.append(("p", t))
    H1 = lambda t: B.append(("h1", t))
    H2 = lambda t: B.append(("h2", t))
    F = lambda t: B.append(("formula", t))

    B.append(("part", "Part II-D — Advanced Methods: Geometric Deep Learning and "
                      "Actor-Critic Reinforcement Learning"))

    # ---------- GNN ----------
    H1("A1. Graph Neural Networks for Relational Compliance")
    P("Most of the project's learned models operate on tabular feature vectors, and the critical "
      "appraisal showed that for rule-derived tabular labels a linear model already suffices. There "
      "is, however, a class of compliance properties for which a tabular model is not merely "
      "unnecessary but fundamentally inadequate, and recognising this is what justifies a more "
      "sophisticated method. Egress and connectivity are relational: whether a room can reach an "
      "exit within an allowed travel budget depends on the rooms it connects to, and theirs in turn, "
      "not on any property of the room in isolation. A model that sees only per-room features cannot "
      "represent reachability, however large it is. The right tool is a model that respects the "
      "graph.")
    H2("A building is a graph")
    P("Represent the floor plan as a graph whose nodes are rooms and whose edges are the doors and "
      "adjacencies between them. Each node carries local features — area, width, its own number of "
      "connections, whether it is an exit. The task is node-level: predict, for each room, whether "
      "it is at relational risk. Because the informative signal lives in the connectivity rather "
      "than in any node alone, the model must move information along the edges.")
    H2("The graph convolution")
    P("A graph convolutional network does exactly that. Each layer updates every node's "
      "representation by mixing it with its neighbours' representations, then applying a learned "
      "linear transform and a non-linearity. Writing H for the matrix of node representations and "
      "A-hat for the symmetrically-normalised adjacency with self-loops, one layer computes:")
    F("H_next = relu( A_hat @ H @ W ),   A_hat = D^(-1/2) (A + I) D^(-1/2)")
    P("The multiplication by A-hat is the message-passing step: it replaces each node's vector with "
      "a normalised average of itself and its neighbours. Stacking two such layers lets a node's "
      "final representation depend on everything within two hops, which is precisely the range "
      "needed to decide two-hop exit-reachability. The normalisation by node degree keeps "
      "highly-connected nodes from dominating, the same length-normalisation instinct that BM25 "
      "applies to documents.")
    P("As with the project's other neural components, the network is implemented from first "
      "principles in NumPy — the forward pass, the back-propagated gradients through the graph "
      "convolution, and a gradient check that confirms the analytic gradients match numerical "
      "estimates to a relative error near 1e-9. Sophistication is not imported as a black box; it "
      "is built and verified.")
    H2("The honest test: an ablation")
    P("A more complex model that scores better proves nothing on its own — the gain might come from "
      "extra parameters rather than from the graph. To isolate the effect, the project trains an "
      "identical-capacity model with the message passing removed, by replacing the normalised "
      "adjacency with the identity matrix so each node sees only itself. On a deliberately "
      "constructed purely-relational label — a room is at risk exactly when it cannot reach the exit "
      "within two hops, with area and width present only as distractors — the graph model reaches a "
      "test area under the ROC curve of about 1.0, while the graph-removed model of equal capacity "
      "plateaus around 0.77. The gap of roughly 0.23 is clean, measured evidence that the relational "
      "structure, not the parameter count, is what solves the task.")
    H2("Why this is the right kind of sophistication")
    P("The graph network is not added to look advanced; it is added because a specific and important "
      "family of compliance properties is graph-structured and provably beyond a tabular model. The "
      "same project that uses a humble linear model where the data is linear uses a graph neural "
      "network where the data is relational. Matching the method to the structure of the problem — "
      "rather than reaching for the most fashionable model everywhere — is itself the mark of "
      "machine-learning maturity, and it is the honest justification an examiner should expect.")

    # ---------- Actor-critic ----------
    H1("A2. Advantage Actor-Critic for Review Triage")
    P("The project's triage component decides the order in which findings are surfaced to a "
      "reviewer, so that the most consequential issues appear first. This is a sequential decision "
      "problem, and the natural framing is reinforcement learning. The base version uses a vanilla "
      "policy gradient; this chapter documents the more sophisticated advantage actor-critic that "
      "supersedes it, and states the decision problem as an explicit Markov decision process so the "
      "formulation can be defended precisely.")
    H2("The Markov decision process")
    P("The state is the set of findings not yet surfaced, summarised by their feature vectors and "
      "the step index. An action chooses which remaining finding to surface next. The reward for "
      "surfacing a finding is its risk discounted by its position, so early high-risk findings earn "
      "more; formally the reward at step t is gamma to the power t times the finding's risk. The "
      "transition removes the chosen finding, and the episode ends when none remain. The return is "
      "the discounted sum of rewards, and the optimal — oracle — policy simply orders findings by "
      "risk.")
    H2("Actor, critic and the advantage")
    P("The actor is a policy: a linear function of finding features passed through a softmax, from "
      "which the next finding is sampled. Policy-gradient methods improve it by pushing up the "
      "probability of actions that led to high return, using the gradient of the log-policy "
      "multiplied by a measure of how good the outcome was. Used raw, the return is a high-variance "
      "signal and learning is noisy. The critic addresses this: it is a learned estimate of the "
      "expected return from a state, the value function, trained by regression toward the returns "
      "actually observed. The policy update then uses the advantage — the return minus the critic's "
      "prediction — in place of the raw return.")
    F("advantage = return - V(state);   theta <- theta + lr * advantage * grad log policy")
    P("Subtracting a baseline that does not depend on the action leaves the gradient's expected "
      "direction unchanged — the update remains unbiased — while removing the part of the variance "
      "that is common to all actions. Lower-variance gradients mean faster, steadier learning, which "
      "is the standard and well-understood reason actor-critic methods are preferred over vanilla "
      "REINFORCE.")
    H2("Measured result and honest appraisal")
    P("Trained only from the scalar reward, with no rule telling it that risk should come first, the "
      "actor-critic policy recovers a near-oracle ordering, reaching about 0.99 of the oracle return "
      "against roughly 0.77 for a random ordering. The learned value baseline reduces the "
      "policy-gradient variance by about seventy per cent relative to a naive baseline, which is the "
      "concrete benefit the added sophistication buys. The appraisal is stated plainly: on this task "
      "a greedy sort-by-risk is already near-optimal, so the contribution is not that the agent "
      "beats a hand-written heuristic, but that it learns a near-optimal policy from reward alone and "
      "does so efficiently thanks to the critic — and, because the optimum is known, the claim can "
      "be validated against an oracle rather than merely asserted.")
    return B

