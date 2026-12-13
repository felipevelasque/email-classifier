# app/schemas.py
from typing import Any

from pydantic import BaseModel, Field


class AnalyzeMeta(BaseModel):
    language: str = "pt"
    signals: list[str] = []
    used_hf: bool = False
    # "modelo": a categoria veio do Hugging Face; "regras": veio das regras.
    decided_by: str = Field("regras", pattern="^(modelo|regras)$")
    used_openai: bool = False
    fallbacks: list[str] = []
    overrides: dict[str, Any] | None = None
    elapsed_ms: int | None = None
    output_size: int | None = None


class AnalyzeResponse(BaseModel):
    category: str = Field(pattern="^(Produtivo|Improdutivo)$")
    # Probabilidade do modelo para a categoria. None quando quem decidiu foram as regras.
    confidence: float | None = Field(None, ge=0, le=1)
    reply: str
    meta: AnalyzeMeta
