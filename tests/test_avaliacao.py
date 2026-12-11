from collections import Counter

from evaluation.evaluate import LABELS, evaluate, load_dataset

# Acertos medidos com as regras atuais (62 de 90). Se uma mudança melhorar a
# acurácia, suba este número; se piorar, o teste avisa.
ACERTOS_MINIMOS = 62


def test_dataset_bem_formado():
    items = load_dataset()
    assert len(items) >= 50
    assert len({i["id"] for i in items}) == len(items)
    assert all(i["label"] in LABELS for i in items)
    assert all(i["text"].strip() for i in items)
    assert set(Counter(i["lang"] for i in items)) == {"pt", "en", "es"}


def test_acuracia_nao_piora():
    report = evaluate(load_dataset())
    acertos = report["total"] - len(report["erros"])
    assert not report["usou_hf"]
    assert acertos >= ACERTOS_MINIMOS, f"acertos caíram para {acertos}/{report['total']}"
