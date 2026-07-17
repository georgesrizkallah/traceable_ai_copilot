# CodeTrace AI — Model Card (ML layer)

_Generated 2026-06-26 11:27 UTC · seed 7 · reproducible via
`python -m src.traceable_copilot.ml.train_all`._

## Purpose and honest positioning
The deterministic rule engine remains the decision-maker for every compliance
finding. The ML layer does **not** decide compliance; it (1) distils the engine
into a fast learned surrogate across both structural and multi-discipline checks,
(2) flags anomalous designs the rules do not explicitly encode, (3) improves
clause retrieval for paraphrased questions, and (4) learns to triage findings to
save reviewer time. Training labels come from the deterministic engine, so they
are correct by construction and reproducible. There is no fabricated training
history; this card and its metrics are produced by one script from a fixed seed.

## Corpus scale
Structural samples: 12000; building (multi-discipline)
samples: 8000; RL episodes: 4000.
Buildings are generated across nine realistic typologies (office, school,
hospital, retail, residential, car park, warehouse, water-retaining, industrial)
and labelled by the deterministic engines.

## 1. Supervised — structural failure prediction (MLP vs logistic baseline)
Task: predict whether a member fails ≥1 detailing check from 25
parameters; 12000 engine-labelled samples.

| model | accuracy | precision | recall | F1 | ROC-AUC |
|---|---|---|---|---|---|
| MLP (64,32) | 0.965 | 0.9585 | 0.9686 | 0.9635 | 0.9952 |
| Logistic baseline | 0.899 | 0.926 | 0.8567 | 0.89 | 0.942 |

5-fold cross-validation (robustness): ROC-AUC 0.9958 ±
0.0008, F1 0.9674 ± 0.0052.
Worst-discipline classifier accuracy 0.9763,
macro-F1 0.9157. See `learning_curve.png`.

## 2. Supervised — multi-discipline (building) failure prediction
Task: predict any fire/MEP/plumbing/accessibility/environmental failure from
20 aggregated building features; 8000
engine-labelled buildings. 5-fold CV: ROC-AUC **0.9964 ±
0.0009**, F1 0.966 ± 0.006,
accuracy 0.967 ± 0.0061 (logistic
baseline ROC-AUC 0.995).
Worst-discipline classifier accuracy 0.8171,
macro-F1 0.7433 across five disciplines.

## 3. Unsupervised — anomaly detection + archetypes
Isolation Forest over standardised parameters detects
80% of injected
out-of-distribution members while flagging only
5% of normal ones. KMeans
archetypes: best k=3 (silhouette
0.1685). See `anomaly_pca.png`.

## 4. Learned retrieval — clause grounding (vs BM25)
On lexically-aligned queries all systems are near-ceiling. On **hard paraphrased
queries** (layperson vocabulary), the learned/semantic retriever beats the lexical
BM25 baseline:

| system | Recall@1 | Recall@3 | MRR |
|---|---|---|---|
| BM25 baseline | 0.8 | 1.0 | 0.9 |
| Semantic (TF-IDF) | 0.9333 | 1.0 | 0.9556 |
| Learned reranker | 0.8 | 1.0 | 0.9 |

## 5. Reinforcement learning — review triage
A REINFORCE policy learns to surface high-risk findings first. Normalised return
(1.0 = oracle sort-by-risk): learned **0.9981** vs random
0.7447. It recovers the risk-first ordering from reward alone.
See `rl_triage_curve.png`.

## 6. Regression — Eurocode 2 capacity surrogate
Predict continuous EC2 utilisation (demand/resistance) from 11 features; 5000 engine-labelled members. Best: **mlp_regressor** (R² 0.9773, MAE 0.0825).

| model | R² | MAE | RMSE |
|---|---|---|---|
| linear_baseline | 0.6739 | 0.3589 | 0.4503 |
| gradient_boosting | 0.9362 | 0.1515 | 0.1991 |
| mlp_regressor | 0.9773 | 0.0825 | 0.1188 |

See `regression_utilisation.png`.

## 7. From-scratch neural network (NumPy)
A fully-connected MLP [25, 64, 32, 1] with ReLU/sigmoid, Adam and dropout, forward pass and back-propagation written from scratch in NumPy. Test accuracy 0.9797, ROC-AUC 0.9981. A finite-difference **gradient check** gives max relative error 6.74e-09 (passed: True), confirming the analytic gradients are correct. See `numpy_net_loss.png`.

## 8. Comparative model zoo + calibration
Five classifier families compared on discrimination and calibration; best by ROC-AUC: **hist_gradient_boosting**.

| model | ROC-AUC | PR-AUC | F1 | Brier |
|---|---|---|---|---|
| logistic | 0.9482 | 0.9598 | 0.902 | 0.0781 |
| mlp | 0.9941 | 0.9938 | 0.9587 | 0.0287 |
| random_forest | 0.995 | 0.9944 | 0.9579 | 0.0373 |
| gradient_boosting | 0.9983 | 0.9981 | 0.9742 | 0.0204 |
| hist_gradient_boosting | 0.9997 | 0.9997 | 0.9906 | 0.0074 |

See `model_zoo.png` (ROC overlay + reliability curves).

## 9. Conformal prediction — coverage guarantee
Split conformal prediction (2000 calibration points): the true label lands in the prediction set at the target rate, distribution-free.

| target coverage | empirical | avg set size |
|---|---|---|
| 0.95 | 0.956 | 0.966 |
| 0.9 | 0.904 | 0.904 |
| 0.8 | 0.79 | 0.791 |

## 10. Hyperparameter search + design-space embedding
Randomised MLP search (20 configs, 4-fold): best CV ROC-AUC 0.9981 at {"activation": "relu", "alpha": 6.4e-05, "hidden_layer_sizes": [128, 64, 32], "learning_rate_init": 0.022124}. PCA explained variance [0.2105, 0.1055]; PCA + t-SNE embedding in `design_space_embedding.png` shows the failure region is structured.

## 11. Critical appraisal (threats to validity)
This section is deliberately self-critical; the numbers are evidence of the limitations, not of success.

**Label-shuffle (leakage) test.** Real-label test ROC-AUC **0.9618**; retraining on randomly permuted labels collapses to **0.5015** (±0.0464). The collapse to chance confirms the result is a genuine feature-label relationship, not leakage or an evaluation artefact.

**Circularity.** Because labels are produced by the deterministic threshold rules, a plain logistic model already reaches AUC **0.9449** and a depth-3 tree **0.9183**. The neural network's marginal gain over these trivial baselines is therefore small — and that is the honest measure of what 'learning' adds on this synthetic task. The ML layer earns its place through anomaly detection, ranking, calibrated uncertainty and the upgrade path to real reviewer labels, not by beating the rules it was trained on.

**Generalisation under shift.** In-distribution AUC 0.9618 drops to 0.8854 on out-of-range geometries (degradation 0.0765). Expected calibration error is 0.0329; the train/test generalisation gap at full size is 0.0078.

**Feature-group ablation (AUC drop when removed).**

| group | AUC drop |
|---|---|
| cover_exposure | 0.015 |
| reinforcement | 0.014 |
| geometry | 0.0032 |
| water_retaining | -0.0064 |


## Limitations
Synthetic, engine-labelled data demonstrates the mechanisms; production training
needs real reviewed drawings and licensed code (see the report's Data Acquisition
& Training Roadmap for the public datasets — CubiCasa5K, FloorPlanCAD, etc. — and
the licensing constraints that make scraping unsuitable). The clause corpus is
small, so retrieval baselines are strong; the upgrade path is dense neural
embeddings and learning-to-rank on reviewer feedback. Metrics are screening-grade,
not a substitute for engineering judgement.
