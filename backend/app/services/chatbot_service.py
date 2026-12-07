"""
Chatbot orchestration service (RAG over GovernmentSchemes).

Flow:
  1. Classify the question type (eligibility / documents / explain /
     deadline / benefit_amount / general) via keyword heuristics — used to
     pick the right fallback template and to nudge Gemini's system prompt.
  2. Retrieve context: either the explicitly-selected scheme (if the student
     asked from a scheme's detail page) or the top-K semantically similar
     schemes via app/services/semantic_search_service.semantic_search.
  3. Guardrail — if nothing relevant is retrieved (empty result, or every
     candidate's similarity is below MIN_SEMANTIC_RELEVANCE), respond with
     an explicit "I couldn't find a matching scheme" message WITHOUT calling
     Gemini at all. This is the strongest guardrail against fabrication:
     no retrieved context ever means no generated answer about a scheme.
  4. For "Am I eligible?" specifically: the eligibility verdict ALWAYS comes
     from the deterministic Eligibility Engine (app/services/
     eligibility_service.py), never from Gemini. Gemini (or the fallback
     template) only phrases the verdict in natural language; the system
     instruction explicitly forbids contradicting the supplied verdict.
  5. Build a structured, factual context block from the retrieved scheme(s)
     — only fields that actually exist in the DB document. Gemini is
     instructed to answer ONLY from this block and to say so explicitly if
     the answer isn't contained in it, rather than inventing details.
  6. Call Gemini; if it's unavailable/misconfigured/fails, fall back to a
     deterministic template answer built from the same structured facts —
     the fallback is trivially grounded because it's just reading fields,
     never generating free text.
  7. Persist the exchange to ChatHistory and return the answer plus which
     schemes were referenced, for the frontend to link to.
"""
import logging
import re
from datetime import datetime
from typing import Dict, List, Optional

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorCollection

from app.core.exceptions import NotFoundException
from app.models.chat import ChatRequest, QuestionType
from app.models.eligibility import EligibilityResult
from app.services import chat_history_service, eligibility_service, gemini_service, semantic_search_service

logger = logging.getLogger(__name__)

# Minimum FAISS cosine similarity for a retrieved scheme to be considered
# "relevant enough to answer from." Deliberately low because the active
# encoder in offline/test environments is the DeterministicHashEncoder
# fallback (see embedding_service.py), whose bag-of-words cosine scores run
# lower than a real Sentence-Transformer's for short queries against long
# descriptions. A production deployment with real embeddings should raise
# this (e.g. 0.3-0.4) since genuine semantic similarity scores run higher
# and more reliably separate relevant from irrelevant matches.
MIN_SEMANTIC_RELEVANCE = 0.05

NO_MATCH_MESSAGE = (
    "I couldn't find a scheme in our database that matches your question. "
    "Try rephrasing it, or browse the full scheme list to find something relevant — "
    "I only answer based on schemes we actually have on record, so I won't guess."
)

_QUESTION_TYPE_PATTERNS = [
    (QuestionType.eligibility, re.compile(r"\b(eligible|eligibility|qualify|qualif|can i apply|am i able)\b", re.I)),
    (QuestionType.documents, re.compile(r"\b(document|documents|papers|certificate|proof|paperwork)\b", re.I)),
    (QuestionType.deadline, re.compile(r"\b(deadline|last date|due date|when.*(apply|close)|closing date)\b", re.I)),
    (QuestionType.benefit_amount, re.compile(r"\b(how much|amount|benefit|money|stipend|worth|receive|award)\b", re.I)),
    (QuestionType.explain, re.compile(r"\b(explain|what is|tell me about|describe|overview|details? (of|about))\b", re.I)),
]


def classify_question_type(message: str) -> QuestionType:
    for question_type, pattern in _QUESTION_TYPE_PATTERNS:
        if pattern.search(message):
            return question_type
    return QuestionType.general


def _format_deadline(deadline: Optional[datetime]) -> str:
    if deadline is None:
        return "Not specified in our records"
    return deadline.strftime("%d %B %Y")


def _format_benefit(scheme_doc: dict) -> str:
    amount = scheme_doc.get("benefit_amount")
    benefits_text = scheme_doc.get("benefits", "")
    if amount:
        return f"Rs. {amount:,.0f} — {benefits_text}" if benefits_text else f"Rs. {amount:,.0f}"
    return benefits_text or "Not specified in our records"


def _format_eligibility_rules_summary(rules: dict) -> str:
    lines = []
    if rules.get("min_age") is not None or rules.get("max_age") is not None:
        lines.append(f"Age: {rules.get('min_age') or 0}-{rules.get('max_age') or 'no upper limit'} years")
    if rules.get("categories"):
        lines.append(f"Eligible categories: {', '.join(rules['categories'])}")
    if rules.get("max_income") is not None:
        lines.append(f"Maximum family income: Rs. {rules['max_income']:,.0f} per year")
    if rules.get("states"):
        lines.append(f"Available in states: {', '.join(rules['states'])}")
    if rules.get("genders"):
        lines.append(f"Eligible gender(s): {', '.join(rules['genders'])}")
    if rules.get("education_levels"):
        lines.append(f"Education levels: {', '.join(rules['education_levels'])}")
    if rules.get("courses"):
        lines.append(f"Eligible courses: {', '.join(rules['courses'])}")
    if rules.get("min_cgpa") is not None:
        lines.append(f"Minimum CGPA: {rules['min_cgpa']}")
    if rules.get("disability_required"):
        lines.append("Requires disability status")
    if rules.get("minority_required"):
        lines.append("Requires minority status")
    return "; ".join(lines) if lines else "No specific restrictions listed"


def build_scheme_context(scheme_doc: dict, eligibility_result: Optional[EligibilityResult] = None) -> str:
    """Structured, factual context block for one scheme — the ONLY source of truth Gemini/the fallback may draw from."""
    rules = scheme_doc.get("eligibility_rules", {}) or {}
    documents = scheme_doc.get("documents_required") or []

    lines = [
        f"Scheme title: {scheme_doc.get('title')}",
        f"Scheme type: {scheme_doc.get('scheme_type', 'Not specified')}",
        f"Description: {scheme_doc.get('description', 'Not specified')}",
        f"Benefits: {_format_benefit(scheme_doc)}",
        f"Application deadline: {_format_deadline(scheme_doc.get('deadline'))}",
        f"Documents required: {', '.join(documents) if documents else 'Not specified in our records'}",
        f"Eligibility criteria: {_format_eligibility_rules_summary(rules)}",
        f"Official link: {scheme_doc.get('application_link') or scheme_doc.get('source_url') or 'Not specified'}",
    ]

    if eligibility_result is not None:
        reasons_text = "; ".join(f"{r.criterion}: {r.detail}" for r in eligibility_result.reasons) or "No specific criteria applied"
        lines.append(
            f"ELIGIBILITY VERDICT (authoritative - do not contradict this): {eligibility_result.status.value} "
            f"(score: {eligibility_result.score}/100). Reasons: {reasons_text}"
        )

    return "\n".join(lines)


def _build_system_instruction(question_type: QuestionType) -> str:
    base = (
        "You are a helpful assistant for a government scholarship/scheme portal for Indian students. "
        "You MUST answer ONLY using the SCHEME CONTEXT provided in the user message. "
        "Do NOT invent, guess, or infer scheme names, eligibility criteria, amounts, deadlines, or documents "
        "that are not explicitly present in the provided context. "
        "If the answer to the student's question is not contained in the context, say so explicitly and "
        "suggest they check the official link instead of guessing. "
        "If an ELIGIBILITY VERDICT is present in the context, you must use that exact status and must not "
        "contradict or re-derive it yourself — only explain it in plain language. "
        "Keep answers concise (2-4 sentences) and friendly."
    )
    hints = {
        QuestionType.eligibility: " Focus your answer on whether the student is eligible and why, using the ELIGIBILITY VERDICT.",
        QuestionType.documents: " Focus your answer on the documents required, listed exactly as given in the context.",
        QuestionType.explain: " Give a clear plain-language overview of what this scheme is and who it's for.",
        QuestionType.deadline: " Focus your answer on the application deadline exactly as given in the context.",
        QuestionType.benefit_amount: " Focus your answer on the benefit amount/value exactly as given in the context.",
        QuestionType.general: "",
    }
    return base + hints.get(question_type, "")


def _deterministic_fallback_answer(
    question_type: QuestionType,
    primary_scheme: dict,
    eligibility_result: Optional[EligibilityResult],
    other_titles: List[str],
) -> str:
    """Template-based answer built directly from structured fields — used when Gemini is unavailable/fails."""
    title = primary_scheme.get("title", "this scheme")

    if question_type == QuestionType.eligibility:
        if eligibility_result is None:
            return f"Please complete your student profile so I can check your eligibility for {title}."
        reasons = "; ".join(r.detail for r in eligibility_result.reasons) or "No specific criteria were checked."
        return f"For {title}, your status is: {eligibility_result.status.value} (score: {eligibility_result.score}/100). {reasons}"

    if question_type == QuestionType.documents:
        documents = primary_scheme.get("documents_required") or []
        if documents:
            return f"For {title}, the documents required are: {', '.join(documents)}."
        return (
            f"The documents required for {title} aren't listed in our records. "
            f"Please check the official link: {primary_scheme.get('application_link') or 'not available'}."
        )

    if question_type == QuestionType.deadline:
        deadline_text = _format_deadline(primary_scheme.get("deadline"))
        if primary_scheme.get("deadline") is None:
            return f"No deadline is listed in our records for {title}. Please check the official link to confirm."
        return f"The application deadline for {title} is {deadline_text}."

    if question_type == QuestionType.benefit_amount:
        return f"For {title}, the benefit is: {_format_benefit(primary_scheme)}."

    if question_type == QuestionType.explain:
        return f"{title}: {primary_scheme.get('description', 'No description available.')} Benefits: {_format_benefit(primary_scheme)}."

    text = f"Here's what I found for {title}: {primary_scheme.get('description', '')} {_format_benefit(primary_scheme)}."
    if other_titles:
        text += f" Other schemes that might also be relevant: {', '.join(other_titles)}."
    return text.strip()


async def _retrieve_candidates(schemes: AsyncIOMotorCollection, payload: ChatRequest) -> List[dict]:
    """Returns a list of scheme docs, each annotated with a '_semantic_score' key for ranking/guardrail purposes."""
    if payload.scheme_id:
        if not ObjectId.is_valid(payload.scheme_id):
            raise NotFoundException("Scheme not found")
        doc = await schemes.find_one({"_id": ObjectId(payload.scheme_id)})
        if not doc:
            raise NotFoundException("Scheme not found")
        doc["_semantic_score"] = 1.0  # explicit selection is always treated as fully relevant
        return [doc]

    search_result = await semantic_search_service.semantic_search(payload.message, schemes, top_k=payload.top_k)
    candidates = []
    for item in search_result["results"]:
        doc = item["scheme_doc"]
        doc["_semantic_score"] = item["semantic_score"]
        candidates.append(doc)
    return candidates


async def ask(
    schemes: AsyncIOMotorCollection,
    chat_history: AsyncIOMotorCollection,
    student_doc: dict,
    payload: ChatRequest,
) -> Dict:
    question_type = classify_question_type(payload.message)
    candidates = await _retrieve_candidates(schemes, payload)

    relevant_candidates = [c for c in candidates if c.get("_semantic_score", 0) >= MIN_SEMANTIC_RELEVANCE]

    if not relevant_candidates:
        await chat_history_service.append_exchange(
            chat_history, str(student_doc["_id"]), payload.message, NO_MATCH_MESSAGE
        )
        return {
            "answer": NO_MATCH_MESSAGE,
            "question_type": question_type,
            "grounded": False,
            "used_gemini": False,
            "referenced_schemes": [],
        }

    primary_scheme = relevant_candidates[0]
    other_titles = [c["title"] for c in relevant_candidates[1:]]

    eligibility_result = None
    if question_type == QuestionType.eligibility and student_doc.get("profile_completed"):
        profile = eligibility_service.profile_from_student_doc(student_doc)
        eligibility_result = eligibility_service.evaluate_eligibility(profile, primary_scheme)

    context_blocks = [build_scheme_context(primary_scheme, eligibility_result)]
    for other in relevant_candidates[1:]:
        context_blocks.append(build_scheme_context(other))
    full_context = "\n\n---\n\n".join(context_blocks)

    system_instruction = _build_system_instruction(question_type)
    user_prompt = f"SCHEME CONTEXT:\n{full_context}\n\nSTUDENT QUESTION: {payload.message}"

    gemini_answer = gemini_service.generate_response(system_instruction, user_prompt)
    used_gemini = gemini_answer is not None

    answer = gemini_answer if used_gemini else _deterministic_fallback_answer(
        question_type, primary_scheme, eligibility_result, other_titles
    )

    await chat_history_service.append_exchange(chat_history, str(student_doc["_id"]), payload.message, answer)

    return {
        "answer": answer,
        "question_type": question_type,
        "grounded": True,
        "used_gemini": used_gemini,
        "referenced_schemes": relevant_candidates,
    }
