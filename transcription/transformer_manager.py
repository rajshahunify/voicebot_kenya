# transcription/transformer_manager.py
from sentence_transformers import SentenceTransformer
import logging


# ✅ Preload models for each language at startup
main_model="all-MiniLM-L6-v2"
# ✅ Preload models for each language at startup
MODEL_MAP = {
    "lang_select":main_model,
    "en": main_model,
    "sw": main_model,
    "hi": "l3cube-pune/hindi-sentence-similarity-sbert",
    "gu": "intfloat/multilingual-e5-large",
    "ar": "paraphrase-multilingual-MiniLM-L12-v2",
}


# ✅ Cache model objects after loading
LANG_MODELS = {}

def load_all_models():
    """Load all language models once at startup."""
    for lang, model_name in MODEL_MAP.items():
        try:
            logging.info(f"🔄 Loading SentenceTransformer for {lang}: {model_name}")
            LANG_MODELS[lang] = SentenceTransformer(model_name)
            logging.info(f"✅ Loaded {lang} model successfully")
        except Exception as e:
            logging.error(f"❌ Failed to load {lang} model ({model_name}): {e}")

def get_model(lang: str):
    """Return loaded model for given language, fallback to English."""
    if lang not in LANG_MODELS:
        logging.info(f"⚠️ No model found for {lang}, falling back to English.")
        lang = "en"
    model_name = MODEL_MAP.get(lang, MODEL_MAP["en"])
    # logging.info(f"model used: {model_name}")

    return LANG_MODELS[lang]
