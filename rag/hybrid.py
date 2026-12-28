"""Hybrid retrieval: vector search + BM25 fused with RRF (stdlib only).

Offline evaluation on the 60-question set in eval/ (810 entries):
entry-level vector-only Recall@3 80.0% / MRR 0.722, hybrid (vector
weight 0.85, RRF k=60) Recall@3 87.3% / MRR 0.802. Equal-weight fusion
was worse (74.5%) because BM25 alone is much weaker (63.6%).

Note on distance metrics: the offline evaluation ranked by cosine
similarity over raw embeddings, while Chroma's default collection space
is L2 distance. Rankings are usually close for normalized embeddings
but not identical, so online numbers may differ slightly from eval/.
"""

import collections
import hashlib
import math
import re


def tokenize(text: str) -> list[str]:
    """Chinese character bigrams plus alphanumeric words."""
    cleaned = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "", text.lower())
    bigrams = [cleaned[i:i + 2] for i in range(len(cleaned) - 1)]
    words = re.findall(r"[0-9]+|[a-z]+", cleaned)
    return bigrams + words


class BM25Index:
    """Minimal BM25 over a fixed corpus; entry titles repeat for weight."""

    def __init__(self, documents, title_repeat: int = 3, k1: float = 1.5, b: float = 0.75):
        self.documents = list(documents)
        self.k1, self.b = k1, b
        texts = []
        for doc in self.documents:
            title = (doc.metadata or {}).get("title", "")
            texts.append(((title + " ") * title_repeat + doc.page_content) if title else doc.page_content)
        tokenized = [tokenize(t) for t in texts]
        self._tf = [collections.Counter(t) for t in tokenized]
        self._len = [len(t) for t in tokenized]
        self._avg_len = (sum(self._len) / len(self._len)) if self._len else 0.0
        df = collections.Counter()
        for tokens in tokenized:
            df.update(set(tokens))
        n = len(tokenized)
        self._idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def scores(self, query: str) -> list[float]:
        query_tokens = tokenize(query)
        out = []
        for i, tf in enumerate(self._tf):
            score = 0.0
            for token in query_tokens:
                freq = tf.get(token, 0)
                if freq:
                    denom = freq + self.k1 * (1 - self.b + self.b * self._len[i] / self._avg_len)
                    score += self._idf.get(token, 0.0) * freq * (self.k1 + 1) / denom
            out.append(score)
        return out

    def rank(self, query: str) -> list:
        scores = self.scores(query)
        order = sorted(range(len(scores)), key=lambda i: -scores[i])
        return [self.documents[i] for i in order]


def rrf_fuse(rankings, weights, k: int = 60, key=None):
    """Weighted reciprocal-rank fusion over ranked document lists."""
    key = key or _doc_key
    scores: dict[str, float] = collections.defaultdict(float)
    docs: dict[str, object] = {}
    for ranking, weight in zip(rankings, weights):
        for rank, doc in enumerate(ranking, start=1):
            doc_key = key(doc)
            docs.setdefault(doc_key, doc)
            scores[doc_key] += weight / (k + rank)
    return [docs[doc_key] for doc_key in sorted(scores, key=lambda d: -scores[d])]


def _doc_key(doc) -> str:
    metadata = doc.metadata or {}
    if metadata.get("item_id"):
        return f"item:{metadata['item_id']}"
    digest = hashlib.sha256(doc.page_content.encode("utf-8")).hexdigest()
    return f"doc:{metadata.get('source_id', '')}:{digest}"


class HybridRetriever:
    """Drop-in retriever with the same ``invoke(query) -> list[Document]``
    shape as the LangChain retriever it replaces.

    The BM25 corpus is loaded lazily from the vector store on first use
    (810 entries build in well under a second) and can be invalidated
    after re-ingestion. Vector candidates are truncated at
    ``candidate_k`` before fusion; the offline evaluation fused full
    rankings, but RRF contributions beyond rank ~50 are negligible.
    """

    def __init__(
        self,
        vector_store,
        k: int = 3,
        candidate_k: int = 50,
        vector_weight: float = 0.85,
        rrf_k: int = 60,
        title_repeat: int = 3,
    ):
        self.vector_store = vector_store
        self.k = k
        self.candidate_k = candidate_k
        self.vector_weight = vector_weight
        self.rrf_k = rrf_k
        self.title_repeat = title_repeat
        self._bm25: BM25Index | None = None

    def invalidate(self) -> None:
        self._bm25 = None

    def _load_bm25(self) -> BM25Index | None:
        if self._bm25 is not None:
            return self._bm25
        try:
            raw = self.vector_store.get()
        except Exception:
            return None
        contents = raw.get("documents") or []
        metadatas = raw.get("metadatas") or [{}] * len(contents)
        if not contents:
            return None
        try:
            from langchain_core.documents import Document
        except ImportError:  # offline eval / unit tests without LangChain
            from types import SimpleNamespace

            def Document(page_content, metadata):  # noqa: N802
                return SimpleNamespace(page_content=page_content, metadata=metadata)

        documents = [
            Document(page_content=content, metadata=dict(metadata or {}))
            for content, metadata in zip(contents, metadatas)
        ]
        self._bm25 = BM25Index(documents, title_repeat=self.title_repeat)
        return self._bm25

    def invoke(self, query: str) -> list:
        vector_docs = self.vector_store.similarity_search(query, k=self.candidate_k)
        bm25 = self._load_bm25()
        if bm25 is None:
            return vector_docs[: self.k]
        fused = rrf_fuse(
            [vector_docs, bm25.rank(query)],
            [self.vector_weight, 1 - self.vector_weight],
            k=self.rrf_k,
        )
        return fused[: self.k]
