from pathlib import Path
import re
import sys
from pypdf import PdfReader
from config import CHUNK_TARGET_WORDS, CHUNK_MAX_WORDS, CHUNK_OVERLAP_WORDS

HEADING = re.compile(r"^\s*(\d+\.(?:\d+\.?)*)\s+([A-Za-z][^\n]{1,100})\s*$")
SENTENCES = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])")
def is_unnumbered_heading(line, previous_line, next_line):
    """Recognize standalone title-like lines without document-specific names."""
    title = line.strip()
    words = title.split()
    if not title or len(words) > 10 or len(title) > 80:
        return False
    if previous_line.strip() or not next_line.strip():
        return False
    if re.search(r"[.!?:;]$", title) or "|" in title or not re.search(r"[A-Za-z]", title):
        return False
    return all(not word[0].isalpha() or word[0].isupper() for word in words)

def chunk_page(text, page_number, initial_section="Unspecified", target=CHUNK_TARGET_WORDS, maximum=CHUNK_MAX_WORDS, overlap=CHUNK_OVERLAP_WORDS):
    if not 0 <= overlap < target <= maximum:
        raise ValueError("Require 0 <= overlap < target <= maximum")
    sections = []
    section, lines = initial_section, []
    def flush():
        body = "\n".join(lines).strip()
        if body:
            sections.append((section, body))
        lines.clear()
    page_lines = text.splitlines()
    for index, line in enumerate(page_lines):
        match = HEADING.match(line)
        previous_line = page_lines[index - 1] if index else ""
        next_line = page_lines[index + 1] if index + 1 < len(page_lines) else ""
        if (match and len(line.split()) <= 12 and not re.search(r"[.!?]\s*$", line)) or is_unnumbered_heading(line, previous_line, next_line):
            flush()
            section = line.strip()
        else:
            lines.append(line)
    flush()
    output = []
    for heading, body in sections:
        paragraphs = re.split(r"\n\s*\n", body)
        sentences = []
        for paragraph in paragraphs:
            normalized = " ".join(paragraph.split())
            if normalized:
                sentences.extend(SENTENCES.split(normalized))
        start = 0
        while start < len(sentences):
            end, count = start, 0
            while end < len(sentences):
                size = len(sentences[end].split())
                if end > start and count + size > maximum:
                    break
                count += size
                end += 1
                if count >= target:
                    break
            output.append({"text": " ".join(sentences[start:end]), "page": page_number, "section": heading})
            if end == len(sentences):
                break
            next_start, shared = end, 0
            while next_start > start + 1:
                size = len(sentences[next_start - 1].split())
                if shared + size > overlap:
                    break
                shared += size
                next_start -= 1
            start = next_start
    return output, section

def split_words(text, chunk_size=CHUNK_TARGET_WORDS, overlap=CHUNK_OVERLAP_WORDS):
    chunks, _ = chunk_page(text, 1, target=chunk_size, maximum=max(chunk_size, CHUNK_MAX_WORDS), overlap=overlap)
    return [chunk["text"] for chunk in chunks]

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python backend/chunk_example.py "path/to/document.pdf"')
    path = Path(sys.argv[1]); section = "Unspecified"
    for page_number, page in enumerate(PdfReader(path).pages, 1):
        chunks, section = chunk_page(page.extract_text() or "", page_number, section)
        for index, chunk in enumerate(chunks, 1):
            print(f"\n{path.name} | page {page_number} | {chunk['section']} | chunk {index} | {len(chunk['text'].split())} words\n{chunk['text']}")
