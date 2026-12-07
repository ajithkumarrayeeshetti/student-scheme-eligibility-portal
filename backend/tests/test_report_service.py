"""
Tests for app/services/report_service.py.
"""
import io
from datetime import datetime, timezone

import openpyxl
import pandas as pd
from bson import ObjectId

from app.models.eligibility import EligibilityReason, EligibilityResult, EligibilityStatus
from app.models.scheme import SchemeResponse
from app.services import report_service


def _eligibility_result(title="Test Scheme", status=EligibilityStatus.eligible, score=95.0, benefit_amount=50000):
    scheme = SchemeResponse(
        id=str(ObjectId()), title=title, description="A test scheme.", scheme_type="Scholarship",
        source_portal="Test Portal", source_url="https://example.gov.in",
        eligibility_rules={
            "min_age": None, "max_age": None, "categories": [], "max_income": None,
            "states": [], "genders": [], "education_levels": [], "courses": [],
            "min_cgpa": None, "disability_required": False, "minority_required": False,
        },
        benefits="Full tuition", benefit_amount=benefit_amount, documents_required=[],
        deadline=datetime(2027, 6, 30, tzinfo=timezone.utc), application_link="https://example.gov.in/apply",
        is_active=True, verified=True, view_count=0,
        created_at=datetime.now(timezone.utc), updated_at=datetime.now(timezone.utc),
    )
    return EligibilityResult(
        scheme_id=scheme.id, scheme_title=title, status=status, score=score,
        reasons=[EligibilityReason(criterion="income", passed=True, detail="Within limit", weight=100.0)],
        scheme=scheme,
    )


def test_generate_csv_contains_expected_columns_and_row():
    results = [_eligibility_result()]
    content = report_service.generate_csv(results)
    df = pd.read_csv(io.BytesIO(content))
    assert list(df.columns) == report_service.COLUMNS
    assert df.iloc[0]["Scheme Title"] == "Test Scheme"
    assert df.iloc[0]["Status"] == "Eligible"


def test_generate_csv_empty_results_has_header_only():
    content = report_service.generate_csv([])
    df = pd.read_csv(io.BytesIO(content))
    assert list(df.columns) == report_service.COLUMNS
    assert len(df) == 0


def test_generate_excel_contains_data_and_title_row():
    results = [_eligibility_result(title="Excel Test Scheme")]
    content = report_service.generate_excel(results, student_name="Jane Doe")
    workbook = openpyxl.load_workbook(io.BytesIO(content))
    sheet = workbook["Eligible Schemes"]
    assert "Jane Doe" in sheet["A1"].value
    values = [cell.value for cell in sheet[3]]
    assert "Excel Test Scheme" in values


def test_generate_pdf_returns_nonempty_bytes():
    results = [_eligibility_result()]
    content = report_service.generate_pdf(results, student_name="Jane Doe")
    assert isinstance(content, bytes)
    assert len(content) > 100
    assert content[:4] == b"%PDF"


def test_generate_pdf_handles_empty_results():
    content = report_service.generate_pdf([], student_name="Jane Doe")
    assert content[:4] == b"%PDF"


def test_generate_pdf_handles_missing_deadline_and_benefit():
    result = _eligibility_result(benefit_amount=None)
    result.scheme.deadline = None
    content = report_service.generate_pdf([result])
    assert content[:4] == b"%PDF"


def test_generate_csv_handles_multiple_rows_sorted_by_caller():
    results = [
        _eligibility_result(title="Scheme A", score=90.0),
        _eligibility_result(title="Scheme B", score=60.0, status=EligibilityStatus.partially_eligible),
    ]
    content = report_service.generate_csv(results)
    df = pd.read_csv(io.BytesIO(content))
    assert len(df) == 2
    assert set(df["Scheme Title"]) == {"Scheme A", "Scheme B"}
