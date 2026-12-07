"""
Semantic search + personalized ranking.

Two distinct capabilities live here:

1. Semantic search (`semantic_search`): natural-language query -> embed ->
   FAISS nearest-neighbor lookup over scheme embeddings -> ranked schemes by
   cosine similarity alone. This is the "search box" experience.

2. Personalized ranking (`personalized_rank`): combines FOUR signals into
   one weighted composite score for a specific student:
     - eligibility_score   (from the rule-based Eligibility Engine, 0-100)
     - semantic_score       (cosine similarity to the student's query, 0-1;
                              neutral/omitted if no query given)
     - deadline_urgency     (closer deadlines score higher, 0-1)
     - benefit_amount       (log-normalized against the candidate set, 0-1)
     - preference_score     (match against student-declared soft
                              preferences like preferred scheme types/states)
   This is what powers "recommended for you" — eligibility is not just
   another weighted factor to be averaged away by a big benefit amount;
   see `personalized_rank` docstring for how hard eligibility failures are
   still surfaced rather than hidden.

The FAISS index is a process-level singleton (`_manager`) so it's built/
loaded once and reused across requests; `reindex()` rebuilds it from
scratch (used by the weekly scraper job and an admin-triggered manual
reindex) and persists it to disk via SchemeFaissIndex.save/load.
"""
import logging
import math
from datetime import datetime, timezone
from typing import Dict, List, Optional

from motor.motor_asyncio import AsyncIOMotorCollection

from app.config import settings
from app.models.search import RankedSchemeResult, StudentPreferences
from app.services import eligibility_service, nlp_preprocessing_service
from app.services.embedding_service import EmbeddingService
from app.services.scheme_service import list_all_schemes_for_matching
from app.utils.faiss_index import SchemeFaissIndex

logger = logging.getLogger(__name__)

DEFAULT_WEIGHTS = {
    "eligibility": 0.35,
    "semantic": 0.25,
    "deadline_urgency": 0.15,
    "benefit_amount": 0.15,
    "preference_match": 0.10,
}

DEADLINE_URGENCY_HORIZON_DAYS = 90


class _SemanticSearchManager:
    """Process-level singleton holding the embedding backend and FAISS index."""

    def __init__(self):
        self._embedding_service: Optional[EmbeddingService] = None
        self._index: Optional[SchemeFaissIndex] = None

    def get_embedding_service(self) -> EmbeddingService:
        if self._embedding_service is None:
            self._embedding_service = EmbeddingService(model_name=settings.EMBEDDING_MODEL_NAME)
        return self._embedding_service

    def get_index(self) -> Optional[SchemeFaissIndex]:
        if self._index is None:
            self._index = SchemeFaissIndex.load(settings.FAISS_INDEX_DIR)
        return self._index

    def set_index(self, index: SchemeFaissIndex) -> None:
        self._index = index

    def reset(self) -> None:
        """Used by tests to force a clean singleton state between test cases."""
        self._embedding_service = None
        self._index = None


_manager = _SemanticSearchManager()


def get_manager() -> _SemanticSearchManager:
    return _manager


def build_corpus_text(scheme_doc: dict) -> str:
    """
    Builds the natural-language text embedded for a scheme. Kept as
    readable prose (title + description + benefits + a plain-English
    rendering of key eligibility constraints) rather than a lemmatized bag
    of words — Sentence-Transformer models are trained on natural sentences
    and perform worse on stemmed/lemmatized fragments.
    """
    rules = scheme_doc.get("eligibility_rules", {}) or {}
    parts = [scheme_doc.get("title", ""), scheme_doc.get("description", ""), scheme_doc.get("benefits", "")]

    if rules.get("categories"):
        parts.append(f"Eligible categories: {', '.join(rules['categories'])}.")
    if rules.get("states"):
        parts.append(f"Available in: {', '.join(rules['states'])}.")
    if rules.get("courses"):
        parts.append(f"For courses: {', '.join(rules['courses'])}.")
    if rules.get("education_levels"):
        parts.append(f"For education levels: {', '.join(rules['education_levels'])}.")

    combined = " ".join(p for p in parts if p)
    return nlp_preprocessing_service.clean_text(combined)


async def reindex_all_schemes(schemes: AsyncIOMotorCollection, persist: bool = True) -> Dict:
    """
    Rebuilds the FAISS index from every active scheme in the DB. Called by
    the weekly scraper job after new schemes are ingested, and available as
    an admin-triggered manual action.
    """
    embedding_service = _manager.get_embedding_service()
    scheme_docs = await list_all_schemes_for_matching(schemes)

    if not scheme_docs:
        index = SchemeFaissIndex(dimension=embedding_service.dimension)
        _manager.set_index(index)
        if persist:
            index.save(settings.FAISS_INDEX_DIR)
        return {"schemes_indexed": 0, "using_fallback_encoder": embedding_service.using_fallback}

    texts = [build_corpus_text(doc) for doc in scheme_docs]
    scheme_ids = [str(doc["_id"]) for doc in scheme_docs]

    vectors = embedding_service.embed_texts(texts)

    index = SchemeFaissIndex(dimension=embedding_service.dimension)
    index.build(vectors, scheme_ids)
    _manager.set_index(index)

    if persist:
        index.save(settings.FAISS_INDEX_DIR)

    return {"schemes_indexed": len(scheme_docs), "using_fallback_encoder": embedding_service.using_fallback}


async def semantic_search(
    query: str, schemes: AsyncIOMotorCollection, top_k: int = 10
) -> Dict:
    """
    Embeds the query and returns the top_k most semantically similar active
    schemes by cosine similarity. If no index exists yet (fresh deployment,
    never reindexed), triggers a build on the fly so the endpoint still
    works rather than returning an error.
    """
    embedding_service = _manager.get_embedding_service()
    index = _manager.get_index()

    if index is None or index.size == 0:
        logger.info("No FAISS index available — building one on demand before searching.")
        await reindex_all_schemes(schemes)
        index = _manager.get_index()

    if index is None or index.size == 0:
        return {"results": [], "using_fallback_encoder": embedding_service.using_fallback}

    cleaned_query = nlp_preprocessing_service.clean_text(query)
    query_vector = embedding_service.embed_text(cleaned_query)
    matches = index.search(query_vector, top_k=top_k)

    results = []
    for scheme_id, score in matches:
        from bson import ObjectId
        doc = await schemes.find_one({"_id": ObjectId(scheme_id)})
        if doc and doc.get("is_active", True):
            results.append({"scheme_doc": doc, "semantic_score": score})

    return {"results": results, "using_fallback_encoder": embedding_service.using_fallback}


# ---- Personalized ranking components ------------------------------------------------

def compute_deadline_urgency(deadline: Optional[datetime]) -> float:
    """No deadline -> neutral 0.5. Closer deadlines score higher (max 1.0 at/after due, decaying to 0 by the horizon)."""
    if deadline is None:
        return 0.5
    now = datetime.now(timezone.utc)
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)
    days_left = (deadline - now).total_seconds() / 86400
    if days_left <= 0:
        return 0.0  # already passed — shouldn't normally appear in active results
    urgency = 1.0 - min(days_left, DEADLINE_URGENCY_HORIZON_DAYS) / DEADLINE_URGENCY_HORIZON_DAYS
    return round(max(0.0, min(1.0, urgency)), 4)


def compute_benefit_score(benefit_amount: Optional[float], max_benefit_in_set: float) -> float:
    """Log-normalized so a scheme with 10x the median benefit doesn't linearly dominate the ranking."""
    if benefit_amount is None or benefit_amount <= 0:
        return 0.0
    if max_benefit_in_set <= 0:
        return 0.0
    score = math.log1p(benefit_amount) / math.log1p(max_benefit_in_set)
    return round(max(0.0, min(1.0, score)), 4)


def compute_preference_score(scheme_doc: dict, preferences: StudentPreferences) -> float:
    """
    No preferences declared -> neutral 1.0 (nothing to violate).
    Otherwise: fraction of declared preference dimensions this scheme matches.
    """
    dimensions_checked = 0
    dimensions_matched = 0

    if preferences.preferred_scheme_types:
        dimensions_checked += 1
        if scheme_doc.get("scheme_type") in preferences.preferred_scheme_types:
            dimensions_matched += 1

    if preferences.preferred_states:
        dimensions_checked += 1
        scheme_states = (scheme_doc.get("eligibility_rules") or {}).get("states", [])
        if not scheme_states or any(s in preferences.preferred_states for s in scheme_states):
            dimensions_matched += 1

    if dimensions_checked == 0:
        return 1.0
    return round(dimensions_matched / dimensions_checked, 4)


def _normalize_weights(overrides: Dict[str, Optional[float]]) -> Dict[str, float]:
    """Merges any provided weight overrides with defaults, then renormalizes to sum to 1."""
    weights = dict(DEFAULT_WEIGHTS)
    for key, value in overrides.items():
        if value is not None:
            weights[key] = value

    total = sum(weights.values())
    if total <= 0:
        return dict(DEFAULT_WEIGHTS)
    return {k: v / total for k, v in weights.items()}


async def personalized_rank(
    schemes: AsyncIOMotorCollection,
    student_doc: dict,
    query: Optional[str] = None,
    top_k: int = 10,
    preferences: Optional[StudentPreferences] = None,
    weight_overrides: Optional[Dict[str, Optional[float]]] = None,
) -> Dict:
    """
    Produces the final "recommended for you" ranking for a student:
    eligibility + semantic relevance + deadline urgency + benefit amount +
    preference match, combined into one 0-100 final_score per scheme.

    Note on eligibility's role: eligibility is a WEIGHTED factor here, not a
    hard gate — a "Not Eligible" scheme can still appear (e.g. a huge
    scholarship the student narrowly misses on one criterion), but its
    eligibility_score contribution will be low, pulling its final_score
    down. The eligibility_status is always returned alongside the score so
    the frontend can visually flag "Not Eligible" results distinctly even
    when they rank reasonably high on other factors — recommendation
    relevance and eligibility gating are kept visually separate on purpose.
    """
    preferences = preferences or StudentPreferences()
    weight_overrides = weight_overrides or {}
    weights = _normalize_weights(weight_overrides)

    embedding_service = _manager.get_embedding_service()
    using_fallback = embedding_service.using_fallback

    semantic_scores_by_id: Dict[str, float] = {}
    if query:
        search_result = await semantic_search(query, schemes, top_k=max(top_k * 3, 30))
        using_fallback = search_result["using_fallback_encoder"]
        for item in search_result["results"]:
            semantic_scores_by_id[str(item["scheme_doc"]["_id"])] = item["semantic_score"]
        candidate_docs = [item["scheme_doc"] for item in search_result["results"]]
    else:
        candidate_docs = await list_all_schemes_for_matching(schemes)

    if not candidate_docs:
        return {"results": [], "using_fallback_encoder": using_fallback, "weights_used": weights}

    student_profile = eligibility_service.profile_from_student_doc(student_doc)
    max_benefit = max((doc.get("benefit_amount") or 0) for doc in candidate_docs) or 0

    # If there's no query, semantic contributes nothing meaningful — redistribute
    # its weight across the remaining factors so scores still max out at 100.
    effective_weights = dict(weights)
    if not query:
        semantic_weight = effective_weights.pop("semantic")
        remaining_total = sum(effective_weights.values()) or 1.0
        effective_weights = {k: v + (v / remaining_total) * semantic_weight for k, v in effective_weights.items()}
        effective_weights["semantic"] = 0.0

    ranked: List[Dict] = []
    for doc in candidate_docs:
        scheme_id = str(doc["_id"])
        eligibility_result = eligibility_service.evaluate_eligibility(student_profile, doc)
        semantic_score = semantic_scores_by_id.get(scheme_id, 0.0)
        deadline_score = compute_deadline_urgency(doc.get("deadline"))
        benefit_score = compute_benefit_score(doc.get("benefit_amount"), max_benefit)
        preference_score = compute_preference_score(doc, preferences)

        final_score = (
            effective_weights["eligibility"] * (eligibility_result.score / 100.0)
            + effective_weights["semantic"] * semantic_score
            + effective_weights["deadline_urgency"] * deadline_score
            + effective_weights["benefit_amount"] * benefit_score
            + effective_weights["preference_match"] * preference_score
        ) * 100.0

        ranked.append(
            {
                "scheme_doc": doc,
                "final_score": round(final_score, 2),
                "eligibility_score": eligibility_result.score,
                "eligibility_status": eligibility_result.status.value,
                "semantic_score": round(semantic_score, 4),
                "deadline_urgency_score": deadline_score,
                "benefit_score": benefit_score,
                "preference_score": preference_score,
            }
        )

    ranked.sort(key=lambda r: r["final_score"], reverse=True)
    return {"results": ranked[:top_k], "using_fallback_encoder": using_fallback, "weights_used": weights}
