# Bilingual RAG Assistant (Arabic / English)

A retrieval-augmented generation assistant for asking questions about your own PDF documents in **Arabic or English** — ask in either language, and it answers in that language, grounded in whichever source documents actually contain the answer, regardless of what language *they're* written in.

Upload a PDF, then have a real conversation about it — follow-up questions ("and what about the youth account?") work correctly because the assistant rewrites vague follow-ups into standalone questions before searching, rather than treating every message as a one-off.

![Bilingual chat demo](docs/screenshot.png)

## How it works

1. Streamlit saves an uploaded PDF locally and fires an Inngest ingestion event.
2. The ingestion workflow chunks the PDF text (`llama-index`) and embeds each chunk with **Voyage AI's multilingual embedding model** — Arabic and English text land in the same vector space, so a question in either language can retrieve source chunks in either language.
3. Embeddings are stored in **Qdrant** with source metadata.
4. A question triggers a query workflow: the language of the question is detected, a follow-up question is rewritten into a standalone one using conversation history (if any), the standalone question retrieves relevant chunks, and **Claude** answers — always in the language the question was asked in, translating/synthesizing from the source content as needed.
5. Conversation history is trimmed to a token budget (via Anthropic's own token counter) and passed back to the client each turn, so multi-turn conversations stay coherent without growing unbounded.

Every step above runs as an observable, retryable Inngest function — you can watch each one execute in the Inngest dev server's UI.

## Stack

| Piece | Choice |
|---|---|
| Generation | Anthropic Claude (`claude-sonnet-4-5` by default, configurable) |
| Embeddings | Voyage AI (`voyage-multilingual-2`) |
| Vector store | Qdrant |
| Orchestration | Inngest (observable workflows) + FastAPI |
| UI | Streamlit (chat interface, RTL rendering for Arabic) |
| PDF parsing / chunking | LlamaIndex |

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Node.js/npm (for the Inngest Dev Server)
- Docker (recommended for running Qdrant)
- An [Anthropic API key](https://console.anthropic.com/)
- A [Voyage AI API key](https://dashboard.voyageai.com/organization/api-keys) (200M tokens free per account — more than enough for this project's scale)

## Setup

```powershell
git clone <your-repo-url>
cd bilingual-rag-assistant
uv sync
```

Copy the example environment file and add your keys:

```powershell
Copy-Item .env.example .env
```

Start Qdrant:

```powershell
docker run --name bilingual-rag-qdrant -p 6333:6333 -p 6334:6334 -v bilingual-rag-qdrant-data:/qdrant/storage qdrant/qdrant
```

## Run locally

Open three terminals in the project directory.

Terminal 1 — FastAPI:

```powershell
uv run uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 — Inngest Dev Server:

```powershell
npx inngest-cli@latest dev -u http://127.0.0.1:8000/api/inngest
```

Terminal 3 — Streamlit:

```powershell
uv run streamlit run streamlit_app.py
```

Open the Streamlit address shown in the terminal, upload a PDF (a sample fictional bank report is included in `sample-pdfs/` if you want to try it immediately), give it a few seconds to finish ingesting, and start asking questions — in Arabic or English.

## Local services

| Service | Address |
| --- | --- |
| Streamlit | `http://localhost:8501` |
| FastAPI | `http://127.0.0.1:8000` |
| Inngest Dev Server | `http://127.0.0.1:8288` |
| Qdrant | `http://127.0.0.1:6333` |

## Known limitations

- **Arabic sentence chunking**: `SentenceSplitter` was tuned against English sentence structure and tokenizes by a `tiktoken` encoding, which is less token-efficient for Arabic script than English. Chunk boundaries on Arabic text haven't been rigorously validated — worth checking chunk quality if you're ingesting long, dense Arabic documents.
- **Language detection** (`language.py`) is a cheap script-based heuristic (Arabic-script character ratio), not a language-ID model. It won't catch Franco-Arabic (Arabic typed in Latin letters) or distinguish Arabic from Persian/Urdu script.
- **No automated tests yet.** Everything here has been verified by hand against `sample-pdfs/Nile-Trust-Bank-Q2-2026-Report.pdf`.

## Privacy

Uploaded PDFs, Qdrant data, workflow output, and `.env` files are intentionally excluded from Git. Text relevant to a question is sent to Anthropic (for answers) and Voyage AI (for embeddings). Do not upload documents you are not permitted to process.
