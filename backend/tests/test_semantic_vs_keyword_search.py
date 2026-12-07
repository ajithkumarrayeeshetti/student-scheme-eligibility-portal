"""
Compares semantic search (app/services/semantic_search_service.py) against
plain keyword/substring search (app/services/scheme_service.search_schemes'
`keyword` filter) on natural-language queries.

Honesty note on what this demonstrates in THIS environment: the semantic
encoder active here is the DeterministicHashEncoder fallback (bag-of-words
cosine similarity — see test_embedding_service.py for why: this sandbox has
no network path to huggingface.co for real Sentence-Transformer weights).
That fallback does NOT understand synonyms or paraphrase the way a real
transformer embedding would. What it DOES demonstrate, and what these tests
assert, is a structural advantage that holds even at the bag-of-words level:
plain keyword search here treats the entire query as one regex needle it
must find as a literal substring in the title/description, so any
multi-word natural-language query that doesn't appear verbatim returns
nothing — while similarity-based ranking (bag-of-words today, true semantic
embeddings in production) scores by partial term overlap and returns the
most relevant result even when the query's exact wording never appears in
the source text. A production deployment with real Sentence-Transformer
weights would show a strictly larger gap (true synonym/paraphrase
understanding on top of this structural advantage).
"""
from datetime import datetime, timezone

import pytest

from app.services import scheme_service, semantic_search_service
from app.services.semantic_search_service import get_manager


@pytest.fixture(autouse=True)
def reset_manager(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "FAISS_INDEX_DIR", str(tmp_path / "faiss_data"))
    get_manager().reset()
    yield
    get_manager().reset()


def _scheme_doc(**overrides):
    doc = {
        "scheme_type": "Scholarship",
        "source_portal": "Test Portal",
        "source_url": None,
        "application_link": "https://example.gov.in/apply",
        "benefits": "Financial support as per scheme guidelines.",
        "benefit_amount": 25000,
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


async def _seed_sample_schemes(mock_mongo):
    schemes = mock_mongo["government_schemes"]
    docs = [
        _scheme_doc(
            title="Disability Support Scholarship",
            description="Financial assistance for students with physical disabilities pursuing higher education.",
        ),
        _scheme_doc(
            title="Merit Scholarship for Toppers",
            description="Scholarship for academically excellent students regardless of background.",
        ),
        _scheme_doc(
            title="Girls Education Grant",
            description="Grant supporting girl students in rural areas to continue schooling.",
        ),
        _scheme_doc(
            title="Sports Talent Award",
            description="Recognition and funding for state-level athletes and sports achievers.",
        ),
    ]
    for doc in docs:
        await schemes.insert_one(doc)
    return schemes


@pytest.mark.asyncio
async def test_semantic_search_finds_relevant_result_keyword_search_misses(mock_mongo):
    schemes = await _seed_sample_schemes(mock_mongo)
    await semantic_search_service.reindex_all_schemes(schemes)

    query = "physical disabilities higher education"

    keyword_result = await scheme_service.search_schemes(schemes, keyword=query, is_active=True)
    semantic_result = await semantic_search_service.semantic_search(query, schemes, top_k=3)

    # The exact multi-word phrase never appears verbatim in any document
    # (the description says "...physical disabilities pursuing higher education...",
    # with "pursuing" breaking the substring match) -> keyword search finds nothing.
    assert keyword_result["total"] == 0

    # Semantic (bag-of-words fallback) still surfaces the right scheme by overlap.
    assert len(semantic_result["results"]) > 0
    assert semantic_result["results"][0]["scheme_doc"]["title"] == "Disability Support Scholarship"


@pytest.mark.asyncio
async def test_semantic_search_finds_result_with_reordered_terms(mock_mongo):
    schemes = await _seed_sample_schemes(mock_mongo)
    await semantic_search_service.reindex_all_schemes(schemes)

    query = "support for rural girl students"

    keyword_result = await scheme_service.search_schemes(schemes, keyword=query, is_active=True)
    semantic_result = await semantic_search_service.semantic_search(query, schemes, top_k=3)

    # Description says "Grant supporting girl students in rural areas..." — different
    # word order/phrasing than the query, so literal substring keyword search misses it.
    assert keyword_result["total"] == 0
    assert semantic_result["results"][0]["scheme_doc"]["title"] == "Girls Education Grant"


@pytest.mark.asyncio
async def test_keyword_search_succeeds_when_query_is_verbatim_substring(mock_mongo):
    """Sanity check: keyword search DOES work for its intended use case (exact phrase present)."""
    schemes = await _seed_sample_schemes(mock_mongo)

    keyword_result = await scheme_service.search_schemes(schemes, keyword="Merit Scholarship", is_active=True)
    assert keyword_result["total"] == 1
    assert keyword_result["results"][0]["title"] == "Merit Scholarship for Toppers"


@pytest.mark.asyncio
async def test_semantic_search_still_ranks_correctly_for_short_single_word_query(mock_mongo):
    """For a single shared word, both approaches should surface relevant matches, but
    semantic search returns a ranked/scored list rather than an unordered set."""
    schemes = await _seed_sample_schemes(mock_mongo)
    await semantic_search_service.reindex_all_schemes(schemes)

    keyword_result = await scheme_service.search_schemes(schemes, keyword="scholarship", is_active=True)
    semantic_result = await semantic_search_service.semantic_search("scholarship", schemes, top_k=4)

    keyword_titles = {r["title"] for r in keyword_result["results"]}
    semantic_titles = {r["scheme_doc"]["title"] for r in semantic_result["results"]}

    # Both should find the two schemes whose title/description literally contain "scholarship"
    assert "Disability Support Scholarship" in keyword_titles
    assert "Merit Scholarship for Toppers" in keyword_titles
    assert "Disability Support Scholarship" in semantic_titles
    assert "Merit Scholarship for Toppers" in semantic_titles

    # But semantic search additionally provides a relevance ordering via scores
    scores = [r["semantic_score"] for r in semantic_result["results"]]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.asyncio
async def test_semantic_search_query_about_athletes_ranks_sports_scheme_top(mock_mongo):
    schemes = await _seed_sample_schemes(mock_mongo)
    await semantic_search_service.reindex_all_schemes(schemes)

    query = "funding recognition for state level athletes"
    keyword_result = await scheme_service.search_schemes(schemes, keyword=query, is_active=True)
    semantic_result = await semantic_search_service.semantic_search(query, schemes, top_k=3)

    assert keyword_result["total"] == 0  # no verbatim match
    assert semantic_result["results"][0]["scheme_doc"]["title"] == "Sports Talent Award"
