import pytest

import app.services.classifier as classifier
from app.services.classifier import classify_email


@pytest.mark.parametrize(
    "texto",
    [
        "Bom dia, o sistema está com erro ao gerar o boleto. Podem verificar?",
        "Não recebi retorno do meu último e-mail sobre o contrato.",
        "qual o status?",
        "URGENTE: não consigo acessar o sistema",
        "I can't log in, my account is locked.",
        "No puedo acceder a la plataforma desde ayer.",
        "Favor alterar o e-mail de contato da nossa conta.",
        "O problema ainda não foi resolvido, podem olhar de novo?",
    ],
)
def test_emails_que_pedem_acao_sao_produtivos(texto):
    categoria, confianca, _, _ = classify_email(texto)
    assert categoria == "Produtivo"
    assert 0 < confianca <= 1


@pytest.mark.parametrize(
    "texto",
    [
        "Muito obrigado pela ajuda!",
        "Feliz natal a todos da equipe",
        "Problema resolvido, pode desconsiderar.",
        "Convite para o nosso webinar de lançamento",
        "Merry Christmas to the whole team!",
        "¡Buen fin de semana a todos!",
        "Estou fora do escritório até segunda, com acesso limitado ao e-mail.",
        "The incident has been resolved, no action needed.",
        "Ok, combinado.",
    ],
)
def test_emails_sem_acao_sao_improdutivos(texto):
    categoria, _, _, _ = classify_email(texto)
    assert categoria == "Improdutivo"


def test_nao_descarta_sinais_quando_ha_obrigado():
    _, _, sinais, _ = classify_email("Obrigado, segue o anexo com o contrato.")
    assert sinais[0] == "obrigado"
    assert {"anexo", "contrato"} <= set(sinais)


def test_sinais_sem_duplicatas():
    _, _, sinais, _ = classify_email("Muito obrigado! Obrigado mesmo pelo anexo.")
    assert len(sinais) == len(set(sinais))


def test_problema_detectado_tem_confianca_minima(monkeypatch):
    # O modelo devolve Produtivo com confiança baixa; um erro explícito deve elevar para 0.80.
    monkeypatch.setattr(classifier, "hf_zero_shot", lambda _texto: ("Produtivo", 0.55))
    categoria, confianca, _, info = classify_email("o sistema está com erro")
    assert categoria == "Produtivo"
    assert confianca >= 0.80
    assert info["used_hf"] is True
    assert info["overrides"]["issue_detected"] is True


def test_usa_regras_quando_hugging_face_nao_esta_configurado():
    _, _, _, info = classify_email("Preciso da nota fiscal")
    assert info["used_hf"] is False


def test_nf_isolado_vira_sinal_mas_dentro_de_palavra_nao():
    _, _, sinais, _ = classify_email("Pode enviar a NF do pedido?")
    assert "nf" in sinais
    _, _, sinais, _ = classify_email("Informações sobre a conferência")
    assert "nf" not in sinais


@pytest.mark.parametrize(
    "termo, texto",
    [
        ("nota fiscal", "segue a nota fiscal do mês"),
        ("feliz natal", "Feliz   Natal!"),
        ("muito obrigado", "muito obrigado pelo retorno"),
    ],
)
def test_termos_com_mais_de_uma_palavra_dao_match(termo, texto):
    from app.services.classifier import _literal_to_regex, normalize

    assert _literal_to_regex(termo).search(normalize(texto))
