## Email Auto Classifier

[![Testes](https://github.com/felipevelasque/email-classifier/actions/workflows/tests.yml/badge.svg)](https://github.com/felipevelasque/email-classifier/actions/workflows/tests.yml)

Aplicação web que classifica e-mails automaticamente em **Produtivo** ou **Improdutivo**, sugerindo respostas automáticas baseadas no conteúdo.  
O projeto combina **NLP + regras heurísticas + LLMs (OpenAI / Hugging Face)** para oferecer alta precisão e explicabilidade.

---

## Objetivo do Projeto

- **Classificar** e-mails recebidos em duas categorias:
- **Produtivo**: requer ação/resposta específica (ex.: erro no sistema, solicitação de prazo, status de chamado).
- **Improdutivo**: não requer ação (ex.: agradecimentos, felicitações, newsletters).
- **Gerar respostas automáticas** contextualizadas, de forma natural, utilizando **LLMs** com fallback para **templates prontos**.
- **Exibir resultados na interface** com categoria, sinais detectados, nível de confiança e resposta sugerida.

---

## Funcionalidades

- Upload de arquivos `.txt` ou `.pdf` (drag & drop ou seleção manual)  
- Campo de texto para colar conteúdo de e-mail  
- Classificação híbrida (Regras + Hugging Face + OpenAI)  
- Resposta automática gerada pela IA  
- Visualização de **categoria (badge)**, **confiança (progress bar)** e **sinais detectados (chips)**  
- Overrides inteligentes:
    - Agradecimento sem pedido → Improdutivo  
    - Marketing/newsletter → Improdutivo  
    - Resolvido/cancelado → Improdutivo  
    - Urgência → Produtivo com boost  
    - Perguntas curtas de status/prazo → Produtivo mesmo sem `?`
- Detecção automática de idioma do e-mail (PT / EN / ES) com geração de resposta no idioma detectado  
- Analisar resposta (com atalho `Ctrl+Enter` / `⌘+Enter`)  
- Tratamento de erros com mensagens claras:  
    - Nenhum texto ou arquivo enviado → `400 Bad Request`  
    - Arquivo vazio ou PDF sem texto → `422 Unprocessable Entity`  
    - Formato não suportado ou PDF corrompido → `415 Unsupported Media Type`  
    - Arquivo maior que o limite (`MAX_UPLOAD_MB`, padrão 2MB) → `413 Arquivo muito grande`  
    - Requisição inválida (campo errado) → `422 Unprocessable Entity`

---

## Tecnologias

**Backend**: Python 3.11 + [FastAPI]
**Frontend**: HTML, CSS, Javascript
**NLP/AI**:
  - Hugging Face Zero-Shot Classification
  - OpenAI GPT para respostas naturais
  - Regras heurísticas customizadas (palavras-chave e contexto)  
**Outros**:
  - pdfminer.six (leitura de PDFs)
  - Unidecode (normalização de texto)
  - Python JSON Logger (logs estruturados)
  - Uvicorn (servidor ASGI)

---

## Como rodar localmente

1. **Clone o repositório**
```bash 
git clone https://github.com/felipevelasque/email-classifier.git
cd email-classifier
```

2. Crie e ative um ambiente virtual
```bash 
python -m venv .venv
source .venv/bin/activate   # Linux/Mac
.venv\Scripts\activate      # Windows
```

3. Instale as dependências
```bash 
pip3 install -r requirements.txt
```

4. Configure variáveis de ambiente no arquivo .env (raiz do projeto):<br><br>

O projeto depende de algumas chaves de API e variáveis de configuração.  
Para rodar **localmente**, crie um arquivo `.env` na raiz do projeto baseado no `.env.example`:
```bash
cp .env.example .env
```

| Variável | Para que serve | Padrão |
|---|---|---|
| `OPENAI_API_KEY` | Gera as respostas com a OpenAI. Sem ela, o app usa templates prontos | — |
| `OPENAI_MODEL` | Modelo da OpenAI | `gpt-4o-mini` |
| `HF_API_TOKEN` | Classificação zero-shot no Hugging Face. Sem ela, o app usa só as regras | — |
| `HF_ZEROSHOT_MODEL` | Modelo zero-shot do Hugging Face | `MoritzLaurer/mDeBERTa-v3-base-mnli-xnli` |
| `MAX_UPLOAD_MB` | Tamanho máximo do arquivo enviado | `2` |
| `MAX_TEXT_CHARS` | Caracteres analisados por e-mail | `50000` |

5. Execute o servidor
```bash 
uvicorn app.main:app --reload
```

6. Acesse no navegador
```bash 
http://localhost:8000
```

---

## Testes

Os testes usam **pytest** e não chamam as APIs externas (Hugging Face e OpenAI são substituídos por dublês):

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Eles cobrem a detecção de idioma, as regras de classificação, a geração de respostas (incluindo retry da OpenAI) e os códigos de erro da API.

O GitHub Actions roda os testes em Python 3.11 e 3.13 a cada push na `main` e em cada pull request (`.github/workflows/tests.yml`).

---

**Estrutura do projeto**
```
email-classifier/
├── app
│   ├── core
│   │   ├── logging.py
│   │   └── settings.py
│   ├── main.py
│   ├── routers
│   │   └── analyze.py
│   ├── schemas.py
│   └── services
│       ├── classifier.py
│       └── replier.py
├── examples
│   ├── bigfile.txt
│   ├── empty.txt
│   ├── status.txt
│   └── thanks.txt
├── tests
│   ├── test_api.py
│   ├── test_classifier.py
│   ├── test_language.py
│   └── test_replier.py
├── requirements.txt
├── README.md
├── static
│   ├── app.js
│   └── style.css
└── templates
    └── index.html
```
---

**Testando via curl**<br>
recomendado instalar jq (se ainda não tiver)
```bash 
brew install jq #macOS (Homebrew)
sudo apt-get install jq -y  #Ubuntu/Debian
```


**Casos normais:**<br>
Pergunta de status -> Produtivo HTTP 200 OK
```bash  
curl -s -X POST -F "email_file=@examples/status.txt" http://localhost:8000/api/analyze | jq . 
```

Agradecimento -> Improdutivo HTTP 200 OK
```bash 
curl -s -X POST -F "email_file=@examples/thanks.txt" http://localhost:8000/api/analyze | jq . 
```

**Casos de erro:**<br>
Arquivo vazio -> HTTP 422 Unprocessable Entity
```bash 
curl -s -X POST -F "email_file=@examples/empty.txt" http://localhost:8000/api/analyze | jq .
```
Arquivo muito grande -> HTTP 413 Payload Too Large
```bash 
curl -s -X POST -F "email_file=@examples/bigfile.txt" http://localhost:8000/api/analyze | jq .
```
Requisição inválida (campo errado) → HTTP 422 Unprocessable Entity
```bash 
curl -s -X POST -F "email_file=so-um-texto" http://localhost:8000/api/analyze | jq .
```

Observação para Windows.
No PowerShell, use:
```bash 
curl -s -X POST -F "email_file=@examples/status.txt;type=text/plain" http://localhost:8000/api/analyze | jq .
```