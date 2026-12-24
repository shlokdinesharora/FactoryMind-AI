import asyncio
import hashlib
import io
import json
import logging
import os
import sqlite3
import shutil
import subprocess
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager, contextmanager, closing
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import chromadb
import httpx
import ollama
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pypdf import PdfReader
from docx import Document
from docx.table import Table

from chunk_example import chunk_page
from config import (COLLECTION_NAME, USE_HYBRID, MAX_BYTES, EMBEDDING_MODEL,
    EMBEDDING_KEEP_ALIVE, EMBEDDING_TIMEOUT, GENERATION_MODEL,
    GENERATION_KEEP_ALIVE, GENERATION_TIMEOUT, GENERATION_GPU,
    GENERATION_CONTEXT, CHAT_SUBPROCESS_TIMEOUT)

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / 'data' / 'chroma_db'
UPLOAD_PATH = ROOT / 'data' / 'uploaded_documents'
JOBS_PATH = ROOT / 'data' / 'ingestion_jobs.sqlite3'
CHAT_ENABLED = True
operation_lock = threading.RLock()
chat_lock = threading.Lock()
indexing_queue = ThreadPoolExecutor(max_workers=1, thread_name_prefix='document-index')
logger = logging.getLogger('uvicorn.error')
embedding_client = ollama.Client(timeout=EMBEDDING_TIMEOUT)
monitor_client = ollama.Client(timeout=5)
model_lock = threading.Lock()
model_status = 'loading'
model_thread = None
shutting_down = threading.Event()


def preload_embedding_model():
    global model_status

    try:
        embedding_client.embed(
            model=EMBEDDING_MODEL,
            input='warmup',
            keep_alive=EMBEDDING_KEEP_ALIVE
        )

        with model_lock:
            model_status = 'ready'

        logger.info('Embedding model is ready.')
        resume_waiting_documents()

    except Exception as exc:
        with model_lock:
            model_status = 'error' if is_ollama_online() else 'offline'

        logger.warning(
            'Could not preload the embedding model; uploads will retry: %s',
            exc
        )
        return

    if shutting_down.is_set():
        return

    try:
        ollama.Client(timeout=GENERATION_TIMEOUT).generate(
            model=GENERATION_MODEL,
            prompt='',
            options={
                'num_gpu': GENERATION_GPU,
                'num_ctx': GENERATION_CONTEXT
            },
            keep_alive=GENERATION_KEEP_ALIVE
        )

        logger.info('Generation model is ready on CPU.')

    except Exception as exc:
        logger.warning(
            'Could not preload the generation model; it will load on demand: %s',
            exc
        )


def start_model_loading():
    global model_status, model_thread
    with model_lock:
        if model_status == 'loading' or shutting_down.is_set():
            return
        if model_thread is not None and model_thread.is_alive():
            model_status = 'loading'
            return
        model_status = 'loading'
        model_thread = threading.Thread(target=preload_embedding_model, daemon=True)
        model_thread.start()


def is_ollama_online():
    try:
        monitor_client.ps()
        return True
    except Exception:
        return False


def resume_waiting_documents():
    with operation_lock:
        if shutting_down.is_set():
            return
        with jobs_connection() as connection:
            rows = connection.execute("SELECT document_id FROM jobs WHERE status = 'processing' AND stage = 'waiting_ollama'").fetchall()
            connection.execute("UPDATE jobs SET stage = 'queued' WHERE status = 'processing' AND stage = 'waiting_ollama'")
        for (document_id,) in rows:
            try:
                indexing_queue.submit(index_document, document_id)
            except RuntimeError:
                with jobs_connection() as connection:
                    connection.execute("UPDATE jobs SET stage = 'waiting_ollama' WHERE document_id = ? AND status = 'processing'", (document_id,))


def stop_background_work():
    indexing_queue.shutdown(wait=True, cancel_futures=True)

    with model_lock:
        loading_thread = model_thread

    if loading_thread:
        loading_thread.join(timeout=30)

        if loading_thread.is_alive():
            logger.warning(
                'Model load is still running; could not unload models on shutdown.'
            )
            return

    for model in (GENERATION_MODEL, EMBEDDING_MODEL):
        try:
            ollama.Client(timeout=10).generate(
                model=model,
                prompt='',
                keep_alive=0
            )

            logger.info('%s released from memory.', model)

        except Exception as exc:
            logger.warning(
                'Could not release %s: %s',
                model,
                exc
            )

@asynccontextmanager
async def lifespan(app: FastAPI):
    global model_status
    shutting_down.clear()
    initialize_jobs()
    reconcile_recycle_bin()
    with model_lock:
        model_status = 'idle'
    start_model_loading()
    try:
        with jobs_connection() as connection:
            connection.execute("UPDATE jobs SET stage = 'queued' WHERE status = 'processing'")
            pending = connection.execute("SELECT document_id FROM jobs WHERE status = 'processing'").fetchall()
        for (document_id,) in pending:
            indexing_queue.submit(index_document, document_id)
        yield
    finally:
        shutting_down.set()
        await asyncio.to_thread(stop_background_work)


app = FastAPI(title='FactoryMind AI', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:4200', 'http://127.0.0.1:4200', 'http://localhost:5173', 'http://127.0.0.1:5173'], allow_methods=['*'], allow_headers=['*'])


def get_collection(create=False):
    client = chromadb.PersistentClient(path=str(DB_PATH))
    try:
        return client.get_collection(COLLECTION_NAME)
    except chromadb.errors.NotFoundError:
        if create:
            return client.get_or_create_collection(COLLECTION_NAME)
        return None


@contextmanager
def jobs_connection():
    JOBS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(JOBS_PATH)) as connection:
        with connection:
            yield connection


def initialize_jobs():
    with jobs_connection() as connection:
        connection.execute('''CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            citations TEXT NOT NULL,
            response_seconds REAL NOT NULL,
            created_at TEXT NOT NULL
        )''')
        connection.execute('''CREATE INDEX IF NOT EXISTS idx_chat_session
            ON chat_history(session_id, id)''')
        connection.execute("""CREATE TABLE IF NOT EXISTS chat_statistics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            response_seconds REAL NOT NULL,
            created_at TEXT NOT NULL
        )""")
        connection.execute('''CREATE TABLE IF NOT EXISTS jobs (
            document_id TEXT PRIMARY KEY, filename TEXT NOT NULL,
            stored_name TEXT NOT NULL, added_at TEXT NOT NULL,
            pages INTEGER, status TEXT NOT NULL, error TEXT, stage TEXT
        )''')
        columns = {row[1] for row in connection.execute('PRAGMA table_info(jobs)')}
        if 'stage' not in columns:
            connection.execute('ALTER TABLE jobs ADD COLUMN stage TEXT')
        if 'warning' not in columns:
            connection.execute('ALTER TABLE jobs ADD COLUMN warning TEXT')
        if 'warning_ack' not in columns:
            connection.execute('ALTER TABLE jobs ADD COLUMN warning_ack INTEGER NOT NULL DEFAULT 0')
        connection.execute('''CREATE TABLE IF NOT EXISTS recycle_bin (
            document_id TEXT PRIMARY KEY, filename TEXT NOT NULL, stored_name TEXT,
            added_at TEXT, pages INTEGER, status TEXT, error TEXT,
            deleted_at TEXT NOT NULL, records TEXT NOT NULL
        )''')
        recycle_columns = {row[1] for row in connection.execute('PRAGMA table_info(recycle_bin)')}
        if 'warning' not in recycle_columns:
            connection.execute('ALTER TABLE recycle_bin ADD COLUMN warning TEXT')
        if 'warning_ack' not in recycle_columns:
            connection.execute('ALTER TABLE recycle_bin ADD COLUMN warning_ack INTEGER NOT NULL DEFAULT 0')


def reconcile_recycle_bin():
    with jobs_connection() as connection:
        rows = connection.execute('SELECT records FROM recycle_bin').fetchall()
    ids = [item['id'] for (records,) in rows for item in json.loads(records)]
    if ids:
        collection = get_collection()
        if collection is not None:
            collection.delete(ids=ids)


def set_job_stage(document_id, stored_name, stage):
    with jobs_connection() as connection:
        result = connection.execute("UPDATE jobs SET stage = ? WHERE document_id = ? AND stored_name = ? AND status = 'processing'", (stage, document_id, stored_name))
        return result.rowcount > 0


def extract_docx_sections(content):
    """Return Word content grouped by heading, without inventing page numbers."""
    document = Document(io.BytesIO(content))
    sections = []
    heading = 'Unspecified'
    lines = []

    def flush():
        if lines:
            sections.append((heading, '\n'.join(lines)))
            lines.clear()

    for block in document.iter_inner_content():
        if isinstance(block, Table):
            for row in block.rows:
                cells = [' '.join(cell.text.split()) for cell in row.cells]
                if any(cells):
                    lines.append(' | '.join(cells))
        else:
            text = block.text.strip()
            if not text:
                continue
            if block.style and block.style.name.lower().startswith('heading'):
                flush()
                heading = text
            else:
                lines.append(text)
    flush()
    return sections


def index_document(document_id):
    stored_name = None
    stage = 'reading'
    try:
        with jobs_connection() as connection:
            row = connection.execute('SELECT filename, stored_name, added_at FROM jobs WHERE document_id = ? AND status = ?', (document_id, 'processing')).fetchone()
        if row is None:
            return
        name, stored_name, added_at = row
        if not set_job_stage(document_id, stored_name, 'reading'):
            return
        content = (UPLOAD_PATH / stored_name).read_bytes()
        suffix = Path(name).suffix.lower()
        if suffix == '.pdf':
            reader = PdfReader(io.BytesIO(content))
            page_count = len(reader.pages)
            with jobs_connection() as connection:
                connection.execute("UPDATE jobs SET pages = ? WHERE document_id = ? AND stored_name = ? AND status = 'processing'", (page_count, document_id, stored_name))
            parts = [(index, page.extract_text() or '', None) for index, page in enumerate(reader.pages, 1)]
            missing = [str(index) for index, text, _ in parts if not text.strip()]
            warning = None
            if missing:
                displayed = ', '.join(missing[:30])
                remaining_pages = f' and {len(missing) - 30} more' if len(missing) > 30 else ''
                warning = f'No selectable text found on page(s): {displayed}{remaining_pages}. These pages were not indexed; they may be blank or scanned.'
            with jobs_connection() as connection:
                connection.execute("UPDATE jobs SET warning = ?, warning_ack = 0 WHERE document_id = ? AND stored_name = ? AND status = 'processing'", (warning, document_id, stored_name))
        elif suffix == '.docx':
            parts = [('NA', text, heading) for heading, text in extract_docx_sections(content)]
            page_count = None
        else:
            parts = [('NA', content.decode('utf-8-sig'), None)]
            page_count = None
        if not set_job_stage(document_id, stored_name, 'chunking'):
            return
        stage = 'chunking'
        chunks, ids, texts, metadata = [], [], [], []
        section = 'Unspecified'
        docx_chunk_number = 0
        for page, text, docx_heading in parts:
            if docx_heading is not None:
                section = docx_heading
            page_chunks, section = chunk_page(text, page, section)
            for number, chunk in enumerate(page_chunks, 1):
                if suffix == '.docx':
                    docx_chunk_number += 1
                    number = docx_chunk_number
                ids.append(f'{document_id}-{page}-{number}')
                texts.append(chunk['text'])
                metadata.append({'document_id': document_id, 'filename': name, 'title': Path(name).stem, 'page': page, 'section': chunk['section'], 'chunk': number, 'added_at': added_at})
                chunks.append(f"search_document: {Path(name).stem} - {chunk['section']}: {chunk['text']}")
        if not chunks:
            if suffix == '.pdf':
                raise ValueError('No selectable text was found. Scanned documents need OCR before they can be indexed.')
            raise ValueError('No extractable text was found in the document.')
        if not set_job_stage(document_id, stored_name, 'embedding'):
            return
        stage = 'embedding'
        vectors = []
        for text in chunks:
            if shutting_down.is_set():
                return
            with jobs_connection() as connection:
                if not connection.execute('SELECT 1 FROM jobs WHERE document_id = ? AND stored_name = ?', (document_id, stored_name)).fetchone():
                    return
            vectors.append(embedding_client.embed(model=EMBEDDING_MODEL, input=text, keep_alive=EMBEDDING_KEEP_ALIVE).embeddings[0])
        if not set_job_stage(document_id, stored_name, 'saving'):
            return
        stage = 'saving'
        with operation_lock:
            if shutting_down.is_set():
                return
            with jobs_connection() as connection:
                if not connection.execute('SELECT 1 FROM jobs WHERE document_id = ? AND stored_name = ?', (document_id, stored_name)).fetchone():
                    return
                get_collection(create=True).upsert(ids=ids, embeddings=vectors, documents=texts, metadatas=metadata)
                connection.execute("UPDATE jobs SET status = 'ready', stage = NULL, pages = ?, error = NULL WHERE document_id = ? AND stored_name = ?", (page_count, document_id, stored_name))
    except Exception as exc:
        if stage == 'embedding' and isinstance(exc, httpx.TransportError) and not is_ollama_online():
            global model_status
            with model_lock:
                model_status = 'offline'
            set_job_stage(document_id, stored_name, 'waiting_ollama')
            logger.warning('Indexing paused while Ollama is offline: %s', document_id)
            return
        logger.exception('Document indexing failed: %s', document_id)
        if isinstance(exc, FileNotFoundError):
            reason = 'The uploaded file is missing. Delete this entry and upload the file again.'
        elif isinstance(exc, UnicodeDecodeError):
            reason = 'The text file is not UTF-8 encoded. Save it as UTF-8 and upload it again.'
        elif isinstance(exc, ValueError) and str(exc).startswith(('No selectable text', 'No extractable text')):
            reason = str(exc)
        elif stage == 'reading':
            reason = 'The document could not be read. Check that the PDF or DOCX file is valid and not password protected.'
        elif stage == 'embedding' and isinstance(exc, httpx.TimeoutException):
            reason = 'Creating embeddings took too long. Check Ollama and retry.'
        elif stage == 'embedding':
            reason = 'The embedding model could not process the document. Check that Ollama is running, then retry.'
        elif stage == 'saving':
            reason = 'The processed document could not be saved to the knowledge base. Check the backend log, then retry.'
        else:
            reason = 'The document could not be split into chunks. Check the backend log for details.'
        with jobs_connection() as connection:
            connection.execute("UPDATE jobs SET status = 'failed', stage = NULL, error = ? WHERE document_id = ? AND stored_name = ?", (reason, document_id, stored_name))


@app.get('/api/health')
def health():
    global model_status
    with model_lock:
        status = model_status
    if status in ('ready', 'offline', 'loading', 'error'):
        try:
            running = monitor_client.ps().models
            if status == 'offline':
                start_model_loading()
                status = 'loading'
            elif status == 'ready' and not any((model.model or model.name or '').split(':')[0] == EMBEDDING_MODEL for model in running):
                start_model_loading()
                status = 'loading'
        except Exception:
            with model_lock:
                model_status = 'offline'
            status = 'offline'
    return {'status': 'ok', 'embedding_model': status}


@app.post('/api/model/load')
def load_embedding_model():
    start_model_loading()
    return {'status': 'loading'}


@app.get('/api/documents')
def documents():
    with operation_lock:
        collection = get_collection()
        items = collection.get(include=['metadatas'])['metadatas'] if collection else []
        by_document = {}
        for meta in items:
            if not meta:
                continue
            key = meta.get('document_id') or meta.get('filename', 'Unknown document')
            item = by_document.setdefault(key, {'id': key, 'name': meta.get('filename', 'Unknown document'), 'chunks': 0, 'pages': set(), 'added_at': meta.get('added_at'), 'status': 'ready', 'error': None})
            item['chunks'] += 1
            page = meta.get('page')
            if isinstance(page, int):
                item['pages'].add(page)
        output = [{**item, 'pages': len(item['pages']) or None} for item in by_document.values()]
        with jobs_connection() as connection:
            rows = connection.execute('SELECT document_id, filename, added_at, pages, status, error, stage, warning, warning_ack FROM jobs').fetchall()
        jobs = {row[0]: {'id': row[0], 'name': row[1], 'added_at': row[2], 'pages': row[3], 'status': row[4], 'error': row[5], 'stage': row[6], 'warning': row[7], 'warning_needs_review': bool(row[7]) and not bool(row[8]), 'chunks': by_document.get(row[0], {}).get('chunks', 0)} for row in rows}
        output = [item for item in output if item['id'] not in jobs] + list(jobs.values())
        return {'documents': sorted(output, key=lambda item: item['name'].casefold()), 'total_chunks': len(items)}


@app.post('/api/documents', status_code=202, include_in_schema=False)
@app.post('/api/documents/upload', status_code=202)
def upload_document(file: UploadFile = File(...)):
    name = Path((file.filename or '').replace('\\', '/')).name
    suffix = Path(name).suffix.lower()
    if not name or suffix not in {'.pdf', '.txt', '.docx'}:
        raise HTTPException(400, 'Please choose a PDF, TXT or DOCX document.')
    content = file.file.read(MAX_BYTES + 1)
    if not content or len(content) > MAX_BYTES:
        raise HTTPException(400, 'Choose a non-empty document no larger than 10 MB.')
    document_id = hashlib.sha256(content).hexdigest()
    with operation_lock:
        collection = get_collection(create=True)
        existing = collection.get(include=['metadatas'])['metadatas']
        if any(meta and (meta.get('document_id') == document_id or meta.get('filename', '').casefold() == name.casefold()) for meta in existing):
            raise HTTPException(409, 'This document or a document with the same name is already indexed.')
        with jobs_connection() as connection:
            existing_jobs = connection.execute('SELECT document_id, filename FROM jobs').fetchall()
            recycled = connection.execute('SELECT document_id, filename FROM recycle_bin').fetchall()
        if any(doc_id == document_id or filename.casefold() == name.casefold() for doc_id, filename in existing_jobs):
            raise HTTPException(409, 'This document or a document with the same name is already indexed or being processed.')
        if any(doc_id == document_id or filename.casefold() == name.casefold() for doc_id, filename in recycled):
            raise HTTPException(409, 'This document is in the recycle bin. Restore it or permanently delete it before uploading again.')
        added_at = datetime.now().astimezone().date().isoformat()
        UPLOAD_PATH.mkdir(parents=True, exist_ok=True)
        stored = UPLOAD_PATH / f'{uuid.uuid4().hex}{suffix}'
        stored.write_bytes(content)
        try:
            with jobs_connection() as connection:
                connection.execute('INSERT INTO jobs (document_id, filename, stored_name, added_at, status, stage) VALUES (?, ?, ?, ?, ?, ?)', (document_id, name, stored.name, added_at, 'processing', 'queued'))
        except Exception:
            stored.unlink(missing_ok=True)
            raise
        indexing_queue.submit(index_document, document_id)
        return {'id': document_id, 'name': name, 'pages': None, 'added_at': added_at, 'status': 'processing', 'stage': 'queued', 'error': None}


@app.post('/api/documents/{document_id}/retry', status_code=202)
def retry_document(document_id: str):
    with operation_lock:
        with jobs_connection() as connection:
            row = connection.execute('SELECT stored_name, status FROM jobs WHERE document_id = ?', (document_id,)).fetchone()
            if row is None:
                raise HTTPException(404, 'This document is no longer in the knowledge base.')
            if row[1] != 'failed':
                raise HTTPException(409, 'Only failed documents can be retried.')
            if not (UPLOAD_PATH / row[0]).is_file():
                raise HTTPException(400, 'The uploaded file is missing. Delete this entry and upload it again.')
            connection.execute("UPDATE jobs SET status = 'processing', stage = 'queued', error = NULL WHERE document_id = ?", (document_id,))
        try:
            indexing_queue.submit(index_document, document_id)
        except RuntimeError as exc:
            with jobs_connection() as connection:
                connection.execute("UPDATE jobs SET status = 'failed', stage = NULL, error = ? WHERE document_id = ?", ('The server is shutting down. Restart it and retry.', document_id))
            raise HTTPException(503, 'The server is shutting down. Restart it and retry.') from exc
    return {'status': 'processing', 'stage': 'queued'}


@app.post('/api/documents/{document_id}/acknowledge-warning')
def acknowledge_warning(document_id: str):
    with jobs_connection() as connection:
        result = connection.execute("UPDATE jobs SET warning_ack = 1 WHERE document_id = ? AND status = 'ready' AND warning IS NOT NULL", (document_id,))
        if result.rowcount == 0:
            raise HTTPException(404, 'This document has no warning to acknowledge.')
    return {'acknowledged': True}


@app.delete('/api/documents/{document_id}')
def delete_document(document_id: str):
    with operation_lock:
        collection = get_collection()
        records = []
        seen = set()
        if collection:
            for field in ('document_id', 'filename'):
                data = collection.get(where={field: document_id}, include=['metadatas', 'documents', 'embeddings'])
                for i, meta in enumerate(data['metadatas']):
                    if meta and (meta.get('document_id') or meta.get('filename', 'Unknown document')) == document_id and data['ids'][i] not in seen:
                        vector = data['embeddings'][i]
                        records.append({'id': data['ids'][i], 'metadata': meta, 'text': data['documents'][i], 'embedding': vector.tolist() if hasattr(vector, 'tolist') else list(vector)})
                        seen.add(data['ids'][i])
        with jobs_connection() as connection:
            job = connection.execute('SELECT filename, stored_name, added_at, pages, status, error, warning, warning_ack FROM jobs WHERE document_id = ?', (document_id,)).fetchone()
            if not records and not job:
                raise HTTPException(404, 'This document is no longer in the knowledge base.')
            if job:
                name, stored_name, added_at, pages, status, error, warning, warning_ack = job
            else:
                meta = records[0]['metadata']
                name, stored_name, added_at, status, error, warning, warning_ack = meta.get('filename', 'Unknown document'), None, meta.get('added_at'), 'ready', None, None, 0
                pages = len({item['metadata'].get('page') for item in records if isinstance(item['metadata'].get('page'), int)}) or None
            connection.execute('INSERT INTO recycle_bin (document_id, filename, stored_name, added_at, pages, status, error, deleted_at, records, warning, warning_ack) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', (document_id, name, stored_name, added_at, pages, status, error, datetime.now().astimezone().isoformat(), json.dumps(records), warning, warning_ack))
            connection.execute('DELETE FROM jobs WHERE document_id = ?', (document_id,))
        if records:
            collection.delete(ids=[item['id'] for item in records])
        return {'deleted': True}


@app.get('/api/recycle-bin')
def recycle_bin():
    with jobs_connection() as connection:
        rows = connection.execute('SELECT document_id, filename, pages, added_at, deleted_at FROM recycle_bin ORDER BY deleted_at DESC').fetchall()
    return {'documents': [{'id': row[0], 'name': row[1], 'pages': row[2], 'added_at': row[3], 'deleted_at': row[4]} for row in rows]}


@app.post('/api/recycle-bin/{document_id}/restore')
def restore_document(document_id: str):
    with operation_lock:
        with jobs_connection() as connection:
            row = connection.execute('SELECT filename, stored_name, added_at, pages, status, error, records, warning, warning_ack FROM recycle_bin WHERE document_id = ?', (document_id,)).fetchone()
            if row is None:
                raise HTTPException(404, 'This document is no longer in the recycle bin.')
            name, stored_name, added_at, pages, status, error, serialized, warning, warning_ack = row
            records = json.loads(serialized)
            collection = get_collection(create=True)
            existing = collection.get(include=['metadatas'])['metadatas']
            if any(meta and (meta.get('document_id') or meta.get('filename', 'Unknown document')) != document_id and meta.get('filename', '').casefold() == name.casefold() for meta in existing):
                raise HTTPException(409, 'A matching document is already in the knowledge base.')
            if connection.execute('SELECT 1 FROM jobs WHERE document_id = ? OR filename = ? COLLATE NOCASE', (document_id, name)).fetchone():
                raise HTTPException(409, 'A matching document is already in the knowledge base.')
            needs_indexing = status == 'processing' or (status == 'ready' and not records)
            old_stored_name = stored_name
            if needs_indexing:
                if not stored_name or not (UPLOAD_PATH / stored_name).is_file():
                    raise HTTPException(400, 'The saved file is missing; it cannot be restored for indexing.')
                stored_name = f'{uuid.uuid4().hex}{Path(name).suffix.lower()}'
                shutil.copyfile(UPLOAD_PATH / old_stored_name, UPLOAD_PATH / stored_name)
            try:
                if records:
                    collection.upsert(ids=[item['id'] for item in records], embeddings=[item['embedding'] for item in records], documents=[item['text'] for item in records], metadatas=[item['metadata'] for item in records])
                if stored_name:
                    connection.execute('INSERT INTO jobs (document_id, filename, stored_name, added_at, pages, status, error, stage, warning, warning_ack) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', (document_id, name, stored_name, added_at or datetime.now().astimezone().date().isoformat(), pages, 'processing' if needs_indexing else status, error, 'queued' if needs_indexing else None, warning, warning_ack))
                connection.execute('DELETE FROM recycle_bin WHERE document_id = ?', (document_id,))
            except Exception:
                if records:
                    collection.delete(ids=[item['id'] for item in records])
                if needs_indexing:
                    (UPLOAD_PATH / stored_name).unlink(missing_ok=True)
                raise
        if needs_indexing:
            (UPLOAD_PATH / old_stored_name).unlink(missing_ok=True)
            indexing_queue.submit(index_document, document_id)
    return {'restored': True}


@app.delete('/api/recycle-bin/{document_id}')
def permanently_delete_document(document_id: str):
    with operation_lock:
        with jobs_connection() as connection:
            row = connection.execute('SELECT stored_name, records FROM recycle_bin WHERE document_id = ?', (document_id,)).fetchone()
            if row is None:
                raise HTTPException(404, 'This document is no longer in the recycle bin.')
            ids = [item['id'] for item in json.loads(row[1])]
            if ids:
                collection = get_collection()
                if collection is not None:
                    collection.delete(ids=ids)
            if row[0]:
                (UPLOAD_PATH / row[0]).unlink(missing_ok=True)
            connection.execute('DELETE FROM recycle_bin WHERE document_id = ?', (document_id,))
    return {'deleted': True}


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[str] = Field(default_factory=list, max_length=2)


@app.post('/api/ask')
def ask(payload: Question):
    started = time.perf_counter()
    if not CHAT_ENABLED:
        raise HTTPException(503, 'Answer generation is currently turned off.')
    question = payload.question.strip()
    if not question:
        raise HTTPException(400, 'Please enter a question.')
    if not chat_lock.acquire(blocking=False):
        raise HTTPException(429, 'Another question is being answered. Please wait and try again.')
    try:
        with operation_lock:
            collection = get_collection()
            if collection is None or not collection.count():
                raise HTTPException(400, 'Upload and index a document before asking a question.')
        try:
            process = subprocess.run([sys.executable, str(ROOT / 'backend' / 'ask_indexed.py'),
                '--request',
                json.dumps({
                    'question': question,
                    'history': [
                        item.strip()[:500]
                        for item in payload.history
                        if item.strip()
                    ]
                }, ensure_ascii=True)], cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=CHAT_SUBPROCESS_TIMEOUT, env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(504, 'The answer took too long. Please try again.') from exc
        if process.returncode:
            raise HTTPException(503, 'Could not generate an answer. Check that Ollama is running and both models are installed.')
        lines = process.stdout.splitlines()

        result_line = next(
            (
                line for line in reversed(lines)
                if line.startswith("Result JSON: ")
            ),
            None
        )

        if result_line is None:
            raise HTTPException(
                502, "The answer could not be read. Please try again."
            )

        try:
            result = json.loads(
                result_line[len("Result JSON: "):]
            )

            answer = result["answer"]
            citations = result["citations"]

            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("Invalid answer")

            if not isinstance(citations, list):
                raise ValueError("Invalid citations")

            for citation in citations:
                if not isinstance(citation, dict):
                    raise ValueError("Invalid citation")

                for field in ("source", "passage", "chunk_id"):
                    if (
                        not isinstance(citation.get(field), str)
                        or not citation[field].strip()
                    ):
                        raise ValueError("Invalid citation field")

        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(
                502, "The answer could not be read. Please try again."
            ) from exc

        if citations:
            with operation_lock:
                current = get_collection()

                if current is None:
                    raise HTTPException(
                        409, "The source documents have changed. Please ask again."
                    )

                records = current.get(
                    ids=list(dict.fromkeys(
                        item["chunk_id"] for item in citations
                    )),
                    include=["documents", "metadatas"]
                )

                indexed = {
                    chunk_id: (text, meta)
                    for chunk_id, text, meta in zip(
                        records["ids"],
                        records["documents"],
                        records["metadatas"]
                    )
                }

                def normalize(text):
                    return " ".join(text.casefold().split())

                def source_label(meta):
                    page = (
                        f" | Page {meta['page']}"
                        if str(meta.get("page", "NA")).upper() != "NA"
                        else ""
                    )
                    section = meta.get("section", "Unspecified")
                    section = (
                        f" | Section: {section}"
                        if section != "Unspecified"
                        else ""
                    )
                    return f"{meta.get('filename', '')}{page}{section}"

                for citation in citations:
                    record = indexed.get(citation["chunk_id"])

                    if record is None:
                        raise HTTPException(
                            409, "A source document changed. Please ask again."
                        )

                    text, meta = record

                    if (
                        not text
                        or not meta
                        or source_label(meta) != citation["source"]
                        or normalize(citation["passage"]) not in normalize(text)
                    ):
                        raise HTTPException(
                            409, "A source document changed. Please ask again."
                        )

        public_citations = [
            {
                "source": item["source"],
                "passage": item["passage"]
            }
            for item in citations
        ]

        response_seconds = time.perf_counter() - started

        try:
            with jobs_connection() as connection:
                connection.execute(
                    "INSERT INTO chat_statistics (response_seconds, created_at) VALUES (?, ?)",
                    (response_seconds, datetime.now().astimezone().isoformat())
                )
        except sqlite3.Error:
            logger.exception("Could not record chat statistics.")

        return {
            "response_time_seconds": response_seconds,
            "answer": answer,
            "source": public_citations[0]["source"] if public_citations else None,
            "passage": public_citations[0]["passage"] if public_citations else None,
            "citations": public_citations
        }

    finally:
        chat_lock.release()



class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    question: str = Field(min_length=1, max_length=2000)


session_lock = threading.Lock()


@app.post('/api/chat')
def chat(payload: ChatRequest):
    session_id = payload.session_id.strip()
    question = payload.question.strip()

    if not session_id or not question:
        raise HTTPException(400, 'Session ID and question are required.')

    if not session_lock.acquire(blocking=False):
        raise HTTPException(429, 'Another chat request is being processed.')

    try:
        with jobs_connection() as connection:
            rows = connection.execute(
                """SELECT question FROM chat_history
                   WHERE session_id = ?
                   ORDER BY id DESC LIMIT 2""",
                (session_id,)
            ).fetchall()

        history = [row[0] for row in reversed(rows)]

        result = ask(Question(
            question=question,
            history=history
        ))

        with jobs_connection() as connection:
            connection.execute(
                """INSERT INTO chat_history
                   (session_id, question, answer, citations,
                    response_seconds, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    session_id,
                    question,
                    result["answer"],
                    json.dumps(result["citations"], ensure_ascii=False),
                    result["response_time_seconds"],
                    datetime.now().astimezone().isoformat()
                )
            )

        return {
            **result,
            "session_id": session_id,
            "sources": result["citations"]
        }

    finally:
        session_lock.release()


@app.get('/api/chat/history/{session_id}')
def chat_history(session_id: str):
    with jobs_connection() as connection:
        rows = connection.execute(
            """SELECT id, question, answer, citations,
                      response_seconds, created_at
               FROM chat_history
               WHERE session_id = ?
               ORDER BY id ASC""",
            (session_id,)
        ).fetchall()

    return {
        "session_id": session_id,
        "history": [
            {
                "id": row[0],
                "question": row[1],
                "answer": row[2],
                "sources": json.loads(row[3]),
                "response_time_seconds": row[4],
                "created_at": row[5]
            }
            for row in rows
        ]
    }


@app.delete('/api/chat/history/{session_id}')
def delete_chat_history(session_id: str):
    if not session_lock.acquire(blocking=False):
        raise HTTPException(429, 'A chat request is being processed.')

    try:
        with jobs_connection() as connection:
            result = connection.execute(
                "DELETE FROM chat_history WHERE session_id = ?",
                (session_id,)
            )

        return {
            "deleted": True,
            "turns_removed": result.rowcount
        }

    finally:
        session_lock.release()


@app.get('/api/stats')
def stats():
    document_data = documents()

    with jobs_connection() as connection:
        count, average = connection.execute(
            "SELECT COUNT(*), AVG(response_seconds) FROM chat_statistics"
        ).fetchone()

    evaluation = None
    evaluation_path = (
        ROOT / 'backend' / 'evaluation' / 'evaluation_summary.json'
    )

    if evaluation_path.is_file():
        try:
            data = json.loads(
                evaluation_path.read_text(encoding='utf-8')
            )
            if isinstance(data, dict):
                evaluation = data
        except (OSError, ValueError):
            logger.warning("Could not read evaluation summary.")

    return {
        'document_count': sum(
            item['status'] == 'ready'
            for item in document_data['documents']
        ),
        'chunk_count': document_data['total_chunks'],
        'questions_asked': count,
        'average_response_time': average,
        'evaluation': evaluation,
        'configuration': {
            'generation_model': GENERATION_MODEL,
            'embedding_model': EMBEDDING_MODEL,
            'retrieval': 'Hybrid' if USE_HYBRID else 'Vector',
            'inference': 'Local CPU',
            'keep_alive': GENERATION_KEEP_ALIVE
        }
    }
