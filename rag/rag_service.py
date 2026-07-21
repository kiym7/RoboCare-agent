"""Retrieve knowledge documents and summarize them with the chat model."""

from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate

from rag.vector_store import VectorStoreService
from utils.prompt_loader import load_rag_prompts


class RagSummarizeService:
    def __init__(self, chat_model, embedding_model):
        self.vector_store = VectorStoreService(embedding_model)
        self.retriever = self.vector_store.get_retriever()
        self.prompt_template = PromptTemplate.from_template(load_rag_prompts())
        self.chain = self.prompt_template | chat_model | StrOutputParser()

    def retriever_docs(self, query: str) -> list[Document]:
        return self.retriever.invoke(query)

    def rag_summarize(self, query: str) -> str:
        context_docs = self.retriever_docs(query)
        context = "\n".join(
            f"【参考资料{index}】: 参考资料：{doc.page_content} | 参考元数据：{doc.metadata}"
            for index, doc in enumerate(context_docs, start=1)
        )
        return self.chain.invoke({"input": query, "context": context})
