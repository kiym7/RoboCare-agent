from langchain_core.documents import Document

from rag import vector_store


class FakeVectorStore:
    def __init__(self):
        self.records = {}

    def delete(self, ids=None, where=None):
        if ids:
            for item_id in ids:
                self.records.pop(item_id, None)
        if where:
            key, value = next(iter(where.items()))
            self.records = {
                item_id: document
                for item_id, document in self.records.items()
                if document.metadata.get(key) != value
            }

    def add_documents(self, documents, ids):
        for item_id, document in zip(ids, documents, strict=True):
            self.records[item_id] = document
        return ids


def docs(*contents):
    return [Document(page_content=content, metadata={"section": index}) for index, content in enumerate(contents)]


def test_repeated_source_upsert_is_idempotent(tmp_path):
    store = FakeVectorStore()
    source = tmp_path / "guide.txt"

    first_ids = vector_store.upsert_source_documents(store, source, docs("a", "b", "c"))
    second_ids = vector_store.upsert_source_documents(store, source, docs("a", "b", "c"))

    assert first_ids == second_ids
    assert len(store.records) == 3


def test_updating_source_removes_stale_extra_chunks(tmp_path):
    store = FakeVectorStore()
    source = tmp_path / "guide.txt"
    vector_store.upsert_source_documents(store, source, docs("old-a", "old-b", "old-c"))

    ids = vector_store.upsert_source_documents(store, source, docs("new-a"))

    assert len(ids) == 1
    assert len(store.records) == 1
    assert next(iter(store.records.values())).page_content == "new-a"


def test_different_sources_get_different_ids(tmp_path):
    store = FakeVectorStore()

    first = vector_store.upsert_source_documents(store, tmp_path / "a.txt", docs("same"))
    second = vector_store.upsert_source_documents(store, tmp_path / "b.txt", docs("same"))

    assert first != second
    assert len(store.records) == 2
