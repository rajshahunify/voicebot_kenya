# from transcription.transformer import encode_text
# def build_choice_embeddings(ivr_flow: dict) -> dict:
#     """
#     Build choice embeddings for all 'choice' steps in the IVR flow.
#     """
#     choice_embeddings = {}
#     for step_key, step_data in ivr_flow["steps"].items():
#         if step_data.get("type") == "choice":
#             choice_embeddings[step_key] = {
#                 choice: encode_text(choice)
#                 for choice in step_data["choices"].keys()
#             }
#     return choice_embeddings


from transcription.transformer import encode_text

def build_choice_embeddings(ivr_flow: dict, lang: str ) -> dict:
    """Build choice embeddings for all 'choice' steps in the IVR flow."""
    choice_embeddings = {}
    for step_key, step_data in ivr_flow["steps"].items():
        if step_data.get("type") == "choice":
            choice_embeddings[step_key] = {
                choice: encode_text(choice, lang)
                for choice in step_data["choices"].keys()
            }
    return choice_embeddings
