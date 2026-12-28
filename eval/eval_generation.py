#!/usr/bin/env python3
"""Generation evaluation with qwen4-max only.

Retrieval: hybrid (title-weighted BM25 + cached vectors, RRF w=0.85), top3.
Generation: POST compatible-mode chat/completions, model qwen4-max,
reasoning_effort=low, temperature=0. Answers cached per question id in
generation_answers.jsonl, so reruns do not re-spend quota.
"""
import argparse
import collections
import hashlib
import json
import math
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_hybrid import BM25, load_jsonl, rank_of  # noqa: E402

HERE = Path(__file__).resolve().parent
ENDPOINT = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
OUT = HERE / "generation_answers.jsonl"
SYSTEM = (
    "你是扫地机器人客服助手。只依据下面提供的资料回答问题，不要编造资料里没有的信息。"
    "如果资料不足以回答，明确回复：资料不足，无法确认。回答简洁，控制在150字以内。"
)


def hybrid_top3(entries, dataset):
    cache = json.loads((HERE / "embeddings_cache.json").read_text(encoding="utf-8"))

    def vec(text):
        return cache[hashlib.sha256(f"text-embedding-v4\n{text}".encode()).hexdigest()]

    ev = [vec(e["text"]) for e in entries]
    norms = [math.sqrt(sum(x * x for x in v)) for v in ev]
    bm25 = BM25([(e["title"] + " ") * 3 + e["text"] for e in entries])
    ids = [e["item_id"] for e in entries]
    by_id = {e["item_id"]: e for e in entries}
    result = {}
    for q in dataset:
        qv = vec(q["question"])
        qn = math.sqrt(sum(x * x for x in qv))
        sims = [sum(a * b for a, b in zip(qv, v)) / (qn * norms[i]) for i, v in enumerate(ev)]
        score = collections.defaultdict(float)
        for r, i in enumerate(rank_of(sims)):
            score[ids[i]] += 0.85 / (60 + r + 1)
        for r, i in enumerate(rank_of(bm25.scores(q["question"]))):
            score[ids[i]] += 0.15 / (60 + r + 1)
        top3 = sorted(ids, key=lambda i: -score[i])[:3]
        result[q["id"]] = [by_id[i] for i in top3]
    return result


def call_qwen(question, context_entries):
    import os
    api_key = os.environ.get("DASHSCOPE_API_KEY")
    if not api_key:
        raise SystemExit("set DASHSCOPE_API_KEY first")

    context = "\n".join(f"[{i + 1}] {e['text']}" for i, e in enumerate(context_entries))
    body = {
        "model": "qwen4-max",
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"资料：\n{context}\n\n问题：{question}"},
        ],
        "temperature": 0,
        "reasoning_effort": "low",
        "max_tokens": 600,
    }
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    choice = data["choices"][0]["message"]["content"]
    return choice, data.get("usage", {}), data.get("model")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    entries = load_jsonl("entries.jsonl")
    dataset = load_jsonl("dataset.jsonl")
    top3 = hybrid_top3(entries, dataset)

    done = {}
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done[row["id"]] = row

    todo = [q for q in dataset if q["id"] not in done]
    if args.limit:
        todo = todo[: args.limit]
    print(f"cached={len(done)} todo={len(todo)}")
    total_usage = collections.Counter()
    for q in todo:
        answer, usage, model = call_qwen(q["question"], top3[q["id"]])
        row = {
            "id": q["id"], "type": q["type"], "question": q["question"],
            "answerable": q.get("answerable", True),
            "gold_items": q["gold_items"], "gold_points": q.get("gold_points", []),
            "context_items": [e["item_id"] for e in top3[q["id"]]],
            "context_texts": [e["text"] for e in top3[q["id"]]],
            "answer": answer, "usage": usage, "model": model,
        }
        with OUT.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        total_usage.update({k: v for k, v in usage.items() if isinstance(v, int)})
        print(q["id"], model, usage, answer[:60].replace("\n", " "))
    print("usage_total", dict(total_usage))


if __name__ == "__main__":
    main()
