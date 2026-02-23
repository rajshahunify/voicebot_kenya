# from transcription.create_embeddings import build_choice_embeddings

# import json
# def load_language_flow(lang: str) -> tuple[dict, dict]:
#     """
#     Load IVR flow JSON and build embeddings for a given language.
#     Returns (ivr_flow, choice_embeddings).
#     """
#     flow_file = f"json_files/{lang}.json"
#     with open(flow_file, "r", encoding="utf-8") as f:
#         ivr_flow = json.load(f)

#     choice_embeddings = build_choice_embeddings(ivr_flow)
#     return ivr_flow, choice_embeddings


from transcription.create_embeddings import build_choice_embeddings

import json
def load_language_flow(lang: str) -> tuple[dict, dict]:
    """
    Load IVR flow JSON and build embeddings for a given language.
    Returns (ivr_flow, choice_embeddings).
    """
    flow_file = f"json_files/{lang}.json"
    with open(flow_file, "r", encoding="utf-8") as f:
        ivr_flow = json.load(f)

    choice_embeddings = build_choice_embeddings(ivr_flow,lang)
    return ivr_flow, choice_embeddings 