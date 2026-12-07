# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System deps: Playwright (Chromium) needs these even in headless server mode;
# skip the browser install step below if the scraper's JS-rendering path
# isn't needed in a given deployment (static-site scraping still works fine).
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget gnupg ca-certificates fonts-liberation libnss3 libatk-bridge2.0-0 \
    libx11-xcb1 libxcomposite1 libxdamage1 libxrandr2 libgbm1 libasound2 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Only needed if scraping JS-heavy sites; comment out to shrink the image
# if your deployment only scrapes static (BeautifulSoup) sources.
RUN python -m playwright install --with-deps chromium || true

# NLTK data needed by nlp_preprocessing_service.py — baked into the image so
# the container doesn't need outbound internet access at runtime for this.
RUN python -m nltk.downloader punkt punkt_tab wordnet omw-1.4 \
    averaged_perceptron_tagger averaged_perceptron_tagger_eng stopwords

COPY . .

# FAISS index persistence directory (see FAISS_INDEX_DIR in .env) — mount
# this as a volume in production so the index survives redeploys instead of
# rebuilding from scratch on every restart.
RUN mkdir -p /app/faiss_data

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
