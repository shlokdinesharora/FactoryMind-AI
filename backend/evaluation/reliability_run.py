"""Collect independent-session answers for manual reliability review."""
import csv
import json
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / 'backend' / 'evaluation' / 'reliability_questions.csv'
RUNS = ROOT / 'backend' / 'evaluation' / 'experiments'
API = 'http://127.0.0.1:8000'


def request(path, method='GET', body=None):
    data = json.dumps(body).encode('utf-8') if body is not None else None
    req = Request(API + path, data=data, method=method,
                  headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=315) as response:
        return json.load(response)


def main():
    with QUESTIONS.open(encoding='utf-8-sig', newline='') as file:
        questions = list(csv.DictReader(file))
    run = RUNS / ('reliability_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    run.mkdir(parents=True, exist_ok=False)
    rows = []
    fields = list(questions[0]) + ['answer', 'citations', 'seconds', 'error', 'classification', 'citation_review', 'notes']
    for question in questions:
        session = str(uuid.uuid4())
        started = time.perf_counter()
        row = {**question, 'answer': '', 'citations': '', 'error': '',
               'classification': '', 'citation_review': '', 'notes': ''}
        try:
            result = request('/api/chat', 'POST', {'session_id': session, 'question': question['question']})
            row['answer'] = result['answer']
            row['citations'] = json.dumps(result.get('citations', []), ensure_ascii=False)
        except Exception as exc:
            row['error'] = str(exc)
        row['seconds'] = round(time.perf_counter() - started, 3)
        try:
            request('/api/chat/history/' + session, 'DELETE')
        except Exception as exc:
            print('Session cleanup failed:', session, exc, flush=True)
        rows.append(row)
        with (run / 'results.csv').open('w', encoding='utf-8-sig', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        print(question['id'], row['seconds'], row['error'] or row['answer'], flush=True)
    print('Review:', run / 'results.csv', flush=True)


if __name__ == '__main__':
    main()
