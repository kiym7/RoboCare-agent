from model.factory import ChatModelFactory


def test_chat_model_leaves_retries_to_the_sse_policy(monkeypatch):
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")

    model = ChatModelFactory().generator()

    assert model.max_retries == 1
