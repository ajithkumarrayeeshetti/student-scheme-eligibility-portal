"""
Registry of active scraper sources.

INTENTIONALLY EMPTY for now. Each entry should be a concrete BaseScraper
subclass built against a real, confirmed government/scholarship website's
actual HTML structure — never against invented selectors or fabricated
sample markup. Once real target URLs are confirmed, add one module per
source under app/scrapers/ (e.g. nsp_scraper.py, state_portal_scraper.py)
and register the class here.

Example of what an entry will look like once a real source is added:

    from app.scrapers.nsp_scraper import NSPScraper
    ACTIVE_SCRAPERS: List[Type[BaseScraper]] = [NSPScraper]
"""
from typing import List, Type

from app.scrapers.base_scraper import BaseScraper

ACTIVE_SCRAPERS: List[Type[BaseScraper]] = []
