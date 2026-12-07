"""
Data cleaning pipeline for raw scraped scheme data.

Responsibilities:
  1. Normalize free-text fields into the structured types GovernmentSchemes
     expects (dates, income ceilings, category lists, gender lists, state
     names, age bounds).
  2. Drop items that are incomplete (missing required fields after
     normalization), expired (deadline already passed), or have a broken
     official/application link.
  3. Deduplicate items — both within a single scrape run and against what's
     already in the DB — using a normalized (source_portal, title) key, so
     re-running the scraper weekly updates existing schemes instead of
     creating duplicates.

This module is pure/testable: normalization functions take strings and
return structured values with no I/O. Only `drop_dead_links` does network
I/O (via the scraper's `is_link_alive`), and it's isolated so unit tests can
skip it or mock it.
"""
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from dateutil import parser as date_parser

from app.scrapers.schema import RawScrapedScheme

logger = logging.getLogger(__name__)

# Canonical category vocabulary (must match CategoryEnum in app/models/student.py)
CANONICAL_CATEGORIES = ["General", "OBC", "SC", "ST", "EWS"]

CATEGORY_ALIASES = {
    "general": "General",
    "gen": "General",
    "unreserved": "General",
    "obc": "OBC",
    "other backward class": "OBC",
    "other backward classes": "OBC",
    "sc": "SC",
    "scheduled caste": "SC",
    "scheduled castes": "SC",
    "st": "ST",
    "scheduled tribe": "ST",
    "scheduled tribes": "ST",
    "ews": "EWS",
    "economically weaker section": "EWS",
    "economically weaker sections": "EWS",
}

GENDER_ALIASES = {
    "male": "male",
    "boy": "male",
    "boys": "male",
    "men": "male",
    "female": "female",
    "girl": "female",
    "girls": "female",
    "women": "female",
    "woman": "female",
    "other": "other",
    "transgender": "other",
    "third gender": "other",
}

# Canonical Indian states/UTs for normalization (title-case source of truth)
CANONICAL_STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa",
    "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala",
    "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
    "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
    "Uttar Pradesh", "Uttarakhand", "West Bengal", "Delhi", "Jammu and Kashmir",
    "Ladakh", "Puducherry", "Chandigarh", "Andaman and Nicobar Islands",
    "Dadra and Nagar Haveli and Daman and Diu", "Lakshadweep",
]
_STATE_LOOKUP = {s.lower(): s for s in CANONICAL_STATES}

EDUCATION_LEVEL_ALIASES = {
    "1st year": "1st Year", "first year": "1st Year", "year 1": "1st Year",
    "2nd year": "2nd Year", "second year": "2nd Year", "year 2": "2nd Year",
    "3rd year": "3rd Year", "third year": "3rd Year", "year 3": "3rd Year",
    "4th year": "4th Year", "fourth year": "4th Year", "year 4": "4th Year",
    "postgraduate": "Postgraduate", "pg": "Postgraduate", "masters": "Postgraduate",
    "post-graduate": "Postgraduate",
}


@dataclass
class CleanedScheme:
    """Structured, normalized scheme data — ready to map onto SchemeCreateRequest."""
    title: str
    description: str
    scheme_type: str
    source_portal: str
    source_url: Optional[str]
    application_link: Optional[str]
    benefits: str
    benefit_amount: Optional[float]
    deadline: Optional[datetime]
    documents_required: List[str] = field(default_factory=list)
    eligibility_rules: Dict = field(default_factory=dict)
    dedupe_key: str = ""


@dataclass
class CleaningStats:
    total_input: int = 0
    dropped_incomplete: int = 0
    dropped_expired: int = 0
    dropped_broken_link: int = 0
    dropped_duplicate: int = 0
    kept: int = 0


# ---- Individual field normalizers ----------------------------------------------------

def normalize_category_list(raw_text: Optional[str]) -> List[str]:
    """
    'SC/ST/OBC students only' -> ['SC', 'ST', 'OBC']
    'Open to all categories'  -> []   (empty = unrestricted)
    None                      -> []
    """
    if not raw_text:
        return []
    text_lower = raw_text.lower()
    if "all categor" in text_lower or "open to all" in text_lower:
        return []

    found = set()
    # Split on common separators so multi-category text parses cleanly
    tokens = re.split(r"[,/&]|and|\bor\b", text_lower)
    for token in tokens:
        token = token.strip()
        if token in CATEGORY_ALIASES:
            found.add(CATEGORY_ALIASES[token])
        else:
            # Word-boundary match only — short aliases like "sc"/"st"/"obc"
            # must not match as raw substrings (e.g. "st" inside "students").
            for alias, canonical in CATEGORY_ALIASES.items():
                if re.search(r"\b" + re.escape(alias) + r"\b", token):
                    found.add(canonical)

    # Preserve canonical ordering for stable output/testing
    return [c for c in CANONICAL_CATEGORIES if c in found]


def normalize_gender_list(raw_text: Optional[str]) -> List[str]:
    """'Girls only' -> ['female']; 'All genders' / None -> []"""
    if not raw_text:
        return []
    text_lower = raw_text.lower()
    if "all gender" in text_lower or "both gender" in text_lower or "any gender" in text_lower:
        return []

    found = set()
    for alias, canonical in GENDER_ALIASES.items():
        if re.search(r"\b" + re.escape(alias) + r"\b", text_lower):
            found.add(canonical)
    return sorted(found)


def normalize_state_list(raw_text: Optional[str]) -> List[str]:
    """
    'Gujarat, Maharashtra' -> ['Gujarat', 'Maharashtra']
    'All India' / 'All states' / None -> []  (empty = unrestricted)
    """
    if not raw_text:
        return []
    text_lower = raw_text.lower()
    if "all india" in text_lower or "all state" in text_lower or text_lower.strip() == "all":
        return []

    found = []
    for part in re.split(r"[,/]|\band\b", raw_text):
        part_clean = part.strip().lower()
        if part_clean in _STATE_LOOKUP:
            canonical = _STATE_LOOKUP[part_clean]
            if canonical not in found:
                found.append(canonical)
    return found


def normalize_education_levels(raw_text: Optional[str]) -> List[str]:
    if not raw_text:
        return []
    text_lower = raw_text.lower()
    found = set()
    for alias, canonical in EDUCATION_LEVEL_ALIASES.items():
        if alias in text_lower:
            found.add(canonical)
    return sorted(found)


def normalize_income(raw_text: Optional[str]) -> Optional[float]:
    """
    'Rs. 2,50,000 per annum' -> 250000.0
    '₹2.5 Lakh'               -> 250000.0
    '8 lakh'                  -> 800000.0
    'No income limit' / None  -> None
    """
    if not raw_text:
        return None
    text_lower = raw_text.lower()
    if "no income" in text_lower or "not applicable" in text_lower or "n/a" in text_lower:
        return None

    # Handle "X lakh" / "X lakhs" notation (common on Indian gov sites)
    lakh_match = re.search(r"([\d,]+(?:\.\d+)?)\s*lakh", text_lower)
    if lakh_match:
        try:
            value = float(lakh_match.group(1).replace(",", ""))
            return value * 100000
        except ValueError:
            return None

    # Handle "X crore" notation
    crore_match = re.search(r"([\d,]+(?:\.\d+)?)\s*crore", text_lower)
    if crore_match:
        try:
            value = float(crore_match.group(1).replace(",", ""))
            return value * 10000000
        except ValueError:
            return None

    # Plain numeric with optional currency symbols/commas
    numeric_match = re.search(r"[\d,]+(?:\.\d+)?", raw_text)
    if numeric_match:
        try:
            return float(numeric_match.group(0).replace(",", ""))
        except ValueError:
            return None

    return None


def normalize_age_bounds(raw_text: Optional[str]) -> Tuple[Optional[int], Optional[int]]:
    """
    '18-25 years'        -> (18, 25)
    'Below 30 years'     -> (None, 30)
    'Minimum 21 years'   -> (21, None)
    'Above 18'           -> (18, None)
    None                 -> (None, None)
    """
    if not raw_text:
        return None, None
    text_lower = raw_text.lower()

    range_match = re.search(r"(\d{1,3})\s*(?:-|to)\s*(\d{1,3})", text_lower)
    if range_match:
        return int(range_match.group(1)), int(range_match.group(2))

    below_match = re.search(r"(?:below|under|max(?:imum)?)\s*(\d{1,3})", text_lower)
    if below_match:
        return None, int(below_match.group(1))

    above_match = re.search(r"(?:above|over|min(?:imum)?)\s*(\d{1,3})", text_lower)
    if above_match:
        return int(above_match.group(1)), None

    single_match = re.search(r"\d{1,3}", text_lower)
    if single_match:
        # Ambiguous single number with no qualifier — treat conservatively as
        # a minimum age rather than guessing a range.
        return int(single_match.group(0)), None

    return None, None


def normalize_deadline(raw_text: Optional[str]) -> Optional[datetime]:
    """
    Parses varied date formats government sites use ('31/12/2026',
    '31st December 2026', '2026-12-31', 'December 31, 2026') into a
    timezone-aware UTC datetime. Returns None if unparseable — callers
    should treat that as "no known deadline" rather than expired.
    """
    if not raw_text or not raw_text.strip():
        return None
    cleaned = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", raw_text.strip(), flags=re.IGNORECASE)
    try:
        parsed = date_parser.parse(cleaned, dayfirst=True, fuzzy=True)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (ValueError, OverflowError):
        logger.warning("Could not parse deadline text: %r", raw_text)
        return None


def normalize_scheme_type(raw_text: Optional[str]) -> str:
    if not raw_text:
        return "Other"
    text_lower = raw_text.lower()
    mapping = {
        "scholarship": "Scholarship",
        "fellowship": "Fellowship",
        "grant": "Grant",
        "loan": "Loan Subsidy",
        "stipend": "Stipend",
    }
    for keyword, canonical in mapping.items():
        if keyword in text_lower:
            return canonical
    return "Other"


def make_dedupe_key(source_portal: str, title: str) -> str:
    """Normalize whitespace/case so trivial formatting differences don't create duplicates."""
    normalized_title = re.sub(r"\s+", " ", title.strip().lower())
    return f"{source_portal.strip().lower()}::{normalized_title}"


# ---- Item-level validation ------------------------------------------------------------

def is_incomplete(raw: RawScrapedScheme) -> Tuple[bool, str]:
    """A scheme is unusable without at minimum a real name, link, and some description/benefits text."""
    if not raw.name or not raw.name.strip():
        return True, "Missing scheme name"
    if not raw.official_link or not raw.official_link.strip():
        return True, "Missing official link"
    if not (raw.description or raw.benefits_text or raw.eligibility_text):
        return True, "Missing all of description/benefits/eligibility text"
    return False, ""


def is_expired(deadline: Optional[datetime]) -> bool:
    if deadline is None:
        return False  # unknown deadline is not treated as expired
    now = datetime.now(timezone.utc)
    return deadline < now


# ---- Main pipeline entrypoint ----------------------------------------------------------

def clean_scraped_items(
    raw_items: List[RawScrapedScheme],
    existing_dedupe_keys: Optional[Dict[str, str]] = None,
    check_links: bool = False,
    link_checker=None,
) -> Tuple[List[CleanedScheme], CleaningStats]:
    """
    Runs the full cleaning pipeline over a batch of raw scraped items.

    existing_dedupe_keys: optional map of {dedupe_key: existing_scheme_id}
        from the DB, used only for logging/stat purposes here — the actual
        upsert decision (insert vs update) happens in the scraper service
        that calls this pipeline.
    check_links: if True, calls link_checker(url) -> bool for each item and
        drops items with a dead official_link. Off by default so unit tests
        (and CI) don't require real network access; the weekly scheduled job
        turns this on.
    link_checker: callable(url) -> bool. Required if check_links=True.
    """
    stats = CleaningStats(total_input=len(raw_items))
    existing_dedupe_keys = existing_dedupe_keys or {}
    seen_in_batch: Dict[str, CleanedScheme] = {}
    cleaned: List[CleanedScheme] = []

    for raw in raw_items:
        incomplete, reason = is_incomplete(raw)
        if incomplete:
            logger.info("Dropping incomplete item %r: %s", raw.name, reason)
            stats.dropped_incomplete += 1
            continue

        deadline = normalize_deadline(raw.deadline_text)
        if is_expired(deadline):
            logger.info("Dropping expired item %r (deadline %s)", raw.name, deadline)
            stats.dropped_expired += 1
            continue

        if check_links:
            if link_checker is None:
                raise ValueError("link_checker must be provided when check_links=True")
            if not link_checker(raw.official_link):
                logger.info("Dropping item %r due to broken link: %s", raw.name, raw.official_link)
                stats.dropped_broken_link += 1
                continue

        min_age, max_age = normalize_age_bounds(raw.age_limit_text)

        item = CleanedScheme(
            title=raw.name.strip(),
            description=(raw.description or raw.eligibility_text or raw.benefits_text or "").strip(),
            scheme_type=normalize_scheme_type(raw.scheme_type_text),
            source_portal=raw.source_portal.strip(),
            source_url=raw.scraped_from_url,
            application_link=raw.official_link.strip(),
            benefits=(raw.benefits_text or "Refer to official notification for benefit details.").strip(),
            benefit_amount=normalize_income(raw.benefit_amount_text) if raw.benefit_amount_text else None,
            documents_required=list(raw.documents_required or []),
            deadline=deadline,
            eligibility_rules={
                "min_age": min_age,
                "max_age": max_age,
                "categories": normalize_category_list(raw.category_text),
                "max_income": normalize_income(raw.income_limit_text),
                "states": normalize_state_list(raw.state_text),
                "genders": normalize_gender_list(raw.gender_text),
                "education_levels": normalize_education_levels(raw.education_text),
                "courses": [raw.course_text.strip()] if raw.course_text else [],
                "min_cgpa": None,  # rarely published in scrapeable form; left for admin review
                "disability_required": bool(
                    raw.eligibility_text and "disab" in raw.eligibility_text.lower()
                ),
                "minority_required": bool(
                    raw.eligibility_text and "minority" in raw.eligibility_text.lower()
                ),
            },
        )
        item.dedupe_key = make_dedupe_key(item.source_portal, item.title)

        # In-batch dedupe: keep the most complete-looking record if the same
        # scheme appears twice in one run (e.g. listed on both a homepage and
        # a category page).
        if item.dedupe_key in seen_in_batch:
            existing = seen_in_batch[item.dedupe_key]
            if len(item.description) > len(existing.description):
                seen_in_batch[item.dedupe_key] = item
            stats.dropped_duplicate += 1
            continue

        seen_in_batch[item.dedupe_key] = item

    cleaned = list(seen_in_batch.values())
    stats.kept = len(cleaned)
    return cleaned, stats
