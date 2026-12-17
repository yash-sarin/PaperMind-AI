# PaperMind AI

PaperMind AI is a local research workspace for reading PDFs and studying their contents. It indexes text from uploaded PDFs, retrieves relevant passages, and uses a locally running Ollama model for generation.

## Features

- Upload, open, and delete PDFs in the Library.
- Ask questions in Chat and use cited page links to open the PDF viewer.
- Generate Study Guides, Flashcards, and Quizzes from indexed source text.
- Download an answer and its source references as PDF or TXT.

## Architecture

| Component | Role |
| --- | --- |
| `papermind-frontend/` | Next.js, React, and TypeScript for the Library, Chat, and PDF viewer |
| `backend/` | FastAPI API, PyMuPDF extraction, and SQLAlchemy metadata |
| Qdrant | Stores passage embeddings and page and chunk metadata |
| Sentence Transformers | Encodes passages with `BAAI/bge-small-en-v1.5` |
| Ollama | Runs `llama3.2:latest` locally |
| PostgreSQL and Redis | Local services in the Docker Compose setup. The backend uses PostgreSQL at startup. |

A PDF is extracted and split into passages. The backend embeds and indexes the passages in Qdrant. When a tool needs source material, the backend retrieves passages and returns evidence with the result.

## Security scope

This repository is source code for a local, single-user application; making the GitHub repository public does not deploy the application or make its local data public. The application does not currently implement user authentication or authorization and must not be exposed directly to the public internet. Keep the API bound to loopback, and use an authenticated deployment architecture before hosting it for remote users.

The Docker Compose database and vector-store ports bind to `127.0.0.1` so they are not published on all network interfaces. Do not remove this restriction on an untrusted network.

Uploaded PDF filenames are treated as untrusted input. The backend rejects path components and creates files exclusively to prevent path traversal and accidental overwrites.

## Windows setup

The verified environment used Python 3.11, Node.js 24 with npm, Docker Desktop with Docker Compose, and Ollama. Start Docker Desktop and Ollama before running the app. The following installation commands are for a fresh clone. Keep any existing environment files and data volumes.

### Configure local services

From the repository root in PowerShell, create a local configuration file:

```powershell
Copy-Item .env.example .env
```

Set `PAPERMIND_POSTGRES_PASSWORD` in the new `.env` to a password you choose for this installation. Use the same password in the backend database URL, with special characters URL-encoded in the URL. Keep both local `.env` files out of Git.

```powershell
docker compose up -d postgres redis qdrant
ollama list
```

Confirm that `llama3.2:latest` is available before using generation. Confirm that `BAAI/bge-small-en-v1.5` is in the local Hugging Face cache before an offline backend start. On a new machine, provision the configured model and embedding before using offline mode. Neither model is bundled with the repository.

### Start the backend

From the repository root in another PowerShell window:

```powershell
Set-Location backend
Copy-Item .env.example .env
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

Edit `backend/.env` and replace `<url-encoded-password>` in `DATABASE_URL` with the password configured for PostgreSQL. The remaining template values point at the local services. `OLLAMA_API_KEY` can be empty for the local Ollama server.

Run the backend from the `backend` directory:

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check [backend health](http://127.0.0.1:8000/api/v1/health), [Qdrant health](http://127.0.0.1:6333/healthz), and the [Ollama model list](http://127.0.0.1:11434/api/tags).

### Start the frontend

From the repository root in a separate PowerShell window:

```powershell
Set-Location papermind-frontend
Copy-Item .env.example .env.local
npm.cmd ci
npm.cmd run build -- --webpack
npm.cmd run start -- --hostname 127.0.0.1 --port 3001
```

Open [PaperMind AI](http://127.0.0.1:3001). For development, run `npm.cmd run dev -- --hostname 127.0.0.1` and open the development frontend at `http://127.0.0.1:3000`. `NEXT_PUBLIC_API_URL` is a browser-visible API URL. Set it before building and keep credentials out of it.

## Verification

The production build `al3Ke7JUZUOE5a5x9mKoY` was verified on the release machine for core study workflows, citations, export, and Library upload and delete. A new build receives a different build ID. The frontend regression commands are:

```powershell
node.exe --test tests/quiz-empty.test.cjs tests/response-evidence.test.cjs
.\node_modules\.bin\tsc.cmd --noEmit --incremental false
```

Backend regression tests live in `backend/test_*.py`. Use the project virtual environment, local environment configuration, and cached embedding model. Some existing smoke scripts also require local services.

## Known limitations

- Research Summary, Compare Papers, Multi-PDF Chat, and Review Paper remain unavailable in the launcher after the release audit.
- Scanned image-only PDFs need text extraction before indexing. Generated answers and citations should be checked against the source.
- Generation speed depends on the machine and the selected document. The verified setup uses local CPU-only inference for the main generation workflows.

## License

The project uses the MIT license documented in [LICENSE](LICENSE). Dependencies and model weights retain their own terms. See [third-party licensing notes](THIRD_PARTY_NOTICES.md).
