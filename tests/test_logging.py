import logging

from pythonjsonlogger.json import JsonFormatter

from app.core.logging import setup_logger


def test_log_em_json_usa_python_json_logger(monkeypatch):
    monkeypatch.setenv("LOG_FORMAT", "json")
    setup_logger()
    assert isinstance(logging.getLogger().handlers[0].formatter, JsonFormatter)


def test_log_em_texto_por_padrao(monkeypatch):
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    setup_logger()
    assert not isinstance(logging.getLogger().handlers[0].formatter, JsonFormatter)
