"""
One-time setup script: downloads NLTK corpora required by
app/services/nlp_preprocessing_service.py, and attempts to install the
spaCy English model. Run this once after `pip install -r requirements.txt`,
before starting the API or running tests that exercise NLP preprocessing.

Usage:
    python scripts/setup_nlp_data.py

Note: on some NLTK versions/mirrors, `nltk.download()` leaves a package as
a downloaded .zip without auto-extracting it (observed with 'wordnet' and
'omw-1.4' in some environments). This script explicitly unzips the corpora
directory afterward as a safety net, since nlp_preprocessing_service checks
for the extracted directory, not the zip.
"""
import zipfile
from pathlib import Path

import nltk


NLTK_PACKAGES = [
    ("tokenizers/punkt", "punkt"),
    ("tokenizers/punkt_tab", "punkt_tab"),
    ("corpora/wordnet", "wordnet"),
    ("corpora/omw-1.4", "omw-1.4"),
    ("taggers/averaged_perceptron_tagger", "averaged_perceptron_tagger"),
    ("taggers/averaged_perceptron_tagger_eng", "averaged_perceptron_tagger_eng"),
    ("corpora/stopwords", "stopwords"),
]


def download_nltk_data():
    for _, package_id in NLTK_PACKAGES:
        print(f"Downloading NLTK package: {package_id}")
        nltk.download(package_id, quiet=False)

    # Safety net: extract any zips that weren't auto-unzipped.
    nltk_data_dir = Path(nltk.data.path[0]) if nltk.data.path else Path.home() / "nltk_data"
    for subdir in ("corpora", "tokenizers", "taggers"):
        target_dir = nltk_data_dir / subdir
        if not target_dir.exists():
            continue
        for zip_path in target_dir.glob("*.zip"):
            extracted_marker = target_dir / zip_path.stem
            if extracted_marker.exists():
                continue
            print(f"Extracting {zip_path} ...")
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(target_dir)


def try_install_spacy_model():
    try:
        import spacy
        spacy.load("en_core_web_sm")
        print("spaCy model 'en_core_web_sm' already installed.")
        return
    except Exception:
        pass

    print(
        "spaCy model 'en_core_web_sm' not found. Install it with:\n"
        "    python -m spacy download en_core_web_sm\n"
        "(Requires network access to GitHub release assets / spaCy's model host. "
        "If unavailable, the app will automatically fall back to NLTK-based "
        "tokenization/lemmatization with NER disabled — see nlp_preprocessing_service.py.)"
    )


if __name__ == "__main__":
    download_nltk_data()
    try_install_spacy_model()
    print("NLP data setup complete.")
