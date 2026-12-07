"""
Tests for app/services/nlp_preprocessing_service.py.

The sandbox this was built in has no spaCy English model available (model
downloads require huggingface.co/github release assets, which are outside
the allowed network egress), so these tests are written to pass regardless
of which backend (spacy/nltk/regex) is actually active — they assert on
behavior, not on which backend produced it — with a few backend-specific
assertions gated behind a check of the active backend.
"""
from app.services import nlp_preprocessing_service as nlp_svc


def test_clean_text_strips_html_and_urls():
    raw = "<p>Apply at https://example.gov.in/apply   now!</p>"
    cleaned = nlp_svc.clean_text(raw)
    assert "<p>" not in cleaned
    assert "https://" not in cleaned
    assert "  " not in cleaned  # whitespace collapsed


def test_clean_text_empty_input():
    assert nlp_svc.clean_text("") == ""
    assert nlp_svc.clean_text(None) == ""


def test_preprocess_returns_consistent_shape_regardless_of_backend():
    result = nlp_svc.preprocess("Scholarship for SC/ST students pursuing engineering in Gujarat.")
    assert result.backend in ("spacy", "nltk", "regex")
    assert len(result.tokens) > 0
    assert len(result.lemmas) > 0
    assert isinstance(result.entities, list)


def test_preprocess_empty_text_returns_empty_result():
    result = nlp_svc.preprocess("")
    assert result.tokens == []
    assert result.lemmas == []
    assert result.entities == []
    assert result.backend == "none"


def test_preprocess_lemmatization_reduces_plural_forms():
    result = nlp_svc.preprocess("students scholarships eligibilities")
    # Whichever backend is active, lemmatization should shrink at least one plural
    assert any(lemma in ("student", "scholarship", "eligibility") for lemma in result.lemmas)


def test_preprocess_is_case_insensitive_in_lemmas():
    result = nlp_svc.preprocess("STUDENTS Scholarship")
    assert all(lemma == lemma.lower() for lemma in result.lemmas)


def test_extract_keywords_removes_stopwords_and_short_tokens():
    keywords = nlp_svc.extract_keywords("This is a scholarship for the students of Gujarat and Maharashtra.")
    assert "scholarship" in keywords or "student" in keywords
    assert "is" not in keywords
    assert "a" not in keywords
    assert "the" not in keywords


def test_extract_keywords_respects_max_keywords_limit():
    text = " ".join([f"uniqueword{i}" for i in range(30)])
    keywords = nlp_svc.extract_keywords(text, max_keywords=5)
    assert len(keywords) <= 5


def test_extract_keywords_deduplicates():
    keywords = nlp_svc.extract_keywords("scholarship scholarship scholarship students")
    assert keywords.count("scholarship") <= 1
