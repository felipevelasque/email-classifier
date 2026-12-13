import pytest

import app.core.settings as settings
import app.services.classifier as classifier
import app.services.replier as replier
from app.core.rate_limit import limiter


@pytest.fixture(autouse=True)
def sem_apis_externas(monkeypatch):
    """Por padrão, os testes não chamam Hugging Face nem OpenAI."""
    monkeypatch.setattr(classifier, "HF_TOKEN", None)
    monkeypatch.setattr(replier, "OPENAI_KEY", None)
    monkeypatch.setattr(settings, "OPENAI_KEY", None)
    monkeypatch.setattr(settings, "LLM_CLASSIFIER", False)
    monkeypatch.setattr("time.sleep", lambda *_: None)


@pytest.fixture(autouse=True)
def zera_limite_de_requisicoes():
    """Cada teste começa com o contador de requisições vazio."""
    limiter.reset()
    yield
    limiter.reset()
