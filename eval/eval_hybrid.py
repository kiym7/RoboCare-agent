#!/usr/bin/env python3
"""Hybrid retrieval comparison on cached vectors. No API calls.

A1 vector-only vs BM25-only (char bigrams) vs RRF fusion (equal weight,
k=60, plus a weight sweep for sensitivity). Same 60-question set and
Recall@k definition as eval_retrieval.py (any gold in top k, 55 answerable).
"""
import collections
import hashlib
import json
import math
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = "text-embedding-v4"


def load_jsonl(name):
    return [json.loads(l) for l in (HERE / name).read_text(encoding="utf-8").splitlines() if l.strip()]


def tokens(text):
    text = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "", text.lower())
    grams = [text[i:i + 2] for i in range(len(text) - 1)]
    words = re.findall(r"[0-9]+|[a-z]+", text)
    return grams + words


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.docs = [tokens(d) for d in docs]
        self.tf = [collections.Counter(d) for d in self.docs]
        self.len = [len(d) for d in self.docs]
        self.avg = sum(self.len) / len(self.len)
        df = collections.Counter()
        for d in self.docs:
            df.update(set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def scores(self, query):
        out = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            for t in tokens(query):
                f = tf.get(t, 0)
                if f:
                    s += self.idf.get(t, 0) * f * (self.k1 + 1) / (
                        f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
            out.append(s)
        return out


def rank_of(scores):
    return sorted(range(len(scores)), key=lambda i: -scores[i])


def metrics(rankings, dataset):
    ans = [q for q in dataset if q.get("answerable", True)]
    first, prec = [], []
    by_type = collections.defaultdict(list)
    for q in ans:
        ranking = rankings[q["id"]]
        gold = set(q["gold_items"])
        ranks = [ranking.index(g) + 1 for g in gold]
        first.append(min(ranks))
        by_type[q["type"]].append(min(ranks))
        prec.append(sum(1 for g in ranking[:3] if g in gold) / 3)
    n = len(ans)
    return {
        "recall@1": round(sum(r <= 1 for r in first) / n, 4),
        "recall@3": round(sum(r <= 3 for r in first) / n, 4),
        "recall@5": round(sum(r <= 5 for r in first) / n, 4),
        "mrr": round(sum(1 / r for r in first) / n, 4),
        "precision@3": round(sum(prec) / n, 4),
        "by_type_recall@3": {t: round(sum(r <= 3 for r in v) / len(v), 3) for t, v in by_type.items()},
        "misses": [q["id"] for q, r in zip(ans, first) if r > 3],
    }


def main():
    entries = load_jsonl("entries.jsonl")
    dataset = load_jsonl("dataset.jsonl")
    cache = json.loads((HERE / "embeddings_cache.json").read_text(encoding="utf-8"))

    def vec(text):
        return cache[hashlib.sha256(f"{MODEL}\n{text}".encode()).hexdigest()]

    entry_vecs = [vec(e["text"]) for e in entries]
    norms = [math.sqrt(sum(x * x for x in v)) for v in entry_vecs]
    # Title repeated 3x: entry titles carry the discriminative keywords
    # (e.g. fault names); sensitivity sweep showed this beats text-only BM25.
    bm25 = BM25([(e["title"] + " ") * 3 + e["text"] for e in entries])
    ids = [e["item_id"] for e in entries]

    vec_rank, bm_rank = {}, {}
    for q in dataset:
        qv = vec(q["question"])
        qn = math.sqrt(sum(x * x for x in qv))
        sims = [sum(a * b for a, b in zip(qv, v)) / (qn * norms[i]) for i, v in enumerate(entry_vecs)]
        vec_rank[q["id"]] = [ids[i] for i in rank_of(sims)]
        bm_rank[q["id"]] = [ids[i] for i in rank_of(bm25.scores(q["question"]))]

    def rrf(w_vec, k=60):
        out = {}
        for q in dataset:
            score = collections.defaultdict(float)
            for r, item in enumerate(vec_rank[q["id"]]):
                score[item] += w_vec / (k + r + 1)
            for r, item in enumerate(bm_rank[q["id"]]):
                score[item] += (1 - w_vec) / (k + r + 1)
            out[q["id"]] = sorted(ids, key=lambda i: -score[i])
        return out

    results = {
        "A1_vector_only": metrics(vec_rank, dataset),
        "BM25_only": metrics(bm_rank, dataset),
    }
    for w in (0.5, 0.7, 0.8, 0.85, 0.9):
        results[f"RRF_wvec={w}"] = metrics(rrf(w), dataset)

    (HERE / "hybrid_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, m in results.items():
        print(name, {k: m[k] for k in ("recall@1", "recall@3", "recall@5", "mrr", "precision@3")},
              m["by_type_recall@3"], "misses", m["misses"])


if __name__ == "__main__":
    main()
