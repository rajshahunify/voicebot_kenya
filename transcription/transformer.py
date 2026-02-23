# from sentence_transformers import SentenceTransformer,util
# import torch
# import logging
# # Load SentenceTransformer once
# semantic_model = SentenceTransformer("all-MiniLM-L6-v2")

# def encode_text(text):
#     return semantic_model.encode(text, convert_to_tensor=True,show_progress_bar=False)

# def find_best_choice(step_key, user_text, choice_embeddings):
#     """Find best-matching choice using semantic similarity."""
#     if step_key not in choice_embeddings:
#         return None
#     user_embedding = encode_text(user_text)
#     best_match = None
#     best_score = -1
#     for choice, emb in choice_embeddings[step_key].items():
#         score = util.cos_sim(user_embedding, emb).item()
#         if score > best_score:
#             best_score = score
#             best_match = choice
#     logging.info(f"[Match] User said '{user_text}' → Matched '{best_match}' (score={best_score:.3f})")
#     if best_score > 0.5:
#         return best_match
#     return None



# from sentence_transformers import SentenceTransformer,util
from transcription.transformer_manager import get_model,load_all_models
from sentence_transformers import util
import logging


LANGUAGE_SIMILARITY_THRESHOLD = {
    "en": 0.45,   # English
    "sw": 0.50,   # Swahili
    "hi": 0.48,   # Hindi
    "gu": 0.50,   # Gujarati
    "ar": 0.52,   # Arabic
}

load_all_models()
logging.info("all models loaded successfully")
def encode_text(text: str, lang: str ):
    """Encode text using language-specific SentenceTransformer."""
    model = get_model(lang)
    # logging.info(f"[🔤 Encode] Lang={lang} | Text='{text}'")
    return model.encode(text, convert_to_tensor=True, show_progress_bar=False)

def find_best_choice(step_key, user_text, choice_embeddings, lang):
    """Find best-matching choice using semantic similarity."""
    logging.info(f" find best choice language : { lang}")
    if step_key not in choice_embeddings:        
        logging.info(f"[⚠️ find_best_choice] No embeddings found for step '{step_key}'")

        return None

    user_embedding = encode_text(user_text, lang)
    best_match, best_score = None, -1

    for choice, emb in choice_embeddings[step_key].items():
        score = util.cos_sim(user_embedding, emb).item()
        if score > best_score:
            best_score, best_match = score, choice


    threshold = LANGUAGE_SIMILARITY_THRESHOLD.get(lang, 0.5)  # default fallback

    logging.info(f"[Match-{lang}] '{user_text}' → '{best_match}' (score={best_score:.3f} , threshold={threshold}))")

    logging.info(f"[jay ] Lang={lang}, | threshold={threshold}), | Score={best_score}")

    if best_score > threshold:
        return best_match
    return None
