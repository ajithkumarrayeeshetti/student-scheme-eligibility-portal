"""
Text preprocessing pipeline for scheme descriptions: tokenization,
lemmatization, and named-entity recognition (NER).

Design note — graceful degradation:
spaCy's English pipeline (`en_core_web_sm`) requires a ~40MB model download
that isn't always available (offline environments, restricted egress,
air-gapped deployment). This module tries spaCy first for full
tokenization+lemmatization+NER, and if the model can't be loaded, falls back
to NLTK for tokenization+lemmatization (POS-tag-aware, via WordNet) with NER
simply returning an empty list rather than crashing the app. Every caller
gets a consistent return shape regardless of which backend is active — only
NER quality/availability differs.

This is not a workaround — it's the same posture the eligibility/embedding
services take: never let an optional enrichment step take down a request
whose core job (serving scheme data, running eligibility, doing keyword
search) doesn't actually require it.
"""
import logging
import re
from dataclasses import dataclass, field
from typing import List, Tuple

logger = logging.getLogger(__name__)

_spacy_nlp = None
_spacy_load_attempted = False

_nltk_ready = False
_nltk_load_attempted = False
_lemmatizer = None


@dataclass
class PreprocessResult:
    cleaned_text: str
    tokens: List[str]
    lemmas: List[str]
    entities: List[Tuple[str, str]] = field(default_factory=list)  # (text, label)
    backend: str = "none"  # "spacy" or "nltk"


def _try_load_spacy():
    global _spacy_nlp, _spacy_load_attempted
    if _spacy_load_attempted:
        return _spacy_nlp
    _spacy_load_attempted = True
    try:
        import spacy
        _spacy_nlp = spacy.load("en_core_web_sm")
        logger.info("spaCy model 'en_core_web_sm' loaded — full NLP pipeline (tokenize+lemmatize+NER) active.")
    except Exception as exc:  # noqa: BLE001 — OSError if model missing, ImportError if spacy absent, etc.
        logger.warning(
            "spaCy model unavailable (%s). Falling back to NLTK for tokenization/lemmatization; "
            "NER will be skipped for this session.", exc,
        )
        _spacy_nlp = None
    return _spacy_nlp


def _try_load_nltk():
    global _nltk_ready, _nltk_load_attempted, _lemmatizer
    if _nltk_load_attempted:
        return _nltk_ready
    _nltk_load_attempted = True
    try:
        import nltk
        from nltk.stem import WordNetLemmatizer

        # Verify required corpora are present; don't attempt a network
        # download here (that belongs in a setup/build step, not request path).
        nltk.data.find("tokenizers/punkt")
        nltk.data.find("corpora/wordnet")
        nltk.data.find("taggers/averaged_perceptron_tagger")

        _lemmatizer = WordNetLemmatizer()
        _nltk_ready = True
        logger.info("NLTK tokenizer/lemmatizer ready.")
    except Exception as exc:  # noqa: BLE001
        logger.warning("NLTK data unavailable (%s). Falling back to a basic regex tokenizer with no lemmatization.", exc)
        _nltk_ready = False
    return _nltk_ready


def _basic_regex_tokenize(text: str) -> List[str]:
    """Last-resort tokenizer used only if neither spaCy nor NLTK is usable."""
    return re.findall(r"[A-Za-z0-9']+", text.lower())


def _wordnet_pos(nltk_tag: str) -> str:
    from nltk.corpus import wordnet
    if nltk_tag.startswith("J"):
        return wordnet.ADJ
    if nltk_tag.startswith("V"):
        return wordnet.VERB
    if nltk_tag.startswith("N"):
        return wordnet.NOUN
    if nltk_tag.startswith("R"):
        return wordnet.ADV
    return wordnet.NOUN


def clean_text(raw_text: str) -> str:
    """Strip HTML-ish artifacts, collapse whitespace — applied before tokenization."""
    if not raw_text:
        return ""
    no_html = re.sub(r"<[^>]+>", " ", raw_text)
    no_urls = re.sub(r"https?://\S+", " ", no_html)
    collapsed = re.sub(r"\s+", " ", no_urls).strip()
    return collapsed


def preprocess(raw_text: str) -> PreprocessResult:
    """
    Runs the full pipeline (tokenize, lemmatize, NER) over a piece of text —
    typically a scheme's description/eligibility text before embedding, or
    an incoming semantic search query.
    """
    cleaned = clean_text(raw_text)
    if not cleaned:
        return PreprocessResult(cleaned_text="", tokens=[], lemmas=[], entities=[], backend="none")

    nlp = _try_load_spacy()
    if nlp is not None:
        doc = nlp(cleaned)
        tokens = [t.text for t in doc if not t.is_space]
        lemmas = [t.lemma_.lower() for t in doc if not t.is_space and not t.is_punct]
        entities = [(ent.text, ent.label_) for ent in doc.ents]
        return PreprocessResult(cleaned_text=cleaned, tokens=tokens, lemmas=lemmas, entities=entities, backend="spacy")

    if _try_load_nltk():
        import nltk
        tokens = nltk.word_tokenize(cleaned)
        tagged = nltk.pos_tag(tokens)
        lemmas = [_lemmatizer.lemmatize(tok.lower(), _wordnet_pos(tag)) for tok, tag in tagged if tok.isalnum()]
        return PreprocessResult(cleaned_text=cleaned, tokens=tokens, lemmas=lemmas, entities=[], backend="nltk")

    tokens = _basic_regex_tokenize(cleaned)
    return PreprocessResult(cleaned_text=cleaned, tokens=tokens, lemmas=tokens, entities=[], backend="regex")


def extract_keywords(raw_text: str, max_keywords: int = 15) -> List[str]:
    """
    Lightweight keyword extraction for keyword-search comparison purposes:
    lemmatized, de-duplicated, stopword-free content tokens. Used by
    tests/test_semantic_vs_keyword_search.py to build a naive keyword-overlap
    baseline to compare semantic search against.
    """
    result = preprocess(raw_text)
    stopwords = _get_stopwords()
    seen = []
    for lemma in result.lemmas:
        if lemma in stopwords or len(lemma) < 3:
            continue
        if lemma not in seen:
            seen.append(lemma)
        if len(seen) >= max_keywords:
            break
    return seen


_STOPWORDS_CACHE = None


def _get_stopwords() -> set:
    global _STOPWORDS_CACHE
    if _STOPWORDS_CACHE is not None:
        return _STOPWORDS_CACHE
    try:
        from nltk.corpus import stopwords
        _STOPWORDS_CACHE = set(stopwords.words("english"))
    except Exception:  # noqa: BLE001
        # Small hardcoded fallback list if the NLTK stopwords corpus isn't available
        _STOPWORDS_CACHE = {
            "the", "a", "an", "and", "or", "of", "to", "for", "in", "on", "is",
            "are", "this", "that", "with", "as", "by", "at", "be", "it", "from",
        }
    return _STOPWORDS_CACHE
