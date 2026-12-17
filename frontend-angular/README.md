# FactoryMind AI — Angular dashboard

The dashboard lists the indexed documents in the configured Chroma collection, uploads PDF and UTF-8 TXT documents, and sends questions through the existing FactoryMind question-answering script.

## Start the app on Windows

First start Ollama in CPU-only mode, and keep it running. The models `qwen2.5:3b` and `nomic-embed-text` must already be available in Ollama.

Open PowerShell in the project root and start the backend:

```powershell
.\.venv311\Scripts\python.exe -m uvicorn main:app --app-dir backend --reload
```

Open a second PowerShell terminal in the project root and start Angular:

```powershell
cd frontend-angular
npm install
npm start
```

Visit http://localhost:4200. If dependencies have already been installed, you can skip `npm install`.

## Notes

- Documents are stored in the configured `factory_kb_v1` collection, with uploaded originals under `data/uploaded_documents`.
- Uploads accept PDF and UTF-8 TXT files up to 10 MB. PDF pages need selectable text; scanned documents require OCR.
- Questions use the existing `backend/ask_indexed.py` logic and settings, including the existing citations and validation behavior.
- Removing a document deletes its indexed database entries, while keeping the original file.
- Upload dates are recorded for new uploads; older indexed documents without a recorded date show a dash.
