# FactoryMind AI

**A fully local, document-grounded AI knowledge assistant powered by Retrieval-Augmented Generation (RAG).**

FactoryMind AI enables users to ask natural-language questions about enterprise documents and receive answers accompanied by verifiable source citations.

Developed as a 30-day Generative AI internship project, the application uses synthetic manufacturing documents to demonstrate local enterprise knowledge retrieval without paid APIs, cloud-based inference or external AI services.

## Key Features

- Fully local AI inference through Ollama.
- PDF and TXT document ingestion.
- Section-aware and sentence-aware text chunking.
- Hybrid retrieval combining BM25 and semantic vector search.
- Reciprocal Rank Fusion for combining retrieval rankings.
- Document, page and section-level citations.
- Expandable supporting passages.
- Insufficient-information refusal mechanism.
- Independent conversational sessions with SQLite persistence.
- Document upload, sorting, deletion and restoration.
- Duplicate document detection using file hashes.
- Background indexing with progress indicators.
- Model availability monitoring and error handling.
- Evaluation dashboard with accuracy, retrieval and latency metrics.
- Automated batch indexing and evaluation scripts.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | Angular, TypeScript, CSS |
| Backend | Python 3.11, FastAPI |
| Local inference runtime | Ollama |
| Generation model | Phi4-mini |
| Embedding model | nomic-embed-text |
| Vector database | ChromaDB |
| Keyword retrieval | BM25 |
| Rank fusion | Reciprocal Rank Fusion |
| Application persistence | SQLite |
| PDF extraction | pypdf |
| Version control | Git and GitHub |

## System Architecture

```text
                     Angular Frontend
                            |
                         REST API
                            |
                     FastAPI Backend
                            |
          +-----------------+-----------------+
          |                 |                 |
     Document          Question           Application
     Ingestion         Answering             State
          |                 |                 |
    Text Extraction   Session Context      SQLite
          |                 |                 |
       Chunking       Hybrid Retrieval    Chat History
          |                 |              Ingestion Jobs
      Embeddings         ChromaDB          Recycle Bin
          |                 |              Statistics
       ChromaDB         Top 5 Chunks
                            |
                        Phi4-mini
                            |
                     Citation Validation
                            |
                     Grounded Response
```

The application separates document ingestion, information retrieval, answer generation and application persistence.

All processing and storage take place locally.

## How the RAG Pipeline Works

### 1. Document Ingestion

Uploaded PDF and TXT documents are validated, extracted and divided into meaningful text chunks.

Each chunk retains metadata including:

- Document identifier.
- Filename.
- Page number, where applicable.
- Section heading.
- Chunk position.
- Ingestion date.

The chunks are converted into embeddings using nomic-embed-text and stored in ChromaDB.

### 2. Hybrid Retrieval

The application combines two complementary retrieval techniques:

- **Semantic vector search:** Retrieves passages based on contextual meaning and semantic similarity.
- **BM25 keyword search:** Retrieves passages based on lexical relevance, including equipment identifiers, technical terminology and part numbers.

Reciprocal Rank Fusion combines both rankings:

```text
RRF(d) = sum(1 / (k + rank(d)))
```

The five highest-ranked chunks are selected as supporting context for answer generation.

### 3. Grounded Answer Generation

Phi4-mini receives the question and retrieved context through a structured prompt.

Each retrieved chunk is assigned a temporary source identifier, such as S1 or S2.

The model returns a structured response:

```json
{
  "answer": "The maximum spindle speed is 4,000 RPM.",
  "sources": ["S1"]
}
```

The backend resolves the identifiers into original document metadata and supporting passages.

Programmatic validation ensures that returned citations correspond to existing indexed evidence.

### 4. Conversational Context

Each conversation has a unique session identifier.

The backend retrieves up to two previous completed questions from SQLite and selectively uses conversational context to interpret follow-up questions.

Completed questions, answers, citations and response durations are persisted in SQLite.

### 5. Insufficient Information

When the supplied evidence is insufficient, the application is designed to return:

> The knowledge base does not contain enough information to answer this question.

Refusal behaviour is evaluated explicitly, although it is not guaranteed to succeed in every case.

## Evaluation Hardware

FactoryMind AI was developed and evaluated on the following laptop:

| Component | Specification |
|---|---|
| Laptop | Lenovo IdeaPad L340 (81LK) |
| Processor | Intel Core i5-9300HF |
| CPU frequency | 2.40 GHz |
| Physical cores | 4 |
| Logical processors | 8 |
| RAM | 8 GB (7.91 GB reported) |
| Dedicated GPU | NVIDIA GeForce GTX 1050 |
| NVIDIA driver | 537.58 |
| Operating system | Windows 11 Home Single Language, 64-bit |
| Python | 3.11.9 |
| Node.js | 24.22.0 |
| npm | 11.19.1 |
| Ollama | 0.40.19 |
| Angular | 22.3.0 |

Despite the presence of a dedicated GPU, the generation model was configured for **CPU-only inference**.

### Evaluated Model Versions

| Model | Model ID | Download size |
|---|---|---:|
| phi4-mini:latest | `78fad5d182a7` | 2.5 GB |
| nomic-embed-text:latest | `0a109f422b47` | 274 MB |

Performance measurements are specific to the evaluated hardware and software configuration.

## Prerequisites

Install the following software before setting up the application:

- Python 3.11.
- Node.js and npm.
- Ollama.
- Git.

The setup instructions below are intended for Windows PowerShell.

No API keys or paid subscriptions are required.

## Installation

### 1. Clone the Repository

```powershell
git clone https://github.com/shlokdinesharora/FactoryMind-AI.git
cd FactoryMind-AI
```

### 2. Create a Python Virtual Environment

```powershell
py -3.11 -m venv .venv311
```

Activate the environment:

```powershell
.\.venv311\Scripts\Activate.ps1
```

Install the Python dependencies:

```powershell
& ".\.venv311\Scripts\python.exe" -m pip install -r requirements.txt
```

Verify dependency compatibility:

```powershell
& ".\.venv311\Scripts\python.exe" -m pip check
```

### 3. Download the Ollama Models

Ensure Ollama is installed and running.

```powershell
ollama pull phi4-mini
ollama pull nomic-embed-text
```

Verify that both models are available:

```powershell
ollama list
```

### 4. Install Frontend Dependencies

```powershell
cd frontend-angular
npm ci
cd ..
```

The Python dependency versions and Angular package lock file are included in the repository to improve reproducibility.

## Running the Application

Use separate terminals for the backend and frontend.

### Terminal 1 — Start FastAPI

From the project root:

```powershell
& ".\.venv311\Scripts\python.exe" -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Backend:

```text
http://127.0.0.1:8000
```

Interactive Swagger API documentation:

```text
http://127.0.0.1:8000/docs
```

### Terminal 2 — Index the Knowledge Base

With FastAPI and Ollama running:

```powershell
& ".\.venv311\Scripts\python.exe" backend/index_documents.py
```

The indexing script automatically discovers the supplied PDF and TXT documents, uploads them through the document API and waits for indexing to complete.

Expected indexing summary for the supplied dataset:

```text
Indexed documents: 20
Total chunks: 137
Errors: 0
Indexing complete.
```

To preview indexing operations without modifying the knowledge base:

```powershell
& ".\.venv311\Scripts\python.exe" backend/index_documents.py --dry-run
```

The script skips existing filenames and prevents accidental PDF/TXT format duplicates.

### Terminal 3 — Start Angular

```powershell
cd frontend-angular
npm start
```

Open the application in a browser:

```text
http://localhost:4200
```

## Application Workspaces

### Chat

The chat workspace supports natural-language questions, conversational follow-ups, independent sessions and source citations.

Example direct question:

```text
What is the maximum spindle speed of the CL-200?
```

Example paraphrased question:

```text
How big a hole can I make with the DP-10?
```

Example conversational follow-up:

```text
And what voltage does it run on?
```

Example multi-document question:

```text
What is the maximum load per item on the CV-3,
and how often should its belt be inspected?
```

Example out-of-scope question:

```text
What is the monthly salary of a hydraulic press operator?
```

### Documents

The document management workspace supports:

- PDF and TXT uploads.
- File validation and duplicate detection.
- Background indexing.
- Processing status and warnings.
- Document sorting.
- Document deletion.
- Failed indexing retries.

Changes to indexed documents are reflected in retrieval without requiring an application restart.

### Recycle Bin

Deleted documents can be restored or permanently removed.

Deleting a document removes its indexed vectors from the active knowledge base.

### Results

The Results dashboard displays:

- Indexed document count.
- Indexed chunk count.
- Questions asked.
- Average response time.
- Model configuration.
- Answer correctness.
- Retrieval hit rate.
- Citation accuracy.
- Unknown-question refusal results.

## Synthetic Knowledge Base

The supplied knowledge base contains 20 synthetic manufacturing documents.

| Category | Documents |
|---|---:|
| Standard operating procedures | 6 |
| Maintenance | 4 |
| Quality inspection | 4 |
| Safety | 3 |
| Troubleshooting | 3 |
| **Total** | **20** |

### Document Formats

| Format | Count |
|---|---:|
| PDF | 17 |
| TXT | 3 |
| **Total** | **20** |

The supplied documents produce 137 indexed chunks under the evaluated configuration.

All equipment names, specifications, operating procedures and technical values are fictional and intended exclusively for training and evaluation.

The official dataset is stored in:

```text
data/sample_documents/
```

## RAG Configuration

| Parameter | Value |
|---|---|
| RAG baseline | Phi-SourceID-V3 |
| Generation model | Phi4-mini |
| Embedding model | nomic-embed-text |
| Retrieval strategy | Hybrid BM25 and vector search |
| Rank fusion | Reciprocal Rank Fusion |
| Chunking strategy | Section-aware and sentence-aware |
| Target chunk size | 500 words |
| Nominal maximum chunk size | 550 words |
| Configured overlap | 80 words |
| Top K retrieval | 5 |
| Conversation history | Up to two previous completed questions |
| Generation inference | CPU-only |
| ChromaDB collection | factory_kb_v1 |

Actual chunk lengths depend on document structure, section boundaries and sentence lengths.

The official evaluation used the earlier 200/250/30-word configuration. A comparison of chunking on the supplied mixed-format documents produced identical chunk text and metadata with 500/550/80; no question-based comparison was run. Existing indexed documents are not automatically re-indexed when configuration changes.

The original all-PDF corpus contained 140 chunks with an average chunk length of 42.19 words. The final mixed-format corpus contains 137 chunks.

## REST API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/documents/upload` | Upload a document |
| GET | `/api/documents` | List documents |
| DELETE | `/api/documents/{document_id}` | Delete a document |
| POST | `/api/chat` | Ask a question within a session |
| GET | `/api/chat/history/{session_id}` | Retrieve conversation history |
| DELETE | `/api/chat/history/{session_id}` | Delete conversation history |
| GET | `/api/stats` | Retrieve application statistics |
| GET | `/api/health` | Check backend and model availability |

Additional endpoints support document restoration, permanent deletion, indexing retries, warning acknowledgement and model loading.

Legacy endpoints are retained for backward compatibility.

### Example Chat Request

```json
{
  "session_id": "example-session",
  "question": "What is the maximum spindle speed of the CL-200?"
}
```

The backend retrieves conversational context using the supplied session identifier and returns the generated answer, citations and response duration.

## Evaluation Methodology

The application was evaluated using a fixed dataset of 30 questions.

| Question category | Count |
|---|---:|
| Direct factual | 12 |
| Paraphrased | 6 |
| Multi-document | 4 |
| Conversational follow-up | 4 |
| Out-of-scope | 4 |
| **Total** | **30** |

The evaluation runner uses the same chat API as the frontend.

Each evaluation question receives an independent session. Follow-up questions include an additional setup request to establish conversational context.

Only the 30 designated evaluation questions contribute to the reported scores and average response latency.

### Evaluation Metrics

- **Answer correctness:** Fully correct answers divided by total evaluation questions.
- **Retrieval hit rate@5:** Answerable questions for which an expected document appears among the five retrieved chunks.
- **Citation accuracy:** Relevant supporting passages divided by total returned citations.
- **Unknown refusals:** Correct refusals of questions not covered by the knowledge base.
- **Response latency:** Average end-to-end response duration.
- **Multi-document coverage:** Retrieval coverage of the expected supporting documents.

Answers are manually classified as Correct, Partly or Wrong.

Only fully correct answers contribute to the official answer correctness percentage.

Citation relevance is evaluated at the supporting-passage level, which is stricter than simply checking whether the cited document and page contain the requested fact.

## Running the Evaluation

Ensure FastAPI, Ollama and the indexed knowledge base are available.

For a new isolated evaluation, run the interactive workflow:

```powershell
& ".\.venv311\Scripts\python.exe" backend/evaluation/evaluate.py --interactive
```

The runner records generated answers, citations, retrieved documents, refusal behaviour, response times and API errors in a new timestamped folder under `backend/evaluation/experiments/`. When collection finishes, open the reported `evaluation_results.csv` and manually review the `classification` and `correct_citations` fields. Save and close the CSV, return to the terminal and press Enter. The runner validates the review and writes `evaluation_summary.json` in the same experiment folder.

If the terminal was closed after collection, resume review with:

```powershell
& ".\.venv311\Scripts\python.exe" backend/evaluation/evaluate.py --review "path\to\evaluation_results.csv"
```

The original collection-only and official scoring commands remain available for compatibility:

```powershell
& ".\.venv311\Scripts\python.exe" backend/evaluation/evaluate.py
& ".\.venv311\Scripts\python.exe" backend/evaluation/evaluate.py --score
```

Official evaluation files:

```text
data/eval_questions.csv
backend/evaluation/evaluation_results.csv
backend/evaluation/evaluation_summary.json
```

The interactive workflow keeps experimental outputs separate from the official evaluation files below. Do not replace the official files with experimental results without reviewing the implications.

## Final Evaluation Results

The following results represent the official submission evaluation conducted on 17 December 2026.

| Metric | Assignment target | Achieved | Status |
|---|---:|---:|---|
| Answer correctness | ≥75% | **93.33%** | Passed |
| Retrieval hit rate@5 | ≥80% | **100%** | Passed |
| Citation accuracy | ≥90% | **87.50%** | Below target |
| Unknown refusals | 4/4 ideal | **3/4** | Below target |
| Average response time | <20s | **22.90s** | Below target |

### Category-wise Performance

| Category | Correct answers | Accuracy |
|---|---:|---:|
| Direct factual | 12/12 | 100% |
| Paraphrased | 6/6 | 100% |
| Multi-document | 3/4 | 75% |
| Conversational follow-up | 4/4 | 100% |
| Out-of-scope | 3/4 | 75% |
| **Overall** | **28/30** | **93.33%** |

### Additional Results

| Metric | Result |
|---|---:|
| Relevant citations | 42/48 |
| Multi-document retrieval coverage | 100% |
| Responses below 35 seconds | 29/30 |
| API errors | 0 |
| Indexed documents | 20 |
| Indexed chunks | 137 |

The application exceeded the assignment's answer correctness and retrieval targets. Citation accuracy, refusal reliability and average response latency remain areas for improvement.

## Evaluation Reproducibility

The final implementation was evaluated twice using the same knowledge base, models, retrieval configuration and evaluation questions.

| Metric | Run 1 | Run 2 |
|---|---:|---:|
| Answer correctness | 93.33% | 93.33% |
| Retrieval hit rate@5 | 100% | 100% |
| Citation accuracy | 87.50% | 87.50% |
| Unknown refusals | 3/4 | 3/4 |
| Multi-document accuracy | 75% | 75% |
| Conversational accuracy | 100% | 100% |
| API errors | 0 | 0 |

Both supplied evaluation runs produced identical generated answer text, retrieved document rankings and selected citations.

The same answer and citation failures occurred in both runs, while response latency varied.

This demonstrates repeatability on the fixed synthetic evaluation dataset. It does not establish universal model determinism or generalisation to unseen enterprise documents.

The original evaluation remains the official submission result. The second evaluation is retained as supporting reproducibility evidence.

Further details are available in `docs/reproducibility.md`.

## Comparative Experiments

Several approaches were investigated to improve citation relevance and multi-document synthesis.

| Experiment | Outcome |
|---|---|
| Expanded citation-selection instructions | No demonstrated improvement |
| Answer-aware semantic citation filtering | Improved simulated precision but removed legitimate evidence |
| Task-specific synthesis instructions | Improved some citations without improving answer correctness |
| Sentence-level context formatting | Introduced citation-selection regressions |
| Sentence-level evidence identifiers | Improved some citations but introduced grounding failures |

### Semantic Citation Filtering Experiment

An offline experiment evaluated whether semantic similarity between the question-answer representation and supporting chunks could remove irrelevant citations.

| Metric | Original baseline | Simulated filtering |
|---|---:|---:|
| Total citations | 49 | 46 |
| Relevant citations | 44 | 42 |
| Irrelevant citations | 5 | 4 |
| Citation accuracy | 89.80% | 91.30% |

Although simulated citation accuracy exceeded 90%, the filtering mechanism removed two relevant citations while eliminating only one irrelevant citation.

The approach was rejected because semantic similarity does not reliably establish factual support.

The simpler source-ID-based architecture was retained because none of the tested alternatives consistently improved overall reliability.

Further details are available in `docs/experiments.md`.

## Assignment Alignment and Design Decisions

The implementation follows the assignment's core local RAG architecture, with several deliberate technology and configuration adaptations.

| Component | Assignment configuration | Implemented configuration |
|---|---|---|
| Frontend | React + Vite | Angular |
| Styling | Tailwind CSS | Custom CSS |
| Generation model | Suggested Qwen or Llama models | Phi4-mini |
| Chunk target | Approximately 500 words | 500 words |
| Chunk overlap | Approximately 80 words | 80 words |
| Retrieval | Vector search | Hybrid BM25 and vector search |
| Session persistence | SQLite or JSON | SQLite |

Hybrid search and duplicate detection are optional extensions explicitly supported by the assignment.

Section-aware chunking was retained to preserve meaningful boundaries within the short synthetic documents.

The official scores were obtained with the earlier chunk configuration; the two configurations produced identical chunks on the supplied corpus, but have not been compared through question-based evaluation.

The selected architecture balances local hardware constraints, implementation complexity and observed evaluation performance.

## Known Limitations

- Citation validation confirms source integrity but does not guarantee semantic support for every generated claim.
- Multi-document answers may incorrectly combine requirements from different activities.
- Unknown-question refusal behaviour is imperfect.
- Ambiguous standalone questions may produce unintended interpretations.
- Long conversational chains have not been extensively evaluated.
- CPU inference can exceed the desired response-time target.
- Hybrid retrieval currently ranks the entire indexed collection, limiting scalability for much larger datasets.
- Retrieval hit rate is measured at the document level rather than exact supporting-passage level.
- Some evaluation questions overlap with development testing.
- Session identifiers provide conversation separation but not authentication or role-based access control.
- Full server-side session discovery is not implemented.
- Performance on larger and more diverse enterprise documents remains unverified.

## Future Improvements

Potential improvements include:

- Semantic answer and citation verification.
- More reliable unknown-question refusal handling.
- Compound question decomposition.
- Comparative chunking experiments.
- Improved ambiguity resolution.
- Retrieval scalability optimisation.
- CPU inference latency optimisation.
- Backend modularisation.
- Authentication and role-based access control.
- Evaluation on independent and larger enterprise datasets.

These improvements are outside the current evaluated implementation.

## Project Structure

```text
FactoryMind-AI/
|
|-- backend/
|   |-- main.py
|   |-- ask_indexed.py
|   |-- chunk_example.py
|   |-- config.py
|   |-- index_documents.py
|   |
|   |-- evaluation/
|       |-- evaluate.py
|       |-- evaluation_results.csv
|       |-- evaluation_summary.json
|
|-- data/
|   |-- sample_documents/
|   |-- eval_questions.csv
|   |-- facts_table.csv
|
|-- frontend-angular/
|   |-- src/
|   |-- public/
|   |-- angular.json
|   |-- package.json
|   |-- package-lock.json
|
|-- docs/
|   |-- architecture.md
|   |-- evaluation_report.md
|   |-- experiments.md
|   |-- reproducibility.md
|   |
|   |-- reproducibility/
|       |-- run_2_results.csv
|       |-- run_2_summary.json
|
|-- requirements.txt
|-- .gitignore
|-- README.md
```

Runtime databases, uploaded document copies, virtual environments, generated frontend files and development backups are excluded from version control.

## Documentation

| Document | Description |
|---|---|
| [Architecture](docs/architecture.md) | Detailed system architecture and implementation |
| [Evaluation Report](docs/evaluation_report.md) | Evaluation methodology, measured results and failure analysis |
| [Comparative Experiments](docs/experiments.md) | Experimental approaches, results and engineering decisions |
| [Reproducibility](docs/reproducibility.md) | Repeated evaluation and hardware configuration |
| [Evaluation Dataset](data/eval_questions.csv) | Fixed 30-question evaluation dataset |
| [Evaluation Results](backend/evaluation/evaluation_results.csv) | Official scored evaluation results |
| [Evaluation Summary](backend/evaluation/evaluation_summary.json) | Official aggregate performance metrics |

## Reproducibility and Installation Verification

The pinned Python dependencies were successfully installed in a separate virtual environment.

Python dependency compatibility and required package imports were verified.

Angular dependencies were installed using the supplied package lock file, and the production build completed successfully.

A complete fresh-clone runtime test starting with an empty database has not yet been independently verified.

## Project Status

The evaluated application implementation is frozen as the FactoryMind AI v1.0 submission baseline.

Experimental improvements that did not demonstrate reliable benefits
