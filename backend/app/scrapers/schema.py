"""
The extraction schema every scraper (BeautifulSoup or Playwright based) must
populate. This is intentionally looser/more permissive than the final
GovernmentSchemes DB schema — scraped HTML is messy, so fields here are
mostly raw strings that get parsed/normalized by the cleaning pipeline
(app/services/data_cleaning_service.py) before being written to Mongo.

Field mapping to GovernmentSchemes (see app/models/scheme.py):
    name              -> title
    description       -> description
    eligibility_text  -> parsed into eligibility_rules (best-effort; a human
                         admin should review auto-extracted rules before
                         trusting them for hard eligibility gating)
    benefits_text     -> benefits
    income_limit_text -> eligibility_rules.max_income (normalized)
    category_text     -> eligibility_rules.categories (normalized)
    gender_text       -> eligibility_rules.genders (normalized)
    education_text    -> eligibility_rules.education_levels (normalized)
    age_limit_text    -> eligibility_rules.min_age / max_age (normalized)
    documents_required-> stored as-is, surfaced to students in the UI
    deadline_text     -> deadline (normalized to datetime)
    official_link     -> application_link / source_url
"""
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class RawScrapedScheme:
    # Required — a scraper that can't populate these should skip the item
    name: str
    official_link: str
    source_portal: str

    # Everything else is optional raw text; the cleaning pipeline decides
    # whether an item has "enough" to be usable (see is_incomplete()).
    description: Optional[str] = None
    eligibility_text: Optional[str] = None
    benefits_text: Optional[str] = None
    income_limit_text: Optional[str] = None
    category_text: Optional[str] = None
    gender_text: Optional[str] = None
    education_text: Optional[str] = None
    age_limit_text: Optional[str] = None
    documents_required: List[str] = field(default_factory=list)
    deadline_text: Optional[str] = None
    state_text: Optional[str] = None
    course_text: Optional[str] = None
    scheme_type_text: Optional[str] = None
    benefit_amount_text: Optional[str] = None

    # Provenance / debugging
    scraped_from_url: Optional[str] = None
    raw_html_snippet: Optional[str] = None  # small excerpt kept for debugging parse failures, not the whole page
