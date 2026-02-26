"""
Automated eval: run question bank through pipeline, assert 80%+ pass.
Run: pytest tests/test_queries.py -v
"""
import json
import pytest
from pathlib import Path

# Add src to path
ROOT = Path(__file__).resolve().parent.parent
import sys
sys.path.insert(0, str(ROOT / "src"))

from nl_to_sql.pipeline import run_pipeline

DB_PATH = ROOT / "data" / "affiliati.db"
QUESTIONS_FILE = ROOT / "config" / "questions_eval.jsonl"


def load_questions():
    """Load questions from eval file."""
    if not QUESTIONS_FILE.exists():
        pytest.skip(f"Questions file not found: {QUESTIONS_FILE}")
    questions = []
    with open(QUESTIONS_FILE) as f:
        for line in f:
            if line.strip():
                questions.append(json.loads(line))
    return questions


@pytest.fixture(scope="module")
def db_exists():
    """Ensure DB exists before running tests."""
    if not DB_PATH.exists():
        pytest.skip(f"DB not found. Run: python scripts/seed_data.py")
    return True


@pytest.mark.parametrize("item", load_questions(), ids=lambda x: x["question"][:40].replace("'", ""))
def test_question_passes(item, db_exists):
    """Each question in the eval set should pass the pipeline."""
    result = run_pipeline(item["question"], db_path=DB_PATH)
    assert result.success, f"Failed: {result.error}"


def test_overall_accuracy(db_exists):
    """At least 80% of questions should pass."""
    questions = load_questions()
    if not questions:
        pytest.skip("No questions loaded")
    passed = sum(1 for q in questions if run_pipeline(q["question"], db_path=DB_PATH).success)
    pct = 100.0 * passed / len(questions)
    assert pct >= 80, f"Accuracy {pct:.1f}% below 80% target ({passed}/{len(questions)} passed)"


if __name__ == "__main__":
    # Run without pytest: python tests/test_queries.py
    import sys
    sys.exit(pytest.main([__file__, "-v"]))
