import os

from dotenv import load_dotenv

load_dotenv()

HF_TOKEN = os.getenv("HF_API_TOKEN")
HF_MODEL = os.getenv("HF_ZEROSHOT_MODEL", "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli")
HF_API_URL = os.getenv("HF_API_URL", "https://router.huggingface.co/hf-inference/models")

# OPENAI_KEY é aceito por compatibilidade com a versão antiga do .env.example
OPENAI_KEY = os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
# Classifica com a LLM (saída estruturada) antes do Hugging Face e das regras.
# Desligado por padrão: cada análise passa a fazer mais uma chamada paga.
LLM_CLASSIFIER = os.getenv("LLM_CLASSIFIER", "false").strip().lower() in {"1", "true", "sim", "yes"}
TEMP = float(os.getenv("TEMPERATURE", "0.4"))
MAX_TOKENS = int(os.getenv("MAX_TOKENS_REPLY", "220"))

# limites
MAX_TEXT_CHARS = int(os.getenv("MAX_TEXT_CHARS", "50000"))  # caracteres analisados por e-mail
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "2"))  # tamanho máximo do arquivo enviado
RATE_LIMIT_PER_MINUTE = int(
    os.getenv("RATE_LIMIT_PER_MINUTE", "10")
)  # análises por IP por minuto (0 desliga)
