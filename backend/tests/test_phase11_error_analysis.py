import json
from pathlib import Path

from ml.evaluation.error_analysis_idrid import categorize_error


BACKEND_DIR = Path(__file__).resolve().parents[1]
ERROR_ANALYSIS_JSON = BACKEND_DIR / "ml" / "evaluation" / "idrid_error_analysis_406.json"


def test_categorize_error_primary_buckets():
    assert categorize_error(0, 1) == "No DR -> Mild"
    assert categorize_error(1, 0) == "Mild -> No DR"
    assert categorize_error(2, 1) == "Moderate -> Mild"
    assert categorize_error(3, 2) == "Severe -> Moderate"
    assert categorize_error(4, 3) == "Proliferative -> Severe"


def test_categorize_error_other_bucket():
    assert categorize_error(0, 3) == "Other incorrect"
    assert categorize_error(2, 3) == "Other incorrect"
    assert categorize_error(4, 0) == "Other incorrect"


def test_phase11_error_analysis_json_invariants():
    assert ERROR_ANALYSIS_JSON.exists(), "Run ml.evaluation.error_analysis_idrid first"
    data = json.loads(ERROR_ANALYSIS_JSON.read_text(encoding="utf-8"))

    assert data["cohort_size"] == 406
    assert data["correct_count"] + data["misclassified_count"] == 406
    assert (
        data["adjacent_1_grade_errors"] + data["multi_grade_errors_ge_2"]
        == data["misclassified_count"]
    )
    assert sum(data["error_categories"].values()) == data["misclassified_count"]
    assert len(data["score_distributions_by_gt"]) == 5
    assert sum(v["count"] for v in data["score_distributions_by_gt"].values()) == 406
    assert len(data["quality_correlations"]) == 4
