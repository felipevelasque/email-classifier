from collections import Counter

import pytest

from evaluation.evaluate import CONJUNTOS, HOLDOUT, LABELS, evaluate, load_dataset

# Acertos medidos com as regras atuais. Se uma mudança melhorar a acurácia,
# suba o número; se piorar, o teste avisa.
ACERTOS_MINIMOS = 90  # de 90, no conjunto usado para ajustar as regras
ACERTOS_MINIMOS_TESTE = 32  # de 36, no conjunto separado


@pytest.mark.parametrize("conjunto", sorted(CONJUNTOS))
def test_dataset_bem_formado(conjunto):
    items = load_dataset(CONJUNTOS[conjunto])
    assert len(items) >= 30
    assert len({i["id"] for i in items}) == len(items)
    assert all(i["label"] in LABELS for i in items)
    assert all(i["text"].strip() for i in items)
    assert set(Counter(i["lang"] for i in items)) == {"pt", "en", "es"}


def test_acuracia_nao_piora():
    report = evaluate(load_dataset())
    acertos = report["total"] - len(report["erros"])
    assert report["decidido_por"] == {"regras": report["total"]}
    assert acertos >= ACERTOS_MINIMOS, f"acertos caíram para {acertos}/{report['total']}"


def test_conjuntos_nao_se_repetem():
    ajuste = {i["text"] for i in load_dataset()}
    teste = {i["text"] for i in load_dataset(HOLDOUT)}
    assert not ajuste & teste


def test_acuracia_no_conjunto_separado_nao_piora():
    report = evaluate(load_dataset(HOLDOUT))
    acertos = report["total"] - len(report["erros"])
    assert acertos >= ACERTOS_MINIMOS_TESTE, f"acertos caíram para {acertos}/{report['total']}"
