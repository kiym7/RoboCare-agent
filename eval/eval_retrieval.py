#!/usr/bin/env python3
"""RoboCare RAG retrieval baseline: A0 current chunking vs A1 entry-level chunks.

Stdlib only. Embeddings via the DashScope compatible-mode API using the
DASHSCOPE_API_KEY environment variable. Run eval/build_entries.py first.
Use --dry-run to validate data and estimate API volume without any API call.

A0 relevance judgement: a chunk counts as relevant to a gold entry when the
character-bigram overlap coefficient between chunk text and gold entry text
(normalized: whitespace/markdown/leading numbering removed) is >= 0.5, or the
chunk contains the gold entry title. Approximation; A1 relevance is exact
via item_id. A0 chunking approximates LangChain RecursiveCharacterTextSplitter
(chunk_size=200, chunk_overlap=20, separators from config/chroma.yml).
"""
import argparse
import hashlib
import json
import math
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE.parent / "data"
ENTRIES = HERE / "entries.jsonl"
DATASET = HERE / "dataset.jsonl"
CACHE = HERE / "embeddings_cache.json"
MODEL = "text-embedding-v4"
ENDPOINT = "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings"
BATCH = 10
SEPARATORS = ["\n\n", "\n", ".", "!", "?", "。", "！", "？", " ", ""]


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _split_recursive(text, separators, chunk_size):
    if len(text) <= chunk_size:
        return [text] if text.strip() else []
    sep = next((s for s in separators if s and s in text), "")
    if not sep:
        return [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]
    rest = separators[separators.index(sep) + 1:]
    parts, buf = [], ""
    for piece in text.split(sep):
        piece = piece + sep if piece else sep
        if len(piece) > chunk_size:
            if buf:
                parts.append(buf)
                buf = ""
            parts.extend(_split_recursive(piece, rest, chunk_size))
        elif len(buf) + len(piece) <= chunk_size:
            buf += piece
        else:
            parts.append(buf)
            buf = piece
    if buf:
        parts.append(buf)
    return [p for p in parts if p.strip()]


def chunk_a0(text, chunk_size=200, overlap=20):
    pieces = _split_recursive(text, SEPARATORS, chunk_size)
    chunks, cur = [], ""
    for piece in pieces:
        if cur and len(cur) + len(piece) > chunk_size:
            chunks.append(cur)
            cur = cur[-overlap:] if overlap else ""
            if cur and piece.startswith(cur):
                cur = ""
        cur += piece
    if cur.strip():
        chunks.append(cur)
    return [c.strip() for c in chunks if c.strip()]


def build_chunks(entries):
    a1 = [{"chunk_id": e["item_id"], "item_id": e["item_id"], "text": e["text"]} for e in entries]
    a0 = []
    for path in sorted(DATA_DIR.glob("*.txt")):
        text = path.read_text(encoding="utf-8")
        for i, chunk in enumerate(chunk_a0(text)):
            a0.append({"chunk_id": f"{path.stem}-{i:04d}", "item_id": None, "text": chunk})
    return a0, a1


def _norm(text):
    text = re.sub(r"^\d+\.\s*", "", text, flags=re.M)
    return re.sub(r"[\s\*#\-【】\[\]]", "", text)


def _bigrams(text):
    t = _norm(text)
    return {t[i:i + 2] for i in range(len(t) - 1)}


def a0_relevant(chunk_text, gold_entry):
    if gold_entry["title"] and _norm(gold_entry["title"]) in _norm(chunk_text):
        return True
    a, b = _bigrams(chunk_text), _bigrams(gold_entry["text"])
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= 0.5


def cache_key(text):
    return hashlib.sha256(f"{MODEL}\n{text}".encode("utf-8")).hexdigest()


def load_cache():
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {}


def embed_texts(texts, cache):
    """Embed missing texts in batches of 10. Returns (vectors, api_calls, usage)."""
    missing = [t for t in dict.fromkeys(texts) if cache_key(t) not in cache]
    calls, usage = 0, {}
    if missing:
        import os
        api_key = os.environ.get("DASHSCOPE_API_KEY")
        if not api_key:
            raise SystemExit("set DASHSCOPE_API_KEY first (or use --dry-run)")

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args):
                raise RuntimeError("redirect refused, verify the endpoint")

        opener = urllib.request.build_opener(NoRedirect())
        for i in range(0, len(missing), BATCH):
            batch = missing[i:i + BATCH]
            body = json.dumps({"model": MODEL, "input": batch}).encode("utf-8")
            request = urllib.request.Request(
                ENDPOINT, data=body,
                headers={"Content-Type": "application/json",
                         "Authorization": f"Bearer {api_key}"}, method="POST")
            with opener.open(request, timeout=60) as response:
                payload = json.loads(response.read().decode("utf-8"))
            calls += 1
            for item in payload["data"]:
                cache[cache_key(batch[item["index"]])] = item["embedding"]
            for k, v in (payload.get("usage") or {}).items():
                if isinstance(v, (int, float)):
                    usage[k] = usage.get(k, 0) + v
            CACHE.write_text(json.dumps(cache), encoding="utf-8")
    return [cache[cache_key(t)] for t in texts], calls, usage


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def evaluate(name, chunks, chunk_vecs, questions, q_vecs, entries_by_id):
    answerable = [(q, v) for q, v in zip(questions, q_vecs) if q["answerable"]]
    unans = [(q, v) for q, v in zip(questions, q_vecs) if not q["answerable"]]
    hits = {1: 0, 3: 0, 5: 0}
    rr_sum = 0.0
    prec_sum = 0.0
    per_q = []
    for q, qv in answerable:
        sims = [cosine(qv, cv) for cv in chunk_vecs]
        ranked = sorted(range(len(chunks)), key=lambda i: sims[i], reverse=True)
        rel = []
        for i in ranked:
            c = chunks[i]
            if c["item_id"] is not None:
                rel.append(c["item_id"] in q["gold_items"])
            else:
                rel.append(any(a0_relevant(c["text"], entries_by_id[g])
                               for g in q["gold_items"]))
        for k in hits:
            hits[k] += any(rel[:k])
        first = next((r + 1 for r, x in enumerate(rel) if x), None)
        rr_sum += 1.0 / first if first else 0.0
        prec_sum += sum(rel[:3]) / 3
        per_q.append({"id": q["id"], "first_relevant_rank": first,
                      "top3": [chunks[i]["chunk_id"] for i in ranked[:3]]})
    n = len(answerable)
    top1_unans = [round(max(cosine(v, cv) for cv in chunk_vecs), 4) for _, v in unans]
    return {
        "config": name, "chunks": len(chunks), "answerable": n,
        "recall@1": round(hits[1] / n, 4), "recall@3": round(hits[3] / n, 4),
        "recall@5": round(hits[5] / n, 4), "mrr": round(rr_sum / n, 4),
        "precision@3": round(prec_sum / n, 4),
        "unanswerable_top1_similarity": top1_unans, "per_question": per_q,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="validate and estimate only, no API calls")
    args = ap.parse_args()

    entries = load_jsonl(ENTRIES)
    questions = load_jsonl(DATASET)
    entries_by_id = {e["item_id"]: e for e in entries}
    assert len(entries_by_id) == len(entries), "duplicate item_id"
    assert len(questions) == 60, f"dataset must have 60 rows, got {len(questions)}"
    for q in questions:
        for g in q["gold_items"]:
            assert g in entries_by_id, f"{q['id']} gold {g} not in entries"
        assert q["answerable"] == bool(q["gold_items"]), q["id"]

    a0, a1 = build_chunks(entries)
    all_texts = ([c["text"] for c in a0] + [c["text"] for c in a1]
                 + [q["question"] for q in questions])
    unique = list(dict.fromkeys(all_texts))
    cache = load_cache()
    missing = [t for t in unique if cache_key(t) not in cache]
    est = {
        "entries": len(entries), "questions": len(questions),
        "a0_chunks": len(a0), "a1_chunks": len(a1),
        "unique_texts_to_embed": len(unique),
        "cached_texts": len(unique) - len(missing),
        "texts_needing_api": len(missing),
        "api_batches_of_10": math.ceil(len(missing) / BATCH),
        "chars_needing_api": sum(len(t) for t in missing),
        "total_chars_unique": sum(len(t) for t in unique),
    }
    print(json.dumps(est, ensure_ascii=False, indent=2))
    if args.dry_run:
        print("DRY-RUN OK: no API calls made.")
        return

    vecs, calls, usage = embed_texts(all_texts, cache)
    a0_vecs = vecs[:len(a0)]
    a1_vecs = vecs[len(a0):len(a0) + len(a1)]
    q_vecs = vecs[len(a0) + len(a1):]
    results = {
        "model": MODEL, "estimate": est, "api_calls": calls, "usage": usage,
        "A0_current_chunking": evaluate("A0", a0, a0_vecs, questions, q_vecs, entries_by_id),
        "A1_entry_chunks": evaluate("A1", a1, a1_vecs, questions, q_vecs, entries_by_id),
    }
    (HERE / "results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# RoboCare RAG 检索评测结果", "",
             f"模型 {MODEL}，API 调用 {calls} 次，usage {usage}", "",
             "| 配置 | 切片数 | Recall@1 | Recall@3 | Recall@5 | MRR | Precision@3 | 无答案top1相似度 |",
             "|---|---|---|---|---|---|---|---|"]
    for key in ("A0_current_chunking", "A1_entry_chunks"):
        r = results[key]
        lines.append(f"| {key} | {r['chunks']} | {r['recall@1']} | {r['recall@3']} | "
                     f"{r['recall@5']} | {r['mrr']} | {r['precision@3']} | "
                     f"{r['unanswerable_top1_similarity']} |")
    (HERE / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
