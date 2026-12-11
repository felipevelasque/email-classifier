## Email Auto Classifier

[![Testes](https://github.com/felipevelasque/email-classifier/actions/workflows/tests.yml/badge.svg)](https://github.com/felipevelasque/email-classifier/actions/workflows/tests.yml)

Aplicação web que classifica e-mails automaticamente em **Produtivo** ou **Improdutivo**, sugerindo respostas automáticas baseadas no conteúdo.  
O projeto combina **NLP + regras heurísticas + LLMs (OpenAI / Hugging Face)**, e mostra os sinais que levaram a cada classificação. A acurácia medida está na seção [Avaliação](#avaliação).

---

## Objetivo do Projeto

- **Classificar** e-mails recebidos em duas categorias:
- **Produtivo**: requer ação/resposta específica (ex.: erro no sistema, solicitação de prazo, status de chamado).
- **Improdutivo**: não requer ação (ex.: agradecimentos, felicitações, newsletters).
- **Gerar respostas automáticas** contextualizadas, de forma natural, utilizando **LLMs** com fallback para **templates prontos**.
- **Exibir resultados na interface** com categoria, sinais detectados, quem decidiu (modelo ou regras) e resposta sugerida.

---

## Funcionalidades

- Upload de arquivos `.txt` ou `.pdf` (drag & drop ou seleção manual)  
- Campo de texto para colar conteúdo de e-mail  
- Classificação híbrida (Regras + Hugging Face + OpenAI)  
- Resposta automática gerada pela IA  
- Visualização de **categoria (badge)**, **sinais detectados (chips)** e **confiança do modelo (progress bar)**, que só aparece quando a categoria vem do Hugging Face  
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
    - Mais análises que o limite por IP (`RATE_LIMIT_PER_MINUTE`, padrão 10 por minuto) → `429 Too Many Requests`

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
  - Docker e Docker Compose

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
| `RATE_LIMIT_PER_MINUTE` | Análises por IP por minuto (`0` desliga) | `10` |

5. Execute o servidor
```bash 
uvicorn app.main:app --reload
```

6. Acesse no navegador
```bash 
http://localhost:8000
```

---

## Rodar com Docker

Com o Docker instalado, um comando constrói a imagem e sobe o app em http://localhost:8000:
```bash
docker compose up --build
```

O `.env` é opcional. Sem ele, o app classifica só com as regras e responde com os templates, sem chamar nenhuma API paga. Para usar as chaves, crie o `.env` como no passo 4 acima antes de subir o contêiner.

A imagem roda sem root, aceita a porta pela variável `PORT` (padrão `8000`) e tem um healthcheck em `/healthz`. A CI constrói a imagem e testa o `/healthz` em todo PR.

---

## Confiança

A resposta da API traz `confidence` e `meta.decided_by`:

- **`decided_by: "modelo"`:** a categoria veio do modelo zero-shot do Hugging Face, e `confidence` é a probabilidade que o modelo deu para ela.
- **`decided_by: "regras"`:** a categoria veio das regras, porque não há `HF_API_TOKEN` ou porque uma regra trocou a categoria do modelo. Nesse caso, `confidence` é `null` e a interface mostra "Decidido pelas regras".

As regras não calculam uma probabilidade. Por isso o app não mostra um número que pareça confiança sem ser.

---

## Segurança

- **Limite de requisições:** cada análise pode chamar a OpenAI, que é paga. A rota `/api/analyze` aceita até `RATE_LIMIT_PER_MINUTE` análises por IP por minuto e responde `429` com `Retry-After` depois disso. O contador fica em memória, então vale por processo: com vários workers ou instâncias, cada um conta separado. Ele não substitui um limite de gastos configurado na conta da OpenAI.
- **Prompt injection:** o e-mail vai para a LLM entre `<email>` e `</email>`, e o prompt do sistema manda ignorar instruções escritas dentro dele. Tags `<email>` no texto são removidas para que o e-mail não feche o bloco. A categoria é decidida pelo classificador, não pela LLM, e a resposta aparece num campo de texto, sem ser interpretada como HTML. Isso reduz o risco, mas não o elimina: uma LLM ainda pode seguir instruções do e-mail.
- **Nome do arquivo:** o front-end mostra o nome do arquivo com `textContent`, então um nome com HTML aparece como texto e não é executado.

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

## Avaliação

O arquivo `evaluation/dataset.jsonl` tem 90 e-mails curtos rotulados à mão: 30 em português, 30 em inglês e 30 em espanhol, com 15 Produtivos e 15 Improdutivos em cada idioma. Para medir a acurácia:

```bash
python -m evaluation.evaluate        # só regras, sem APIs externas
python -m evaluation.evaluate --hf   # com Hugging Face, se HF_TOKEN estiver definido
```

Resultado atual, só com as regras:

| | Acurácia |
|---|---|
| **Geral** | **68,9%** (62 de 90) |
| Português | 80,0% |
| Inglês | 63,3% |
| Espanhol | 63,3% |

| Classe | Precisão | Recall |
|---|---|---|
| Produtivo | 61,6% | 100% |
| Improdutivo | 100% | 37,8% |

Todos os erros são e-mails Improdutivos classificados como Produtivos: quando nenhuma regra decide, o classificador escolhe Produtivo. Ele erra, por exemplo, em respostas automáticas de ausência, felicitações, avisos de feriado e "desconsiderem o e-mail anterior". O script lista cada erro.

Limitações: os e-mails são curtos e escritos para este conjunto, e os três idiomas têm casos parecidos. O número com o Hugging Face ainda não foi medido. O teste `tests/test_avaliacao.py` falha se o número de acertos cair abaixo do atual.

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
├── evaluation
│   ├── dataset.jsonl
│   └── evaluate.py
├── examples
│   ├── bigfile.txt
│   ├── empty.txt
│   ├── status.txt
│   └── thanks.txt
├── tests
│   ├── test_api.py
│   ├── test_avaliacao.py
│   ├── test_classifier.py
│   ├── test_language.py
│   ├── test_rate_limit.py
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