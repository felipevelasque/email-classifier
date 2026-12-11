# app/schemas.py
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

class AnalyzeMeta(BaseModel):
    language: str = "pt"
    signals: List[str] = []
    used_hf: bool = False
    # "modelo": a categoria veio do Hugging Face; "regras": veio das regras.
    decided_by: str = Field("regras", pattern="^(modelo|regras)$")
    used_openai: bool = False
    fallbacks: List[str] = []
    overrides: Optional[Dict[str, Any]] = None
    elapsed_ms: Optional[int] = None
    output_size: Optional[int] = None

class AnalyzeResponse(BaseModel):
    category: str = Field(pattern="^(Produtivo|Improdutivo)$")
    # Probabilidade do modelo para a categoria. None quando quem decidiu foram as regras.
    confidence: Optional[float] = Field(None, ge=0, le=1)
    reply: str
    meta: AnalyzeMeta
