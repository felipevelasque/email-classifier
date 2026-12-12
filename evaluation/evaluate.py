"""Mede a acurácia do classificador num conjunto de e-mails rotulados à mão.

Uso:
    python -m evaluation.evaluate          # só regras (sem APIs externas)
    python -m evaluation.evaluate --hf     # usa o Hugging Face se HF_TOKEN estiver definido
    python -m evaluation.evaluate --llm    # usa a LLM (saída estruturada) se OPENAI_API_KEY estiver definida
    python -m evaluation.evaluate --conjunto teste   # mede no conjunto separado (holdout.jsonl)
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import app.core.settings as settings
import app.services.classifier as classifier

DATASET = Path(__file__).with_name("dataset.jsonl")
# Conjunto separado: não é usado para ajustar as regras, só para medir.
HOLDOUT = Path(__file__).with_name("holdout.jsonl")
CONJUNTOS = {"ajuste": DATASET, "teste": HOLDOUT}
LABELS = ("Produtivo", "Improdutivo")


def load_dataset(path: Path = DATASET) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def evaluate(items: list[dict]) -> dict:
    """Classifica cada e-mail e calcula acurácia geral, por idioma e por classe."""
    results = []
    for item in items:
        predicted, _, _, meta = classifier.classify_email(item["text"])
        results.append({**item, "predicted": predicted, "decided_by": meta["decided_by"]})

    def accuracy(rows: list[dict]) -> float:
        return sum(r["predicted"] == r["label"] for r in rows) / len(rows) if rows else 0.0

    per_lang = {
        lang: accuracy([r for r in results if r["lang"] == lang])
        for lang in sorted({r["lang"] for r in results})
    }

    confusion = Counter((r["label"], r["predicted"]) for r in results)
    per_class = {}
    for label in LABELS:
        tp = confusion[(label, label)]
        predicted_as = sum(v for (_, p), v in confusion.items() if p == label)
        actual = sum(v for (t, _), v in confusion.items() if t == label)
        per_class[label] = {
            "precisao": tp / predicted_as if predicted_as else 0.0,
            "recall": tp / actual if actual else 0.0,
            "total": actual,
        }

    return {
        "total": len(results),
        "acuracia": accuracy(results),
        "por_idioma": per_lang,
        "por_classe": per_class,
        "confusao": {f"{t} -> {p}": v for (t, p), v in sorted(confusion.items())},
        "decidido_por": dict(Counter(r["decided_by"] for r in results)),
        "erros": [r for r in results if r["predicted"] != r["label"]],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--hf", action="store_true", help="usa o Hugging Face (precisa de HF_TOKEN)"
    )
    parser.add_argument(
        "--llm",
        action="store_true",
        help="usa a LLM com saída estruturada (precisa de OPENAI_API_KEY)",
    )
    parser.add_argument(
        "--conjunto",
        choices=sorted(CONJUNTOS),
        default="ajuste",
        help="ajuste: os 90 e-mails usados para ajustar as regras; teste: os e-mails separados",
    )
    args = parser.parse_args()

    # Sem as flags, mede só as regras, mesmo que o .env tenha chaves.
    if not args.hf:
        classifier.HF_TOKEN = None
    settings.LLM_CLASSIFIER = args.llm
    if args.llm and not settings.OPENAI_KEY:
        parser.error("--llm precisa de OPENAI_API_KEY no ambiente ou no .env")
    if args.hf and not classifier.HF_TOKEN:
        parser.error("--hf precisa de HF_API_TOKEN no ambiente ou no .env")

    report = evaluate(load_dataset(CONJUNTOS[args.conjunto]))

    print(f"Conjunto: {args.conjunto}")
    # Mostra quem decidiu de fato: a LLM ou o Hugging Face podem falhar e cair nas regras.
    print(f"Decidido por: {report['decidido_por']}")
    print(f"Acurácia: {report['acuracia']:.1%} ({report['total']} e-mails)")
    for lang, acc in report["por_idioma"].items():
        print(f"  {lang}: {acc:.1%}")
    for label, m in report["por_classe"].items():
        print(
            f"{label}: precisão {m['precisao']:.1%}, recall {m['recall']:.1%} ({m['total']} e-mails)"
        )
    print("Matriz de confusão (real -> previsto):")
    for k, v in report["confusao"].items():
        print(f"  {k}: {v}")
    if report["erros"]:
        print("Erros:")
        for r in report["erros"]:
            print(f"  [{r['id']}] esperado {r['label']}, previsto {r['predicted']}: {r['text']}")


if __name__ == "__main__":
    main()
