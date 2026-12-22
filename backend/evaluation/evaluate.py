import argparse
import csv
import json
import time
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]

EVALUATION_DIR = ROOT / "backend" / "evaluation"

QUESTIONS_FILE = ROOT / "data" / "eval_questions.csv"
RESULTS_FILE = EVALUATION_DIR / "evaluation_results.csv"
SUMMARY_FILE = EVALUATION_DIR / "evaluation_summary.json"
TRACE_FILE = EVALUATION_DIR / "retrieval_traces.jsonl"

API_URL = "http://127.0.0.1:8000"

REFUSAL = (
    "The knowledge base does not contain enough "
    "information to answer this question."
)

EXPECTED_COUNTS = {
    "direct": 12,
    "paraphrased": 6,
    "multi_document": 4,
    "follow_up": 4,
    "unknown": 4,
}


def load_questions():
    with QUESTIONS_FILE.open(
        encoding="utf-8-sig", newline=""
    ) as file:
        questions = list(csv.DictReader(file))

    for row in questions:
        row["category"] = row["type"]
        row["expected_documents"] = row["expected_document"]
        row["expected_pages"] = row["expected_page"]

    counts = Counter(
        row["category"] for row in questions
    )

    if dict(counts) != EXPECTED_COUNTS:
        raise ValueError(
            f"Invalid question distribution: {dict(counts)}"
        )

    if len({row["id"] for row in questions}) != 30:
        raise ValueError("Question IDs must be unique.")

    return questions


def ask(question, session_id):
    payload = json.dumps({
        "question": question,
        "session_id": session_id
    }).encode("utf-8")

    request = Request(
        API_URL + "/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urlopen(request, timeout=315) as response:
        return json.loads(response.read())


def delete_session(session_id):
    request = Request(
        API_URL + "/api/chat/history/" + session_id,
        method="DELETE"
    )

    with urlopen(request, timeout=15) as response:
        return json.loads(response.read())


def trace_position():
    return (
        TRACE_FILE.stat().st_size
        if TRACE_FILE.exists()
        else 0
    )


def read_new_trace(position, question):
    if not TRACE_FILE.exists():
        return None

    with TRACE_FILE.open("rb") as file:
        file.seek(position)

        for line in file:
            try:
                trace = json.loads(line)

                if trace.get("question") == question:
                    return trace

            except (ValueError, UnicodeDecodeError):
                continue

    return None


def expected_documents(row):
    return [
        item.strip()
        for item in row["expected_documents"].split("|")
        if item.strip()
    ]


def retrieval_metrics(row, trace):
    if row["category"] == "unknown":
        return "", "", []

    if trace is None:
        return "", "", []

    retrieved = trace.get("retrieved", [])[:5]

    filenames = [
        item.get("metadata", {}).get("filename", "")
        for item in retrieved
    ]

    expected = expected_documents(row)

    matches = [
        any(
            filename.startswith(document + "_")
            for filename in filenames
        )
        for document in expected
    ]

    return (
        int(any(matches)),
        int(all(matches)),
        filenames
    )


def save_results(rows, results_file=RESULTS_FILE):
    if not rows:
        return

    with results_file.open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys())
        )

        writer.writeheader()
        writer.writerows(rows)


def run_evaluation(results_file=RESULTS_FILE):
    questions = load_questions()

    if results_file == RESULTS_FILE and results_file.exists():
        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        backup = EVALUATION_DIR / (
            f"evaluation_results_{timestamp}.csv"
        )

        results_file.replace(backup)

        print("Previous results archived:", backup.name)

    rows = []

    for index, question in enumerate(questions, 1):

        history = (
            [question["history"]]
            if question["history"]
            else []
        )

        print(
            f"\n[{index}/30] "
            f"{question['id']} "
            f"({question['category']})"
        )

        print(question["question"])

        session_id = str(uuid.uuid4())

        answer = ""
        citations = []
        error = ""
        seconds = 0.0
        position = trace_position()

        try:
            for previous_question in history:
                setup = ask(previous_question, session_id)

                if setup["answer"].strip() == REFUSAL:
                    raise RuntimeError("Follow-up setup was refused.")

            position = trace_position()
            started = time.perf_counter()

            try:
                result = ask(
                    question["question"],
                    session_id
                )

                answer = result["answer"]
                citations = result.get("citations") or []

            finally:
                seconds = time.perf_counter() - started

        except Exception as exc:
            error = str(exc)

        finally:
            try:
                delete_session(session_id)
            except Exception as exc:
                print("Session cleanup failed:", session_id, exc)

        trace = read_new_trace(
            position,
            question["question"]
        )

        hit, coverage, filenames = retrieval_metrics(
            question,
            trace
        )

        refused = answer.strip() == REFUSAL

        correct = ""

        if error:
            correct = 0

        elif question["category"] == "unknown":
            correct = int(refused and not citations)

        elif refused:
            correct = 0

        row = {
            **question,
            "actual_answer": answer,
            "citations": json.dumps(
                citations, ensure_ascii=False
            ),
            "retrieved_documents": json.dumps(
                filenames, ensure_ascii=False
            ),
            "retrieval_hit_at_5": hit,
            "document_coverage": coverage,
            "response_seconds": round(seconds, 3),
            "refused": int(refused),
            "citation_count": len(citations),
            "correct": correct,
            "classification": (
                "Correct" if correct == 1
                else "Wrong" if correct == 0
                else ""
            ),
            "correct_citations": (
                0 if not citations else ""
            ),
            "review_notes": "",
            "error": error
        }

        rows.append(row)

        # Save progress after every question.
        save_results(rows, results_file)

        print("Answer:", answer or error)
        print("Citations:", len(citations))
        print(f"Time: {seconds:.2f}s")

    print("\nEvaluation collection complete.")
    print("Results:", results_file)
    print("Manual review is required before scoring.")


def percentage(numerator, denominator):
    if not denominator:
        return None

    return round(
        numerator / denominator * 100,
        2
    )


def score_evaluation(results_file=RESULTS_FILE, summary_file=SUMMARY_FILE):
    with results_file.open(
        encoding="utf-8-sig", newline=""
    ) as file:
        rows = list(csv.DictReader(file))

    if len(rows) != 30:
        raise ValueError(
            "Evaluation must contain all 30 questions."
        )

    if len({row["id"] for row in rows}) != 30:
        raise ValueError("Duplicate question IDs.")

    if Counter(
        row["category"] for row in rows
    ) != EXPECTED_COUNTS:
        raise ValueError("Invalid category distribution.")

    for row in rows:
        classification = row.get("classification", "").strip()

        if not classification:
            classification = {
                "1": "Correct",
                "0": "Wrong"
            }.get(row["correct"], "")

        if classification not in {"Correct", "Partly", "Wrong"}:
            raise ValueError(
                f"{row['id']}: invalid or missing classification."
            )

        row["classification"] = classification
        row["correct"] = "1" if classification == "Correct" else "0"

        if row["correct"] not in {"0", "1"}:
            raise ValueError(
                f"{row['id']}: answer review incomplete."
            )

        try:
            correct_citations = int(
                row["correct_citations"]
            )

            citation_count = int(
                row["citation_count"]
            )

        except ValueError:
            raise ValueError(
                f"{row['id']}: citation review incomplete."
            )

        if not 0 <= correct_citations <= citation_count:
            raise ValueError(
                f"{row['id']}: invalid citation score."
            )

    answerable = [
        row for row in rows
        if row["category"] != "unknown"
    ]

    unknown = [
        row for row in rows
        if row["category"] == "unknown"
    ]

    multi_document = [
        row for row in rows
        if row["category"] == "multi_document"
    ]

    if any(
        row["retrieval_hit_at_5"] not in {"0", "1"}
        for row in answerable
    ):
        raise ValueError(
            "Missing retrieval traces. "
            "Inspect the affected questions before scoring."
        )

    correct_answers = sum(
        int(row["correct"]) for row in rows
    )

    citation_count = sum(
        int(row["citation_count"]) for row in rows
    )

    correct_citations = sum(
        int(row["correct_citations"]) for row in rows
    )

    times = [
        float(row["response_seconds"])
        for row in rows
    ]

    summary = {
        "evaluated_at": datetime.now().isoformat(),
        "total_questions": len(rows),

        "answer_correctness": percentage(
            correct_answers, len(rows)
        ),

        "hit_rate_at_5": percentage(
            sum(
                int(row["retrieval_hit_at_5"])
                for row in answerable
            ),
            len(answerable)
        ),

        "citation_accuracy": percentage(
            correct_citations, citation_count
        ),

        "unknown_refusals": sum(
            int(row["correct"]) for row in unknown
        ),

        "unknown_total": len(unknown),

        "average_response_time": round(
            sum(times) / len(times), 2
        ),

        "under_35_seconds": sum(
            seconds < 35 for seconds in times
        ),

        "multi_document_coverage": percentage(
            sum(
                int(row["document_coverage"])
                for row in multi_document
            ),
            len(multi_document)
        ),

        "correct_answers": correct_answers,

        "partly_correct_answers": sum(
            row["classification"] == "Partly"
            for row in rows
        ),

        "wrong_answers": sum(
            row["classification"] == "Wrong"
            for row in rows
        ),

        "total_citations": citation_count,

        "correct_citations": correct_citations,

        "api_errors": sum(
            bool(row["error"]) for row in rows
        ),

        "category_accuracy": {
            category: percentage(
                sum(
                    int(row["correct"])
                    for row in rows
                    if row["category"] == category
                ),
                count
            )
            for category, count
            in EXPECTED_COUNTS.items()
        }
    }

    summary_file.write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8"
    )

    print(json.dumps(summary, indent=2))

    print("\nSummary saved:", summary_file)


def review_and_score(results_file, summary_file):
    print("\nReview the CSV before continuing:", results_file)
    print("For each answer, review classification (Correct, Partly, or Wrong) and correct_citations.")
    print("Save and close the CSV; press Enter to score, or Ctrl+C to stop.")
    while True:
        try:
            input()
        except EOFError:
            print("No interactive input. Resume with --review", results_file)
            return
        try:
            score_evaluation(results_file, summary_file)
            return
        except (ValueError, KeyError) as exc:
            print(f"Review incomplete or invalid: {exc}")
            print("Correct the CSV, save it, and press Enter to retry (or Ctrl+C to stop).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--score",
        action="store_true",
        help="Calculate metrics after manual review."
    )
    group.add_argument(
        "--interactive", action="store_true",
        help="Collect into a new experiment folder, pause for review, then score."
    )
    group.add_argument(
        "--review", type=Path, metavar="RESULTS_CSV",
        help="Resume manual review and scoring of an existing results CSV."
    )

    args = parser.parse_args()

    EVALUATION_DIR.mkdir(
        parents=True, exist_ok=True
    )

    if args.interactive:
        experiment_dir = EVALUATION_DIR / "experiments" / (
            datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_" + uuid.uuid4().hex[:8]
        )
        experiment_dir.mkdir(parents=True, exist_ok=False)
        results_file = experiment_dir / "evaluation_results.csv"
        run_evaluation(results_file)
        review_and_score(results_file, experiment_dir / "evaluation_summary.json")
    elif args.review:
        results_file = args.review.resolve()
        if results_file == RESULTS_FILE.resolve() or results_file.parent == EVALUATION_DIR.resolve():
            parser.error("--review requires a results CSV in a separate experiment folder.")
        review_and_score(results_file, results_file.parent / "evaluation_summary.json")
    elif args.score:
        score_evaluation()
    else:
        run_evaluation()
