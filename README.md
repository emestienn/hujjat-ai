<div align="center">

<img src="frontend/public/favicon.svg" width="72" alt="Hujjat AI logo" />

# Hujjat AI

**Chat with your documents in Uzbek, Russian or English. Every answer cites the exact file and page.**

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Claude](https://img.shields.io/badge/Claude-D97757?logo=claude&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-8E75B2?logo=googlegemini&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Tests](https://img.shields.io/badge/tests-45%20passing-22c55e)

<img src="docs/chat.png" alt="Hujjat AI chat with cited answers" width="100%" />

</div>

## Why

*Hujjat* means "document" in Uzbek. Students, lawyers and office workers in Uzbekistan spend hours searching
long PDFs (university rules, contracts, laws, company policies) that mix Uzbek, Russian and English.
Hujjat AI lets you upload those files and simply ask. It answers **only from your documents**, in the
language you asked in, and shows **which page** each fact came from, so you can verify it in one click.

## Features

- **Upload PDF, DOCX, TXT, Markdown, or a photo** (PNG/JPG/WEBP/BMP/TIFF): text is extracted page by page
  and split into overlapping chunks.
- **OCR for scanned PDFs and photos**: pages with no embedded text, and images uploaded directly, are read
  with Tesseract (English, Russian and Uzbek), so photographed or scanned documents work too.
- **Hybrid search (RAG)**: BM25 keyword search plus Gemini embeddings, merged with Reciprocal Rank Fusion.
- **Claude or Gemini answers**, streamed token by token over Server-Sent Events.
- **Citations you can click**: `[1]` chips open the original passage with your search words highlighted.
- **Renders tables, formulas and diagrams**: Markdown tables, LaTeX math, and Mermaid flowcharts/trees/
  graphs/charts in answers are rendered, not left as raw text.
- **Multilingual**: ask in Uzbek, Russian or English. Uzbek apostrophes (oʻ, gʻ) are normalised for search.
- **Scope control**: tick documents in the sidebar to search only those files.
- **Separate, persistent chats**: every conversation is saved server-side with its own title (auto-named
  from the first question, renameable), so you can start a new chat per topic and switch between them
  without losing history — across reloads and devices, not just in the browser.
- **Export**: download a full conversation, with its citations, as a Markdown file.
- **AI-assisted editing, with a live diff and a download**: switch the composer to "Edit" mode and
  describe a change ("raise the salary to 15,000,000 UZS per month"). Hujjat AI finds the right page,
  streams its rewrite into a right-hand panel that shows the whole document with that page highlighted,
  then a word-level diff (additions in green, removals struck through) before you apply it — nothing is
  saved until you click Apply. Once applied, download the result as a `.docx`: for Word documents the
  original file is patched in place paragraph by paragraph, so fonts, headings and bullets survive;
  everything else (PDFs, photos, plain text) is rebuilt into a clean, properly formatted `.docx`.
- **Works without an API key**: demo mode quotes the most relevant sentences, so anyone can try it.
- **Production-ready basics**: typed REST API with OpenAPI docs, 45 tests, CI, Docker, `.env` config.

| Source viewer | Mobile |
|---|---|
| <img src="docs/source.png" alt="Source passage panel" /> | <img src="docs/mobile.png" alt="Mobile layout" width="260" /> |

## How it works

```mermaid
flowchart LR
    A[Upload PDF / DOCX] --> B[Extract text per page]
    B --> C[Chunk 900 chars<br/>150 overlap]
    C --> D[(SQLite<br/>chunks + embeddings)]
    Q[Question] --> E[BM25 keyword search]
    Q --> F[Gemini embedding<br/>cosine similarity]
    D --> E & F
    E & F --> G[Reciprocal Rank Fusion<br/>top 5 passages]
    G --> H[Claude / Gemini<br/>answer with citations]
    H -->|SSE stream| UI[React UI]
```

**Why hybrid search?** Embedding models miss exact terms like article numbers, names and many Uzbek
words. Keyword search misses paraphrases ("cost" vs "fee"). Running both and fusing the rankings with
RRF gets the best of each without having to calibrate their scores against each other.

**Why not a vector database?** For thousands of chunks, NumPy cosine similarity over vectors stored in
SQLite is fast, has zero infrastructure, and keeps the retrieval logic easy to read. The `Retriever` class
is the single place to swap in pgvector or Chroma later.

## Quick start

### 1. Backend (Python 3.11+)

OCR for scanned PDFs needs the Tesseract engine installed separately (it's not a Python package):
macOS `brew install tesseract tesseract-lang`, Debian/Ubuntu `apt-get install tesseract-ocr tesseract-ocr-rus
tesseract-ocr-uzb`. Without it, scanned PDFs just fall back to the old "no text found" error.

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp ../.env.example ../.env                          # add ANTHROPIC_API_KEY and/or GEMINI_API_KEY
uvicorn app.main:app --reload
```

API docs: <http://localhost:8000/docs>

### 2. Frontend (Node 20+)

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173> and click **"Try it with a sample student handbook"**.

### Or run everything with Docker

```bash
cp .env.example .env    # optional: add your keys
docker compose up --build
```

Open <http://localhost:8000>. The API also serves the built frontend.

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `LLM_PROVIDER` | `auto` | `claude`, `gemini`, `demo`, or `auto` (Claude → Gemini → demo) |
| `ANTHROPIC_API_KEY` | | Enables Claude answers |
| `CLAUDE_MODEL` | `claude-haiku-5-5` | Any Claude model ID |
| `GEMINI_API_KEY` | | Enables Gemini answers **and** semantic search |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Any Gemini model ID |
| `TOP_K` | `5` | Passages sent to the model per question |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `900` / `150` | Chunking, in characters |

## API

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Active provider, search mode, document count |
| `GET` | `/api/documents` | List uploaded documents |
| `POST` | `/api/documents` | Upload a file (multipart `file`) |
| `DELETE` | `/api/documents/{id}` | Delete a document and its chunks |
| `POST` | `/api/chat` | Ask a question, get `{answer, sources, conversation_id}` |
| `POST` | `/api/chat/stream` | Same, streamed as SSE: `meta` → `sources` → `token`… → `done` |
| `GET` | `/api/conversations` | List chats, most recently active first |
| `POST` | `/api/conversations` | Start a new, empty chat |
| `GET` | `/api/conversations/{id}` | Get a chat's messages |
| `PATCH` | `/api/conversations/{id}` | Rename a chat |
| `DELETE` | `/api/conversations/{id}` | Delete a chat |
| `POST` | `/api/edit/stream` | Find the relevant page and stream the AI's rewrite of it, as SSE |
| `POST` | `/api/edit/apply` | Persist an edited page and re-index it |
| `GET` | `/api/documents/{id}/pages` | Full text of a document, page by page |
| `GET` | `/api/documents/{id}/export` | Download the document's current content as `.docx` |

```bash
curl -F "file=@samples/student-handbook.pdf" localhost:8000/api/documents
curl -X POST localhost:8000/api/chat -H "Content-Type: application/json" \
     -d '{"question": "Kutubxona soat nechagacha ishlaydi?"}'
```

## Project structure

```
backend/
  app/
    main.py          FastAPI app, routes, serves the built frontend
    ingest.py        PDF/DOCX/TXT/image parsing and page-aware chunking
    retrieval.py     BM25 + embeddings + Reciprocal Rank Fusion
    embeddings.py    Gemini embeddings (optional)
    llm.py           Claude, Gemini and demo providers, prompt, citations
    db.py            SQLite store for documents, pages, search chunks, conversations and messages
    export.py        Builds/patches the downloadable .docx for a document's current content
    routes/          /api/documents, /api/chat, /api/conversations and /api/edit endpoints
  tests/             45 pytest tests (no network needed)
frontend/
  src/               React + TypeScript + Tailwind CSS UI
samples/             Fictional bilingual student handbook used for the demo
```

## Tests

```bash
cd backend && pytest && ruff check .
```

The tests cover parsing, chunking, OCR fallback for scanned PDFs, Uzbek tokenisation, keyword and semantic
retrieval, document filtering, every API endpoint, the SSE stream, and the exact request sent to Claude
and Gemini (using stub clients).

## Roadmap

- User accounts and private document collections
- Answer evaluation set to measure retrieval quality across languages

## Author

**Tanzila Nosirova** · Master's student at New Uzbekistan University · [github.com/emestienn](https://github.com/emestienn)

## License

MIT
