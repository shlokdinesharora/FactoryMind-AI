# FactoryMind AI

A fully local, Retrieval-Augmented Generation (RAG) knowledge assistant designed to answer questions using enterprise documents, with source citations and conversational context.

FactoryMind AI was developed as an internship project using synthetic manufacturing documents to demonstrate document-grounded question answering without relying on paid APIs or cloud-based AI services.

## Features

- Fully local LLM inference using Ollama.
- PDF and TXT document ingestion.
- Section-aware and sentence-aware text chunking.
- Hybrid retrieval using BM25 and vector similarity.
- Document, page and section-level citations.
- Expandable supporting passages.
- Insufficient-information refusals.
- Independent conversational sessions with SQLite persistence.
- Document upload, deletion, restoration and duplicate detection.
- Background document indexing with progress indicators.
- Evaluation dashboard displaying accuracy, retrieval and latency metrics.
- Automated batch indexing and evaluation scripts.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | Angular, TypeScript, CSS |
| Backend | Python 3.11, FastAPI |
| Local inference | Ollama |
| Generation model | Phi4-mini |
| Embedding model | nomic-embed-text |
| Vector database | ChromaDB |
| Keyword retrieval | BM25 |
| Rank fusion | Reciprocal Rank Fusion |
| Persistent storage | SQLite |
| PDF extraction | pypdf |

## System Architecture

```text
Angular Frontend
       |
    REST API
       |
FastAPI Backend
       |
       +-- Document Management
       |      |
       |      Text Extraction
       |      Section-aware Chunking
       |      Nomic Embeddings
       |      ChromaDB
       |
       +-- Question Answering
       |      |
       |      Conversation Context
       |      Hybrid Retrieval
       |      Top 5 Chunks
       |      Phi4-mini
       |      Citation Validation
       |      Grounded Answer
       |
       +-- SQLite
              Chat History
              Ingestion Jobs
              Recycle Bin
              Response Statistics
```

## Prerequisites

The application was developed and tested using:

- Windows 11
- Python 3.11
- Node.js 24.22.0
- npm 11.19.1
- Ollama 0.40.19
- Angular 22.3.0

The evaluated configuration uses CPU-based inference and does not require a dedicated GPU.

## Installation

### 1. Set up the Python environment

From the project root:

```powershell
python -m venv .venv311
```

Activate the environment:

```powershell
.\.venv311\Scripts\Activate.ps1
```

Install the dependencies:

```powershell
python -m pip install -r requirements.txt
```

### 2. Download the Ollama models

Install Ollama and ensure it is running.

```powershell
ollama pull phi4-mini
ollama pull nomic-embed-text
```

### 3. Install frontend dependencies

```powershell
cd frontend-angular
npm ci
cd ..
```

## Running the Application

### Terminal 1 — Start the backend

From the project root:

```powershell
.\.venv311\Scripts\python.exe -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

The backend is available at:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

### Terminal 2 — Index the sample documents

```powershell
.\.venv311\Scripts\python.exe backend/index_documents.py
```

The script discovers the supplied PDF and TXT documents, uploads them through the document API and waits for indexing to complete.

To preview indexing operations without modifying the knowledge base:

```powershell
.\.venv311\Scripts\python.exe backend/index_documents.py --dry-run
```

### Terminal 3 — Start the frontend

```powershell
cd frontend-angular
npm start
```

Open the application at:

```text
http://localhost:4200
```

## Using FactoryMind AI

### Chat

Ask questions about indexed documents. Answers include supporting citations when relevant information is available.

Example questions:

- What is the maximum spindle speed of the CL-200?
- How big a hole can I make with the DP-10?
- And what voltage does it run on?
- What is the maximum load per item on the CV-3, and how often should its belt be inspected?

### Documents

Upload, inspect, sort and delete documents from the knowledge base.

Deleted documents can be restored through the recycle bin or permanently removed.

### Results

View knowledge base statistics, model configuration and evaluation metrics.

## Knowledge Base

The supplied dataset contains 20 synthetic manufacturing documents.

| Category | Documents |
|---|---:|
| Standard operating procedures | 6 |
| Maintenance | 4 |
| Quality inspection | 4 |
| Safety | 3 |
| Troubleshooting | 3 |
| **Total** | **20** |

The dataset consists of 17 PDF files and 3 TXT files, producing 137 indexed chunks in the evaluated configuration.

All equipment specifications, procedures and operational values are fictional and intended exclusively for training and evaluation.

## RAG Configuration

| Parameter | Value |
|---|---|
| Generation model | Phi4-mini |
| Embedding model | nomic-embed-text |
| Retrieval strategy | Hybrid BM25 and vector search |
| Chunking strategy | Section-aware and sentence-aware |
| Target chunk size | 200 words |
| Nominal maximum chunk size | 250 words |
| Configured overlap | 30 words |
| Final retrieved chunks | 5 |
| Conversation history | Up to two previous completed questions |
| Inference | Local CPU |

Actual chunk lengths depend on document structure, section boundaries and sentence lengths.

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/documents/upload` | Upload a document |
| GET | `/api/documents` | List indexed documents |
| DELETE | `/api/documents/{document_id}` | Delete a document |
| POST | `/api/chat` | Ask a question within a session |
| GET | `/api/chat/history/{session_id}` | Retrieve conversation history |
| DELETE | `/api/chat/history/{session_id}` | Delete conversation history |
| GET | `/api/stats` | Retrieve application statistics |
| GET | `/api/health` | Check backend and embedding model availability |

Additional endpoints support document restoration, permanent deletion, indexing retries and model loading.

## Evaluation

The application was evaluated using a fixed dataset of 30 questions.

| Question category | Count |
|---|---:|
| Direct factual | 12 |
| Paraphrased | 6 |
| Multi-document | 4 |
| Conversational follow-up | 4 |
| Out-of-scope | 4 |

### Running the evaluation

Ensure the backend, Ollama and indexed knowledge base are available.

```powershell
.\.venv311\Scripts\python.exe backend/evaluation/evaluate.py
```

The evaluation runner creates independent sessions, executes questions, records citations, collects retrieval traces and measures response times.

After manually reviewing answer correctness and citation relevance, generate the evaluation summary:

```powershell
.\.venv311\Scripts\python.exe backend/evaluation/evaluate.py --score
```

### Final Evaluation Results

| Metric | Assignment target | Measured result |
|---|---:|---:|
| Answer correctness | ≥75% | **93.33%** |
| Document-level hit rate @5 | ≥80% | **100%** |
| Citation accuracy | ≥90% | **87.50%** |
| Unknown-question refusals | 4/4 | **3/4** |
| Average response time | <20 seconds | **22.90 seconds** |

Additional results:

- Direct factual accuracy: 100%.
- Paraphrased question accuracy: 100%.
- Multi-document accuracy: 75%.
- Conversational follow-up accuracy: 100%.
- Multi-document retrieval coverage: 100%.
- API errors: 0.
- Responses below 35 seconds: 29 out of 30.

The measured results represent performance on the supplied synthetic evaluation dataset and are not guarantees of performance on unseen documents.

## Comparative Experiments

Several approaches were investigated to improve citation relevance and multi-document synthesis:

- Expanded citation-selection instructions.
- Answer-aware semantic citation filtering.
- Task-specific synthesis instructions.
- Sentence-level context formatting.
- Sentence-level evidence identifiers.

These experiments demonstrated trade-offs between citation precision, answer correctness and evidence completeness. The simpler source-ID-based generation architecture was retained because the experimental alternatives did not reliably improve overall performance.

## Design Decisions

The implementation follows the assignment's local RAG architecture, with several technology and configuration adaptations:

- Angular is used instead of React.
- Phi4-mini is used as the generation model.
- Section-aware chunking uses a smaller configured target than the suggested 500-word configuration.
- Hybrid retrieval combines lexical and semantic search.
- SQLite stores completed conversational turns and application state.

These decisions were made to balance implementation requirements, available hardware and observed model behaviour.

## Known Limitations

- Citation validation confirms source integrity but does not guarantee semantic support for every generated claim.
- Multi-document answers may incorrectly combine requirements from different activities.
- Out-of-scope questions are not always refused correctly.
- Ambiguous standalone questions may produce unintended interpretations.
- CPU-based inference can exceed the desired response time.
- Retrieval hit rate is measured at the document level rather than exact supporting-passage level.
- Some evaluation questions overlap with development testing.
- Session IDs provide conversation separation but not authentication or enterprise access control.
- Performance on larger and more diverse enterprise documents remains unverified.

## Project Structure

```text
FactoryMind AI/
├── backend/
│   ├── main.py
│   ├── ask_indexed.py
│   ├── chunk_example.py
│   ├── config.py
│   ├── index_documents.py
│   └── evaluation/
│       ├── evaluate.py
│       ├── evaluation_results.csv
│       └── evaluation_summary.json
├── data/
│   ├── sample_documents/
│   ├── eval_questions.csv
│   └── facts_table.csv
├── frontend-angular/
├── docs/
├── requirements.txt
├── .gitignore
└── README.md
```

Runtime databases, uploaded document copies, virtual environments and development backups are excluded from version control.

## Disclaimer

FactoryMind AI is an educational prototype. Its supplied manufacturing documents are synthetic, and its responses must not be used as real equipment operating instructions, industrial safety procedures or substitutes for qualified professional judgement.