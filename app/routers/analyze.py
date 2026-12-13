# app/routers/analyze.py
import logging
import math
import time

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.core.rate_limit import rate_limit
from app.core.settings import MAX_TEXT_CHARS, MAX_UPLOAD_MB
from app.schemas import AnalyzeMeta, AnalyzeResponse
from app.services.classifier import classify_email, clean_text, detect_language, read_txt_pdf
from app.services.replier import ai_reply, reply_template

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


# Rota síncrona (def, não async def): as chamadas ao Hugging Face e à OpenAI são
# bloqueantes, então o FastAPI roda a rota num thread pool e o servidor continua
# atendendo outras requisições enquanto espera as APIs.
@router.post("/analyze", response_model=AnalyzeResponse, dependencies=[Depends(rate_limit)])
def analyze(
    email_file: UploadFile | None = File(None), email_text: str | None = Form(None)
) -> AnalyzeResponse:
    start = time.perf_counter()

    # --- normaliza texto colado ---
    raw_text = (email_text or "").strip()

    # --- validação de arquivo: pode vir o campo sem arquivo real ---
    # (alguns clientes mandam o campo com filename vazio)
    file_text = ""
    if email_file is not None and (email_file.filename or "").strip():
        # mede tamanho
        email_file.file.seek(0, 2)  # fim
        size = email_file.file.tell()
        email_file.file.seek(0)  # volta pro início
        if size > MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(413, detail=f"Arquivo muito grande. Limite: {MAX_UPLOAD_MB}MB.")

        # lê conteúdo (422 se vazio/ilegível)
        file_text = read_txt_pdf(email_file)

    # --- decide conteúdo final (combina texto+arquivo se ambos vierem) ---
    if raw_text and file_text:
        content = f"{raw_text}\n\n---\n[CONTEÚDO DO ANEXO]\n{file_text}"
    elif raw_text:
        content = raw_text
    elif file_text:
        content = file_text
    else:
        # aqui sim: nem texto útil, nem arquivo válido
        raise HTTPException(400, detail="Envie um arquivo .txt/.pdf ou cole o texto do email.")

    # limita o tamanho do texto analisado (e enviado às APIs externas)
    content = content[:MAX_TEXT_CHARS]

    # --- pipeline de classificação ---
    text_clean = clean_text(content)
    snippet = text_clean[:1000]

    # 🔹 detectar idioma do e-mail
    lang = detect_language(snippet, default="pt")

    # classificar
    category, confidence, signals, info = classify_email(content)

    # --- resposta ---
    fallbacks = []
    used_openai = False
    ai_text = ai_reply(category, snippet, signals, lang=lang)
    if ai_text:
        reply_text = ai_text
        used_openai = True
    else:
        reply_text = reply_template(category, signals, lang=lang)
        fallbacks.append("templates")

    logger.info(
        "analyze_result",
        extra={
            "category": category,
            "confidence": confidence,
            "signals": signals[:6],  # limita o tamanho do log
            "used_hf": info.get("used_hf", False),
            "used_openai": used_openai,
        },
    )

    # --- meta ---
    elapsed_ms = max(1, math.ceil((time.perf_counter() - start) * 1000))
    meta = AnalyzeMeta(
        language=lang,
        signals=signals,
        used_hf=info.get("used_hf", False),
        decided_by=info.get("decided_by", "regras"),
        used_llm=info.get("used_llm", False),
        llm_reason=info.get("llm_reason"),
        used_openai=used_openai,
        fallbacks=fallbacks,
        overrides=info.get("overrides"),
        elapsed_ms=elapsed_ms,
        output_size=len(reply_text or ""),
    )

    return AnalyzeResponse(category=category, confidence=confidence, reply=reply_text, meta=meta)
