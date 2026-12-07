# Architecture

## System Overview

```
+---------------------------+        +----------------------------------------------+
|   React + Vite Frontend    |  HTTPS |            FastAPI Backend (Render)            |
|   (Vercel)                  |<------>|                                                |
|                              |  REST  |  Routers: auth, students, schemes, search,     |
|  - Auth pages                 |  JSON  |  chatbot, notifications, admin_management,     |
|  - Student dashboard            |        |  scraper_admin                                 |
|  - Scheme detail                  |        |                                                |
|  - Admin panel + charts             |        |  Services: eligibility_service,                 |
+---------------------------+        |  semantic_search_service, chatbot_service,      |
                                        |  scraper_service, reminder_service,             |
                                        |  report_service, analytics_service               |
                                        +--------------+---------------+------------------+
                                                        |               |
                       +--------------------------------+               +----------------+
                       v                                                                  v
          +-------------------------+                                        +--------------------+
          |   MongoDB Atlas           |                                        |  External services   |
          |  Students, Admins,          |                                        |  - Gemini API           |
          |  GovernmentSchemes,           |                                        |  - SMTP (email)          |
          |  Notifications, ChatHistory,    |                                       +--------------------+
          |  ScraperLogs                     |
          +-------------------------+
                       ^
                       |
          +-------------------------+          +--------------------------+
          |  APScheduler (in-process)  |          |  FAISS index (local disk)  |
          |  - Weekly scraper job        |--------->|  rebuilt after each scrape   |
          |  - Daily reminder job          |          |  or admin-triggered reindex   |
          +-------------------------+          +--------------------------+
```

## Request flow: a student searching for schemes

1. Student types a natural-language query into the Dashboard search bar (debounced 400ms).
2. Frontend calls `POST /api/search/semantic`.
3. `semantic_search_service` embeds the query (Sentence-Transformers, or the deterministic
   fallback encoder if the real model can't load — see `embedding_service.py`) and queries the
   in-process FAISS index for nearest neighbors.
4. Matching schemes are fetched from MongoDB and returned with similarity scores.
5. For the "Recommended for You" tab, `schemes/eligibility/all` additionally runs every
   active scheme through the deterministic rule-based **Eligibility Engine**
   (`eligibility_service.py`) — semantic relevance and eligibility are two separate signals,
   never conflated. `personalized_rank` (used by `/api/search/personalized`) blends both plus
   deadline urgency, benefit amount, and student preferences into one weighted score.

## Request flow: the RAG chatbot

1. Student asks a question (optionally scoped to one scheme via `scheme_id`).
2. `chatbot_service.classify_question_type` picks one of: eligibility / documents / explain /
   deadline / benefit_amount / general.
3. Retrieval: either the explicit scheme, or top-K via `semantic_search_service`.
4. **Guardrail**: if nothing clears the relevance threshold, the chatbot returns a fixed
   "I couldn't find a matching scheme" message and Gemini is never called — this is the primary
   anti-fabrication control.
5. A structured, factual context block is built strictly from DB fields. For eligibility
   questions, the verdict is computed by the deterministic Eligibility Engine and injected as an
   "authoritative — do not contradict" fact; Gemini only phrases it in natural language.
6. Gemini is called with a strict system instruction; if unavailable/fails, a deterministic
   template response (built from the same structured facts) is used instead — quality degrades,
   safety does not.
7. The exchange is persisted to `ChatHistory`.

## Scraper pipeline

```
BaseScraper.scrape() -> RawScrapedScheme[] -> data_cleaning_service.clean_scraped_items()
   -> dedupe / drop incomplete / drop expired / drop broken links / normalize fields
   -> CleanedScheme[] -> upsert into GovernmentSchemes (verified=False, is_active=False)
   -> admin verification queue -> admin approves -> verified=True, is_active=True
   -> eligible students notified (Notifications + email)
```

New scraped schemes are **never auto-published** — they land in the admin verification queue
first, since auto-extracted eligibility rules can misparse edge cases in source HTML.

## Key design decisions

- **Eligibility is rule-based, not LLM-based.** `eligibility_service.py` is a deterministic
  scoring engine (age/category/income/state/gender/education/course/CGPA/disability/minority),
  independently testable and auditable. Gemini explains eligibility; it never decides it.
- **Every external dependency has a graceful fallback**, exercised in this project's own build
  environment (which lacked network access to HuggingFace, spaCy's model host, and the Gemini
  API — a useful real-world test of the fallback paths):
  - `EmbeddingService` -> `DeterministicHashEncoder` if Sentence-Transformers can't load.
  - `nlp_preprocessing_service` -> NLTK, then a regex tokenizer, if spaCy's model is unavailable.
  - `gemini_service.generate_response` -> `None` on any failure, triggering deterministic
    chatbot templates.
- **FAISS index is a rebuildable cache**, not a source of truth — it's rebuilt from MongoDB after
  every scrape and can be rebuilt on demand (`POST /api/search/reindex`).
