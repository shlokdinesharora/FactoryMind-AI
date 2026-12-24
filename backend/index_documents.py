import argparse
import json
import time
import uuid
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:8000"
DEFAULT_FOLDER = ROOT / "data" / "sample_documents"


def request(path, method="GET", data=None, headers=None):
    req = Request(
        API + path,
        data=data,
        headers=headers or {},
        method=method
    )

    with urlopen(req, timeout=60) as response:
        return json.loads(response.read())


def get_documents():
    return request("/api/documents")["documents"]


def upload(path):
    boundary = uuid.uuid4().hex

    content_type = {
        ".pdf": "application/pdf",
        ".txt": "text/plain",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    }[path.suffix.lower()]

    header = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; '
        f'filename="{path.name}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8")

    body = (
        header
        + path.read_bytes()
        + f"\r\n--{boundary}--\r\n".encode("utf-8")
    )

    return request(
        "/api/documents/upload",
        method="POST",
        data=body,
        headers={
            "Content-Type":
                f"multipart/form-data; boundary={boundary}"
        }
    )


def wait_for_documents(ids, timeout=1800):
    deadline = time.monotonic() + timeout
    previous = None

    while time.monotonic() < deadline:
        documents = [
            doc for doc in get_documents()
            if doc["id"] in ids
        ]

        ready = sum(
            doc["status"] == "ready"
            for doc in documents
        )

        failed = sum(
            doc["status"] == "failed"
            for doc in documents
        )

        state = (ready, failed)

        if state != previous:
            print(
                f"Indexing: {ready}/{len(ids)} ready, "
                f"{failed} failed"
            )
            previous = state

        if ready + failed == len(ids):
            return documents

        time.sleep(3)

    raise TimeoutError("Document indexing did not finish in time.")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--folder",
        type=Path,
        default=DEFAULT_FOLDER
    )

    parser.add_argument(
        "--dry-run",
        action="store_true"
    )

    args = parser.parse_args()

    files = sorted(
        path for path in args.folder.iterdir()
        if path.is_file()
        and path.suffix.lower() in {".pdf", ".txt", ".docx"}
    )

    if not files:
        raise SystemExit("No PDF, TXT or DOCX documents found.")

    existing = {
        doc["name"].casefold(): doc
        for doc in get_documents()
    }

    ids = set()
    errors = []

    print(f"Discovered {len(files)} documents.\n")

    for path in files:
        name = path.name.casefold()

        if name in existing:
            doc = existing[name]
            ids.add(doc["id"])
            print("SKIP:", path.name)
            continue

        # Prevent accidental duplicates across supported formats.
        conflicts = [
            doc for doc in existing.values()
            if Path(doc["name"]).stem.casefold()
            == path.stem.casefold()
        ]

        if conflicts:
            print("FORMAT CONFLICT:", path.name)
            errors.append(path.name)
            continue

        if args.dry_run:
            print("WOULD UPLOAD:", path.name)
            continue

        try:
            doc = upload(path)
            ids.add(doc["id"])
            existing[name] = doc
            print("QUEUED:", path.name)

        except Exception as exc:
            errors.append(path.name)
            print("ERROR:", path.name, exc)

    if args.dry_run:
        print("\nDry run complete. No documents modified.")
        return

    if ids:
        documents = wait_for_documents(ids)

        for doc in documents:
            if doc["status"] == "failed":
                errors.append(doc["name"])
                print("FAILED:", doc["name"], doc.get("error"))

    stats = request("/api/stats")

    print("\nINDEXING SUMMARY")
    print("Indexed documents:", stats["document_count"])
    print("Total chunks:", stats["chunk_count"])
    print("Errors:", len(errors))

    if errors:
        print("Affected documents:", ", ".join(errors))
        raise SystemExit(1)

    print("Indexing complete.")


if __name__ == "__main__":
    main()
