"""
Unit tests for the Eligibility Engine (app/services/eligibility_service.py).
These are pure-function tests — no DB, no HTTP — covering:
  - fully eligible profile
  - not-eligible due to hard-fail criteria (category, gender, state)
  - partially eligible (some criteria pass, some fail, no hard fail... in our
    model most numeric fails ARE hard fails, so this covers the "unrestricted
    scheme, single failing criterion" case and multi-category matches)
  - missing/None fields on the student profile
  - boundary income values (exactly at the ceiling, one rupee over/under)
  - schemes with no restrictions at all (open to everyone)
  - multiple eligible categories
"""
from bson import ObjectId

from app.models.eligibility import EligibilityStatus
from app.services.eligibility_service import evaluate_eligibility, profile_from_student_doc


def _scheme_doc(eligibility_rules: dict, **overrides) -> dict:
    doc = {
        "_id": ObjectId(),
        "title": "Test Scheme",
        "description": "A test scheme for unit tests",
        "scheme_type": "Scholarship",
        "source_portal": "Test Portal",
        "source_url": None,
        "eligibility_rules": eligibility_rules,
        "benefits": "₹10,000 per year",
        "benefit_amount": 10000,
        "deadline": None,
        "application_link": None,
        "is_active": True,
        "created_at": ObjectId().generation_time,
        "updated_at": ObjectId().generation_time,
    }
    doc.update(overrides)
    return doc


def _full_profile(**overrides) -> dict:
    profile = {
        "age": 20,
        "gender": "female",
        "state": "Gujarat",
        "district": "Ahmedabad",
        "category": "OBC",
        "income": 200000,
        "course": "B.Tech Computer Engineering",
        "year": "3rd Year",
        "cgpa": 8.5,
        "disability_status": False,
        "minority_status": False,
    }
    profile.update(overrides)
    return profile


# ---- Fully eligible -----------------------------------------------------------

def test_fully_eligible_profile_scores_100():
    rules = {
        "min_age": 18, "max_age": 25,
        "categories": ["OBC", "SC"],
        "max_income": 250000,
        "states": ["Gujarat"],
        "genders": [],
        "education_levels": ["3rd Year"],
        "courses": ["B.Tech"],
        "min_cgpa": 7.0,
        "disability_required": False,
        "minority_required": False,
    }
    result = evaluate_eligibility(_full_profile(), _scheme_doc(rules))
    assert result.status == EligibilityStatus.eligible
    assert result.score == 100.0
    assert all(r.passed for r in result.reasons)


def test_scheme_with_no_restrictions_is_always_eligible():
    rules = {
        "min_age": None, "max_age": None, "categories": [], "max_income": None,
        "states": [], "genders": [], "education_levels": [], "courses": [],
        "min_cgpa": None, "disability_required": False, "minority_required": False,
    }
    result = evaluate_eligibility(_full_profile(), _scheme_doc(rules))
    assert result.status == EligibilityStatus.eligible
    assert result.score == 100.0
    # No applicable criteria means no reasons should be surfaced
    assert result.reasons == []


# ---- Hard-fail categorical mismatches ------------------------------------------

def test_category_mismatch_is_not_eligible():
    rules = {
        "categories": ["SC", "ST"], "max_income": None, "states": [], "genders": [],
        "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(category="General"), _scheme_doc(rules))
    assert result.status == EligibilityStatus.not_eligible
    category_reason = next(r for r in result.reasons if r.criterion == "category")
    assert category_reason.passed is False


def test_gender_mismatch_is_not_eligible():
    rules = {
        "genders": ["male"], "categories": [], "max_income": None, "states": [],
        "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(gender="female"), _scheme_doc(rules))
    assert result.status == EligibilityStatus.not_eligible


def test_state_mismatch_is_not_eligible():
    rules = {
        "states": ["Maharashtra"], "categories": [], "max_income": None, "genders": [],
        "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(state="Gujarat"), _scheme_doc(rules))
    assert result.status == EligibilityStatus.not_eligible


def test_state_all_keyword_matches_every_state():
    rules = {
        "states": ["All"], "categories": [], "max_income": None, "genders": [],
        "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(state="Kerala"), _scheme_doc(rules))
    assert result.status == EligibilityStatus.eligible


def test_disability_required_but_student_lacks_it_is_not_eligible():
    rules = {
        "disability_required": True, "categories": [], "max_income": None,
        "states": [], "genders": [], "education_levels": [], "courses": [],
        "min_cgpa": None, "minority_required": False, "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(disability_status=False), _scheme_doc(rules))
    assert result.status == EligibilityStatus.not_eligible
    disability_reason = next(r for r in result.reasons if r.criterion == "disability")
    assert disability_reason.passed is False


def test_disability_required_and_student_has_it_passes():
    rules = {
        "disability_required": True, "categories": [], "max_income": None,
        "states": [], "genders": [], "education_levels": [], "courses": [],
        "min_cgpa": None, "minority_required": False, "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(disability_status=True), _scheme_doc(rules))
    assert result.status == EligibilityStatus.eligible


# ---- Multiple category matches --------------------------------------------------

def test_multiple_eligible_categories_any_match_passes():
    rules = {
        "categories": ["General", "OBC", "EWS"], "max_income": None, "states": [],
        "genders": [], "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    for cat in ["General", "OBC", "EWS"]:
        result = evaluate_eligibility(_full_profile(category=cat), _scheme_doc(rules))
        assert result.status == EligibilityStatus.eligible, f"Category {cat} should be eligible"

    result_fail = evaluate_eligibility(_full_profile(category="SC"), _scheme_doc(rules))
    assert result_fail.status == EligibilityStatus.not_eligible


# ---- Boundary income values -----------------------------------------------------

def test_income_exactly_at_ceiling_passes():
    rules = {
        "max_income": 250000, "categories": [], "states": [], "genders": [],
        "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(income=250000), _scheme_doc(rules))
    assert result.status == EligibilityStatus.eligible


def test_income_one_rupee_over_ceiling_fails():
    rules = {
        "max_income": 250000, "categories": [], "states": [], "genders": [],
        "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(income=250001), _scheme_doc(rules))
    assert result.status == EligibilityStatus.not_eligible
    income_reason = next(r for r in result.reasons if r.criterion == "income")
    assert income_reason.passed is False


def test_income_one_rupee_under_ceiling_passes():
    rules = {
        "max_income": 250000, "categories": [], "states": [], "genders": [],
        "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(income=249999), _scheme_doc(rules))
    assert result.status == EligibilityStatus.eligible


def test_zero_income_is_valid_boundary():
    rules = {
        "max_income": 250000, "categories": [], "states": [], "genders": [],
        "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(income=0), _scheme_doc(rules))
    assert result.status == EligibilityStatus.eligible


# ---- Boundary age values --------------------------------------------------------

def test_age_exactly_at_min_and_max_bounds_pass():
    rules = {
        "min_age": 18, "max_age": 25, "categories": [], "max_income": None,
        "states": [], "genders": [], "education_levels": [], "courses": [],
        "min_cgpa": None, "disability_required": False, "minority_required": False,
    }
    assert evaluate_eligibility(_full_profile(age=18), _scheme_doc(rules)).status == EligibilityStatus.eligible
    assert evaluate_eligibility(_full_profile(age=25), _scheme_doc(rules)).status == EligibilityStatus.eligible
    assert evaluate_eligibility(_full_profile(age=17), _scheme_doc(rules)).status == EligibilityStatus.not_eligible
    assert evaluate_eligibility(_full_profile(age=26), _scheme_doc(rules)).status == EligibilityStatus.not_eligible


# ---- Boundary CGPA values ---------------------------------------------------------

def test_cgpa_exactly_at_minimum_passes():
    rules = {
        "min_cgpa": 7.5, "categories": [], "max_income": None, "states": [],
        "genders": [], "education_levels": [], "courses": [],
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    assert evaluate_eligibility(_full_profile(cgpa=7.5), _scheme_doc(rules)).status == EligibilityStatus.eligible
    assert evaluate_eligibility(_full_profile(cgpa=7.49), _scheme_doc(rules)).status == EligibilityStatus.not_eligible


# ---- Missing / None fields on the student profile --------------------------------

def test_missing_income_when_scheme_requires_it_is_not_eligible():
    rules = {
        "max_income": 250000, "categories": [], "states": [], "genders": [],
        "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(income=None), _scheme_doc(rules))
    assert result.status == EligibilityStatus.not_eligible
    income_reason = next(r for r in result.reasons if r.criterion == "income")
    assert "missing" in income_reason.detail.lower()


def test_missing_category_when_scheme_unrestricted_still_eligible():
    rules = {
        "categories": [], "max_income": None, "states": [], "genders": [],
        "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(category=None), _scheme_doc(rules))
    assert result.status == EligibilityStatus.eligible


def test_completely_empty_profile_against_strict_scheme_is_not_eligible():
    rules = {
        "min_age": 18, "max_age": 25, "categories": ["OBC"], "max_income": 250000,
        "states": ["Gujarat"], "genders": ["female"], "education_levels": ["3rd Year"],
        "courses": ["B.Tech"], "min_cgpa": 7.0, "disability_required": False,
        "minority_required": False,
    }
    empty_profile = {
        "age": None, "gender": None, "state": None, "district": None,
        "category": None, "income": None, "course": None, "year": None,
        "cgpa": None, "disability_status": None, "minority_status": None,
    }
    result = evaluate_eligibility(empty_profile, _scheme_doc(rules))
    assert result.status == EligibilityStatus.not_eligible
    assert result.score == 0.0
    assert all(not r.passed for r in result.reasons)


def test_profile_from_student_doc_extracts_nested_profile():
    student_doc = {
        "profile": {
            "age": 22, "gender": "male", "state": "Rajasthan", "category": "General",
            "income": 300000, "course": "MBA", "year": "1st Year", "cgpa": 6.9,
            "disability_status": False, "minority_status": True,
        }
    }
    profile = profile_from_student_doc(student_doc)
    assert profile["age"] == 22
    assert profile["minority_status"] is True
    assert profile["district"] is None  # not present in this doc, defaults to None


def test_profile_from_student_doc_handles_missing_profile_key():
    profile = profile_from_student_doc({})
    assert profile["age"] is None
    assert profile["income"] is None


# ---- Partial eligibility with unrestricted scheme + course substring match ------

def test_course_substring_matching_is_case_insensitive():
    rules = {
        "courses": ["computer"], "categories": [], "max_income": None, "states": [],
        "genders": [], "education_levels": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(course="B.Tech COMPUTER Engineering"), _scheme_doc(rules))
    assert result.status == EligibilityStatus.eligible

    result_fail = evaluate_eligibility(_full_profile(course="B.Tech Mechanical"), _scheme_doc(rules))
    assert result_fail.status == EligibilityStatus.not_eligible


def test_reasons_only_include_applicable_criteria():
    """A scheme that only restricts on income should only surface an 'income' reason."""
    rules = {
        "max_income": 250000, "categories": [], "states": [], "genders": [],
        "education_levels": [], "courses": [], "min_cgpa": None,
        "disability_required": False, "minority_required": False,
        "min_age": None, "max_age": None,
    }
    result = evaluate_eligibility(_full_profile(), _scheme_doc(rules))
    assert len(result.reasons) == 1
    assert result.reasons[0].criterion == "income"
    assert result.reasons[0].weight == 100.0
