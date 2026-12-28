#!/usr/bin/env python3
"""Build eval/entries.jsonl from data/*.txt using the production parser.

No API calls. The generated file is the gold entry library the retrieval
and hybrid evaluation scripts score against (810 entries).
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from rag.entries import parse_entry_file  # noqa: E402


def main():
    entries = []
    for path in sorted((HERE.parent / "data").glob("*.txt")):
        entries.extend(parse_entry_file(path))
    out = HERE / "entries.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for entry in entries:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"wrote {len(entries)} entries to {out}")


if __name__ == "__main__":
    main()
