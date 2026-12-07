"""
Tests for app/services/semantic_search_service.py: reindexing, semantic
search ranking, and the multi-factor personalized ranking blend.

Uses the real EmbeddingService, which automatically falls back to
DeterministicHashEncoder in this environment (no transformers/torch
available) — see test_embedding_service.py. That fallback is deterministic
bag-of-words similarity, which is sufficient to test ranking *mechanics*
(ordering, weighting, score composition) even though it isn't genuine
semantic understanding; see test_semantic_vs_keyword_search.py for the
keyword-vs-semantic comparison this fallback still meaningfully supports.
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.models.search import StudentPreferences
from app.services import semantic_search_service
from app.services.semantic_search_service import get_manager


@pytest.fixture(autouse=True)
def reset_manager(tmp_path, monkeypatch):
    """Ensure a clean FAISS singleton + isolated index directory per test."""
    from app.config import settings
    monkeypatch.setattr(settings, "FAISS_INDEX_DIR", str(tmp_path / "faiss_data"))
    get_manager().reset()
    yield
    get_manager().reset()


def _scheme_doc(**overrides):
    doc = {
        "title": "Engineering Merit Scholarship",
        "description": "Financial support for engineering students with strong academic records.",
        "scheme_type": "Scholarship",
        "source_portal": "Test Portal",
        "source_url": None,
        "application_link": "https://example.gov.in/apply",
        "benefits": "Rs. 50,000 per annum",
        "benefit_amount": 50000,
        "deadline": None,
        "eligibility_rules": {
            "min_age": None, "max_age": None, "categories": [], "max_income": None,
            "states": [], "genders": [], "education_levels": [], "courses": [],
            "min_cgpa": None, "disability_required": False, "minority_required": False,
        },
        "is_active": True,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    doc.update(overrides)
    return doc


async def _insert_scheme(mock_mongo, **overrides):
    schemes = mock_mongo["government_schemes"]
    doc = _scheme_doc(**overrides)
    result = await schemes.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


def test_build_corpus_text_includes_key_fields():
    doc = _scheme_doc(eligibility_rules={
        **_scheme_doc()["eligibility_rules"], "categories": ["SC", "ST"], "states": ["Gujarat"],
    })
    text = semantic_search_service.build_corpus_text(doc)
    assert "Engineering Merit Scholarship" in text
    assert "SC" in text and "ST" in text
    assert "Gujarat" in text


@pytest.mark.asyncio
async def test_reindex_builds_index_from_active_schemes(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    await _insert_scheme(mock_mongo, title="Scheme A")
    await _insert_scheme(mock_mongo, title="Scheme B")
    await _insert_scheme(mock_mongo, title="Inactive Scheme", is_active=False)

    result = await semantic_search_service.reindex_all_schemes(schemes)
    assert result["schemes_indexed"] == 2
    assert get_manager().get_index().size == 2


@pytest.mark.asyncio
async def test_reindex_with_no_schemes_produces_empty_index(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    result = await semantic_search_service.reindex_all_schemes(schemes)
    assert result["schemes_indexed"] == 0
    assert get_manager().get_index().size == 0


@pytest.mark.asyncio
async def test_semantic_search_ranks_lexically_closer_scheme_higher(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    await _insert_scheme(
        mock_mongo, title="Disability Support Scholarship",
        description="Financial assistance for students with physical disabilities pursuing higher education.",
    )
    await _insert_scheme(
        mock_mongo, title="Sports Talent Grant",
        description="Grant for state-level athletes and sports achievers.",
    )
    await semantic_search_service.reindex_all_schemes(schemes)

    result = await semantic_search_service.semantic_search(
        "financial help for students with physical disabilities", schemes, top_k=2
    )
    assert len(result["results"]) == 2
    top_title = result["results"][0]["scheme_doc"]["title"]
    assert top_title == "Disability Support Scholarship"


@pytest.mark.asyncio
async def test_semantic_search_builds_index_on_demand_if_missing(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    await _insert_scheme(mock_mongo, title="On Demand Scheme")

    result = await semantic_search_service.semantic_search("scholarship", schemes, top_k=5)
    assert len(result["results"]) == 1


@pytest.mark.asyncio
async def test_semantic_search_excludes_inactive_schemes(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    await _insert_scheme(mock_mongo, title="Active Scheme")
    await semantic_search_service.reindex_all_schemes(schemes)

    await schemes.update_one({"title": "Active Scheme"}, {"$set": {"is_active": False}})

    result = await semantic_search_service.semantic_search("scholarship", schemes, top_k=5)
    assert result["results"] == []


@pytest.mark.asyncio
async def test_semantic_search_reports_fallback_encoder_flag(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    await _insert_scheme(mock_mongo)
    result = await semantic_search_service.semantic_search("scholarship", schemes, top_k=5)
    assert result["using_fallback_encoder"] is True


def test_compute_deadline_urgency_no_deadline_is_neutral():
    assert semantic_search_service.compute_deadline_urgency(None) == 0.5


def test_compute_deadline_urgency_near_deadline_scores_high():
    near = datetime.now(timezone.utc) + timedelta(days=5)
    score = semantic_search_service.compute_deadline_urgency(near)
    assert score > 0.9


def test_compute_deadline_urgency_far_deadline_scores_low():
    far = datetime.now(timezone.utc) + timedelta(days=365)
    score = semantic_search_service.compute_deadline_urgency(far)
    assert score == 0.0


def test_compute_deadline_urgency_past_deadline_is_zero():
    past = datetime.now(timezone.utc) - timedelta(days=1)
    assert semantic_search_service.compute_deadline_urgency(past) == 0.0


def test_compute_benefit_score_scales_with_log_of_amount():
    low = semantic_search_service.compute_benefit_score(5000, max_benefit_in_set=100000)
    high = semantic_search_service.compute_benefit_score(100000, max_benefit_in_set=100000)
    assert high == 1.0
    assert 0 < low < high


def test_compute_benefit_score_none_amount_is_zero():
    assert semantic_search_service.compute_benefit_score(None, max_benefit_in_set=100000) == 0.0


def test_compute_preference_score_no_preferences_is_neutral():
    doc = _scheme_doc()
    score = semantic_search_service.compute_preference_score(doc, StudentPreferences())
    assert score == 1.0


def test_compute_preference_score_matches_scheme_type():
    doc = _scheme_doc(scheme_type="Fellowship")
    prefs = StudentPreferences(preferred_scheme_types=["Fellowship"])
    assert semantic_search_service.compute_preference_score(doc, prefs) == 1.0

    prefs_mismatch = StudentPreferences(preferred_scheme_types=["Grant"])
    assert semantic_search_service.compute_preference_score(doc, prefs_mismatch) == 0.0


def test_compute_preference_score_partial_match_across_dimensions():
    doc = _scheme_doc(
        scheme_type="Scholarship",
        eligibility_rules={**_scheme_doc()["eligibility_rules"], "states": ["Kerala"]},
    )
    prefs = StudentPreferences(preferred_scheme_types=["Scholarship"], preferred_states=["Gujarat"])
    assert semantic_search_service.compute_preference_score(doc, prefs) == 0.5


@pytest.mark.asyncio
async def test_personalized_rank_without_query_redistributes_semantic_weight(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    student_doc = {
        "profile": {
            "age": 21, "gender": "female", "state": "Gujarat", "category": "OBC",
            "income": 200000, "course": "B.Tech", "year": "3rd Year", "cgpa": 8.0,
            "disability_status": False, "minority_status": False,
        }
    }
    await _insert_scheme(mock_mongo, title="Perfect Match Scheme")

    result = await semantic_search_service.personalized_rank(schemes, student_doc, query=None, top_k=5)
    assert result["weights_used"]["semantic"] == pytest.approx(0.25, abs=0.01)
    assert len(result["results"]) == 1
    top = result["results"][0]
    assert top["eligibility_status"] == "Eligible"
    assert top["final_score"] > 0


@pytest.mark.asyncio
async def test_personalized_rank_eligibility_pulls_score_down_for_mismatched_scheme(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    student_doc = {
        "profile": {
            "age": 21, "gender": "female", "state": "Gujarat", "category": "General",
            "income": 200000, "course": "B.Tech", "year": "3rd Year", "cgpa": 8.0,
            "disability_status": False, "minority_status": False,
        }
    }
    await _insert_scheme(
        mock_mongo, title="SC Only Scheme",
        eligibility_rules={**_scheme_doc()["eligibility_rules"], "categories": ["SC"]},
    )
    await _insert_scheme(mock_mongo, title="Open Scheme")

    result = await semantic_search_service.personalized_rank(schemes, student_doc, query=None, top_k=5)
    by_title = {r["scheme_doc"]["title"]: r for r in result["results"]}
    assert by_title["SC Only Scheme"]["eligibility_status"] == "Not Eligible"
    assert by_title["Open Scheme"]["final_score"] > by_title["SC Only Scheme"]["final_score"]


@pytest.mark.asyncio
async def test_personalized_rank_weight_override_shifts_ranking(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    student_doc = {
        "profile": {
            "age": 21, "gender": "female", "state": "Gujarat", "category": "General",
            "income": 200000, "course": "B.Tech", "year": "3rd Year", "cgpa": 8.0,
            "disability_status": False, "minority_status": False,
        }
    }
    await _insert_scheme(mock_mongo, title="Small Benefit", benefit_amount=1000)
    await _insert_scheme(mock_mongo, title="Big Benefit", benefit_amount=500000)

    result = await semantic_search_service.personalized_rank(
        schemes, student_doc, query=None, top_k=5,
        weight_overrides={
            "benefit_amount": 0.9, "eligibility": 0.025, "deadline_urgency": 0.025,
            "preference_match": 0.025, "semantic": 0.025,
        },
    )
    by_title = {r["scheme_doc"]["title"]: r for r in result["results"]}
    assert by_title["Big Benefit"]["final_score"] > by_title["Small Benefit"]["final_score"]


@pytest.mark.asyncio
async def test_personalized_rank_with_query_uses_semantic_scores(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    student_doc = {
        "profile": {
            "age": 21, "gender": "female", "state": "Gujarat", "category": "General",
            "income": 200000, "course": "B.Tech", "year": "3rd Year", "cgpa": 8.0,
            "disability_status": False, "minority_status": False,
        }
    }
    await _insert_scheme(
        mock_mongo, title="Disability Scholarship",
        description="Support for students with physical disabilities.",
    )
    await _insert_scheme(mock_mongo, title="Sports Grant", description="Grant for athletes.")
    await semantic_search_service.reindex_all_schemes(schemes)

    result = await semantic_search_service.personalized_rank(
        schemes, student_doc, query="physical disabilities support", top_k=5
    )
    by_title = {r["scheme_doc"]["title"]: r for r in result["results"]}
    assert by_title["Disability Scholarship"]["semantic_score"] > by_title["Sports Grant"]["semantic_score"]


@pytest.mark.asyncio
async def test_personalized_rank_empty_candidate_set_returns_empty_results(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    student_doc = {"profile": {}}
    result = await semantic_search_service.personalized_rank(schemes, student_doc, query=None, top_k=5)
    assert result["results"] == []
