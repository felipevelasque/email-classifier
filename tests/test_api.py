import io

from fastapi.testclient import TestClient

import app.routers.analyze as analyze
import app.services.classifier as classifier
from app.main import app

client = TestClient(app)


def _pdf_em_branco() -> bytes:
    """PDF válido com uma página sem nenhum texto."""
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>",
    ]
    saida = io.BytesIO()
    saida.write(b"%PDF-1.4\n")
    offsets = []
    for i, corpo in enumerate(objetos, start=1):
        offsets.append(saida.tell())
        saida.write(b"%d 0 obj\n" % i + corpo + b"\nendobj\n")
    xref = saida.tell()
    saida.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1))
    for off in offsets:
        saida.write(b"%010d 00000 n \n" % off)
    saida.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objetos) + 1, xref)
    )
    return saida.getvalue()


def test_healthz():
    assert client.get("/healthz").json() == {"ok": True}


def test_analisa_texto_colado():
    r = client.post(
        "/api/analyze", data={"email_text": "O sistema está com erro, podem verificar?"}
    )
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["category"] == "Produtivo"
    assert corpo["reply"]
    assert corpo["meta"]["language"] == "pt"
    assert corpo["meta"]["used_openai"] is False
    assert corpo["meta"]["fallbacks"] == ["templates"]
    # Sem Hugging Face, quem decide são as regras, e elas não calculam confiança.
    assert corpo["confidence"] is None
    assert corpo["meta"]["decided_by"] == "regras"


def test_analisa_arquivo_txt():
    arquivo = ("email.txt", b"Muito obrigado pela ajuda!", "text/plain")
    r = client.post("/api/analyze", files={"email_file": arquivo})
    assert r.status_code == 200
    assert r.json()["category"] == "Improdutivo"


def test_sem_texto_e_sem_arquivo_devolve_400():
    assert client.post("/api/analyze", data={"email_text": "   "}).status_code == 400


def test_formato_nao_suportado_devolve_415():
    arquivo = ("email.docx", b"conteudo", "application/octet-stream")
    assert client.post("/api/analyze", files={"email_file": arquivo}).status_code == 415


def test_txt_vazio_devolve_422():
    arquivo = ("vazio.txt", b"   ", "text/plain")
    assert client.post("/api/analyze", files={"email_file": arquivo}).status_code == 422


def test_pdf_sem_texto_devolve_422():
    arquivo = ("scan.pdf", _pdf_em_branco(), "application/pdf")
    r = client.post("/api/analyze", files={"email_file": arquivo})
    assert r.status_code == 422
    assert "sem texto" in r.json()["detail"]


def test_pdf_corrompido_devolve_415():
    arquivo = ("quebrado.pdf", b"isto nao e um pdf", "application/pdf")
    assert client.post("/api/analyze", files={"email_file": arquivo}).status_code == 415


def test_respeita_o_limite_de_upload_configurado(monkeypatch):
    monkeypatch.setattr(analyze, "MAX_UPLOAD_MB", 1)
    grande = ("grande.txt", b"a " * (700 * 1024), "text/plain")  # ~1,4 MB
    r = client.post("/api/analyze", files={"email_file": grande})
    assert r.status_code == 413
    assert "1MB" in r.json()["detail"]


def test_corta_texto_acima_do_limite(monkeypatch):
    recebido = {}

    def classify_falso(conteudo):
        recebido["tamanho"] = len(conteudo)
        return "Produtivo", 0.7, [], {"used_hf": False, "overrides": {}}

    monkeypatch.setattr(analyze, "MAX_TEXT_CHARS", 100)
    monkeypatch.setattr(analyze, "classify_email", classify_falso)
    r = client.post("/api/analyze", data={"email_text": "erro " * 200})
    assert r.status_code == 200
    assert recebido["tamanho"] == 100


def test_api_mostra_o_motivo_quando_a_llm_decide(monkeypatch):
    from app.services.llm_classifier import LLMClassification

    monkeypatch.setattr(
        classifier,
        "llm_classify",
        lambda _t: LLMClassification(categoria="Improdutivo", motivo="Só agradece."),
    )
    corpo = client.post("/api/analyze", data={"email_text": "Valeu!"}).json()
    assert corpo["category"] == "Improdutivo"
    assert corpo["confidence"] is None
    assert corpo["meta"]["decided_by"] == "llm"
    assert corpo["meta"]["llm_reason"] == "Só agradece."
