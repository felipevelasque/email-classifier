# app/services/classifier.py
import io
import logging
import re
import time
from collections.abc import Iterable
from re import Pattern
from typing import Any

import requests
from fastapi import HTTPException, UploadFile
from langdetect import DetectorFactory, detect_langs
from pdfminer.high_level import extract_text as pdf_extract_text

from app.core.settings import HF_API_URL, HF_MODEL, HF_TOKEN
from app.services.llm_classifier import llm_classify

logger = logging.getLogger(__name__)

DetectorFactory.seed = 0

SUPPORTED = {"pt", "en", "es"}

# ============================================================================
# Helpers de regex padronizados
# ============================================================================

FLAGS = re.IGNORECASE


def normalize(text: str) -> str:
    try:
        from unidecode import unidecode

        return unidecode(text.lower().strip())
    except Exception:
        return text.lower()


def _literal_to_regex(term: str) -> Pattern:
    """
    Converte um termo literal para regex robusto:
    - Escapa metacaracteres do termo
    - Substitui espaços por \\s+ para tolerar múltiplos espaços/pontuações
    - Adiciona bordas de palavra \\b...\\b
    """
    words = normalize(term).split()
    pat = r"\b" + r"\s+".join(re.escape(w) for w in words) + r"\b"
    return re.compile(pat, FLAGS)


def _compile_patterns(terms: Iterable[str]) -> list[Pattern]:
    return [_literal_to_regex(t) for t in terms]


def _compile_map_weights(weight_map: dict[str, float]) -> dict[str, Pattern]:
    """Mantém as chaves originais (para exibir nos chips), valor vira regex compilada."""
    return {k: _literal_to_regex(k) for k in weight_map}


def any_match(patterns: Iterable[Pattern], text: str) -> bool:
    return any(rx.search(text) for rx in patterns)


# ============================================================================
# Detecção de idioma (PT / EN / ES) com heurísticas
# ============================================================================

_EN_WHITELIST = {
    "hi",
    "hello",
    "hey",
    "good morning",
    "good afternoon",
    "good evening",
    "thanks",
    "thank you",
}
_ES_WHITELIST = {"hola", "buenas", "buenos dias", "buenas tardes", "gracias"}
_PT_WHITELIST = {"oi", "ola", "bom dia", "boa tarde", "boa noite", "obrigado", "obrigada"}

_PT_HINTS = {"esta", "nao", "funcionando", "obrigado", "prazo", "voces", "atualizacao"}


def _has_word(norm: str, words: Iterable[str]) -> bool:
    """True se alguma das palavras/expressões aparece como palavra inteira (não como pedaço de outra)."""
    return any(re.search(rf"\b{re.escape(w)}\b", norm) for w in words)


def detect_language(text: str, default: str = "pt") -> str:
    """
    Heurísticas diretas + langdetect como fallback.
    - Viés para PT quando há 'ola' (sem 'h') ou pistas típicas ('está', 'não', 'funcionando', etc.).
    - Suporta textos curtos e médios.
    """
    t = (text or "").strip()
    if not t:
        return default

    norm = normalize(t)

    # Heurísticas diretas PT/ES
    if _has_word(norm, ["hola"]):
        return "es"
    if _has_word(norm, ["ola"]):
        return "pt"

    # Pistas explícitas de PT (sem acento por causa de normalize)
    if _has_word(norm, _PT_HINTS):
        return "pt"

    # Whitelists
    if _has_word(norm, _PT_WHITELIST):
        return "pt"
    if _has_word(norm, _ES_WHITELIST):
        return "es"
    if _has_word(norm, _EN_WHITELIST):
        return "en"

    # Fallback: langdetect
    try:
        langs = detect_langs(t)
        top = max(langs, key=lambda x: x.prob)
        lang, prob = top.lang, float(top.prob)

        # Se langdetect apontar ES mas houver indícios fortes de PT, favorece PT
        # Baixa confiança + frase muito curta → viés a EN se ascii
        if prob < 0.75 and len(t) <= 25 and t.isascii() and any(c.isalpha() for c in t):
            return "en"

        return lang if lang in SUPPORTED else default
    except Exception:
        return default


# ============================================================================
# Limpeza e leitura de arquivos
# ============================================================================

HTML_TAG_RE = re.compile(r"<[^>]+>")
SIGN_RE = re.compile(r"(?is)(atenciosamente,.*$|kind regards,.*$|--+\s*\n.*$)")


def clean_text(text: str) -> str:
    text = text or ""
    text = HTML_TAG_RE.sub(" ", text)
    text = SIGN_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def read_txt_pdf(file: UploadFile) -> str:
    name = (file.filename or "").lower()
    blob = file.file.read()

    if name.endswith(".txt"):
        text = blob.decode(errors="ignore")
        if not text.strip():
            raise HTTPException(422, detail="TXT vazio ou ilegível.")
        return text

    if name.endswith(".pdf"):
        try:
            with io.BytesIO(blob) as f:
                text = pdf_extract_text(f)
        except Exception as e:
            raise HTTPException(415, detail="PDF não suportado (envie PDF pesquisável).") from e
        if not text.strip():
            raise HTTPException(422, detail="PDF sem texto (escaneado/sem OCR) ou vazio.")
        return text

    raise HTTPException(415, detail="Formato não suportado. Use .txt ou .pdf.")


# ============================================================================
# Vocabulários → regex
# ============================================================================

# Listas de vocabulário: o formatador não mexe aqui, para manter os termos agrupados.
# fmt: off
POS_SIGNALS = {
    "anexo": 1.4, "arquivo": 1.2, "solicitacao": 1.3, "pedido": 1.0, "status": 1.4,
    "andamento": 1.1, "atualizacao": 1.1, "erro": 1.5, "sistema": 1.0,
    "prazo": 1.2, "urgente": 1.4, "nota fiscal": 1.2, "nf": 1.1, "contrato": 1.2,
    "chamado": 1.3, "protocolo": 1.0, "boleto": 1.0, "fatura": 1.0,
}
NEG_SIGNALS = {
    "obrigado": 2.2, "muito obrigado": 2.5, "agradeco": 2.2, "agradecimento": 2.5,
    "feliz natal": 2.5, "feliz ano": 2.2, "ano novo": 2.0, "parabens": 2.0,
    "newsletter": 1.6, "divulgacao": 1.5, "marketing": 1.5, "convite": 1.4,
    "bom dia": 0.6, "boa tarde": 0.6, "boa noite": 0.6,
}

RX_POS = _compile_map_weights(POS_SIGNALS)
RX_NEG = _compile_map_weights(NEG_SIGNALS)

REQUEST_TERMS_RX = _compile_patterns([
    # pt
    "verificar","poderiam verificar","podem verificar","informar","enviar","mandar",
    "emitir","atualizar","abrir","analisar","corrigir","resolver","processar","gerar",
    # en
    "preciso","precisamos","gostaria","solicito","por favor","favor","peco que","pedimos","quero",
    "atualizem","alterem","cancelar","alterar","trocar",
    # en
    "check","could you","can you","please send","share","provide","issue","update","open","fix","resolve","process","generate",
    "please","i need","we need","would like","need to","cancel","change","i want",
    # es
    "verificar","podrian","pueden","enviar","mandar","emitir","actualizar","abrir","analizar","corregir","resolver","procesar","generar",
    "necesito","necesitamos","me gustaria","quisiera","solicito","les pido","pido que","quiero",
    "actualicen","cambien","cambiar","cancelar",
])
INFO_TERMS_RX = _compile_patterns(["status","prazo","andamento","atualizacao","update","eta","estado","plazo"])

ACTION_HINTS_RX = _compile_patterns([
    "status","andamento","prazo","erro","atualizacao","protocolo","chamado","contrato",
    "boleto","fatura","nota fiscal","nf","anexo","arquivo",
    "verificar","verifiquem","poderiam verificar","podem verificar","processado",
    "emitir","emissao","resolucao","correcao","resolver","eta",
])
GRATITUDE_HINTS_RX = _compile_patterns([
    "obrigado","muito obrigado","agradeco","agradecimento","feliz natal","feliz ano","ano novo","parabens",
])
FUNCTIONING_PHRASES_RX = _compile_patterns([
    "tudo funcionando","funcionando perfeitamente","problema resolvido","issue resolvida","resolvido",
])
WELL_WISHES_TERMS_RX = _compile_patterns([
    "espero que estejam bem","espero que esteja bem","otima semana","boa semana",
    "boa jornada","bom trabalho","tenha um bom dia","tenha uma boa semana",
    "desejo uma otima semana","bom fim de semana","bom feriado",
    "have a great weekend","have a nice weekend","have a great week","best wishes","all the best",
    "buen fin de semana","buena semana","te deseo lo mejor","les deseo",
])
GREETING_TERMS_RX = _compile_patterns([
    "ola","oi","bom dia","boa tarde","boa noite","tudo bem","como vai","como esta",
])

MARKETING_TERMS_RX = _compile_patterns([
    # pt
    "newsletter","divulgacao","marketing","convite","evento","webinar","lancamento","release","oferta","promocao",
    "desconto","descadastrar","inscreva-se","black friday",
    # en
    "offer","discount","promo","unsubscribe","sign up","register now","shop now","digest","black friday",
    # es
    "boletin","promocion","descuento","darte de baja","darse de baja","inscribete",
])
GRATITUDE_TERMS_RX = _compile_patterns([
    # pt
    "obrigado","obrigada","muito obrigado","agradeco","agradecimento","valeu",
    "feliz natal","feliz ano","ano novo","parabens","feliz aniversario","boas festas",
    # en
    "thank you","thanks","merry christmas","happy new year","happy holidays","happy birthday",
    "congratulations","congrats",
    # es
    "gracias","feliz navidad","ano nuevo","felicitaciones","felicidades","feliz cumpleanos",
])
RESOLVED_TERMS_RX = _compile_patterns([
    # pt
    "tudo funcionando","funcionando perfeitamente","problema resolvido","issue resolvida","resolvido","resolvida",
    "nao preciso","pode desconsiderar","pode cancelar","cancelar solicitacao","cancelada","cancelado",
    "desconsiderem","desconsidere","foi encerrado","foi fechado",
    # en
    "has been resolved","was resolved","is resolved","disregard","has been closed","was closed",
    # es
    "fue resuelta","fue resuelto","ya fue resuelta","resuelta","resuelto","ignoren","fue cerrado","fue cerrada",
])
# "não foi resolvido", "not resolved", "no se ha resuelto": o problema continua.
NEGATED_RESOLVED_RX = re.compile(
    r"\b(nao|not|no|nunca|never|ainda nao|todavia no)\s+(\w+\s+){0,2}"
    r"(resolvid[oa]|resolved|resuelt[oa]|fechad[oa]|closed|cerrad[oa])\b",
    FLAGS,
)
# Avisos que dizem com todas as letras que nada precisa ser feito.
NO_ACTION_TERMS_RX = _compile_patterns([
    # pt
    "fora do escritorio","ausente ate","de ferias ate","nenhuma acao necessaria","nao e necessario fazer nada",
    "nao precisa fazer nada","enviei por engano",
    # en
    "out of office","out of the office","no action needed","no action required","no action is needed",
    "sent by mistake","sent in error",
    # es
    "fuera de la oficina","no es necesario hacer nada","no hace falta hacer nada","lo envie por error","enviado por error",
])
# Comunicados e confirmações sem pedido.
INFO_ONLY_TERMS_RX = _compile_patterns([
    # pt
    "comunicado","lembrete","para conhecimento","so para registro","ok, combinado","combinado","recebido",
    "ate amanha","ate logo",
    # en
    "fyi","reminder","announcement","sounds good","noted","received","see you",
    # es
    "aviso","recordatorio","comunicado","de acuerdo","perfecto","recibido","nos vemos",
])
URGENCY_TERMS_RX = _compile_patterns([
    "urgente","urgencia","urgent","asap","o mais rapido possivel","priority","prioridade","lo antes posible",
])

FOLLOWUP_TERMS_RX = [
    re.compile(r"\bnao\s+responderam\b", FLAGS),
    re.compile(r"\bnao\s+recebi\s+retorno\b", FLAGS),
    re.compile(r"\bnao\s+tive\s+retorno\b", FLAGS),
    re.compile(r"\bsem\s+(resposta|retorno)\b", FLAGS),
    re.compile(r"\b(ultimo|meu\s+ultimo)\s+e[-\s]*mail\b", FLAGS),  # <- casa "email" e "e-mail"
    re.compile(r"\baguardo\s+retorno\b", FLAGS),
    re.compile(r"\bainda\s+nao\s+responderam\b", FLAGS),
    re.compile(r"\b(podem\s+responder|podem\s+me\s+retornar)\b", FLAGS),
    re.compile(r"\bfollow[-\s]*up\b", FLAGS),
]


# Padrões de erro/issue/acesso (já como regex "livre")
ERROR_PATTERNS_RX = [
    re.compile(p, FLAGS) for p in [
        r"\b(erro|error|bug|falha|falhou|trava|travou|crash|crashes|crashed|falla|fallo)\b",
        r"\b(problema|issue|incidente|incidencia)\b",
        r"\b(acessar|acesso|login|logar|log\s+in|autenticacao|senha|usuario|acceder|acceso|contrasena|password)\b",
        r"\b(nao\s+consigo|can'?t|cannot|unable\s+to|no\s+puedo)\b",
        r"\b(locked|bloquead[oa])\b",
        r"\b(is|are|esta|estan)\s+down\b|\bfora\s+do\s+ar\b|\bcaid[oa]\b",
        r"\bse\s+cierra\b|\bfecha\s+sozinh[oa]\b",
        r"\bnao\s+funciona\b",
        r"\bnao\s+esta\s+funcionando\b",
        r"\bno\s+funciona\b",
        r"\bnot\s+working\b",
        r"\bfora\s+do\s+ar\b",
    ]
]

STATUS_TERMS_RX = _compile_patterns(["status","prazo","andamento","update","eta","ticket"])
SHORT_STATUS_QUESTIONS = {
    "status","qual o status","e o status","como esta o status","status do chamado",
    "status do ticket","e o prazo","qual o prazo",
}
NF_RX = re.compile(r"\bnf\b|\bnota\s+fiscal\b", FLAGS)
# fmt: on


def normalize_signals(items: list[str]) -> list[str]:
    """Padroniza variações de 'obrigado', remove duplicatas e põe 'obrigado' primeiro."""
    out = []
    for s in items:
        s2 = re.sub(r"\s+", " ", (s or "").strip().lower())
        if s2 in {"muito obrigado", "obrigado!", "obrigado.", "obrigado,"}:
            s2 = "obrigado"
        out.append(s2)
    dedup = list(dict.fromkeys(out))
    if "obrigado" in dedup:
        dedup = ["obrigado"] + [x for x in dedup if x != "obrigado"]
    return dedup


def _has_issue(text_norm: str) -> bool:
    return any(rx.search(text_norm) for rx in ERROR_PATTERNS_RX)


def _no_action_notice(text_norm: str) -> bool:
    """Resposta automática de ausência, "nenhuma ação necessária", "enviei por engano"."""
    return any_match(NO_ACTION_TERMS_RX, text_norm)


def _is_resolved(text_norm: str) -> bool:
    return any_match(RESOLVED_TERMS_RX, text_norm) and not NEGATED_RESOLVED_RX.search(text_norm)


def has_action_intent(text_norm: str) -> bool:
    """Há evidência de que o e-mail pede algo: problema, pedido, pergunta ou cobrança de retorno."""
    if _no_action_notice(text_norm):
        return False
    return (
        _has_issue(text_norm)
        or any_match(REQUEST_TERMS_RX, text_norm)
        or "?" in text_norm
        or any(rx.search(text_norm) for rx in FOLLOWUP_TERMS_RX)
    )


# ============================================================================
# Sinais (agora com regex)
# ============================================================================


def detect_signals(text_norm: str) -> tuple[list[str], list[str], float]:
    pos_hits, neg_hits = [], []
    score = 0.0
    for key, rx in RX_POS.items():
        if rx.search(text_norm):
            pos_hits.append(key)
            score += POS_SIGNALS[key]
    for key, rx in RX_NEG.items():
        if rx.search(text_norm):
            neg_hits.append(key)
            score -= NEG_SIGNALS[key]
    return pos_hits, neg_hits, score


# ============================================================================
# Classificador por regras
# ============================================================================


def _has_any_rx(text_norm: str, patterns: Iterable[Pattern]) -> bool:
    return any(rx.search(text_norm) for rx in patterns)


def rule_classifier(text: str) -> tuple[str, list[str]]:
    """Classifica pelo saldo de sinais positivos e negativos. Não calcula probabilidade."""
    text_clean = clean_text(text)
    text_norm = normalize(text_clean)

    pos_hits, neg_hits, base_score = detect_signals(text_norm)

    pos_bonus = 0.0
    neg_bonus = 0.0
    if _has_any_rx(text_norm, ACTION_HINTS_RX):
        pos_bonus += 0.6
    if _has_any_rx(text_norm, FUNCTIONING_PHRASES_RX):
        neg_bonus += 0.8

    score = base_score + pos_bonus - neg_bonus

    if score > 0.6:
        category = "Produtivo"
    elif score < -0.6:
        category = "Improdutivo"
    # Sem sinal forte para nenhum lado, só é Produtivo se houver algo a fazer.
    elif has_action_intent(text_norm):
        category = "Produtivo"
    else:
        category = "Improdutivo"

    if _has_any_rx(text_norm, GRATITUDE_HINTS_RX) and not _has_any_rx(text_norm, ACTION_HINTS_RX):
        category = "Improdutivo"

    signals = list(dict.fromkeys(pos_hits + neg_hits))[:8]
    return category, signals


# ============================================================================
# Overrides finais (regex everywhere)
# ============================================================================


# Acima desta probabilidade, a categoria Improdutivo do modelo não é trocada por um pedido detectado.
MODEL_TRUST_THRESHOLD = 0.80


def apply_overrides(
    norm: str, category: str, signals: list[str], model_score: float | None = None
) -> tuple[str, list[str], dict[str, Any]]:
    """Ajusta a categoria com regras explícitas.

    model_score é a probabilidade que o modelo deu para `category`, ou None quando a
    categoria veio das regras.
    """
    meta: dict[str, Any] = {
        "issue_detected": False,
        "followup_detectado": False,
        "gratitude_no_action": False,
        "greeting_only": False,
        "action_over_low_conf": False,
        "marketing_newsletter": False,
        "resolved_or_cancelled": False,
        "info_only": False,
        "urgency_boost": False,
        "short_question_hint": False,
        "neutral_short": False,
        "noise_filter": [],
    }

    # 'nf' só vale se "nota fiscal" ou token isolado 'nf'
    if "nf" in signals and not NF_RX.search(norm):
        signals = [s for s in signals if s != "nf"]
        meta["noise_filter"].append("nf")

    # intenção de ação
    has_request_verb = any_match(REQUEST_TERMS_RX, norm)
    has_info_term = any_match(INFO_TERMS_RX, norm)
    has_question = "?" in norm
    no_action_notice = _no_action_notice(norm)
    has_issue = _has_issue(norm) and not no_action_notice
    has_followup = any(rx.search(norm) for rx in FOLLOWUP_TERMS_RX)

    has_action = not no_action_notice and (
        has_issue or has_request_verb or (has_info_term and has_question) or has_followup
    )
    meta["issue_detected"] = has_issue
    meta["followup_detectado"] = has_followup

    # (1) Gratidão/felicitações sem pedido -> Improdutivo
    has_gratitude = any_match(GRATITUDE_TERMS_RX, norm)
    if has_gratitude and not has_action:
        category = "Improdutivo"
        meta["gratitude_no_action"] = True
        if not any((s or "").strip().lower().startswith("obrigado") for s in signals):
            signals = ["obrigado"] + signals

    # (1.1) Saudação/well-wishes puro (curto) -> Improdutivo
    has_greeting = any_match(GREETING_TERMS_RX, norm)
    has_well_wishes = any_match(WELL_WISHES_TERMS_RX, norm)
    token_count = len(norm.split())

    is_short = token_count <= 6 and len(norm) <= 40
    if (
        (has_greeting or has_well_wishes)
        and not (has_action or has_question or has_issue)
        and is_short
    ):
        category = "Improdutivo"
        meta["greeting_only"] = True
        if "saudacao" not in signals:
            signals = ["saudacao"] + signals

    if meta["followup_detectado"]:
        category = "Produtivo"

    # (2) Marketing/newsletter/convite sem pedido -> Improdutivo
    if any_match(MARKETING_TERMS_RX, norm) and not has_action:
        category = "Improdutivo"
        meta["marketing_newsletter"] = True

    # (2.1) Comunicado ou confirmação sem pedido nem pergunta -> Improdutivo
    if any_match(INFO_ONLY_TERMS_RX, norm) and not has_action and not has_question:
        category = "Improdutivo"
        meta["info_only"] = True

    # (3) Resolvido/cancelado/"nenhuma ação" -> sempre Improdutivo
    if _is_resolved(norm) or no_action_notice:
        category = "Improdutivo"
        meta["resolved_or_cancelled"] = True

    # (4) Pedido detectado vence Improdutivo, a não ser que o e-mail diga que nada precisa
    # ser feito (3) ou que o modelo esteja seguro de que é Improdutivo.
    model_is_sure = model_score is not None and model_score > MODEL_TRUST_THRESHOLD
    if (
        has_action
        and category == "Improdutivo"
        and not meta["resolved_or_cancelled"]
        and not model_is_sure
    ):
        category = "Produtivo"
        meta["action_over_low_conf"] = True

    # (5) Urgência em e-mail Produtivo: só vira sinal
    if any_match(URGENCY_TERMS_RX, norm) and category == "Produtivo":
        meta["urgency_boost"] = True
        if "urgente" in norm and "urgente" not in signals:
            signals = ["urgente"] + signals

    # (6) Pergunta/solicitação curta sobre status/prazo
    status_terms_rx = STATUS_TERMS_RX
    short_len = len(norm) <= 40
    short_tokens = len(norm.split()) <= 6
    looks_like_question = (
        "?" in norm
        or norm.strip() in SHORT_STATUS_QUESTIONS
        or any(rx.search(norm.strip()) for rx in status_terms_rx)
        or any(re.search(rf"{rx.pattern}\s+por\s+favor", norm) for rx in status_terms_rx)
        or bool(re.search(r"\b(qual|sobre|e\s*o|e\s*quanto)\b", norm))
    )
    has_status_term = any_match(status_terms_rx, norm)

    if (short_len or short_tokens) and has_status_term and looks_like_question:
        category = "Produtivo"
        meta["short_question_hint"] = True

    signals = normalize_signals(signals)

    # (7) Muito curta & neutra -> Improdutivo
    neutral_short = len(norm.split()) <= 2 and len(norm) <= 12
    has_marketing = any_match(MARKETING_TERMS_RX, norm)
    has_resolved = _is_resolved(norm)

    if neutral_short and not (
        has_action or has_status_term or has_gratitude or has_marketing or has_resolved
    ):
        category = "Improdutivo"
        meta["neutral_short"] = True

    return category, signals, meta


# ============================================================================
# HF zero-shot
# ============================================================================


def hf_zero_shot(text: str) -> tuple[str, float] | None:
    if not HF_TOKEN:
        return None
    url = f"{HF_API_URL}/{HF_MODEL}"
    headers = {"Authorization": f"Bearer {HF_TOKEN}"}
    payload = {
        "inputs": text,
        "parameters": {
            "candidate_labels": ["Produtivo", "Improdutivo"],
            "hypothesis_template": "Este email requer uma ação imediata da equipe: {}.",
        },
    }
    retries, backoff = 3, 2
    for attempt in range(1, retries + 1):
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=10)
            r.raise_for_status()
            data = r.json()
            labels = data.get("labels") or []
            scores = data.get("scores") or []
            if not labels or not scores:
                return None
            return labels[0], float(scores[0])
        except Exception as e:
            if attempt == retries:
                logger.warning("hf_falhou", extra={"tentativas": retries, "erro": str(e)})
                return None
            time.sleep(backoff**attempt)
    return None


# ============================================================================
# Pipeline principal
# ============================================================================


def classify_email(content: str) -> tuple[str, float | None, list[str], dict[str, Any]]:
    """
    Retorna: category, confidence, signals, meta_info
    meta_info: {"used_hf": bool, "used_llm": bool, "decided_by": "llm" | "modelo" | "regras",
                "llm_reason": str | None, "overrides": {...} | None}

    Ordem: LLM com saída estruturada (se LLM_CLASSIFIER estiver ligado), depois o
    modelo zero-shot do Hugging Face, depois as regras. Quando a LLM decide, as
    regras não mexem na categoria (overrides é None).

    confidence é a probabilidade que o modelo zero-shot deu para a categoria final.
    Quando quem decide são as regras (sem Hugging Face, ou quando uma regra troca
    a categoria do modelo), ela é None: as regras não calculam uma probabilidade.
    """
    text_clean = clean_text(content)
    norm = normalize(text_clean)

    pos_hits, neg_hits, _ = detect_signals(norm)
    signals = list(dict.fromkeys(pos_hits + neg_hits))[:8]

    llm_result = llm_classify(text_clean)
    if llm_result:
        # A LLM não devolve uma probabilidade calibrada, então não há confiança.
        return (
            llm_result.categoria,
            None,
            normalize_signals(signals),
            {
                "used_hf": False,
                "used_llm": True,
                "decided_by": "llm",
                "llm_reason": llm_result.motivo,
                "overrides": None,
            },
        )

    hf_result = hf_zero_shot(text_clean)
    hf_label, hf_score = hf_result if hf_result else (None, None)
    used_hf = hf_result is not None
    category = hf_label if hf_label else rule_classifier(content)[0]

    # overrides finais (já filtram 'nf' ruído e normalizam os sinais)
    category, signals, over_meta = apply_overrides(norm, category, signals, model_score=hf_score)

    if hf_score is not None and category == hf_label:
        decided_by, model_confidence = "modelo", round(float(hf_score), 2)
    else:
        decided_by, model_confidence = "regras", None

    meta = {
        "used_hf": used_hf,
        "used_llm": False,
        "decided_by": decided_by,
        "llm_reason": None,
        "overrides": over_meta,
    }
    return category, model_confidence, signals, meta
