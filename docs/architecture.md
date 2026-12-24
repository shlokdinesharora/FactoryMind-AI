# FactoryMind AI — System Architecture

## 1. Architectural Overview

FactoryMind AI is a fully local Retrieval-Augmented Generation (RAG) application that enables users to query an enterprise knowledge base using natural language.

The system follows a client-server architecture, separating the user interface, application logic, document ingestion, information retrieval and language model inference.

All document processing, storage and inference take place locally without requiring external AI APIs.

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
      Chunking        Hybrid Retrieval    Chat History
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

## 2. Technology Stack

| Layer | Technology | Responsibility |
|---|---|---|
| Presentation | Angular, TypeScript, CSS | User interface and interaction |
| Application | FastAPI, Python 3.11 | REST endpoints and application logic |
| Document extraction | pypdf | PDF text extraction |
| Embeddings | nomic-embed-text | Semantic text representation |
| Vector storage | ChromaDB | Persistent vector storage and similarity search |
| Lexical retrieval | BM25 | Keyword-based relevance ranking |
| Rank fusion | Reciprocal Rank Fusion | Combine retrieval rankings |
| Generation | Phi4-mini | Document-grounded answer generation |
| Inference runtime | Ollama | Local model execution |
| Application persistence | SQLite | Conversation history and application state |

## 3. Document Ingestion Pipeline

The ingestion pipeline transforms uploaded documents into searchable vector representations.

```text
PDF / TXT Upload
       |
File Validation
       |
SHA-256 Duplicate Detection
       |
Background Indexing Queue
       |
Text Extraction
       |
Section-aware Chunking
       |
Embedding Generation
       |
ChromaDB Storage
       |
Document Ready
```

### 3.1 File Validation

The backend validates uploaded documents before indexing.

- Supported formats: PDF, TXT and DOCX.
- Maximum file size: 10 MB.
- Empty documents are rejected.
- Duplicate documents are detected using SHA-256 content hashes and filename checks.
- TXT files are decoded using UTF-8.

### 3.2 Text Extraction

PDF documents are processed page by page using pypdf.

TXT documents are read directly without native page numbers.

DOCX documents are extracted with python-docx. Heading styles define section metadata, and table rows are included in reading order. DOCX page numbers are unavailable without rendering, so citations identify the filename and section and store `page: NA`.

PDF pages without selectable text are skipped and reported through indexing warnings. Documents containing no extractable text are rejected.

Optical Character Recognition is not implemented.

### 3.3 Chunking

FactoryMind AI uses section-aware and sentence-aware chunking.

The algorithm identifies numbered headings and standalone title-like headings, separates content into sections and groups sentences into chunks.

| Parameter | Configured value |
|---|---:|
| Target chunk size | 500 words |
| Nominal maximum chunk size | 550 words |
| Maximum configured overlap | 80 words |

Chunking preserves section boundaries and PDF page boundaries.

The official evaluation used a 200-word target, 250-word maximum and 30-word overlap. The supplied corpus produced identical chunks under both configurations; this was a chunk comparison, not a question-based evaluation. Existing documents are not automatically re-indexed when the configuration changes.

The configured target does not represent the actual size of every chunk. Short sections produce smaller chunks, while longer sections are divided according to the configured word limits.

Sentence preservation means the nominal maximum can be exceeded when an individual sentence is longer than the configured maximum.

The original 20-PDF corpus produced 140 chunks with an average length of 42.19 words. The final mixed-format corpus produces 137 chunks.

### 3.4 Embedding Generation

Each chunk is converted into a vector representation using nomic-embed-text through Ollama.

The embedding input includes document and section context:

```text
search_document: <document title> - <section>: <chunk text>
```

This provides additional contextual information during semantic retrieval.

### 3.5 Vector Storage

ChromaDB stores the generated embeddings, original chunk text and associated metadata.

Each indexed chunk contains metadata such as:

| Field | Purpose |
|---|---|
| document_id | SHA-256 document identifier |
| filename | Original document filename |
| title | Document title derived from filename |
| page | PDF page number or NA for TXT |
| section | Detected section heading |
| chunk | Chunk position |
| added_at | Document ingestion date |

The active collection is named `factory_kb_v1`.

## 4. Retrieval Architecture

FactoryMind AI implements hybrid retrieval by combining semantic vector search with BM25 lexical search.

```text
User Question
       |
Conversation Context
       |
       +-------------------+
       |                   |
  Query Embedding      BM25 Ranking
       |                   |
  Vector Ranking           |
       |                   |
       +-------------------+
                 |
       Reciprocal Rank Fusion
                 |
          Top 5 Chunks
```

### 4.1 Semantic Retrieval

The question is embedded using nomic-embed-text.

ChromaDB compares the query embedding with indexed document embeddings to identify semantically related passages.

Semantic retrieval enables the application to handle paraphrased questions without requiring exact keyword matches.

### 4.2 Lexical Retrieval

BM25 ranks chunks using lexical relevance.

This complements semantic retrieval when questions contain exact identifiers, equipment names, part numbers or technical terminology.

### 4.3 Reciprocal Rank Fusion

Reciprocal Rank Fusion combines the rankings produced by vector search and BM25.

Its general scoring formulation is:

```text
RRF(document) = sum(1 / (k + rank))
```

Documents appearing highly in both retrieval rankings receive stronger combined scores.

The final five highest-ranked chunks are selected for answer generation.

### 4.4 Retrieval Scalability

The current hybrid implementation obtains vector candidates from the entire indexed collection before combining retrieval rankings.

This is practical for the current 137-chunk knowledge base. Larger enterprise collections would require further scalability testing and potentially a bounded candidate retrieval strategy.

## 5. Answer Generation

The generation pipeline uses Phi4-mini through Ollama.

```text
Retrieved Chunks
       |
Assign Source Identifiers
       |
Construct Grounded Prompt
       |
Phi4-mini Inference
       |
Structured JSON Response
       |
Source Identifier Validation
       |
Supporting Passage Resolution
       |
Final Answer and Citations
```

### 5.1 Source Identifiers

Retrieved chunks are assigned temporary identifiers such as S1, S2 and S3.

These identifiers allow the language model to reference retrieved evidence without generating document filenames or quotations independently.

### 5.2 Prompt Construction

The generation prompt instructs the model to:

- Answer using the supplied sources.
- Interpret paraphrased questions.
- Preserve relevant conditions and restrictions.
- Avoid unsupported information.
- Return supporting source identifiers.
- Refuse questions when the supplied evidence is insufficient.

### 5.3 Structured Output

The model generates a structured response containing an answer and selected source identifiers.

```json
{
  "answer": "The maximum spindle speed is 4,000 RPM.",
  "sources": ["S1"]
}
```

Python resolves the identifiers into the corresponding document metadata and original supporting passages.

This approach avoids relying on the model to reproduce exact source quotations.

### 5.4 Citation Validation

Citation validation occurs programmatically.

The generation pipeline validates source identifiers against the supplied evidence.

The FastAPI backend subsequently verifies that cited chunks still exist in ChromaDB and that their source metadata and supporting passages match the indexed content.

This provides source integrity validation.

However, valid source identifiers do not guarantee that a passage logically supports every generated claim. Semantic citation relevance remains a known limitation.

### 5.5 Insufficient-information Handling

When relevant information is unavailable, the application is designed to return:

> The knowledge base does not contain enough information to answer this question.

The final evaluation demonstrated correct refusal behaviour for three of four unknown questions.

## 6. Conversational Session Management

Each conversation is assigned a unique session identifier.

The frontend sends the session identifier and current question to the backend.

```json
{
  "session_id": "unique-session-id",
  "question": "And what voltage does it run on?"
}
```

The backend retrieves up to two previous completed questions from SQLite and passes them to the existing RAG pipeline.

```text
Current Question + Session ID
              |
      Retrieve Session History
              |
      Select Previous Questions
              |
          RAG Pipeline
              |
      Save Completed Chat Turn
              |
        Return Response
```

The RAG pipeline selectively uses previous questions to interpret conversational follow-ups.

Completed conversation turns contain the question, answer, citations, response duration and creation timestamp.

Session identifiers separate conversations, preventing backend history from being shared automatically between unrelated sessions.

The frontend retains localStorage for session discovery and cached conversation display.

Session identifiers do not provide authentication or user-level access control.

## 7. Application Persistence

The application uses SQLite for operational state.

| Table | Responsibility |
|---|---|
| jobs | Document ingestion status and progress |
| recycle_bin | Recoverable deleted documents and associated records |
| chat_history | Completed conversational turns |
| chat_statistics | Response timing statistics |

ChromaDB separately stores indexed document text, metadata and embeddings.

Runtime databases and uploaded document copies are generated locally and excluded from version control.

## 8. Backend Architecture

| Module | Responsibility |
|---|---|
| main.py | FastAPI endpoints, ingestion orchestration, persistence and response validation |
| ask_indexed.py | Retrieval, prompt construction, generation and source resolution |
| chunk_example.py | Section-aware and sentence-aware chunking |
| config.py | Retrieval and chunking configuration |
| index_documents.py | Batch indexing through the upload API |
| evaluation/evaluate.py | Evaluation execution and metric calculation |

The backend launches the question-answering pipeline as a Python subprocess.

This separates question processing from the API request-handling logic, although subprocess startup introduces additional overhead.

Document indexing is performed through a background worker queue.

Concurrent question generation is restricted to avoid excessive local resource contention.

## 9. Frontend Architecture

The Angular frontend provides four primary application views.

| View | Responsibility |
|---|---|
| Chat | Conversational question answering and citations |
| Documents | Upload, sorting and document management |
| Recycle Bin | Restoration and permanent deletion |
| Results | Application statistics and evaluation metrics |

The KnowledgeBaseService handles communication with the FastAPI backend.

Angular signals manage application state, including document status, active conversations, model availability and evaluation statistics.

The frontend periodically checks backend and embedding model availability and updates document processing status.

## 10. API Architecture

| Method | Endpoint | Responsibility |
|---|---|---|
| POST | /api/documents/upload | Upload and queue a document |
| GET | /api/documents | Retrieve document information |
| DELETE | /api/documents/{document_id} | Remove a document from the active knowledge base |
| POST | /api/chat | Generate an answer within a session |
| GET | /api/chat/history/{session_id} | Retrieve completed conversation turns |
| DELETE | /api/chat/history/{session_id} | Delete conversation history |
| GET | /api/stats | Retrieve application and evaluation statistics |
| GET | /api/health | Check backend and model availability |

Legacy endpoints are retained for backward compatibility.

Additional endpoints support document restoration, permanent deletion, indexing retries, warning acknowledgement and model loading.

## 11. Model and Resource Management

The application is configured for local CPU-based inference.

| Parameter | Configuration |
|---|---|
| Generation model | Phi4-mini |
| Embedding model | nomic-embed-text |
| Generation context window | 6,144 tokens |
| Generation model keep-alive | 5 minutes |
| Embedding model keep-alive | Indefinite |
| Generation GPU offloading | Disabled |

Model preloading reduces initial request overhead when sufficient system resources are available.

The application monitors embedding model availability and supports recovery when Ollama becomes unavailable.

CPU inference remains the primary performance constraint.

## 12. Evaluation Architecture

The evaluation runner uses the same chat API as the frontend.

Each evaluation question receives an independent session. Conversational questions include a preceding setup request to establish session context.

The runner records:

- Generated answers.
- Returned citations.
- Retrieved document names.
- Document-level retrieval hit rate.
- Multi-document retrieval coverage.
- Response duration.
- Refusal behaviour.
- API errors.

Answer correctness and citation relevance are manually reviewed.

Answer classifications support Correct, Partly and Wrong. Only fully correct answers contribute to the official answer correctness percentage.

The resulting evaluation summary is displayed in the application's Results dashboard.

## 13. Architectural Design Decisions

| Decision | Rationale | Trade-off |
|---|---|---|
| Fully local inference | Privacy and zero paid API usage | Hardware-dependent latency |
| Hybrid retrieval | Combine semantic and lexical relevance | Additional ranking logic |
| Section-aware chunking | Preserve meaningful document structure | Smaller chunks may fragment context |
| Source-ID generation | Avoid fabricated source quotations | Does not guarantee semantic grounding |
| SQLite persistence | Lightweight local storage | Limited enterprise access control |
| Background indexing | Keep document management responsive | Additional job-management complexity |
| Existing API for batch indexing | Reuse tested ingestion logic | Requires a running backend |
| Angular frontend | Component-based application development | Differs from the assignment's React recommendation |

## 14. Known Architectural Limitations

The current implementation has the following limitations:

- The language model can incorrectly combine requirements belonging to different tasks.
- Citation integrity validation does not guarantee factual entailment.
- Unknown-question refusal behaviour is imperfect.
- Ambiguous standalone questions may produce unintended interpretations.
- Long conversational chains have not been extensively evaluated.
- Hybrid retrieval has not been benchmarked on large enterprise collections.
- Backend responsibilities are concentrated in main.py.
- CPU inference can exceed the assignment's response-time target.
- Authentication and role-based document access are not implemented.
- Full server-side session discovery is not implemented.

## 15. Future Improvements

Potential extensions include:

- Semantic answer and citation verification.
- Compound question decomposition.
- Comparative chunking experiments on longer sections and unseen documents.
- Improved ambiguity resolution.
- Retrieval scalability optimisation.
- Backend modularisation.
- Inference latency optimisation.
- Authentication and role-based access control.
- Evaluation on larger and more diverse enterprise documents.

These improvements are outside the current evaluated implementation.

## 16. Conclusion

FactoryMind AI demonstrates a fully local document-grounded question-answering architecture integrating document ingestion, hybrid retrieval, structured generation, citation validation and persistent conversational sessions.

The implementation prioritises reproducibility, local execution and measurable reliability while maintaining a manageable level of architectural complexity.

The system is an educational prototype and is not validated for real industrial safety or operational decision-making.
