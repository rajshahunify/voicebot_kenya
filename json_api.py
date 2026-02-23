from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional
import logging
import random
import traceback
from transcription.transformer import encode_text, find_best_choice
from transcription.create_embeddings import build_choice_embeddings
# from timelines import start_timeline
from api_calls.handler import ActionHandler
from transcription.load_json import load_language_flow 
from flow_change.switch_language import initialize_language_flow
import os
from dotenv import load_dotenv
from datetime import datetime
from difflib import get_close_matches

load_dotenv()

logging.basicConfig(
    level=logging.INFO,  # or DEBUG for more detail
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    force=True 
)
logger = logging.getLogger("ivr_api")
TRY_COUNT= os.getenv("TRY_COUNT")


# logging = logging.getLogger("ivr_api")
# logging.setLevel(logger.info)

app = FastAPI()

# Session-level global caches (stored in-memory)
SESSIONS = {}
LANG_FLOW_STARTS = {
    "hi_flow_start": "hi",
    "sw_flow_start": "sw",
    "en_flow_start": "en",
    "ar_flow_start": "ar",
    "gu_flow_start": "gu",
    "language_select":"lang_select"
}


FALLBACK_AUDIO = {
    "hi": {
        "not_understood": "prerecorded_audios/hindi/sorry.wav",
    },
    "sw": {
            "not_understood": "prerecorded_audios/swahili/sorry.wav",
    },
    "ar": {
        "not_understood":"prerecorded_audios/arabic/sorry.wav",
    },
    "en": {
              "not_understood": "prerecorded_audios/english/sorry.wav",
    },
    "gu":{
            "not_understood": "prerecorded_audios/gujarati/sorry.wav",
    },
    "lang_select": {
        "not_understood": "prerecorded_audios/english/sorry.wav",
    }
}
FALLBACK_MESSAGES = {
    "hi": {
        "not_understood": ["माफ़ कीजिए, मैं समझ नहीं पाई। कृपया दोहराएँ।"],
    },
    "sw": {
            "not_understood": [
            "Samahani, sikuweza kuelewa. Tafadhali rudia.",
            "Naomba urudie tena tafadhali.",
            "Sikupata vizuri, tafadhali sema tena."],
    },
    "ar": {
        "not_understood":[ "عذرًا، لم أفهم. من فضلك أعد المحاولة."],
    },
    "en": {
              "not_understood": [
                    "Sorry, I could not understand. Please repeat.",
                    "I didn't get that. Could you say it again?",
                    "I'm sorry, I couldn't locate an answer that matches.",
                    "Apologies, no matching information could be found.",
                    "We couldn't locate an answer for your request.",
                    "Apologies, I wasn't able to find a suitable answer.",
                    "Sorry, there doesn't seem to be a relevant response.",
                    "Unfortunately, I wasn't able to find a corresponding solution.",
                    "We couldn't locate an answer for your request.",
                    "There doesn't seem to be a relevant response available.",
                    "We couldn't find an answer that fits your question.",
                    "Apologies, there is no answer matching your query.",
                    "I'm sorry, we couldn't identify a matching response.",
                    "Apologies, we weren't able to find a corresponding response."
                ],
    },
    "gu":{
            "not_understood": ["માફ કરશો, હું સમજી શક્યો નથી. કૃપા કરીને ફરીથી કહો.",
                               "માફ કરશો, મને સમજાયું નથી. કૃપા કરીને ફરીથી પ્રયાસ કરો.",     
                               ],
    },
    "lang_select": {
        "not_understood": ["Sorry, I could not understand. Please repeat."],
    }
}


# ---------- Request Schema ----------
class IVRRequest(BaseModel):
    sid: str
    user_text: str
    lang: Optional[str] = "en"
    last_answer: str
    participant_identity: str
    current_step: str | None

class SessionObject:
    """Wrapper object to provide attribute access to session state."""
    def __init__(self, session_data):
        self.session_states = session_data["session_states"]
        self.last_prompts = session_data["last_prompts"]
        self.choice_embeddings = session_data["choice_embeddings"]
        self.retry_count = session_data["retry_count"]
        self.pending_transitions = session_data["pending_transitions"]
        self.initialized_flags = session_data["initialized_flags"]


# ---------- Helper: Get/Init Session ----------
def get_session(sid: str):
    """Retrieve or initialize session-level state."""
    if sid not in SESSIONS:
        SESSIONS[sid] = {
            "session_states": {},
            "last_prompts": {},
            "choice_embeddings": {},
            "retry_count": {},
            "pending_transitions": {},
            "initialized_flags": {},
        }
    return SESSIONS[sid]


# ---------- Main IVR Endpoint ----------
@app.post("/ivr/handle")
async def handle_ivr(req: IVRRequest):
    """
    Complete IVR flow handler.
    Handles embeddings, actions, transitions, and language initialization.
    """
    try:
        sid = req.sid
        user_text = req.user_text.strip().lower()
        lang = req.lang
        participant_id=req.participant_identity
        new_step = req.current_step

        logger.info(f"[{sid}  {participant_id}] Request received - lang: {lang}, text: {user_text}")

        # --- Load or initialize session ---
        sess = get_session(sid)
        session_states = sess["session_states"]
        last_prompts = sess["last_prompts"]
        retry_count = sess["retry_count"]
        pending_transitions = sess["pending_transitions"]
        initialized_flags = sess["initialized_flags"]

        # --- Load IVR flow for current language ---
        ivr_flow, flow_embeddings = load_language_flow(lang)
        audio_path=None
        # Use cached embeddings if available for this language, otherwise use loaded ones
        if lang not in sess["choice_embeddings"]:
            sess["choice_embeddings"][lang] = flow_embeddings
        
        choice_embeddings = sess["choice_embeddings"][lang]

        # Build embeddings if still None
        if choice_embeddings is None:
            logger.info(f"[{sid}] Building choice embeddings for {lang}")
            choice_embeddings = build_choice_embeddings(ivr_flow,lang)
            sess["choice_embeddings"][lang] = choice_embeddings

        def get_prompt(step_key: str) -> str:
            return ivr_flow["steps"][step_key]["prompt"]

# Track current step safely
        if sid not in session_states:
            current_step = ivr_flow["start"]
            previous_step = ivr_flow["steps"][current_step].get("name", "")
            logger.info(f" first time  sid is added: {current_step}")
            session_states[sid] = {"step": current_step, "previous_step":previous_step}   # store as dict
            last_prompts[sid] = ivr_flow["steps"][current_step]["prompt"]
            logger.info(f"session_states first time:{session_states}")
        else:
            if new_step != None:
                session_states[sid]["step"] = new_step
                session_states[sid]["step_repeat_count"]=True
                logger.info(new_step)
            current_step = session_states[sid].get("step", ivr_flow["start"])
            if ivr_flow["steps"][current_step].get("name", "") != "":
                session_states[sid]["previous_step"] = ivr_flow["steps"][current_step]["name"]
            last_prompts[sid] = ivr_flow["steps"][current_step]["prompt"]
            logger.info(last_prompts[sid])
            logger.info(f" current step: {current_step}")
            logger.info(f"session_states in else part : {session_states}")

        step = ivr_flow["steps"][current_step]
        end=None
        manage_step = current_step

      

        # Handle "repeat"
        if "repeat" in user_text:
            answer_text = last_prompts.get(sid, step["prompt"])

        # Handle empty input
        elif not user_text:
            answer_text = "  "

        # Handle choice step
        elif step.get("type") == "choice":
            if session_states[sid].get("sms_confirmation") or session_states[sid].get("billing_information"):
                logger.info(f"[{sid}] SMS confirmation answered: {user_text}")
                session_states[sid]["sms_confirmation"] = False
                session_states[sid]["billing_information"] = False
                session_states[sid]["step"] = "thank_you"
                answer_text = ivr_flow["steps"]["thank_you"]["prompt"]
                last_prompts[sid] = answer_text
                logger.info(last_prompts[sid])
                return {
                     "sid": sid,
                     "lang_used": lang,
                     "answer": answer_text,
                     "current_step": "thank_you",
                     "session_states": session_states,
                     "retry_count": retry_count,
                     "audio_path": ivr_flow["steps"]["thank_you"].get("audio"),
                     "end": False,
                     "action": None,
                     "name": None,
                     "last_prompts": last_prompts[sid],
                     "last_step": "empty"
                     }
            if sid not in retry_count:
                retry_count[sid] = 0
            # start_timeline(sid, "finding best choice using sentence transformer started")
            matched_choice = find_best_choice(current_step, user_text, choice_embeddings,lang)
            # start_timeline(sid, "finding best choice using sentence transformer completed")
            if matched_choice:
                logger.info("enter in matched_choice")
                next_step = step["choices"][matched_choice]
                session_states[sid]["step"] =  next_step
                answer_text = get_prompt(next_step)
                last_prompts[sid] = answer_text
                logger.info(f"getting current step in choice step:{current_step}")
                logger.info(f"get answer : {answer_text}, {current_step}")

                retry_count[sid] = 0  # reset counter on success
                current_step = next_step
                already_initialized = (
                    sid in initialized_flags and initialized_flags[sid].get(current_step, False)
                )
                logger.info(f"already initialize:{already_initialized}")

                if current_step in LANG_FLOW_STARTS and not already_initialized:
                    logger.info(f"[{sid}] Initializing language flow for step: {current_step}")
                    session_obj = SessionObject(sess)
                    answer_text, lang ,audio_path= initialize_language_flow(session_obj, sid, current_step)
                    initialized_flags.setdefault(sid, {})[current_step] = True
                    logger.info(f" session_state : {session_states}")
                    logger.info(initialized_flags)
                if manage_step in LANG_FLOW_STARTS and matched_choice in ["no","hapana","नहीं","لا"]:
                    logger.info(f"[{sid}] Initializing language flow for step with user text no: {current_step}")
                    session_obj = SessionObject(sess)
                    answer_text, lang,audio_path = initialize_language_flow(session_obj, sid, current_step)
                    initialized_flags.setdefault(sid, {})[manage_step] = False
                    logger.info(f" session_states : {session_states}")
                    logger.info(initialized_flags)
                logger.info(f"exited matched choice {user_text} -> {matched_choice}")
                logger.info(initialized_flags)
                
            
            else:
                retry_count[sid] += 1
                if retry_count[sid] <= int(TRY_COUNT):
                    answer_text = random.choice(FALLBACK_MESSAGES.get(lang, FALLBACK_MESSAGES["en"])["not_understood"])
                    # audio_path="prerecorded_audios/english/sorry.wav"
                    # audio_path=FALLBACK_AUDIO.get(lang, FALLBACK_AUDIO["en"])["not_understood"]
                    if "audio" in step:
                        step["audio"] = None 
                else:
                    retry_count[sid] = 0  # reset after escalation
                    # default to English
                    session_states[sid]["step"] = "connect_agent"
                    answer_text = get_prompt("connect_agent")
                    last_prompts[sid] = answer_text
        
        # Handle direct "next"
        elif step.get("next") not in (None, "", "null") and step.get("type") != "choice" and "action" not in step:
            session_states[sid]["step"] = step["next"]
            answer_text = get_prompt(step["next"])
            last_prompts[sid] = answer_text

        # Handle end step
        elif step.get("end"):
            end=True
            answer_text = step["prompt"]


        else:
            answer_text = "Sorry, I cannot proceed."

        # --- Update session ---
        sess["session_states"] = session_states
        sess["last_prompts"] = last_prompts
        sess["retry_count"] = retry_count

       # Extract the actual step name correctly
        session_data = session_states.get(sid, {})

        logger.info(f"[{sid}  {participant_id}] Current step: {current_step}")

        step_config = ivr_flow["steps"].get(session_data["step"], {})
        # audio_path = None

        if audio_path is None and step_config.get("audio"):
            audio_path=step_config["audio"]
            logger.info(f"Using prerecorded audio: {audio_path}")

        # --- Handle Pending Transitions ---
        if sid in pending_transitions:
            if session_states[sid].get("step_repeat_count"):
                session_states[sid]["step_repeat_count"] = False
                step_config = ivr_flow["steps"].get(current_step, {})
            else:
                pending_step = pending_transitions[sid]
                logger.info(f"[{sid}{participant_id}] Executing pending transition: {current_step} → {pending_step}")

                current_step = pending_step
                step_config = ivr_flow["steps"].get(current_step, {})
            if step_config.get("prompt"):
                answer_text = step_config["prompt"]

            del pending_transitions[sid]
            logger.info(f"[{sid}{participant_id}] Transitioned to {current_step} with message: {answer_text}")

        # --- Handle Action Steps ---
        if "action" in step_config:
            # start_timeline(sid, "API for billing started")
            action = step_config["action"]
            handler = ActionHandler(session_states,last_prompts, ivr_flow["steps"])
            if step_config.get("name","") != "":
               session_states[sid]["previous_step"] = step_config["name"]

            if action == "get_billing_info":
                # First step – you know the mobile number
                session_states[sid]["billing_information"] = True
                input_for_action = "787548879999"  
                # input_for_action = "945465465451"  
                # input_for_action ="9898989898"  
            elif action == "send_sms":
                session_states[sid]["sms_confirmation"] = True
                input_for_action = "254712146256" 
                
            elif action == "transfer_agent":
                input_for_action = participant_id.removeprefix("sip_")
                if step_config.get("name","") == "":
                    name = session_states[sid]["previous_step"]
                else:
                    name = step_config["name"]
                logger.info (f"session_staes before return :{session_states}")
                return {
                    "sid": sid,
                    "lang_used": lang,
                    "answer": answer_text,
                    "current_step": current_step,
                    "session_states": session_states,
                    "retry_count": retry_count,
                    "audio_path":audio_path or None,
                    "end":end or False,
                    "action": action,
                    "name": session_states[sid]["previous_step"],
                    "last_prompts":last_prompts.get(sid,step["prompt"]),
                    "last_step": "empty"
                }
                
            else:
                # All other steps (choose_account, etc.)
                input_for_action = user_text       # what the user said

            # --------------------------------------------------------------
            #  2. Run the action
            # --------------------------------------------------------------
            starttime=datetime.now()
            api_response, next_step = await handler.run(
                action,
                step_config,
                sid,
                lang,
                user_text=input_for_action          # correct value for the step
            )
            endtime=datetime.now()
            # start_timeline(sid, "API for billing completed")
            logger.info(f" time taken for api call : {endtime-starttime}")


            # ✅ Save the step correctly
            session_states[sid]["step"] = next_step
            answer_text = api_response
            logger.info(f" answer text after api call : {answer_text }")
                    
      


            # --- 1) FIRST TIME: ASK FOR CONFIRMATION ---
            if next_step == "confirm_agent_transfer":
                logger.info(f"[{sid}] SMS failed, asking user for agent confirmation")

                # set state
                session_states[sid]["step"] = "confirm_agent_transfer"
                session_states[sid]["sms_confirmation"] = False   # reset flag
                session_states[sid]["previous_step"] = step_config.get("name", "")
                answer_text = step_config.get("prompt")
                logger.info(f"Prompting for confirmation: {answer_text}")
                combined_message = f"{answer_text} {api_response}"
                last_prompts[sid] = combined_message
                logger.info(f"Answer before confirmation: {combined_message}")
                return {
                    "sid": sid,
                    "lang_used": lang,
                    "answer":combined_message,
                    "current_step": "confirm_agent_transfer",
                    "session_states": session_states,
                    "retry_count": retry_count,
                    "audio_path": None,
                    "end": False,
                    "action": None,
                    "name": session_states[sid]["previous_step"],
                    "last_prompts": last_prompts.get(sid, "")
                }


            # --- 2) SECOND TIME: USER RESPONDS TO CONFIRMATION ---
            if session_states[sid].get("step") == "confirm_agent_transfer":
                clean_text = user_text.strip().lower()
                logger.info(f"[{sid}] user text for confirmation: {clean_text}")

                yes_keywords = ["yes", "correct", "ok", "okay", "sure", "yeah", 
                                "ndiyo", "sawa", "نعم", "ايوا", "ايوه"]

                no_keywords = ["no", "nah", "nope", "hapana"]

                yes_match = get_close_matches(clean_text, yes_keywords, n=1, cutoff=0.6)
                no_match  = get_close_matches(clean_text, no_keywords,  n=1, cutoff=0.6)

                logger.info(f"[{sid}] yes_match: {yes_match} || no_match: {no_match}")

                # --- USER AGREES ---
                if yes_match:
                    logger.info(f"[{sid}] User confirmed agent transfer")

                    session_states[sid]["step"] = "connect_agent"

                    answer_text = step_config.get("prompt")
                    logger.info(f"Answer before transfer: {answer_text}")

                    return {
                        "sid": sid,
                        "lang_used": lang,
                        "answer": answer_text,
                        "current_step": "connect_agent",
                        "session_states": session_states,
                        "retry_count": retry_count,
                        "audio_path": None,
                        "end": False,
                        "action": "transfer_agent",   # <-- IMPORTANT
                        "name": session_states[sid].get("previous_step", ""),
                        "last_prompts": last_prompts.get(sid, "")
                    }

                # --- USER DECLINES ---
                else:
                    logger.info(f"[{sid}] User declined agent transfer")

                    session_states[sid]["step"] = "thank_you"

                    answer_text = ivr_flow["steps"]["thank_you"]["prompt"]
                    logger.info(f"Answer after decline: {answer_text}")

                    return {
                        "sid": sid,
                        "lang_used": lang,
                        "answer": answer_text,
                        "current_step": "thank_you",
                        "session_states": session_states,
                        "retry_count": retry_count,
                        "audio_path": None,
                        "end": True,
                        "action": None,
                        "name": session_states[sid].get("previous_step", ""),
                        "last_prompts": last_prompts.get(sid, "")
                    }
            else:
                session_states[sid]["step"] = next_step

            # ✅ Queue transition for next user response
            pending_transitions[sid] = next_step

            logger.info(f"[{sid}] Action executed, API response: {api_response}, next: {next_step}")

        sess["session_states"] = session_states
        sess["pending_transitions"] = pending_transitions
        sess["initialized_flags"] = initialized_flags

        logger.info(f"[{sid}   {participant_id}] Response: {answer_text}...")
        logger.info (f"session_staes before return :{session_states}")
        # --- Return response ---
        return {
            "sid": sid,
            "lang_used": lang,
            "answer": answer_text,
            "current_step": current_step,
            "session_states": session_states,
            "retry_count": retry_count,
            "audio_path":audio_path or None,
            "end":end or False,
            "action": None,
            "name": None,
            "last_prompts":last_prompts.get(sid,step["prompt"]),
            "last_step":session_states[sid].get("step",None)
        }

    except Exception as e:
        logging.error(f"Error in handle_ivr: {str(e)}")
        logging.error(traceback.format_exc())
        return {
            "sid": req.sid,
            "lang_used": req.lang,
            "answer": "An error occurred processing your request.",
            "current_step": "error",
            "session_states": {},
            "retry_count": {},
            "error": str(e)
        }


@app.get("/")
def root():
    return {"message": "IVR Flow API is running."}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("json_api:app", host="0.0.0.0", port=7777)





