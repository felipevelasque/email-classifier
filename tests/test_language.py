import pytest

from app.services.classifier import detect_language


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("Hello, I am going to send the report tomorrow.", "en"),
        ("This point is my choice.", "en"),
        ("Olá, o sistema não está funcionando.", "pt"),
        ("Oi, tudo bem? Preciso do boleto.", "pt"),
        ("Hola, el sistema no funciona desde ayer.", "es"),
        ("Buenas tardes, gracias por la ayuda.", "es"),
    ],
)
def test_detecta_idioma(texto, esperado):
    assert detect_language(texto) == esperado


def test_texto_vazio_usa_idioma_padrao():
    assert detect_language("", default="pt") == "pt"
    assert detect_language("   ", default="en") == "en"
