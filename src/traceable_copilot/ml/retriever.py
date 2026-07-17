"""Learned clause retrieval (learning-to-rank) vs a BM25 baseline.

The product grounds every finding in a retrieved clause. This module shows the
retrieval can be *learned* and measured, not just heuristic:

1. a **BM25 baseline** (classic lexical retrieval);
2. a **TF-IDF dense first stage**;
3. a **supervised reranker** (logistic learning-to-rank) trained on
   (query, candidate) similarity features to reorder the first-stage candidates.

Queries are generated from the rulepacks (each rule's name plus templated finding
phrasings), with the rule's own ``clause_reference`` as ground truth. We split
queries into train/test, fit the reranker on train, and report Recall@1/3 and
MRR on the held-out test queries for all three systems — so the improvement from
learning is an honest, reproducible number.
"""

from __future__ import annotations

import json
import math
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np


def _root() -> Path:
    return Path(__file__).resolve().parents[3]


def _tok(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", str(text).lower())


# ---- corpus + queries ------------------------------------------------------
def _load_corpus() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    arch_rules = json.loads((_root() / "data" / "rules.json").read_text())
    arch_clauses = json.loads((_root() / "data" / "clause_bank.json").read_text())
    s_rules = json.loads((_root() / "data" / "struct_rules.json").read_text())
    s_clauses = json.loads((_root() / "data" / "struct_clause_bank.json").read_text())

    clauses = []
    for c in arch_clauses:
        clauses.append({"ref": c.get("clause_reference"), "title": c.get("title", ""),
                        "text": c.get("text", "")})
    for c in s_clauses.get("clauses", []):
        clauses.append({"ref": c.get("reference"), "title": c.get("title", ""),
                        "text": c.get("text", "")})

    rules = []
    for r in arch_rules:
        rules.append({"name": r.get("name", ""), "ref": r.get("clause_reference"),
                      "rationale": r.get("rationale", "")})
    for r in s_rules.get("rules", []):
        rules.append({"name": r.get("name", ""), "ref": r.get("clause_reference"),
                      "rationale": ""})
    clauses = [c for c in clauses if c["ref"]]
    rules = [r for r in rules if r["ref"]]
    return rules, clauses


_QUERY_TEMPLATES = [
    "{name}",
    "Why was {name} flagged?",
    "Which clause covers {name}?",
    "{name} requirement and rationale",
    "Finding about {name}: what is the rule?",
]


def _build_queries(rules: list[dict[str, Any]], valid_refs: set[str]) -> list[dict[str, str]]:
    queries = []
    for r in rules:
        if r["ref"] not in valid_refs:
            continue
        for t in _QUERY_TEMPLATES:
            queries.append({"text": t.format(name=r["name"]), "gold": r["ref"]})
    return queries


# Layperson / cross-vocabulary synonyms: paraphrased queries that avoid the exact
# clause wording, so a purely lexical baseline degrades and the value of learned
# semantic features becomes measurable.
_HARD_SYNONYMS = {
    "egress": "escape route", "exit": "way out", "door": "doorway", "width": "how wide",
    "clear": "unobstructed", "minimum": "smallest allowed", "maximum": "largest allowed",
    "reinforcement": "rebar", "cover": "concrete protection to the steel", "spacing": "gap between bars",
    "bar": "steel bar", "layers": "rows of steel", "waterstop": "water seal strip",
    "wall": "vertical concrete panel", "slab": "floor plate", "deflection": "sagging",
    "span": "distance between supports", "thickness": "how thick", "occupancy": "how many people",
    "setback": "distance from boundary", "corridor": "passage", "room": "space",
    "exposure": "environment aggressiveness", "ratio": "proportion", "joint": "construction break",
    "construction": "build", "crack": "cracking", "depth": "height of section",
}


def _paraphrase(name: str) -> str:
    out = name.lower()
    for k, v in _HARD_SYNONYMS.items():
        out = re.sub(rf"\b{k}\b", v, out)
    return out


def _build_hard_queries(rules: list[dict[str, Any]], valid_refs: set[str]) -> list[dict[str, str]]:
    out = []
    for r in rules:
        if r["ref"] not in valid_refs:
            continue
        para = _paraphrase(r["name"])
        out.append({"text": f"{para} - which requirement applies?", "gold": r["ref"]})
    return out


# ---- BM25 ------------------------------------------------------------------
class _BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.docs = docs
        self.k1, self.b = k1, b
        self.N = len(docs)
        self.avgdl = sum(len(d) for d in docs) / max(self.N, 1)
        self.df: Counter = Counter()
        for d in docs:
            for w in set(d):
                self.df[w] += 1
        self.idf = {w: math.log(1 + (self.N - n + 0.5) / (n + 0.5)) for w, n in self.df.items()}
        self.tf = [Counter(d) for d in docs]

    def score(self, query: list[str], i: int) -> float:
        dl = len(self.docs[i])
        s = 0.0
        for w in query:
            if w not in self.tf[i]:
                continue
            f = self.tf[i][w]
            s += self.idf.get(w, 0.0) * f * (self.k1 + 1) / (
                f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
        return s


def _mrr_recall(ranked_refs: list[list[str]], golds: list[str]) -> dict[str, float]:
    rr, r1, r3 = [], 0, 0
    for refs, gold in zip(ranked_refs, golds):
        if gold in refs[:1]:
            r1 += 1
        if gold in refs[:3]:
            r3 += 1
        rank = next((i + 1 for i, ref in enumerate(refs) if ref == gold), None)
        rr.append(1.0 / rank if rank else 0.0)
    n = max(len(golds), 1)
    return {"recall@1": round(r1 / n, 4), "recall@3": round(r3 / n, 4),
            "mrr": round(sum(rr) / n, 4)}


def train_retriever(seed: int = 7, out_dir: str | None = None) -> dict[str, Any]:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics.pairwise import cosine_similarity

    rules, clauses = _load_corpus()
    refs = [c["ref"] for c in clauses]
    valid_refs = set(refs)
    corpus_texts = [f"{c['ref']} {c['title']} {c['text']}" for c in clauses]
    doc_toks = [_tok(t) for t in corpus_texts]
    bm25 = _BM25(doc_toks)

    vec = TfidfVectorizer().fit(corpus_texts)
    doc_mat = vec.transform(corpus_texts)

    queries = _build_queries(rules, valid_refs)
    hard_all = _build_hard_queries(rules, valid_refs)
    for q in hard_all:
        q["hard"] = True
    for q in queries:
        q["hard"] = False
    all_q = queries + hard_all
    rng = random.Random(seed)
    rng.shuffle(all_q)
    split = int(0.6 * len(all_q))
    train_q, test_q = all_q[:split], all_q[split:]

    def _features(qtext: str):
        qv = vec.transform([qtext])
        cos = cosine_similarity(qv, doc_mat)[0]
        qtok = _tok(qtext)
        bm = np.array([bm25.score(qtok, i) for i in range(len(clauses))])
        bm_n = (bm - bm.min()) / (np.ptp(bm) + 1e-9)
        qset = set(qtok)
        overlap = np.array([len(qset & set(doc_toks[i])) / (len(qset) + 1e-9)
                            for i in range(len(clauses))])
        ref_match = np.array([1.0 if any(t in set(_tok(clauses[i]["ref"])) for t in qtok) else 0.0
                              for i in range(len(clauses))])
        return cos, bm_n, overlap, ref_match

    # Build training rows for the reranker (learning-to-rank, pointwise).
    Xtr, ytr = [], []
    for q in train_q:
        cos, bm_n, overlap, ref_match = _features(q["text"])
        for i in range(len(clauses)):
            Xtr.append([cos[i], bm_n[i], overlap[i], ref_match[i]])
            ytr.append(1 if clauses[i]["ref"] == q["gold"] else 0)
    reranker = LogisticRegression(max_iter=1000, class_weight="balanced",
                                  random_state=seed).fit(np.array(Xtr), np.array(ytr))

    # Evaluate all three systems on the held-out test queries (overall + hard slice).
    sysrank = {"bm25": [], "tfidf": [], "learned": []}
    golds, is_hard = [], []
    for q in test_q:
        cos, bm_n, overlap, ref_match = _features(q["text"])
        feats = np.column_stack([cos, bm_n, overlap, ref_match])
        score = reranker.predict_proba(feats)[:, 1]
        sysrank["bm25"].append([clauses[i]["ref"] for i in np.argsort(-bm_n)])
        sysrank["tfidf"].append([clauses[i]["ref"] for i in np.argsort(-cos)])
        sysrank["learned"].append([clauses[i]["ref"] for i in np.argsort(-score)])
        golds.append(q["gold"])
        is_hard.append(bool(q.get("hard")))

    def _slice(name, mask):
        idx = [i for i, h in enumerate(is_hard) if (h == mask if mask is not None else True)]
        g = [golds[i] for i in idx]
        return {sys: _mrr_recall([sysrank[sys][i] for i in idx], g)
                for sys in ("bm25", "tfidf", "learned")}

    result = {
        "task": "clause retrieval (learning-to-rank)",
        "n_clauses": len(clauses), "n_queries": len(all_q),
        "n_train_queries": len(train_q), "n_test_queries": len(test_q),
        "overall": _slice("overall", None),
        "lexical_queries": _slice("lexical", False),
        "hard_paraphrased_queries": _slice("hard", True),
        "feature_weights": dict(zip(
            ["tfidf_cosine", "bm25", "token_overlap", "ref_token_match"],
            [round(float(w), 4) for w in reranker.coef_[0]])),
        "seed": seed,
    }
    art = Path(out_dir) if out_dir else _root() / "ml_artifacts"
    art.mkdir(parents=True, exist_ok=True)
    (art / "retriever_metrics.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    print(json.dumps(train_retriever(), indent=2))
