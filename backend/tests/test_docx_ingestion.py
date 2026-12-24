import io
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from docx import Document
from fastapi.testclient import TestClient
import chromadb

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main


class DocxIngestionTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.chroma_client = chromadb.EphemeralClient()
        self.collection_name = 'docx-test-' + uuid.uuid4().hex
        self.collection = self.chroma_client.create_collection(self.collection_name)
        self.patches = [
            patch.object(main, 'get_collection', side_effect=lambda create=False: self.collection),
            patch.object(main, 'JOBS_PATH', root / 'jobs.sqlite3'),
            patch.object(main, 'UPLOAD_PATH', root / 'uploads'),
            patch.object(main.embedding_client, 'embed', return_value=SimpleNamespace(embeddings=[[1.0, 0.0, 0.0]])),
            patch.object(main.indexing_queue, 'submit', side_effect=lambda fn, *args: fn(*args)),
        ]
        for item in self.patches:
            item.start()
        main.initialize_jobs()
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        for item in reversed(self.patches):
            item.stop()
        self.chroma_client.delete_collection(self.collection_name)
        self.directory.cleanup()

    def test_upload_index_delete_restore(self):
        document = Document()
        document.add_paragraph('Service intervals', style='Heading 1')
        document.add_paragraph('Inspect the test valve every 17 days.')
        document.add_paragraph('Pressure limits', style='Heading 2')
        table = document.add_table(rows=2, cols=2)
        table.cell(0, 0).text = 'Valve'
        table.cell(0, 1).text = 'Limit'
        table.cell(1, 0).text = 'Test valve'
        table.cell(1, 1).text = '12 bar'
        stream = io.BytesIO()
        document.save(stream)

        response = self.client.post('/api/documents/upload', files={
            'file': ('test.docx', stream.getvalue(), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        })
        self.assertEqual(response.status_code, 202, response.text)
        document_id = response.json()['id']
        listing = self.client.get('/api/documents').json()
        self.assertEqual(listing['total_chunks'], 2)
        self.assertEqual(listing['documents'][0]['chunks'], 2)
        self.assertIsNone(listing['documents'][0]['pages'])
        records = main.get_collection().get(include=['documents', 'metadatas'])
        self.assertEqual({m['section'] for m in records['metadatas']}, {'Service intervals', 'Pressure limits'})
        self.assertTrue(all(m['page'] == 'NA' for m in records['metadatas']))
        self.assertTrue(any('12 bar' in text for text in records['documents']))

        self.assertEqual(self.client.delete(f'/api/documents/{document_id}').status_code, 200)
        self.assertEqual(self.client.get('/api/documents').json()['total_chunks'], 0)
        self.assertEqual(self.client.post(f'/api/recycle-bin/{document_id}/restore').status_code, 200)
        self.assertEqual(self.client.get('/api/documents').json()['total_chunks'], 2)

    def test_invalid_docx_is_reported_as_failed(self):
        with patch.object(main.logger, 'exception'):
            response = self.client.post('/api/documents/upload', files={'file': ('broken.docx', b'not a Word document')})
        self.assertEqual(response.status_code, 202, response.text)
        listing = self.client.get('/api/documents').json()['documents']
        self.assertEqual(listing[0]['status'], 'failed')
        self.assertIn('DOCX', listing[0]['error'])

    def test_existing_pdf_and_txt_paths(self):
        sample = Path(__file__).resolve().parents[2] / 'data' / 'sample_documents'
        pdf = next(sample.glob('SOP-01*.pdf'))
        pdf_response = self.client.post('/api/documents/upload', files={'file': (pdf.name, pdf.read_bytes(), 'application/pdf')})
        self.assertEqual(pdf_response.status_code, 202, pdf_response.text)
        txt = next(sample.glob('MNT-04*.txt'))
        txt_response = self.client.post('/api/documents/upload', files={'file': (txt.name, txt.read_bytes(), 'text/plain')})
        self.assertEqual(txt_response.status_code, 202, txt_response.text)
        documents = {item['name']: item for item in self.client.get('/api/documents').json()['documents']}
        self.assertEqual({item['status'] for item in documents.values()}, {'ready'})
        self.assertGreater(documents[pdf.name]['chunks'], 0)
        self.assertGreater(documents[txt.name]['chunks'], 0)
        self.assertIsNotNone(documents[pdf.name]['pages'])
        self.assertIsNone(documents[txt.name]['pages'])


if __name__ == '__main__':
    unittest.main()
