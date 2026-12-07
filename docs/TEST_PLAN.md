# Test Plan

## Summary

| Layer | Tool | Status | Count |
|---|---|---|---|
| Backend unit/integration | pytest + mongomock-motor + httpx | **Executed, all passing** | 299 tests |
| Frontend E2E | Playwright | Written, structurally verified, **not executed in this build environment** (see below) | 26 specs across 3 files |

## Backend testing (pytest) — executed

Located in `backend/tests/`. Uses `mongomock-motor` to fully mock MongoDB (no real database
needed) and `httpx.AsyncClient` against the actual FastAPI app instance — these are true
integration tests through the real routing/dependency-injection/validation layers, not isolated
unit stubs.

Run with:
```bash
cd backend
pip install -r requirements.txt
python scripts/setup_nlp_data.py   # one-time NLTK data download
pytest -v
```

### Coverage by area

| File | What it covers |
|---|---|
| `test_auth.py` | Registration, email verification, login, JWT refresh, password reset, enumeration-prevention |
| `test_students.py` | Profile CRUD, partial updates, role guards |
| `test_eligibility_engine.py` | The rule-based scoring engine: boundary income/age/CGPA values, multi-category matches, missing fields, hard-fail semantics |
| `test_schemes.py` | Scheme CRUD, admin-only write access, all search filter combinations, pagination |
| `test_base_scraper.py` | Retry/backoff, graceful failure (never raises), link liveness checks |
| `test_data_cleaning.py` | Date/income/category/state/gender normalization, dedupe, drop-incomplete/expired/broken-link — including two regression tests for a real word-boundary substring bug caught during development ("st" matching inside "students", "men" matching inside "women") |
| `test_scraper_service.py` | Full scrape-clean-upsert-log orchestration, per-source failure isolation |
| `test_embedding_service.py` | Deterministic fallback encoder behavior, graceful degradation without Sentence-Transformers |
| `test_faiss_index.py` | Build/add/search/save/load round-trips |
| `test_semantic_search_service.py`, `test_semantic_vs_keyword_search.py` | Reindexing, ranking mechanics, and an honest comparison against naive keyword search |
| `test_gemini_service.py` | Mocked success/failure/malformed-response paths; guarantees `generate_response` never raises |
| `test_chatbot_service.py`, `test_chatbot_router.py` | Question classification, context building, the no-match guardrail, eligibility-verdict grounding, Gemini-success vs. fallback paths |
| `test_admin_management.py` | Student list, scraped-data verification queue, publish/reject actions, analytics endpoints |
| `test_reminder_service.py` | 7/3/1-day deadline reminder logic, eligibility gating, dedup-on-rerun, email-failure isolation |
| `test_notifications_router.py` | Notification Center list/count/mark-read/mark-all-read, ownership checks |
| `test_report_service.py`, `test_report_endpoint.py` | CSV/Excel/PDF generation content correctness, format validation, eligibility filtering |

### What these tests deliberately do NOT cover

- Real network calls to Gemini, Sentence-Transformers model downloads, or live scraping of real
  government websites — all mocked or exercised via documented fallback paths (see
  `docs/ARCHITECTURE.md`, "Key design decisions").
- Load/performance testing — out of scope for a project at this scale.

## Frontend E2E testing (Playwright) — written, not executed here

Located in `frontend/e2e/`. **Honesty note**: Chromium browser binaries could not be downloaded
in the sandbox this project was built in (the Playwright CDN download, and even `apt-get
install`'s dependency fetch, are outside the allowed network egress in that specific build
environment) — the same class of restriction that blocked spaCy model downloads and live Gemini
API calls elsewhere in this project. These specs are written against the actual component
selectors used in `frontend/src/` (verified by reading the real component code, not guessed) and
are ready to run in any normal dev machine or CI runner with internet access.

### Running them for real

```bash
cd frontend
npm install
npx playwright install --with-deps chromium
# In one terminal: start the backend against a disposable test Mongo
# In another: seed test data
python backend/scripts/seed_e2e_data.py
# Then:
npm run test:e2e
```

### Spec files

| File | Covers |
|---|---|
| `auth.spec.js` | Registration -> verify-email screen, weak-password validation, invalid login error, forgot-password generic confirmation, unauthenticated redirects for both student and admin routes |
| `student-flow.spec.js` | Login, dashboard load, semantic search, scheme detail (eligibility breakdown, documents), AI summary generation, bookmarking, chatbot widget, profile update, report download (CSV), notification center, logout |
| `admin-flow.spec.js` | Admin login, dashboard stats, scheme create/edit, verification queue, student table + search, analytics charts, role-boundary check (student can't reach `/admin`) |

### CI recommendation

```yaml
# .github/workflows/e2e.yml (illustrative)
- run: docker compose up -d mongo
- run: cd backend && pip install -r requirements.txt && python scripts/seed_e2e_data.py && uvicorn app.main:app &
- run: cd frontend && npm ci && npx playwright install --with-deps chromium
- run: cd frontend && npm run test:e2e
```

## Manual/exploratory test checklist (pre-release)

- [ ] Full student journey: register -> verify -> complete profile -> see recommendations ->
      search -> view scheme detail -> chat with the bot -> download a report -> get a deadline
      email (or see it logged if SMTP is unset).
- [ ] Full admin journey: log in -> create a scheme -> trigger the scraper manually -> review the
      verification queue -> approve a scheme -> confirm it appears for eligible students -> check
      analytics update.
- [ ] Confirm the eligibility engine's hard-fail semantics match expectations for at least one
      real scraped scheme (category/state/gender mismatches should always show "Not Eligible").
- [ ] Confirm the chatbot's no-match guardrail fires for an obviously unrelated question.
