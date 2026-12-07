# AI-Based Student Government Scheme Eligibility and Recommendation Portal

A full-stack platform that scrapes government scholarship/scheme data, matches it against
student profiles via a deterministic rule-based eligibility engine, adds NLP semantic search
and a Gemini-powered RAG chatbot for recommendations and Q&A, and includes a complete admin
panel for scheme management, scraped-data review, and analytics.

## Quick start

```bash
# Backend
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python scripts/setup_nlp_data.py     # one-time NLTK data download
cp .env.example .env                  # fill in MongoDB Atlas URI, JWT secrets, etc.
uvicorn app.main:app --reload
pytest -v                              # 299 tests, all passing

# Frontend (separate terminal)
cd frontend
npm install
cp .env.example .env                  # set VITE_API_BASE_URL
npm run dev
```

See `docs/DEPLOYMENT.md` for MongoDB Atlas setup and production deployment (Render + Vercel).

## Documentation

| Doc | Contents |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System diagram, request flows, key design decisions |
| [`docs/API_REFERENCE.md`](docs/API_REFERENCE.md) | Full endpoint reference (extracted from the actual route table) |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | MongoDB Atlas setup, Render/Vercel deploy steps, env var checklist |
| [`docs/TEST_PLAN.md`](docs/TEST_PLAN.md) | Backend pytest coverage (executed) + frontend Playwright specs (written) |
| [`frontend/README.md`](frontend/README.md) | Frontend design system notes, known client-side-only features |

## Tech stack

- **Frontend**: React + Vite, Tailwind CSS (shadcn/ui conventions), React Router, Axios, Chart.js
- **Backend**: FastAPI, Motor (async MongoDB), Pydantic, JWT auth
- **NLP/AI**: spaCy/NLTK preprocessing, Sentence-Transformers embeddings, FAISS vector search,
  Google Gemini for chatbot/summarization
- **Scraping**: BeautifulSoup + Requests (static), Playwright (JS-rendered), APScheduler (weekly)
- **Reports**: Pandas + OpenPyXL (CSV/Excel), fpdf2 (PDF)
- **Database**: MongoDB Atlas

## What's real vs. what's a documented simplification

This project was built and tested end-to-end, including 299 passing backend tests. In the
interest of not overstating what's been verified, here's an honest account of every place a
simplification or untested path exists:

1. **Gemini API and Sentence-Transformers were never called live** during development (the build
   sandbox had no network path to `generativelanguage.googleapis.com` or HuggingFace). Both
   integration points are fully implemented and unit-tested via mocked HTTP — the fallback paths
   (`gemini_service.generate_response` returning `None` -> deterministic chatbot templates;
   `EmbeddingService` -> `DeterministicHashEncoder`) were exercised for real, not mocked away, and
   will work as-is once real credentials/network access are available.
2. **spaCy's English model was never installed** for the same reason — `nlp_preprocessing_service`
   was verified against its NLTK fallback path instead. Run `python -m spacy download
   en_core_web_sm` in an environment with internet access to get full NER.
3. **Playwright E2E specs were written but never executed** — Chromium binary download was
   blocked in the build sandbox. See `docs/TEST_PLAN.md` for how to run them for real.
4. **Saved Schemes has no backend API** — implemented client-side via `localStorage`
   (`frontend/src/hooks/useSavedSchemes.js`). Works per-browser, doesn't sync across devices.
5. **Live government scraper sources were never wired up** — the scraping *framework*
   (`BaseScraper`, retry/backoff, link-liveness checks, the full cleaning/normalization pipeline)
   is real and tested against fake in-memory scrapers, but no concrete scraper for a specific
   real website (e.g. the National Scholarship Portal) was built, since that requires confirming
   real target URLs and their actual HTML structure first — deliberately not fabricated.

## Known limitations

- No OCR for scanned/image-based scholarship notices.
- No voice interface for the chatbot.
- English only — no regional language support yet.
- No native mobile app (the web frontend is responsive but not a packaged app).
- No WhatsApp/SMS alerting channel (email only, via SMTP).
- Saved Schemes is client-side only (see above).
- The eligibility engine's `course` matching is substring-based, not a controlled vocabulary —
  admin-entered course names need to reasonably overlap with student-entered course names.
- Scraper selectors must be written per real target site (see point 5 above) — the framework
  doesn't include ready-made scrapers for any specific government portal.

## Future scope

- **OCR pipeline** for scanned PDF scholarship notices and student-uploaded documents (e.g. via
  Tesseract or a cloud OCR API), feeding extracted text into the existing scraping/cleaning
  pipeline's normalization functions.
- **Voice assistant** layer on top of the existing chatbot RAG pipeline — same retrieval/guardrail
  logic, speech-to-text input and text-to-speech output added at the edges.
- **Regional language support** — translate scheme descriptions and chatbot responses (e.g. via
  Gemini's multilingual capability or a dedicated translation API), and localize the frontend UI
  strings.
- **Mobile app** (React Native or Flutter) reusing the existing REST API — no backend changes
  needed, just a new client.
- **WhatsApp/SMS alerts** as an additional notification channel alongside email, likely via
  Twilio or the WhatsApp Business API, triggered from the same `reminder_service.py` /
  `notification_service.py` logic that already drives email + in-app notifications.
- **Real scraper sources** — wire up `BaseScraper` subclasses for confirmed real government
  scholarship portals once target URLs and their HTML structure are provided (see
  `backend/app/scrapers/registry.py`).
- **A/B-testable ranking weights** for `personalized_rank` (currently fixed defaults with
  per-request overrides) — track which weight configurations lead to more applications submitted.
