import logging
from transcription.load_json import load_language_flow  # adjust import

logger = logging.getLogger(__name__)

LANG_FLOW_STARTS = {
    "hi_flow_start": "hi",
    "sw_flow_start": "sw",
    "en_flow_start": "en",
    "ar_flow_start": "ar",
    "gu_flow_start": "gu",

    "language_select":"lang_select"
}




def initialize_language_flow(obj, sid, current_step):
    """
    Initialize and switch IVR session flow to the language start step.

    Args:
        obj: The class instance holding session state (instead of self)
        sid: Session ID
        current_step: Which step triggered the language change
        r: Redis client

    Returns:
        tuple[str, str]: The start prompt text and selected language
    """
    lang = LANG_FLOW_STARTS[current_step]

    ivr_flow, embeddings = load_language_flow(lang)
    logger.info(f"Switched to {lang.upper()} flow for {sid}")

    # Reset session to language start
    # new_step = ivr_flow["start"]
    # obj.session_states[sid] = new_step
    # Reset session to language start
    obj.session_states[sid] = {"step" : ivr_flow["start"],"previous_step":ivr_flow["steps"][ivr_flow["start"]]["name"]}

          

    # Store embeddings per session
    if not hasattr(obj, "choice_embeddings"):
        obj.choice_embeddings = {}
    obj.choice_embeddings[sid] = embeddings

    # Speak the new start prompt right away
    # answer_text = ivr_flow["steps"][new_step]["prompt"]
    # obj.last_prompts[sid] = answer_text
      # Speak the new start prompt right away
    answer_text = ivr_flow["steps"][ivr_flow["start"]]["prompt"]
    obj.last_prompts[sid] = answer_text
    audio_path = ivr_flow["steps"][ivr_flow["start"]].get("audio",None)

    # Track initialization flags per session + step
    if not hasattr(obj, "initialized_flags"):
        obj.initialized_flags = {}
    if sid not in obj.initialized_flags:
        obj.initialized_flags[sid] = {}
    obj.initialized_flags[sid][current_step] = True

    return answer_text, lang,audio_path