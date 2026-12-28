"""Parse numbered knowledge entries from TXT sources (stdlib only).

The knowledge documents are entry-structured (one numbered item per topic),
so ingestion uses one entry per Document instead of fixed-size chunks.
Offline evaluation (see eval/) showed entry-level ingestion lifts
Recall@3 from 74.5% to 80.0% over the previous 200/20 chunking.
"""

import re
from pathlib import Path

# filename stem -> (item_id prefix, doc name recorded in metadata)
_DOC_PROFILES = {
    "扫地机器人100问2": ("faq", "扫地机器人100问"),
    "扫地机器人100问": ("faq", "扫地机器人100问"),
    "扫拖一体机器人100问": ("mop", "扫拖一体机器人100问"),
    "故障排除": ("fault", "故障排除"),
    "维护保养": ("maint", "维护保养"),
    "选购指南": ("buy", "选购指南"),
}

_ENTRY_START = re.compile(r"^(\d+)\.\s*(.*)$")
_HEADING = re.compile(r"^(#{2,3})\s*(.+?)\s*$")
_COUNT_SUFFIX = re.compile(r"[（(]\d+条[）)]$")


def _extract_title(body: str, prefix: str = "") -> str:
    bold = re.match(r"\*\*(.+?)\*\*", body)
    if bold:
        return bold.group(1).strip()
    fault = re.search(r"故障现象：([^；。]+)", body)
    if fault:
        return fault.group(1).strip()
    if prefix == "buy":
        return re.split(r"[：:]", body, maxsplit=1)[0].strip()
    return body.strip()[:40]


def parse_entries(text: str, source_name: str) -> list[dict]:
    """Parse numbered entries; returns dicts with item_id/doc/category/title/text.

    Categories come from ``##``/``###`` headings. When numbering restarts
    under a new category (维护保养), the category index is embedded in the
    item_id (``maint-c1-005``) so ids stay globally unique and stable.
    """
    stem = Path(source_name).stem
    prefix, doc = _DOC_PROFILES.get(stem, (re.sub(r"\W+", "-", stem).strip("-") or "doc", stem))

    entries: list[dict] = []
    category = doc
    category_index = 0
    seen_numbers: set[int] = set()
    current: dict | None = None

    def flush():
        if current is not None:
            text = "\n".join(current.pop("lines")).strip()
            entries.append({
                "item_id": current["item_id"],
                "doc": current["doc"],
                "category": current["category"],
                "title": _extract_title(text.split("\n", 1)[0].split(". ", 1)[-1], prefix),
                "text": text,
            })

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        heading = _HEADING.match(line)
        if heading:
            flush()
            current = None
            category = _COUNT_SUFFIX.sub("", heading.group(2)).strip()
            category_index += 1
            seen_numbers = set()
            continue
        if line.startswith("# "):
            continue
        start = _ENTRY_START.match(line)
        if start:
            flush()
            number = int(start.group(1))
            if number in seen_numbers:  # numbering restarted without a heading
                category_index += 1
                seen_numbers = set()
            seen_numbers.add(number)
            if prefix == "maint":
                item_id = f"{prefix}-c{max(category_index, 1)}-{number:03d}"
            else:
                item_id = f"{prefix}-{number:03d}"
            current = {
                "item_id": item_id,
                "doc": doc,
                "category": category,
                "lines": [line.strip()],
            }
        elif current is not None and line.strip():
            current["lines"].append(line.strip())
    flush()
    return entries


def parse_entry_file(path: str | Path) -> list[dict]:
    path = Path(path)
    return parse_entries(path.read_text(encoding="utf-8"), path.name)
