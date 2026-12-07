"""
Unit tests for app/services/data_cleaning_service.py.
Pure-function tests — no DB, no network — covering:
  - date normalization across varied formats
  - income normalization (lakh/crore notation, plain numbers, missing)
  - category/gender/state/education normalization incl. multi-value text
  - age bound parsing (range, below, above, single ambiguous number)
  - dedupe key generation and in-batch deduplication
  - dropping incomplete / expired / broken-link items
"""
from datetime import datetime, timedelta, timezone

from app.scrapers.schema import RawScrapedScheme
from app.services.data_cleaning_service import (
    clean_scraped_items,
    is_expired,
    is_incomplete,
    make_dedupe_key,
    normalize_age_bounds,
    normalize_category_list,
    normalize_deadline,
    normalize_education_levels,
    normalize_gender_list,
    normalize_income,
    normalize_scheme_type,
    normalize_state_list,
)


# ---- Category normalization -----------------------------------------------------

def test_normalize_category_single():
    assert normalize_category_list("SC students only") == ["SC"]


def test_normalize_category_multiple_with_slash():
    assert normalize_category_list("SC/ST/OBC students") == ["OBC", "SC", "ST"]


def test_normalize_category_multiple_with_comma_and_and():
    assert normalize_category_list("General, OBC and EWS candidates") == ["General", "OBC", "EWS"]


def test_normalize_category_open_to_all():
    assert normalize_category_list("Open to all categories") == []


def test_normalize_category_none_input():
    assert normalize_category_list(None) == []


def test_normalize_category_full_phrase():
    assert normalize_category_list("Scheduled Caste and Scheduled Tribe students") == ["SC", "ST"]


# ---- Gender normalization --------------------------------------------------------

def test_normalize_gender_girls_only():
    assert normalize_gender_list("Girls only") == ["female"]


def test_normalize_gender_all_genders():
    assert normalize_gender_list("Open to all genders") == []


def test_normalize_gender_none():
    assert normalize_gender_list(None) == []


def test_normalize_gender_boys_and_girls_mentioned():
    result = normalize_gender_list("Available for both boys and girls")
    # "both genders" phrase isn't present but "boys"/"girls" both mentioned -> both captured
    assert set(result) == {"male", "female"}


def test_normalize_gender_women_does_not_false_match_male_via_men_substring():
    """Regression test: 'men' must not match as a substring inside 'women'."""
    assert normalize_gender_list("Open to women") == ["female"]


def test_normalize_category_st_does_not_false_match_inside_students():
    """Regression test: 'st' must not match as a substring inside 'students'."""
    assert normalize_category_list("SC students only") == ["SC"]


# ---- State normalization ----------------------------------------------------------

def test_normalize_state_single():
    assert normalize_state_list("Gujarat") == ["Gujarat"]


def test_normalize_state_multiple():
    assert normalize_state_list("Gujarat, Maharashtra") == ["Gujarat", "Maharashtra"]


def test_normalize_state_all_india():
    assert normalize_state_list("All India") == []


def test_normalize_state_none():
    assert normalize_state_list(None) == []


def test_normalize_state_unrecognized_text_dropped():
    # Unrecognized tokens are silently dropped rather than guessed
    assert normalize_state_list("Somewhere Unknown") == []


# ---- Education level normalization -------------------------------------------------

def test_normalize_education_levels_third_year():
    assert normalize_education_levels("Applicable for 3rd year students") == ["3rd Year"]


def test_normalize_education_levels_postgraduate_alias():
    assert normalize_education_levels("Open to PG students") == ["Postgraduate"]


def test_normalize_education_levels_none():
    assert normalize_education_levels(None) == []


# ---- Income normalization -----------------------------------------------------------

def test_normalize_income_lakh_notation():
    assert normalize_income("Rs. 2.5 Lakh per annum") == 250000.0


def test_normalize_income_lakh_plain_number():
    assert normalize_income("8 lakh") == 800000.0


def test_normalize_income_crore_notation():
    assert normalize_income("1 crore") == 10000000.0


def test_normalize_income_plain_rupee_with_commas():
    assert normalize_income("Rs. 2,50,000 per annum") == 250000.0


def test_normalize_income_no_limit_text():
    assert normalize_income("No income limit") is None


def test_normalize_income_none_input():
    assert normalize_income(None) is None


def test_normalize_income_unparseable_text():
    assert normalize_income("varies by state") is None


# ---- Age bounds ------------------------------------------------------------------

def test_normalize_age_range():
    assert normalize_age_bounds("18-25 years") == (18, 25)


def test_normalize_age_range_with_to():
    assert normalize_age_bounds("18 to 25 years") == (18, 25)


def test_normalize_age_below():
    assert normalize_age_bounds("Below 30 years") == (None, 30)


def test_normalize_age_above():
    assert normalize_age_bounds("Above 18 years") == (18, None)


def test_normalize_age_minimum_keyword():
    assert normalize_age_bounds("Minimum 21 years") == (21, None)


def test_normalize_age_none_input():
    assert normalize_age_bounds(None) == (None, None)


def test_normalize_age_ambiguous_single_number_treated_as_minimum():
    assert normalize_age_bounds("21 years") == (21, None)


# ---- Deadline normalization -----------------------------------------------------------

def test_normalize_deadline_iso_format():
    result = normalize_deadline("2026-12-31")
    assert result.year == 2026 and result.month == 12 and result.day == 31


def test_normalize_deadline_slash_format_dayfirst():
    result = normalize_deadline("31/12/2026")
    assert result.year == 2026 and result.month == 12 and result.day == 31


def test_normalize_deadline_ordinal_text():
    result = normalize_deadline("31st December 2026")
    assert result.year == 2026 and result.month == 12 and result.day == 31


def test_normalize_deadline_month_name_format():
    result = normalize_deadline("December 31, 2026")
    assert result.year == 2026 and result.month == 12 and result.day == 31


def test_normalize_deadline_none_input():
    assert normalize_deadline(None) is None


def test_normalize_deadline_empty_string():
    assert normalize_deadline("") is None


def test_normalize_deadline_garbage_text_returns_none():
    assert normalize_deadline("apply as soon as possible") is None


# ---- Scheme type normalization ---------------------------------------------------------

def test_normalize_scheme_type_scholarship():
    assert normalize_scheme_type("Merit Scholarship Scheme") == "Scholarship"


def test_normalize_scheme_type_fellowship():
    assert normalize_scheme_type("Research Fellowship") == "Fellowship"


def test_normalize_scheme_type_unknown_defaults_other():
    assert normalize_scheme_type("Something Unusual") == "Other"


def test_normalize_scheme_type_none_defaults_other():
    assert normalize_scheme_type(None) == "Other"


# ---- Dedupe key -------------------------------------------------------------------------

def test_make_dedupe_key_normalizes_whitespace_and_case():
    key1 = make_dedupe_key("NSP", "  Merit   Scholarship  ")
    key2 = make_dedupe_key("nsp", "merit scholarship")
    assert key1 == key2


# ---- is_incomplete / is_expired ------------------------------------------------------------

def test_is_incomplete_missing_name():
    raw = RawScrapedScheme(name="", official_link="https://example.com", source_portal="Test")
    incomplete, reason = is_incomplete(raw)
    assert incomplete is True
    assert "name" in reason.lower()


def test_is_incomplete_missing_link():
    raw = RawScrapedScheme(name="Test Scheme", official_link="", source_portal="Test")
    incomplete, reason = is_incomplete(raw)
    assert incomplete is True
    assert "link" in reason.lower()


def test_is_incomplete_missing_all_text_content():
    raw = RawScrapedScheme(name="Test Scheme", official_link="https://example.com", source_portal="Test")
    incomplete, reason = is_incomplete(raw)
    assert incomplete is True


def test_is_incomplete_false_when_description_present():
    raw = RawScrapedScheme(
        name="Test Scheme", official_link="https://example.com", source_portal="Test",
        description="A valid scheme description.",
    )
    incomplete, reason = is_incomplete(raw)
    assert incomplete is False


def test_is_expired_past_deadline():
    past = datetime.now(timezone.utc) - timedelta(days=1)
    assert is_expired(past) is True


def test_is_expired_future_deadline():
    future = datetime.now(timezone.utc) + timedelta(days=30)
    assert is_expired(future) is False


def test_is_expired_none_deadline_not_treated_as_expired():
    assert is_expired(None) is False


# ---- Full pipeline: clean_scraped_items ------------------------------------------------------

def _valid_raw_item(**overrides) -> RawScrapedScheme:
    defaults = dict(
        name="Merit Scholarship 2026",
        official_link="https://example.gov.in/scheme/1",
        source_portal="Test Portal",
        description="A merit-based scholarship for engineering students.",
        eligibility_text="Open to SC/ST/OBC students, age 18-25 years.",
        benefits_text="Rs. 50,000 per annum",
        income_limit_text="2.5 Lakh",
        category_text="SC/ST/OBC",
        gender_text="All genders",
        education_text="3rd year",
        age_limit_text="18-25 years",
        deadline_text="2026-12-31",
        state_text="Gujarat",
        scraped_from_url="https://example.gov.in/schemes",
    )
    defaults.update(overrides)
    return RawScrapedScheme(**defaults)


def test_clean_pipeline_keeps_valid_item():
    cleaned, stats = clean_scraped_items([_valid_raw_item()])
    assert stats.kept == 1
    assert stats.dropped_incomplete == 0
    assert cleaned[0].title == "Merit Scholarship 2026"
    assert cleaned[0].eligibility_rules["max_income"] == 250000.0
    assert cleaned[0].eligibility_rules["categories"] == ["OBC", "SC", "ST"]


def test_clean_pipeline_drops_incomplete_item():
    incomplete_item = RawScrapedScheme(name="", official_link="", source_portal="Test")
    cleaned, stats = clean_scraped_items([incomplete_item])
    assert stats.kept == 0
    assert stats.dropped_incomplete == 1


def test_clean_pipeline_drops_expired_item():
    expired_item = _valid_raw_item(deadline_text="2020-01-01")
    cleaned, stats = clean_scraped_items([expired_item])
    assert stats.kept == 0
    assert stats.dropped_expired == 1


def test_clean_pipeline_keeps_item_with_no_deadline():
    item = _valid_raw_item(deadline_text=None)
    cleaned, stats = clean_scraped_items([item])
    assert stats.kept == 1
    assert cleaned[0].deadline is None


def test_clean_pipeline_dedupes_within_batch_keeping_longer_description():
    item1 = _valid_raw_item(description="Short desc.")
    item2 = _valid_raw_item(description="A much longer and more detailed description of this scheme.")
    cleaned, stats = clean_scraped_items([item1, item2])
    assert stats.kept == 1
    assert stats.dropped_duplicate == 1
    assert "longer" in cleaned[0].description


def test_clean_pipeline_drops_broken_link_when_check_links_enabled():
    item = _valid_raw_item(official_link="https://dead-link.example.com")

    def fake_link_checker(url: str) -> bool:
        return False  # simulate every link being dead

    cleaned, stats = clean_scraped_items([item], check_links=True, link_checker=fake_link_checker)
    assert stats.kept == 0
    assert stats.dropped_broken_link == 1


def test_clean_pipeline_keeps_item_with_alive_link():
    item = _valid_raw_item()

    def fake_link_checker(url: str) -> bool:
        return True

    cleaned, stats = clean_scraped_items([item], check_links=True, link_checker=fake_link_checker)
    assert stats.kept == 1


def test_clean_pipeline_raises_if_check_links_true_without_checker():
    item = _valid_raw_item()
    try:
        clean_scraped_items([item], check_links=True, link_checker=None)
        assert False, "Expected ValueError"
    except ValueError:
        pass


def test_clean_pipeline_mixed_batch_stats_accurate():
    valid = _valid_raw_item(name="Valid Scheme")
    incomplete = RawScrapedScheme(name="", official_link="", source_portal="Test")
    expired = _valid_raw_item(name="Expired Scheme", deadline_text="2019-01-01")
    duplicate = _valid_raw_item(name="Valid Scheme")  # same dedupe key as `valid`

    cleaned, stats = clean_scraped_items([valid, incomplete, expired, duplicate])
    assert stats.total_input == 4
    assert stats.dropped_incomplete == 1
    assert stats.dropped_expired == 1
    assert stats.dropped_duplicate == 1
    assert stats.kept == 1
