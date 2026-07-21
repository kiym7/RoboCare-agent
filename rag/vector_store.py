import hashlib
from pathlib import Path
from typing import Any

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from utils.config_handler import chroma_conf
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
        ids.append(
            hashlib.sha256(f"{source_id}:{index}".encode("utf-8")).hexdigest()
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

    def get_retriever(self):
        return self.vector_store.as_retriever(search_kwargs={"k": chroma_conf["k"]})

    @staticmethod
    def _load_file(path: str) -> list[Document]:
        suffix = Path(path).suffix.lower()
        if suffix == ".txt":
            return txt_loader(path)
        if suffix == ".pdf":
            return pdf_loader(path)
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
                chunks = self.splitter.split_documents(documents)
                if not chunks:
                    logger.warning("[加载知识库] %s 分片后没有有效内容，跳过", path)
                    continue
                ids = upsert_source_documents(self.vector_store, path, chunks)
                logger.info("[加载知识库] %s 已写入 %d 个切片", path, len(ids))
            except Exception:
                logger.exception("[加载知识库] %s 加载失败", path)


if __name__ == "__main__":
    from model.factory import EmbeddingsFactory

    service = VectorStoreService(EmbeddingsFactory().generator())
    service.load_document()
