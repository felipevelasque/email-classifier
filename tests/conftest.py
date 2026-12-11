import pytest

import app.services.classifier as classifier
import app.services.replier as replier


@pytest.fixture(autouse=True)
def sem_apis_externas(monkeypatch):
    """Por padrão, os testes não chamam Hugging Face nem OpenAI."""
    monkeypatch.setattr(classifier, "HF_TOKEN", None)
    monkeypatch.setattr(replier, "OPENAI_KEY", None)
    monkeypatch.setattr("time.sleep", lambda *_: None)
