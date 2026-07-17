"""Comprehensive AI/ML foundations supplement for the technical report (Word).

This module returns a long, pedagogically-structured content stream that explains
the artificial-intelligence and machine-learning foundations of CodeTrace AI from
first principles, and ties every concept to where and how it is actually used in
the product. It is consumed by ``build_word_report.py`` and rendered as Part II of
the Word document, turning the report into a self-contained teaching text on the
AI/ML basis of the system.

Block kinds: ("part", title), ("h1", text), ("h2", text), ("h3", text),
("p", text), ("formula", text), ("table", rows, header).
"""

from __future__ import annotations


def _part1() -> list[tuple]:
    B: list[tuple] = []
    P = lambda t: B.append(("p", t))
    H1 = lambda t: B.append(("h1", t))
    H2 = lambda t: B.append(("h2", t))
    H3 = lambda t: B.append(("h3", t))
    F = lambda t: B.append(("formula", t))

    B.append(("part", "Part II — Artificial Intelligence and Machine Learning Foundations: "
                      "From the Ground Up"))

    # ------------------------------------------------------------------ F1
    H1("F1. Purpose, Scope and How to Read This Part")
    P("Part I documented what CodeTrace AI does and how its components fit together. Part II "
      "explains the artificial-intelligence and machine-learning ideas the system rests on, "
      "starting from first principles and building up to the exact methods used in the product. "
      "It is written so that a reader who has never trained a model can follow the reasoning, and "
      "so that an examiner can trace every learned component back to the concept that justifies it.")
    P("The guiding philosophy of the whole system shapes how machine learning is used here, so it "
      "is worth stating before any mathematics. In a safety-relevant domain such as building-code "
      "compliance, a prediction is only useful if it can be trusted, and trust requires three "
      "properties that ordinary machine-learning systems do not guarantee: the same input must "
      "produce the same output every time; the output must be explainable in terms of evidence a "
      "human can check; and the system must never assert something it cannot support. For that "
      "reason, in CodeTrace AI the learned models never decide whether a design passes or fails. "
      "The deterministic engines decide. The machine-learning layer exists to triage, to "
      "prioritise, to estimate, to retrieve and to flag — always as advice that a human or a "
      "deterministic check can override. Part II repeatedly returns to this distinction because it "
      "is the single most important design decision in the project.")
    P("Each chapter follows the same pattern: first the concept in plain language; then the "
      "minimum mathematics needed to make it precise; then the specific place it appears in "
      "CodeTrace AI, with the measured result the system actually achieves. A consolidated "
      "glossary closes the part.")

    # ------------------------------------------------------------------ F2
    H1("F2. What Machine Learning Is")
    H2("Programs that learn from data rather than from rules")
    P("Conventional software encodes a human's rules directly: if a door is narrower than the "
      "required width, report a violation. Machine learning takes the opposite route. Instead of "
      "writing the rule, the engineer collects examples — inputs paired with the correct answer — "
      "and an algorithm searches for a function that reproduces those answers and, crucially, "
      "generalises to inputs it has never seen. The deterministic rule engines in CodeTrace AI are "
      "the first kind of software. The machine-learning layer is the second. Understanding why the "
      "project uses both, and keeps them strictly separated, is the central theme of this part.")
    P("Formally, supervised learning seeks a function f that maps an input vector x to an output y, "
      "given a training set of pairs (x, y). The algorithm does not memorise the pairs; it adjusts "
      "the parameters of f to minimise a measure of error, called the loss, across the training "
      "set, subject to the hope that low error on training data implies low error on future data. "
      "That hope is called generalisation, and most of the discipline of machine learning is about "
      "making it justified rather than wishful.")
    H2("Three paradigms")
    P("Supervised learning, used most in this project, learns from labelled examples: each design "
      "or finding comes with a known outcome, and the model learns to predict it. Unsupervised "
      "learning has no labels; it finds structure — clusters, densities, outliers — in the data "
      "itself, and the project uses it for anomaly detection, to flag designs unlike anything seen "
      "before. Reinforcement learning learns a policy by trial and feedback rather than from fixed "
      "labels; the project uses a small reinforcement-style component to learn a triage ordering "
      "that surfaces the most consequential findings first. All three appear in the system, and "
      "each is introduced in its own chapter below.")
    H2("Generalisation, overfitting and the bias-variance trade-off")
    P("A model that is too simple cannot capture the real pattern and errs systematically; this is "
      "bias. A model that is too flexible chases noise in the training data and fails on new data; "
      "this is variance, and the failure mode is called overfitting. The art is to choose a model "
      "whose complexity matches the signal in the data. This trade-off explains a finding the "
      "project reports honestly: because the compliance labels come from threshold rules, the true "
      "pattern is close to linear, so a simple linear model already does very well and a large "
      "neural network adds little. That is not a weakness to hide; it is the bias-variance "
      "trade-off telling the truth about the data.")
    H2("The train / validation / test discipline")
    P("To estimate generalisation honestly, data is split into three roles. The training set fits "
      "the model. The validation set tunes choices the training process cannot make for itself, "
      "such as how complex the model should be. The test set, untouched until the very end, gives "
      "an unbiased estimate of performance on unseen data. Violating this separation — letting any "
      "information from the test set leak into training — produces optimistic numbers that collapse "
      "in the real world. CodeTrace AI guards this boundary deliberately, and Chapter F16 describes "
      "the leakage tests that prove the guard holds.")

    # ------------------------------------------------------------------ F3
    H1("F3. Data, Features and Representation")
    H2("From a design to a vector of numbers")
    P("A model cannot consume a floor plan directly; it consumes a feature vector — an ordered list "
      "of numbers that describe the design. Turning raw input into informative numbers is feature "
      "engineering, and it often matters more than the choice of model. In CodeTrace AI the feature "
      "extractor converts a design and its findings into quantities such as counts of rooms and "
      "doors, the minimum and mean door width, the fraction of rooms below an area threshold, the "
      "longest egress travel distance, the number of disciplines with open findings, and the "
      "distribution of risk scores. Each is a deliberate, inspectable measurement, not an opaque "
      "embedding, which keeps the learned layer as transparent as the rest of the system.")
    H2("Normalisation and why scale matters")
    P("Features measured on different scales — a width in metres near one, a travel distance in "
      "tens of metres, a count in the hundreds — can distort models that are sensitive to "
      "magnitude. Normalisation rescales features to comparable ranges so that no feature dominates "
      "merely because its units are large. Tree-based models are largely immune to this, while "
      "linear models and neural networks benefit from it; the project applies standard scaling "
      "where the model requires it.")
    H2("Leakage: the cardinal sin of feature design")
    P("Data leakage occurs when a feature secretly encodes the answer — for example, including a "
      "value that is only known because the outcome is already known. A model trained on a leaked "
      "feature appears excellent and fails completely in deployment, because the leaked information "
      "is unavailable when it matters. Much of the critical appraisal in Chapter F16 is devoted to "
      "demonstrating that the project's strong numbers are not the product of leakage, using a "
      "label-shuffle test that deliberately destroys the signal and confirms performance collapses "
      "to chance, exactly as it must when no leakage is present.")

    # ------------------------------------------------------------------ F4
    H1("F4. Linear Models and Logistic Regression")
    H2("The simplest useful classifier")
    P("Logistic regression is the workhorse of binary classification and the right place to begin, "
      "because every later model can be understood as a relaxation of its assumptions. It computes "
      "a weighted sum of the features plus a bias, then squashes that sum into a probability between "
      "zero and one with the logistic, or sigmoid, function.")
    F("z = w1 x1 + w2 x2 + ... + wn xn + b        p = sigmoid(z) = 1 / (1 + e^(-z))")
    P("The weights express how strongly each feature pushes the prediction toward the positive "
      "class; the bias sets the baseline. Because the sigmoid is monotonic, the decision boundary — "
      "the set of inputs where the predicted probability is one half — is a straight line (in two "
      "dimensions) or a flat hyperplane (in many), which is why logistic regression is called a "
      "linear model.")
    H2("Training: the log-loss and gradient descent")
    P("Training chooses the weights that make the predicted probabilities match the observed labels "
      "as closely as possible. The error measure is the logarithmic loss, also called binary "
      "cross-entropy, which punishes confident wrong answers severely and rewards confident correct "
      "ones.")
    F("L = -(1/N) * sum over examples of [ y log p + (1 - y) log (1 - p) ]")
    P("Minimising this loss has no closed-form solution, so the weights are found by gradient "
      "descent: compute the gradient of the loss with respect to each weight (the direction of "
      "steepest increase), then take a small step in the opposite direction, and repeat. The step "
      "size is the learning rate. Gradient descent is the engine beneath almost every model in this "
      "report, from logistic regression to the from-scratch neural network of Chapter F6.")
    F("w  <-  w  -  (learning rate) * gradient of L with respect to w")
    H2("Regularisation")
    P("Left unchecked, a model can grow large weights that fit noise. Regularisation adds a penalty "
      "on weight magnitude to the loss, discouraging needless complexity and improving "
      "generalisation; the common forms are the sum of squared weights (L2, or ridge) and the sum "
      "of absolute weights (L1, or lasso, which also drives some weights exactly to zero and so "
      "performs feature selection). Regularisation is one of the simplest expressions of the "
      "bias-variance trade-off from Chapter F2.")
    H2("Where it appears in CodeTrace AI")
    P("A regularised linear classifier is one member of the project's model comparison, and it is "
      "the centrepiece of the circularity analysis: precisely because the compliance labels derive "
      "from linear threshold rules, logistic regression already achieves a cross-validated area "
      "under the ROC curve around 0.945, and the system reports this openly to contextualise the "
      "marginal gains of more complex models.")

    # ------------------------------------------------------------------ F5
    H1("F5. Decision Trees, Random Forests and Gradient Boosting")
    H2("Learning rules by splitting")
    P("A decision tree learns a hierarchy of yes/no questions about the features. Each internal "
      "node splits the data on a single feature and threshold; each leaf assigns an outcome. The "
      "tree is grown greedily: at every node the algorithm chooses the split that most reduces "
      "impurity — a measure of how mixed the classes are. Two common impurity measures are the Gini "
      "index and the entropy.")
    F("Gini = 1 - sum of (class proportion)^2        Entropy = - sum of p log p")
    P("Trees are attractive because they are interpretable and need no feature scaling, but a single "
      "deep tree overfits badly: it can carve the training data into pure leaves that describe noise. "
      "The cure is to combine many trees.")
    H2("Bagging and random forests")
    P("A random forest trains many trees, each on a bootstrap resample of the data and each "
      "considering only a random subset of features at every split, then averages their votes. "
      "Averaging many noisy but roughly unbiased trees reduces variance dramatically — the same "
      "principle as polling many independent opinions. This is called bagging, short for bootstrap "
      "aggregating.")
    H2("Boosting and histogram gradient boosting")
    P("Boosting takes a different route: instead of training trees independently and averaging, it "
      "trains them in sequence, each new tree correcting the errors the ensemble has made so far. "
      "Gradient boosting frames this precisely — each tree is fitted to the negative gradient of "
      "the loss, so the ensemble performs gradient descent in function space. Modern implementations "
      "such as histogram-based gradient boosting bin each feature into a small number of buckets, "
      "which makes training fast and memory-light while preserving accuracy. In the project's model "
      "zoo, histogram gradient boosting is the strongest classifier, reaching an area under the ROC "
      "curve near one with a very low Brier score — though, as the critical appraisal stresses, "
      "this partly reflects the rule-derived nature of the labels rather than a hard learning "
      "problem.")

    # ------------------------------------------------------------------ F6
    H1("F6. Neural Networks From First Principles")
    H2("From a neuron to a network")
    P("A neural network generalises logistic regression by stacking many of its units into layers "
      "and inserting non-linear functions between them, which lets the network represent "
      "relationships a single linear boundary cannot. A single artificial neuron computes a weighted "
      "sum of its inputs plus a bias and applies an activation function; a layer is a row of such "
      "neurons; a network is a stack of layers, where each layer's outputs are the next layer's "
      "inputs. The project implements such a network twice: once through a standard library, and "
      "once entirely from scratch in NumPy, specifically so that every step can be inspected and "
      "verified rather than trusted as a black box.")
    H2("Activation functions and why non-linearity matters")
    P("Without a non-linear activation between layers, any stack of linear layers collapses "
      "algebraically into a single linear layer, and the network gains nothing from depth. The "
      "activation supplies the non-linearity. The rectified linear unit, which passes positive "
      "values unchanged and zeroes negatives, is the common choice for hidden layers because it is "
      "cheap and trains well; the sigmoid of Chapter F4 is used at the output of a binary "
      "classifier to produce a probability.")
    F("ReLU(z) = max(0, z)        sigmoid(z) = 1 / (1 + e^(-z))")
    H2("Forward propagation")
    P("Producing a prediction is a forward pass: the input vector is multiplied by the first layer's "
      "weight matrix, the bias is added, the activation is applied, and the result is fed to the "
      "next layer, repeating until the output layer emits a probability. Every operation is a matrix "
      "multiplication followed by an element-wise function, which is why neural networks are "
      "expressed and accelerated with linear algebra.")
    H2("The loss surface and backpropagation")
    P("Training again minimises a loss — cross-entropy for classification — by gradient descent, but "
      "now the loss depends on the weights of every layer through a long chain of compositions. "
      "Backpropagation is the efficient application of the calculus chain rule that computes the "
      "gradient of the loss with respect to every weight in a single backward sweep through the "
      "network. Conceptually, the error at the output is propagated backwards, each layer "
      "distributing blame to its weights in proportion to their contribution. Backpropagation is "
      "not a separate algorithm from gradient descent; it is the method for obtaining the gradients "
      "that gradient descent then uses.")
    H2("Optimisers: stochastic gradient descent and Adam")
    P("Computing the gradient on the entire dataset at every step is wasteful, so stochastic "
      "gradient descent estimates it from small random batches, trading a little noise for far more "
      "updates. Adam, the optimiser the project uses, improves on this by maintaining running "
      "averages of both the gradient and its square for each weight, which adapts the effective "
      "step size per parameter and makes training robust without delicate hand-tuning of the "
      "learning rate.")
    H2("The gradient check: proving the mathematics is right")
    P("A from-scratch network is only trustworthy if its hand-derived gradients are correct, and a "
      "subtle error in backpropagation can still produce a network that trains tolerably while being "
      "wrong. The gradient check catches this. It compares each analytic gradient against a "
      "numerical estimate obtained by perturbing a weight slightly up and down and measuring the "
      "change in loss.")
    F("numerical gradient ~ ( L(w + eps) - L(w - eps) ) / (2 * eps)")
    P("If the analytic and numerical gradients agree to within a tiny relative error, the "
      "backpropagation is implemented correctly. The project's from-scratch network passes this "
      "check with a maximum relative error on the order of 1e-9 — effectively floating-point exact "
      "— which is the strongest possible evidence that the network's learning mathematics is sound "
      "rather than merely plausible. It also achieves an area under the ROC curve near 0.998 on its "
      "task, while the critical appraisal keeps that number in honest perspective.")
    return B


def _part2() -> list[tuple]:
    B: list[tuple] = []
    P = lambda t: B.append(("p", t))
    H1 = lambda t: B.append(("h1", t))
    H2 = lambda t: B.append(("h2", t))
    H3 = lambda t: B.append(("h3", t))
    F = lambda t: B.append(("formula", t))

    # ------------------------------------------------------------------ F7
    H1("F7. Regression and Capacity Prediction")
    H2("Predicting a number rather than a class")
    P("Classification predicts a category; regression predicts a continuous quantity. The simplest "
      "form, linear regression, fits a straight-line relationship between features and a numeric "
      "target by minimising the mean squared error between predictions and truth. A neural network "
      "with a single linear output neuron — a multilayer perceptron regressor — extends this to "
      "non-linear relationships using the same forward-pass and backpropagation machinery of "
      "Chapter F6, with mean squared error in place of cross-entropy.")
    H2("How regression is scored: the coefficient of determination")
    P("Regression quality is summarised by the coefficient of determination, written R squared, "
      "which measures the fraction of the variance in the target that the model explains. A value "
      "of one is perfect prediction; zero means the model does no better than always predicting the "
      "average; negative values mean it does worse than that baseline.")
    F("R^2 = 1 - (sum of squared residuals) / (sum of squared deviations from the mean)")
    P("Examining the residuals — the differences between predicted and actual values — reveals "
      "whether errors are small and unbiased or whether the model systematically mispredicts in "
      "some region, which a single summary number can hide.")
    H2("Where it appears in CodeTrace AI")
    P("The project trains a regression model to predict the Eurocode 2 utilisation ratio of a "
      "structural member — how close it is to its capacity limit — directly from its geometry and "
      "loading, achieving a coefficient of determination around 0.977. This is a deliberately "
      "illustrative surrogate: it shows that a learned estimator can approximate the verified "
      "mechanics quickly, but the actual pass or fail decision is always taken by the exact "
      "Eurocode 2 computation, never by the surrogate. The regression is a fast advisory estimate; "
      "the deterministic calculation is the authority.")

    # ------------------------------------------------------------------ F8
    H1("F8. Unsupervised Learning and Anomaly Detection")
    H2("Finding structure without labels")
    P("Unsupervised learning works on inputs alone, with no target to predict. Its tasks include "
      "clustering, which groups similar examples, and density estimation, which models where data "
      "concentrates. The application most relevant to compliance is anomaly detection: recognising "
      "a design that is unlike anything in the normal population, and therefore deserving of extra "
      "scrutiny, even if no specific rule has fired.")
    H2("Isolation forests")
    P("The project uses an isolation-forest-style approach. Its insight is elegant: anomalies are "
      "few and different, so if one repeatedly partitions the data with random splits, an anomalous "
      "point becomes isolated in its own region after very few splits, while a normal point, "
      "surrounded by many neighbours, takes many splits to isolate. The average number of splits "
      "needed to isolate a point — its path length in the random trees — becomes an anomaly score: "
      "short paths mean anomalous. Unlike methods that must model what normal looks like, this "
      "directly exploits the rarity and difference of anomalies, which makes it fast and effective "
      "in many dimensions.")
    H2("Where it appears in CodeTrace AI")
    P("Anomaly detection gives the system a way to say 'this design is unusual' as a soft signal "
      "alongside the hard, rule-based findings, helping a reviewer notice designs that merit a "
      "second look. As with every learned component, it advises; it does not adjudicate.")

    # ------------------------------------------------------------------ F9
    H1("F9. Measuring Performance Honestly")
    H2("The confusion matrix and its rates")
    P("For a binary classifier, every prediction falls into one of four cells: true positives and "
      "true negatives are correct; false positives are false alarms; false negatives are missed "
      "detections. In compliance, the two errors are not equal — a missed violation (false "
      "negative) is usually far more serious than a false alarm (false positive) — so a single "
      "accuracy figure is inadequate and can be actively misleading.")
    H2("Precision, recall and the F1 score")
    P("Precision asks: of the items the model flagged, how many were truly violations? Recall asks: "
      "of the true violations, how many did the model catch? There is usually a tension between "
      "them, and the F1 score is their harmonic mean, a single number that rewards a balance of the "
      "two.")
    F("Precision = TP / (TP + FP)    Recall = TP / (TP + FN)    F1 = 2*P*R / (P + R)")
    P("The project's benchmark reports all three, and deliberately includes negative-control cases "
      "— fully compliant designs that must produce no findings — so that precision is measured "
      "honestly. A system can trivially achieve perfect recall by flagging everything; only the "
      "negative controls reveal whether it also has precision. The expanded benchmark attains an F1 "
      "around 0.975 with every negative control clean.")
    H2("The ROC curve and the area under it")
    P("A classifier usually outputs a probability, and a threshold converts it to a decision. "
      "Sweeping the threshold from strict to lenient traces the receiver operating characteristic "
      "curve, which plots the true-positive rate against the false-positive rate. The area under "
      "this curve summarises performance across all thresholds at once and has a clean "
      "interpretation: it is the probability that the model ranks a randomly chosen true violation "
      "above a randomly chosen compliant case. One half is random guessing; one is perfect ranking. "
      "Because it is threshold-independent, the area under the ROC curve is the project's primary "
      "classification metric.")
    H2("Cross-validation")
    P("Estimating performance from a single train/test split is noisy: a lucky or unlucky split "
      "misleads. K-fold cross-validation divides the data into k parts, trains on k minus one and "
      "tests on the held-out part, rotates through all k choices, and averages. The result is a more "
      "stable estimate with an indication of its variability. All of the project's headline "
      "classification numbers are cross-validated rather than reported from one split.")

    # ------------------------------------------------------------------ F10
    H1("F10. Probability Calibration")
    H2("Being right about being uncertain")
    P("A model can rank cases well yet still report misleading probabilities — saying ninety per "
      "cent confident when it is right only seventy per cent of the time. Calibration is the "
      "property that predicted probabilities match observed frequencies: among all the cases a "
      "well-calibrated model calls seventy per cent likely, about seventy per cent should indeed be "
      "positive. In a decision-support tool this matters as much as ranking, because a human acts "
      "differently on a confident finding than on a marginal one and must be able to trust the "
      "stated confidence.")
    H2("Measuring and improving calibration")
    P("Calibration is visualised with a reliability diagram, which plots predicted probability "
      "against observed frequency, and summarised by the expected calibration error, the average "
      "gap between the two across probability bands. The Brier score combines calibration and "
      "accuracy into one mean-squared-error of probabilities. When a model is miscalibrated, "
      "post-hoc methods such as Platt scaling (fitting a logistic function to the scores) or "
      "isotonic regression (fitting a monotonic step function) can correct it without retraining. "
      "The project measures the expected calibration error of its models and reports it as part of "
      "the critical appraisal rather than presenting ranking metrics alone.")

    # ------------------------------------------------------------------ F11
    H1("F11. Conformal Prediction: Guarantees Without Distributional Assumptions")
    H2("From a point prediction to a set with a coverage promise")
    P("Most models output a single answer with, at best, a probability attached. Conformal "
      "prediction instead outputs a set of answers with a mathematical guarantee: if one chooses a "
      "target coverage of, say, ninety per cent, the true answer will lie in the predicted set at "
      "least ninety per cent of the time, on average, and this holds without assuming the data "
      "follows any particular distribution. The only requirement is exchangeability — that the order "
      "of the data carries no information — which is far weaker than the assumptions most guarantees "
      "demand.")
    H2("How it works")
    P("The method scores how unusual each calibration example is under the model, using a "
      "nonconformity score such as one minus the predicted probability of the true class. The "
      "appropriate quantile of these scores on held-out calibration data becomes a threshold; for a "
      "new input, the prediction set contains every label whose nonconformity falls below that "
      "threshold. Larger sets honestly signal greater uncertainty; singletons signal confidence. "
      "The project verifies that its conformal layer achieves empirical coverage matching the "
      "requested level, which is exactly the honesty property a compliance tool should prefer over "
      "a confident but unguaranteed single answer.")

    # ------------------------------------------------------------------ F12
    H1("F12. Hyperparameter Optimisation")
    H2("Choosing the choices the model cannot make for itself")
    P("Parameters are learned from data; hyperparameters are the settings chosen before learning — "
      "the depth of a tree, the number and width of network layers, the learning rate, the strength "
      "of regularisation. They control the bias-variance trade-off and must be selected with care. "
      "The project searches a space of hyperparameters and selects the configuration with the best "
      "cross-validated performance, finding, for instance, a hidden-layer configuration that "
      "maximises the cross-validated area under the ROC curve.")
    H2("The validation-overfitting trap")
    P("There is a subtle danger: if one tries enough hyperparameter combinations against the same "
      "validation data, one eventually finds a setting that looks good by chance, overfitting the "
      "validation set just as a model can overfit the training set. The discipline that avoids this "
      "is to keep a final test set untouched throughout the search and to report performance on it "
      "only once, which the project does.")

    # ------------------------------------------------------------------ F13
    H1("F13. Information Retrieval Foundations")
    H2("Why retrieval, not memorisation")
    P("The explanation half of CodeTrace AI rests on information retrieval: given a finding, fetch "
      "the most relevant clause from a corpus of code provisions so the explanation can cite real "
      "evidence rather than invent it. Retrieval, not a model's memory, is what makes the citations "
      "trustworthy, because the cited text is a real document the reader can open.")
    H2("The vector space model, term frequency and inverse document frequency")
    P("Classical retrieval represents each document and each query as a vector over the vocabulary. "
      "A term that appears often in a document is probably important to it (term frequency), but a "
      "term that appears in nearly every document discriminates poorly (so it is down-weighted by "
      "its inverse document frequency). The product, term frequency times inverse document "
      "frequency, is the foundational weighting of text retrieval.")
    H2("BM25: the workhorse ranking function")
    P("BM25 refines this weighting with two corrections that matter in practice: it lets the "
      "contribution of repeated terms saturate, so the tenth occurrence adds less than the second, "
      "and it normalises for document length so that long documents are not unfairly favoured. The "
      "score of a document for a query sums, over the query terms the document contains, an "
      "inverse-document-frequency weight times a saturating, length-normalised term-frequency "
      "factor.")
    F("score = sum over query terms of  IDF(term) * ( tf*(k1+1) ) / ( tf + k1*(1 - b + b*dl/avgdl) )")
    P("Here tf is the term frequency in the document, dl is the document length, avgdl is the "
      "average length, and k1 and b are tuning constants governing saturation and length "
      "normalisation. BM25 is the lexical backbone of the project's retrieval index.")
    H2("Semantic proxy, ranking quality and diversity")
    P("Pure word matching misses paraphrase, so the project augments BM25 with a lightweight "
      "semantic proxy based on character-trigram overlap, measured by the Jaccard similarity — the "
      "size of the intersection of two sets divided by the size of their union — which captures "
      "morphological and spelling closeness without heavyweight embeddings, keeping the system "
      "dependency-light and inspectable. Ranking quality is measured by the mean reciprocal rank, "
      "the average of one over the position of the first relevant result, which rewards putting the "
      "right clause at or near the top. To avoid returning several near-identical clauses, a "
      "maximal-marginal-relevance step trades relevance against novelty so the returned set is both "
      "on-topic and varied.")
    F("Jaccard(A, B) = |A intersect B| / |A union B|        MRR = average of 1 / (rank of first hit)")

    # ------------------------------------------------------------------ F14
    H1("F14. Retrieval-Augmented Generation and the Retrieve-Then-Narrate Variant")
    H2("What RAG is and why it exists")
    P("A language model trained on text will, when asked, produce fluent answers from its parameters "
      "— including, sometimes, confident fabrications. Retrieval-augmented generation reduces this "
      "by first retrieving relevant documents and then conditioning the model's answer on them, so "
      "the output is anchored to real sources rather than to the model's unverifiable memory. It is "
      "the standard pattern for building trustworthy systems on top of language models.")
    H2("The project's stricter variant: retrieve, decide deterministically, then narrate")
    P("CodeTrace AI takes the grounding principle further than ordinary retrieval-augmented "
      "generation. In standard RAG the model still generates the substance of the answer. Here the "
      "substance — whether a design passes or fails, by how much, against which clause — is "
      "produced entirely by the deterministic engines and the retrieval layer. The generative "
      "component, where used, is confined to phrasing that evidence in readable language, and a "
      "grounding gate checks that the phrasing introduces no claim the evidence does not support. "
      "The model never decides and never supplies a fact; it only narrates facts already "
      "established. This is the architectural reason the system can promise determinism and "
      "citation integrity that a generation-driven design cannot.")

    # ------------------------------------------------------------------ F15
    H1("F15. Faithfulness, Grounding and Hallucination")
    H2("What hallucination is")
    P("In language models, a hallucination is a statement that is fluent and confident but "
      "unsupported — an invented citation, a misremembered number, a requirement that does not "
      "exist. In a compliance setting a single hallucinated clause could be dangerous, which is why "
      "the project treats faithfulness as a measurable property rather than a hope.")
    H2("Grounding and the faithfulness metric")
    P("An explanation is grounded, or faithful, when every claim it makes is supported by the cited "
      "evidence and the computed values. The project quantifies this: for each explanation it checks "
      "that the cited clause resolves to a real entry, that every number in the text traces to the "
      "finding's evidence or the clause, and that no requirement is asserted beyond what the clause "
      "states. The fraction of fully grounded explanations is the faithfulness score, which the "
      "system measures at about 0.964 over several hundred explanations.")
    H2("The adversarial control: proving the metric has teeth")
    P("A metric that always reports success is worthless, so the project includes an adversarial "
      "control: a deliberately fabricated explanation, citing a non-existent clause and inventing a "
      "numeric requirement, is fed to the faithfulness checker, which must reject it, while a "
      "genuine explanation must pass. Both outcomes hold, which demonstrates that the faithfulness "
      "score reflects real grounding rather than a metric that cannot fail. The residual few per "
      "cent of imperfectly-grounded explanations are reported honestly as a transparency limitation "
      "— explanations that surface a related computed value not stored in that finding's own "
      "evidence field — rather than tuned away to produce a suspicious perfect score.")

    # ------------------------------------------------------------------ F16
    H1("F16. The Critical Appraisal Toolkit")
    H2("Why a sceptical chapter strengthens the work")
    P("Strong reported numbers invite a fair question: are they real, or artefacts of how the "
      "problem was set up? A mature machine-learning project answers this question itself, before a "
      "reviewer must ask. The project's diagnostics chapter does exactly that, and the techniques "
      "are worth understanding because they generalise far beyond this system.")
    H2("Leakage detection by label shuffling")
    P("To prove that the models learn genuine signal rather than a leaked shortcut, the label-shuffle "
      "test randomly permutes the labels, destroying any true relationship between features and "
      "outcome, and retrains. If performance on shuffled labels collapses to chance — an area under "
      "the ROC curve near one half — while performance on real labels is high, the signal is real "
      "and there is no leakage. The project observes exactly this collapse, from around 0.96 on real "
      "labels to about 0.50 on shuffled ones.")
    H2("Circularity")
    P("Because the training labels are themselves produced by deterministic threshold rules, a model "
      "can in principle recover those rules rather than discover anything new. The project confronts "
      "this circularity openly: it shows that a simple linear model already reaches a high area "
      "under the ROC curve precisely because the decision boundary is close to linear, so the "
      "additional capacity of trees and networks yields only marginal gains. The honest conclusion "
      "is that the learned layer is a fast, smooth approximation of rule-derived structure, which is "
      "exactly why it is positioned as advisory and never as the decision-maker.")
    H2("Distribution shift and calibration drift")
    P("A model evaluated only on data resembling its training set can flatter itself. The project "
      "tests performance under distribution shift — evaluating on a deliberately altered input "
      "distribution — and observes a realistic, moderate drop (for example from about 0.96 to about "
      "0.89), which is the honest signature of a model meeting unfamiliar data. It likewise tracks "
      "the expected calibration error so that confidence claims remain trustworthy as conditions "
      "change. Reporting these degradations, rather than concealing them, is what distinguishes a "
      "defensible evaluation from a marketing one.")

    # ------------------------------------------------------------------ F17
    H1("F17. Why the Model Never Decides: The Architectural Thesis in Machine-Learning Terms")
    P("Every concept in this part converges on one decision. Machine learning is powerful but "
      "probabilistic: it generalises, it estimates, it ranks, and it occasionally errs in ways that "
      "are hard to predict and harder to audit. A building-code compliance verdict cannot rest on "
      "an estimate that might differ between runs, cannot be defended if its basis is an opaque "
      "weight matrix, and must never depend on a fabricated citation. Therefore CodeTrace AI assigns "
      "to machine learning only the tasks where its probabilistic nature is acceptable — triage, "
      "prioritisation, anomaly flagging, fast estimation, retrieval ranking — and reserves every "
      "binding decision for the deterministic engines and the verified mechanics.")
    P("This separation is what lets the system make promises no purely learned or purely generative "
      "design can make: the same design yields byte-identical findings on every run; every finding "
      "cites a real clause and a checked computation; the whole review seals into a cryptographic "
      "audit trail; and the explanation layer is measured for faithfulness with an adversarial "
      "control. Machine learning makes the system helpful. Keeping machine learning out of the "
      "decision is what makes it trustworthy. The contribution of the project is not that it applies "
      "machine learning to building codes, which many could do, but that it integrates machine "
      "learning into a safety-relevant workflow without surrendering determinism, verifiability or "
      "auditability — and measures, honestly, that it has done so.")

    # ------------------------------------------------------------------ F18 glossary
    H1("F18. Consolidated AI / ML Glossary")
    rows = [["Term", "Meaning in this project"],
            ["Feature / feature vector", "The ordered numbers describing a design that a model consumes."],
            ["Label", "The known correct outcome a supervised model learns to predict."],
            ["Loss function", "The error measure a model minimises during training."],
            ["Gradient descent", "Iteratively stepping weights opposite the loss gradient to reduce error."],
            ["Backpropagation", "Chain-rule computation of the loss gradient through a network."],
            ["Overfitting", "Fitting training noise so that performance on new data degrades."],
            ["Bias-variance trade-off", "The balance between a model too simple and one too flexible."],
            ["Cross-validation", "Rotating train/test folds to estimate generalisation stably."],
            ["Precision / Recall / F1", "Flagged-correct rate / caught-violations rate / their harmonic mean."],
            ["ROC-AUC", "Threshold-free ranking quality; probability a positive outranks a negative."],
            ["Calibration / ECE", "Whether stated probabilities match reality / the average gap."],
            ["Conformal prediction", "Prediction sets with distribution-free coverage guarantees."],
            ["Anomaly detection", "Flagging inputs unlike the normal population (isolation forest)."],
            ["BM25", "Length-normalised, saturating term-weighted retrieval ranking function."],
            ["Jaccard similarity", "Intersection over union of two sets; the project's semantic proxy."],
            ["MRR / MMR", "First-hit rank quality / relevance-versus-novelty result selection."],
            ["RAG", "Retrieval-augmented generation: answers conditioned on retrieved sources."],
            ["Grounding / faithfulness", "Every claim supported by cited evidence; measured here."],
            ["Hallucination", "A fluent but unsupported or fabricated statement."],
            ["Label-shuffle test", "Destroying labels to prove performance is real, not leaked."],
            ["Circularity", "Labels derived from rules a model could merely re-learn."]]
    B.append(("table", rows, True))
    return B


def foundations_blocks() -> list[tuple]:
    """The full AI/ML foundations supplement (Part II) as a content stream."""
    return _part1() + _part2()
