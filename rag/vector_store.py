import hashlib
from pathlib import Path
from typing import Any

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.entries import parse_entry_file
from rag.hybrid import HybridRetriever
from utils.config_handler import chroma_conf, rag_conf
from utils.file_handler import listdir_with_allowed_type, pdf_loader, txt_loader
from utils.logger_handler import logger
from utils.path_tool import get_abs_path


def _source_identity(source_path: str | Path) -> tuple[str, str]:
    resolved = Path(source_path).resolve()
    normalized = resolved.as_posix().casefold()
    source_id = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return source_id, str(resolved)


def upsert_source_documents(
    vector_store: Any,
    source_path: str | Path,
    documents: list[Document],
) -> list[str]:
    """Replace all chunks for one source using stable deterministic IDs."""
    source_id, resolved_path = _source_identity(source_path)
    prepared: list[Document] = []
    ids: list[str] = []

    for index, document in enumerate(documents):
        metadata = dict(document.metadata)
        metadata.update({"source_id": source_id, "source_path": resolved_path})
        prepared.append(Document(page_content=document.page_content, metadata=metadata))
        # Entry-level idempotency: TXT entries keep a stable id derived from
        # their item_id, so re-ingesting an edited file replaces entries in
        # place; other chunks (PDF) fall back to positional ids. The whole
        # source is still deleted first, so removed entries never linger.
        identity = metadata.get("item_id") or index
        ids.append(
            hashlib.sha256(f"{source_id}:{identity}".encode("utf-8")).hexdigest()
        )

    vector_store.delete(where={"source_id": source_id})
    if prepared:
        vector_store.add_documents(prepared, ids=ids)
    return ids


class VectorStoreService:
    def __init__(self, embedding_model):
        self.vector_store = Chroma(
            collection_name=chroma_conf["collection_name"],
            embedding_function=embedding_model,
            persist_directory=get_abs_path(chroma_conf["persist_directory"]),
        )
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chroma_conf["chunk_size"],
            chunk_overlap=chroma_conf["chunk_overlap"],
            separators=chroma_conf["separators"],
            length_function=len,
        )
        self._hybrid_retriever = None

    def get_retriever(self):
        if not rag_conf.get("hybrid_enabled", True):
            return self.vector_store.as_retriever(search_kwargs={"k": chroma_conf["k"]})
        if self._hybrid_retriever is None:
            self._hybrid_retriever = HybridRetriever(
                self.vector_store,
                k=chroma_conf["k"],
                candidate_k=rag_conf.get("hybrid_candidate_k", 50),
                vector_weight=rag_conf.get("hybrid_vector_weight", 0.85),
                rrf_k=rag_conf.get("hybrid_rrf_k", 60),
                title_repeat=rag_conf.get("bm25_title_repeat", 3),
            )
        return self._hybrid_retriever

    def _load_file(self, path: str) -> list[Document]:
        suffix = Path(path).suffix.lower()
        if suffix == ".txt":
            # Entry-structured TXT: one Document per numbered entry.
            # Falls back to fixed-size chunking if no entries parse.
            entries = parse_entry_file(path)
            if entries:
                return [
                    Document(
                        page_content=entry["text"],
                        metadata={
                            "item_id": entry["item_id"],
                            "doc": entry["doc"],
                            "category": entry["category"],
                            "title": entry["title"],
                        },
                    )
                    for entry in entries
                ]
            return self.splitter.split_documents(txt_loader(path))
        if suffix == ".pdf":
            return self.splitter.split_documents(pdf_loader(path))
        return []

    def load_document(self) -> None:
        """Load every supported source with idempotent source-level replacement."""
        paths = listdir_with_allowed_type(
            get_abs_path(chroma_conf["data_path"]),
            tuple(chroma_conf["allow_knowledge_file_type"]),
        )
        for path in paths:
            try:
                documents = self._load_file(path)
                if not documents:
                    logger.warning("[加载知识库] %s 没有有效文本内容，跳过", path)
                    continue
                ids = upsert_source_documents(self.vector_store, path, documents)
                logger.info("[加载知识库] %s 已写入 %d 个切片", path, len(ids))
            except Exception:
                logger.exception("[加载知识库] %s 加载失败", path)
        if self._hybrid_retriever is not None:
            self._hybrid_retriever.invalidate()


if __name__ == "__main__":
    from model.factory import EmbeddingsFactory

    service = VectorStoreService(EmbeddingsFactory().generator())
    service.load_document()
