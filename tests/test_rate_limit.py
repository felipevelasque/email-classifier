from fastapi.testclient import TestClient

from app.core.rate_limit import RateLimiter, limiter
from app.main import app

client = TestClient(app)


def test_libera_ate_o_limite_e_bloqueia_depois():
    rl = RateLimiter(max_requests=2, window_seconds=60)
    assert rl.check("1.1.1.1", now=0) == 0
    assert rl.check("1.1.1.1", now=1) == 0
    assert rl.check("1.1.1.1", now=2) == 58  # espera até a 1ª sair da janela


def test_conta_cada_ip_separado():
    rl = RateLimiter(max_requests=1, window_seconds=60)
    assert rl.check("1.1.1.1", now=0) == 0
    assert rl.check("2.2.2.2", now=0) == 0


def test_libera_de_novo_quando_a_janela_passa():
    rl = RateLimiter(max_requests=1, window_seconds=60)
    assert rl.check("1.1.1.1", now=0) == 0
    assert rl.check("1.1.1.1", now=30) > 0
    assert rl.check("1.1.1.1", now=60) == 0


def test_rota_responde_429_com_retry_after(monkeypatch):
    monkeypatch.setattr(limiter, "max_requests", 2)
    dados = {"email_text": "Qual o status do chamado 123?"}
    assert client.post("/api/analyze", data=dados).status_code == 200
    assert client.post("/api/analyze", data=dados).status_code == 200
    resp = client.post("/api/analyze", data=dados)
    assert resp.status_code == 429
    assert int(resp.headers["Retry-After"]) > 0


def test_limite_zero_desliga(monkeypatch):
    monkeypatch.setattr(limiter, "max_requests", 0)
    for _ in range(3):
        assert client.post("/api/analyze", data={"email_text": "Obrigado!"}).status_code == 200
