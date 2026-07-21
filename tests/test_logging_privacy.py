import logging
from types import SimpleNamespace

from langchain_core.messages import HumanMessage

from agent.tools.middleware import log_before_model
from utils.logger_handler import get_logger, logger


def test_default_logger_does_not_write_files():
    assert not any(isinstance(handler, logging.FileHandler) for handler in logger.handlers)


def test_file_logging_requires_explicit_opt_in(tmp_path):
    log_path = tmp_path / "explicit.log"
    explicit_logger = get_logger(
        "explicit-file-test",
        enable_file_logging=True,
        log_file=log_path,
    )

    explicit_logger.info("status only")

    assert log_path.read_text(encoding="utf-8").find("status only") >= 0


def test_model_logging_does_not_persist_message_content(caplog):
    secret = "private-user-message-4815"
    caplog.set_level(logging.DEBUG, logger="agent")

    log_before_model.before_model(
        {"messages": [HumanMessage(content=secret)]},
        SimpleNamespace(),
    )

    assert secret not in caplog.text
