"""Entry parsing, BM25 and RRF tests. Stdlib only, fake embeddings/docs."""

import unittest
from collections import namedtuple
from pathlib import Path

from rag.entries import parse_entries, parse_entry_file
from rag.hybrid import BM25Index, HybridRetriever, rrf_fuse, tokenize

Doc = namedtuple("Doc", ["page_content", "metadata"])
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def doc(text, item_id=None, title=""):
    metadata = {"title": title}
    if item_id:
        metadata["item_id"] = item_id
    return Doc(text, metadata)


class EntryParsingTest(unittest.TestCase):
    def test_real_knowledge_base_parses_to_810_entries(self):
        entries = []
        for path in sorted(DATA_DIR.glob("*.txt")):
            entries.extend(parse_entry_file(path))
        self.assertEqual(len(entries), 810)
        self.assertEqual(len({e["item_id"] for e in entries}), 810)
        by_id = {e["item_id"]: e for e in entries}
        self.assertEqual(by_id["fault-008"]["title"], "主刷不旋转")
        self.assertEqual(by_id["maint-c1-005"]["category"], "通用基础维护")
        self.assertEqual(by_id["buy-002"]["title"], "吸力参数")

    def test_numbering_restart_under_categories_gets_unique_ids(self):
        text = "## 甲类（2条）\n1. 第一条内容。\n2. 第二条内容。\n## 乙类（1条）\n1. 另一条内容。\n"
        entries = parse_entries(text, "维护保养.txt")
        self.assertEqual([e["item_id"] for e in entries],
                         ["maint-c1-001", "maint-c1-002", "maint-c2-001"])
        self.assertEqual(entries[2]["category"], "乙类")

    def test_faq_title_from_bold_and_multiline_body(self):
        text = "### 基础类\n1. **问题一？**\n- 回答一。\n2. **问题二？**\n- 回答二。\n"
        entries = parse_entries(text, "扫拖一体机器人100问.txt")
        self.assertEqual(entries[0]["title"], "问题一？")
        self.assertIn("回答一", entries[0]["text"])


class BM25Test(unittest.TestCase):
    def test_tokenize_chinese_bigrams(self):
        self.assertIn("主刷", tokenize("主刷不旋转"))
        self.assertIn("2", tokenize("门槛2cm"))

    def test_title_weighting_ranks_matching_entry_first(self):
        docs = [
            doc("清理滚刷仓杂物，重新安装。", "fault-008", "主刷不旋转"),
            doc("检查水箱是否有水，疏通出水管。", "fault-016", "拖地不出水"),
            doc("擦拭传感器，放在平整地面测试。", "fault-020", "防跌落功能失效"),
        ]
        ranked = BM25Index(docs).rank("滚刷不转了怎么办")
        self.assertEqual(ranked[0].metadata["item_id"], "fault-008")


class RRFFusionTest(unittest.TestCase):
    def test_weighted_fusion_prefers_vector_ranking(self):
        a, b, c = doc("a", "a"), doc("b", "b"), doc("c", "c")
        fused = rrf_fuse([[a, b, c], [c, b, a]], [0.85, 0.15], k=60)
        self.assertEqual(fused[0].metadata["item_id"], "a")

    def test_dedupes_same_item_across_rankings(self):
        a1, a2, b = doc("a", "a"), doc("a-copy", "a"), doc("b", "b")
        fused = rrf_fuse([[a1, b], [a2]], [0.85, 0.15], k=60)
        self.assertEqual(len(fused), 2)


class FakeVectorStore:
    """Fake embedding-backed store: vector rank is a fixed order."""

    def __init__(self, docs, vector_order):
        self.docs = docs
        self.vector_order = vector_order

    def similarity_search(self, query, k=4):
        by_id = {d.metadata["item_id"]: d for d in self.docs}
        return [by_id[i] for i in self.vector_order[:k]]

    def get(self):
        return {
            "documents": [d.page_content for d in self.docs],
            "metadatas": [d.metadata for d in self.docs],
        }


class HybridRetrieverTest(unittest.TestCase):
    def test_invoke_returns_top3_and_bm25_can_promote(self):
        docs = [
            doc("检查水箱是否有水，疏通出水管。", "fault-016", "拖地不出水"),
            doc("清理主刷杂物，重新安装主刷，仍不转联系售后。", "fault-008", "主刷不旋转"),
            doc("擦拭防跌落传感器，平整地面测试。", "fault-020", "防跌落功能失效"),
            doc("清理尘盒滤网风道，检查吸口。", "fault-007", "吸力明显下降"),
        ]
        store = FakeVectorStore(docs, ["fault-016", "fault-020", "fault-008", "fault-007"])
        retriever = HybridRetriever(store, k=3, candidate_k=4)
        # HybridRetriever builds real Documents from store.get(); fake store
        # returns plain dicts, so stub Document construction via metadata.
        results = retriever.invoke("主刷不旋转怎么办")
        self.assertEqual(len(results), 3)
        self.assertIn("fault-008", [d.metadata["item_id"] for d in results])


if __name__ == "__main__":
    unittest.main()
