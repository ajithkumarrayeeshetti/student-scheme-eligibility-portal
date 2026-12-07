"""
Eligibility Engine.

Deterministic, rule-based comparison of a student profile against a scheme's
eligibility_rules. This is intentionally NOT semantic/AI-based — it must be
100% explainable and auditable (see architecture notes: Gemini explains,
this engine decides).

Scoring model
-------------
Each applicable criterion is weighted. A criterion is "applicable" only if
the scheme actually specifies a constraint for it (empty list / None means
"no restriction", which auto-passes with full weight, since it doesn't
disqualify anyone).

Weights (sum to 100 when every criterion is applicable):
    age            15
    category       15
    income         20
    state          15
    gender          5
    education_level 10
    course          5
    cgpa           10
    disability      2.5
    minority        2.5

If a scheme doesn't restrict on a given criterion, that criterion's weight
is redistributed proportionally across the remaining applicable criteria so
the max score is always 100 for whatever the scheme actually checks.

Status thresholds:
    score == 100                         -> Eligible
    any hard-fail (see HARD_FAIL_KEYS)   -> Not Eligible (regardless of score)
    0 < score < 100 and no hard fail     -> Partially Eligible
    score == 0                           -> Not Eligible

Hard-fail criteria are ones where "close but not quite" doesn't make sense
(e.g. category, gender, disability/minority flags, state) — you either meet
a categorical requirement or you don't. Numeric/range criteria (age, income,
cgpa) are treated as soft in that a near-miss still contributes partial
context in the reasons list, but they still cause a hard-fail on the
specific criterion if breached (since eligibility rules are still binding),
while allowing other unrelated criteria to still show as "passed" in the
transparency breakdown.
"""
from dataclasses import dataclass
from typing import List, Optional

from app.models.eligibility import EligibilityReason, EligibilityResult, EligibilityStatus
from app.models.scheme import EligibilityRules, SchemeResponse

BASE_WEIGHTS = {
    "age": 15.0,
    "category": 15.0,
    "income": 20.0,
    "state": 15.0,
    "gender": 5.0,
    "education_level": 10.0,
    "course": 5.0,
    "cgpa": 10.0,
    "disability": 2.5,
    "minority": 2.5,
}

# Criteria where failing means the student can never qualify for this scheme,
# regardless of how well they score elsewhere.
HARD_FAIL_KEYS = {"category", "gender", "state", "disability", "minority", "age", "income", "education_level", "cgpa"}


@dataclass
class _CriterionOutcome:
    key: str
    applicable: bool
    passed: bool
    detail: str


def _is_state_unrestricted(states: List[str]) -> bool:
    if not states:
        return True
    return any(s.strip().lower() == "all" for s in states)


def _check_age(rules: EligibilityRules, age: Optional[int]) -> _CriterionOutcome:
    if rules.min_age is None and rules.max_age is None:
        return _CriterionOutcome("age", False, True, "No age restriction for this scheme.")
    if age is None:
        return _CriterionOutcome("age", True, False, "Age is required by this scheme but missing from your profile.")

    lower_ok = rules.min_age is None or age >= rules.min_age
    upper_ok = rules.max_age is None or age <= rules.max_age
    if lower_ok and upper_ok:
        bounds = f"{rules.min_age or 0}–{rules.max_age or '∞'}"
        return _CriterionOutcome("age", True, True, f"Your age ({age}) is within the required range ({bounds}).")

    bounds = f"{rules.min_age or 0}–{rules.max_age or '∞'}"
    return _CriterionOutcome("age", True, False, f"Your age ({age}) is outside the required range ({bounds}).")


def _check_category(rules: EligibilityRules, category: Optional[str]) -> _CriterionOutcome:
    if not rules.categories:
        return _CriterionOutcome("category", False, True, "This scheme is open to all categories.")
    if category is None:
        return _CriterionOutcome("category", True, False, "Category is required by this scheme but missing from your profile.")

    allowed = [c.value if hasattr(c, "value") else c for c in rules.categories]
    if category in allowed:
        return _CriterionOutcome("category", True, True, f"Your category ({category}) matches an eligible category ({', '.join(allowed)}).")
    return _CriterionOutcome("category", True, False, f"Your category ({category}) is not among the eligible categories ({', '.join(allowed)}).")


def _check_income(rules: EligibilityRules, income: Optional[float]) -> _CriterionOutcome:
    if rules.max_income is None:
        return _CriterionOutcome("income", False, True, "No income ceiling for this scheme.")
    if income is None:
        return _CriterionOutcome("income", True, False, "Annual income is required by this scheme but missing from your profile.")

    if income <= rules.max_income:
        return _CriterionOutcome("income", True, True, f"Your annual income (₹{income:,.0f}) is within the limit (₹{rules.max_income:,.0f}).")
    return _CriterionOutcome("income", True, False, f"Your annual income (₹{income:,.0f}) exceeds the limit (₹{rules.max_income:,.0f}).")


def _check_state(rules: EligibilityRules, state: Optional[str]) -> _CriterionOutcome:
    if _is_state_unrestricted(rules.states):
        return _CriterionOutcome("state", False, True, "This scheme is open to all states.")
    if state is None:
        return _CriterionOutcome("state", True, False, "State is required by this scheme but missing from your profile.")

    allowed_lower = [s.strip().lower() for s in rules.states]
    if state.strip().lower() in allowed_lower:
        return _CriterionOutcome("state", True, True, f"Your state ({state}) is an eligible state ({', '.join(rules.states)}).")
    return _CriterionOutcome("state", True, False, f"Your state ({state}) is not among the eligible states ({', '.join(rules.states)}).")


def _check_gender(rules: EligibilityRules, gender: Optional[str]) -> _CriterionOutcome:
    if not rules.genders:
        return _CriterionOutcome("gender", False, True, "No gender restriction for this scheme.")
    if gender is None:
        return _CriterionOutcome("gender", True, False, "Gender is required by this scheme but missing from your profile.")

    allowed = [g.value if hasattr(g, "value") else g for g in rules.genders]
    if gender in allowed:
        return _CriterionOutcome("gender", True, True, f"Your gender ({gender}) matches the eligible gender(s) ({', '.join(allowed)}).")
    return _CriterionOutcome("gender", True, False, f"Your gender ({gender}) is not among the eligible gender(s) ({', '.join(allowed)}).")


def _check_education_level(rules: EligibilityRules, year: Optional[str]) -> _CriterionOutcome:
    if not rules.education_levels:
        return _CriterionOutcome("education_level", False, True, "No education-level restriction for this scheme.")
    if year is None:
        return _CriterionOutcome("education_level", True, False, "Education level is required by this scheme but missing from your profile.")

    allowed = [y.value if hasattr(y, "value") else y for y in rules.education_levels]
    if year in allowed:
        return _CriterionOutcome("education_level", True, True, f"Your education level ({year}) matches an eligible level ({', '.join(allowed)}).")
    return _CriterionOutcome("education_level", True, False, f"Your education level ({year}) is not among the eligible levels ({', '.join(allowed)}).")


def _check_course(rules: EligibilityRules, course: Optional[str]) -> _CriterionOutcome:
    if not rules.courses:
        return _CriterionOutcome("course", False, True, "This scheme is open to all courses.")
    if course is None:
        return _CriterionOutcome("course", True, False, "Course is required by this scheme but missing from your profile.")

    course_lower = course.strip().lower()
    matched = [c for c in rules.courses if c.strip().lower() in course_lower or course_lower in c.strip().lower()]
    if matched:
        return _CriterionOutcome("course", True, True, f"Your course ({course}) matches an eligible course ({', '.join(matched)}).")
    return _CriterionOutcome("course", True, False, f"Your course ({course}) does not match any eligible course ({', '.join(rules.courses)}).")


def _check_cgpa(rules: EligibilityRules, cgpa: Optional[float]) -> _CriterionOutcome:
    if rules.min_cgpa is None:
        return _CriterionOutcome("cgpa", False, True, "No minimum CGPA requirement for this scheme.")
    if cgpa is None:
        return _CriterionOutcome("cgpa", True, False, "CGPA is required by this scheme but missing from your profile.")

    if cgpa >= rules.min_cgpa:
        return _CriterionOutcome("cgpa", True, True, f"Your CGPA ({cgpa}) meets the minimum requirement ({rules.min_cgpa}).")
    return _CriterionOutcome("cgpa", True, False, f"Your CGPA ({cgpa}) is below the minimum requirement ({rules.min_cgpa}).")


def _check_disability(rules: EligibilityRules, disability_status: Optional[bool]) -> _CriterionOutcome:
    if not rules.disability_required:
        return _CriterionOutcome("disability", False, True, "No disability-status requirement for this scheme.")
    if disability_status is None:
        return _CriterionOutcome("disability", True, False, "Disability status is required by this scheme but missing from your profile.")

    if disability_status:
        return _CriterionOutcome("disability", True, True, "This scheme requires disability status, which your profile confirms.")
    return _CriterionOutcome("disability", True, False, "This scheme is restricted to students with disability status.")


def _check_minority(rules: EligibilityRules, minority_status: Optional[bool]) -> _CriterionOutcome:
    if not rules.minority_required:
        return _CriterionOutcome("minority", False, True, "No minority-status requirement for this scheme.")
    if minority_status is None:
        return _CriterionOutcome("minority", True, False, "Minority status is required by this scheme but missing from your profile.")

    if minority_status:
        return _CriterionOutcome("minority", True, True, "This scheme requires minority status, which your profile confirms.")
    return _CriterionOutcome("minority", True, False, "This scheme is restricted to students with minority status.")


def evaluate_eligibility(profile: dict, scheme_doc: dict) -> EligibilityResult:
    """
    profile: dict with keys age, gender, state, district, category, income,
             course, year, cgpa, disability_status, minority_status
             (any may be missing/None — that's handled per-criterion).
    scheme_doc: raw mongo document for a GovernmentSchemes record.
    """
    rules = EligibilityRules(**scheme_doc.get("eligibility_rules", {}))

    outcomes: List[_CriterionOutcome] = [
        _check_age(rules, profile.get("age")),
        _check_category(rules, profile.get("category")),
        _check_income(rules, profile.get("income")),
        _check_state(rules, profile.get("state")),
        _check_gender(rules, profile.get("gender")),
        _check_education_level(rules, profile.get("year")),
        _check_course(rules, profile.get("course")),
        _check_cgpa(rules, profile.get("cgpa")),
        _check_disability(rules, profile.get("disability_status")),
        _check_minority(rules, profile.get("minority_status")),
    ]

    applicable = [o for o in outcomes if o.applicable]

    if not applicable:
        # Scheme has no restrictions at all -> open to everyone.
        return EligibilityResult(
            scheme_id=str(scheme_doc["_id"]),
            scheme_title=scheme_doc["title"],
            status=EligibilityStatus.eligible,
            score=100.0,
            reasons=[],
            scheme=SchemeResponse.from_mongo(scheme_doc),
        )

    total_base_weight = sum(BASE_WEIGHTS[o.key] for o in applicable)

    reasons: List[EligibilityReason] = []
    score = 0.0
    hard_fail = False

    for outcome in outcomes:
        if outcome.applicable:
            normalized_weight = round((BASE_WEIGHTS[outcome.key] / total_base_weight) * 100, 2)
        else:
            normalized_weight = 0.0

        if outcome.passed:
            score += normalized_weight

        if outcome.applicable and not outcome.passed and outcome.key in HARD_FAIL_KEYS:
            hard_fail = True

        # Only surface criteria that are actually applicable, so the reasons
        # list stays focused on what mattered for this scheme.
        if outcome.applicable:
            reasons.append(
                EligibilityReason(
                    criterion=outcome.key,
                    passed=outcome.passed,
                    detail=outcome.detail,
                    weight=normalized_weight,
                )
            )

    score = round(min(score, 100.0), 2)

    if hard_fail:
        # A hard fail means Not Eligible even if partial score accrued from
        # unrelated criteria — categorical mismatches are absolute.
        status = EligibilityStatus.not_eligible
    elif score >= 100.0:
        status = EligibilityStatus.eligible
    elif score > 0.0:
        status = EligibilityStatus.partially_eligible
    else:
        status = EligibilityStatus.not_eligible

    return EligibilityResult(
        scheme_id=str(scheme_doc["_id"]),
        scheme_title=scheme_doc["title"],
        status=status,
        score=score,
        reasons=reasons,
        scheme=SchemeResponse.from_mongo(scheme_doc),
    )


def profile_from_student_doc(student_doc: dict) -> dict:
    """Extract the flat profile dict the engine expects from a Student mongo doc."""
    profile = student_doc.get("profile") or {}
    return {
        "age": profile.get("age"),
        "gender": profile.get("gender"),
        "state": profile.get("state"),
        "district": profile.get("district"),
        "category": profile.get("category"),
        "income": profile.get("income"),
        "course": profile.get("course"),
        "year": profile.get("year"),
        "cgpa": profile.get("cgpa"),
        "disability_status": profile.get("disability_status"),
        "minority_status": profile.get("minority_status"),
    }
