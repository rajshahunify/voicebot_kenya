import httpx
import os
import logging
from datetime import datetime
import numpy as np
from dotenv import load_dotenv
import string
import time
from livekit.agents import (
    Agent, AgentSession, AutoSubscribe, JobContext, JobProcess,
    WorkerOptions, StopResponse, cli, metrics, llm, RoomInputOptions
)
from livekit.agents.stt.stt import SpeechEvent, SpeechEventType, SpeechData, APIConnectOptions
from livekit.agents.stt import STT, STTCapabilities
from livekit.agents.types import NotGivenOr, NOT_GIVEN
from livekit.agents.utils.audio import calculate_audio_duration, AudioBuffer
from livekit.agents.llm import ChatMessage, ChatContext
from livekit.rtc import AudioFrame
from livekit.plugins import silero
import redis.asyncio as redis
import uuid
import json
import requests
import re,asyncio
from db import insert_conversation
from pydub import AudioSegment
# from timelines import start_timeline
import base64
# from semaphore_control import acquire_room_redis,release_room_redis
# Load environment variables from .env
load_dotenv()
# Access each API
WHISPER_URL=os.getenv("WHISPER_URL")
GET_UUID_KENYA=os.getenv("GET_UUID_KENYA")
CALL_TRANSFER_KENYA=os.getenv("CALL_TRANSFER_KENYA")
IVR_API_URL=os.getenv("IVR_API_URL")
AUDIO_PATH=os.getenv("AUDIO_SAVE_PATH")
GET_UUID=os.getenv("GET_UUID")
HANG_UP_CALL=os.getenv("HANG_UP_CALL_KENYA")
CALL_TRANSFER=os.getenv("CALL_TRANSFER")
r = redis.Redis(host="localhost", port=6379, db=0, decode_responses=True, max_connections=10)
# Load environment variables
load_dotenv(dotenv_path=".env")
logger = logging.getLogger("voice-agent")

# ---------------------- TTS ----------------------
LANG_VOICE = {
    "en": "en-IN-NeerjaNeural",
    "hi": "hi-IN-SwaraNeural",  # Hindi voice
    "sw": "sw-TZ-DaudiNeural",  # Swahili voice
    "ar":"ar-SA-HamedNeural",   # arabic voice
    "gu":"gu-IN-DhwaniNeural",  #gujrati voice
}
silence_detect={
    "en": "Hello, I am here. How can I help you?",
    "hi":"नमस्ते, मैं यहाँ हूँ। मैं आपकी कैसे मदद कर सकती हूँ?",
    "sw":"Hujambo, niko hapa. Ninawezaje kukusaidia?",
    "ar":"مرحباً، أنا هنا. كيف يمكنني مساعدتك؟",
    "gu":"હેલો, હું અહીં છું. હું તમારી કેવી રીતે મદદ કરી શકું?",
}
agent_failure={
    "en":"Sorry, currently no agent is available. Do you have any further queries ? Say yes or no",
    "hi":"क्षमा करें, वर्तमान में कोई प्रतिनिधि उपलब्ध नहीं है। क्या आपके पास कोई और प्रश्न हैं? कृपया हाँ या नहीं कहें।",
    "sw":"Samahani, kwa sasa hakuna wakala anaye patikana. Tutawasiliana nawe pindi wakala atakapopatikana.",
    "ar":"عذرًا، لا يوجد أي وكيل متاح حاليًا. هل لديك أي استفسارات أخرى؟ من فضلك قل نعم أو لا",
       "gu":"માફ કરશો, હાલમાં કોઈ પ્રતિનિધિ ઉપલબ્ધ નથી. શું તમારી પાસે અન્ય કોઈ પ્રશ્નો છે? કૃપા કરીને હા અથવા ના કહો."
}
# agent_failure_audio={
#     "en":"agent_failure_audio_en.wav",
#     "hi":"agent_failure_audio_hi.wav",
#     "sw":"agent_failure_audio_sw.wav",
#     "ar":"agent_failure_audio_ar.wav",
#     "gu":"agent_failure_audio_gu.wav"
# }
# repeat_count_audio={
#     "en":"repeat_audio_en.wav",
#     "hi":"repeat_audio_hi.wav",
#     "sw":"repeat_audio_sw.wav",
#     "ar":"repeat_audio_ar.wav",
#     "gu":"repeat_audio_gu.wav"
# }
repeat_count_answer={
    "en":"Do you have any further queries ? Say 'yes' or 'no'",
    "hi":"क्या आपके पास कोई और प्रश्न हैं? कृपया 'हाँ' या 'नहीं' कहें।",
    "sw":"Je, una maswali mengine zaidi? Tafadhali sema 'ndiyo' au 'hapana'.",
    "ar":"هل لديك أي استفسارات أخرى؟ من فضلك قل ‘نعم’ أو ‘لا",
    "gu":"શું તમારી પાસે અન્ય કોઈ પ્રશ્નો છે? કૃપા કરીને 'હા' અથવા 'ના' કહો."
}

async def text_to_audio_frames(input_data: str, lang="en"):
    start_time = datetime.now()
    logger.info("text_to_audio_frames | using text to audio frames function")
    """
    Convert text → speech (edge-tts) → LiveKit AudioFrames
    """
    # ✅ Check if input_data is an audio file path
    if os.path.exists(input_data) and input_data.lower().endswith(".wav"):
        logger.info(f"text_to_audio_frames | Detected audio file input: {input_data}")

        # Load existing audio file
        audio = AudioSegment.from_file(input_data)
        audio = audio.set_channels(1).set_frame_rate(48000)
        data = np.array(audio.get_array_of_samples(), dtype=np.int16)
        pad_len = (-len(data)) % 960
        if pad_len:
            data = np.pad(data, (0, pad_len))
            # Yield LiveKit AudioFrames
            for i in range(0, len(data), 960):
                yield AudioFrame(
                    data=data[i:i + 960].tobytes(),
                    sample_rate=48000,
                    num_channels=1,
                    samples_per_channel=960
                )

    else:
        if lang == "sw":
            params={"text":input_data,"lang":lang}
            response=requests.post("http://164.52.203.140:2005/facebooktts",json=params)
            resp=response.json()
            logger.info(f"response from tts api :{resp}")
            audio = AudioSegment.from_file(resp["file"], format="wav")
            audio = audio.set_channels(1).set_frame_rate(48000)  # mono + 48kHz
            logger.info(f"audio segment :{audio}")
            data = np.array(audio.get_array_of_samples(), dtype=np.int16)
            pad_len = (-len(data)) % 960
            if pad_len:
                # data = np.pad(data, (0, pad_len), mode='constant')
                data = np.pad(data, (0, pad_len))
            # Yield LiveKit AudioFrames
            for i in range(0, len(data), 960):
                yield AudioFrame(
                    data=data[i:i + 960].tobytes(),
                    sample_rate=48000,
                    num_channels=1,
                    samples_per_channel=960
                )
        elif lang == "en":
            start_time = datetime.now()
            params={"text":input_data,"language":lang}
            # response=requests.get("http://164.52.203.140:2006/afrotts",params=params)
            # # resp=response.json()
            # if response.status_code != 200:
            #     raise RuntimeError(f"TTS API failed status code :{response.status_code}")
            
            # reps = response.json()
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get("http://164.52.203.140:2006/afrotts",params=params)
                reps=response.json()

            logger.info(f"text_to_audio_frames | response from afro tts api :{response}")
            pcm_bytes = base64.b64decode(reps["data"])
            data = np.frombuffer(pcm_bytes, dtype=np.int16)
            pad_len = (-len(data)) % 960
            if pad_len:
                # data = np.pad(data, (0, pad_len), mode='constant')
                data = np.pad(data, (0, pad_len))
            # Yield LiveKit AudioFrames
            for i in range(0, len(data), 960):
                yield AudioFrame(
                    data=data[i:i + 960].tobytes(),
                    sample_rate=24000,
                    num_channels=1,
                    samples_per_channel=960
                )
            
            
        else:
            start_time = datetime.now()
            params={"text":input_data,"language":lang}
            # response=requests.get("http://164.52.203.140:1908/edge_tts",params=params)
            # # resp=response.json()
            # if response.status_code != 200:
            #     raise RuntimeError(f"TTS API failed status code :{response.status_code}")
            
            # reps = response.json()
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get("http://164.52.203.140:1908/edge_tts",params=params)
                reps=response.json()

            logger.info(f"text_to_audio_frames | response from tts api :{response}")
            pcm_bytes = base64.b64decode(reps["data"])
            data = np.frombuffer(pcm_bytes, dtype=np.int16)
            pad_len = (-len(data)) % 960
            if pad_len:
                # data = np.pad(data, (0, pad_len), mode='constant')
                data = np.pad(data, (0, pad_len))
            # Yield LiveKit AudioFrames
            for i in range(0, len(data), 960):
                yield AudioFrame(
                    data=data[i:i + 960].tobytes(),
                    sample_rate=48000,
                    num_channels=1,
                    samples_per_channel=960
                )
        end_time = datetime.now()
        logger.info(f"text_to_audio_frames | TTS streaming completed in {end_time - start_time}")
            
    # data = np.array(audio.get_array_of_samples(), dtype=np.int16)
 
    # pad_len = (-len(data)) % 960
    # if pad_len:
        # data = np.pad(data, (0, pad_len), mode='constant')
        # data = np.pad(data, (0, pad_len))
    # Yield LiveKit AudioFrames
    # for i in range(0, len(data), 960):
        # yield AudioFrame(
            # data=data[i:i + 960].tobytes(),
            # sample_rate=48000,
            # num_channels=1,
            # samples_per_channel=960
        # )
    
    end_time = datetime.now()
    logger.info(f"text_to_audio_frames | function text to audio frames {end_time-start_time} ::")




# ---------------------- STT ----------------------
class WhisperSTT(STT):
    def __init__(self, vad, agent_ref=None,participant_identity=None,wssid = None):
        super().__init__(capabilities=STTCapabilities(streaming=False, interim_results=False))
        self.agent_ref = agent_ref
        self.participantidentity = participant_identity
        self.sid = wssid
        self.sessions = {}  # session_id -> state dict
        self.silence_tasks = {}
        # asyncio.create_task(self.watch_silence(self.sid))
        self.whisper_url = os.environ.get("LIVEKIT_WHISPER_URL","ws://164.52.203.140:8890")

    @property
    def label(self) -> str:
        return "LiveKitWhisperSTT"
   

    def init_session(self, session_id):
        if session_id not in self.sessions:
            self.sessions[session_id] = {
                "bot_speaking": False,
                "silence_enabled": False,
                "last_audio_frame_time": time.time(),
                "silence_triggered": False,
                "repeat_count":{}
               
            }

            self.silence_tasks[session_id] = asyncio.create_task(self.watch_silence(session_id))
    def stop_silence_watcher(self, session_id):
        task = self.silence_tasks.get(session_id)
        if task and not task.cancelled():
            task.cancel()
            logger.info(f"stop_silence_watcher | Silence watcher task cancelled for session {session_id}")
        self.silence_tasks.pop(session_id, None)
        self.sessions.pop(session_id, None)

    async def watch_silence(self,session_id):
        try:
            lang_used="en" if await r.get(f"language_id:{session_id}")=="lang_select" else await r.get(f"language_id:{session_id}") or "en"
            logger.info(f"watch_silence | language used is at first silence watch :{lang_used}")
            logger.info(f"watch_silence | silence detection started for {self.participantidentity}")
            self.init_session(session_id)
            state = self.sessions[session_id]
            while True:
                await asyncio.sleep(0.2)  # check 5 times per second
                if not state["silence_enabled"] or state["bot_speaking"]:    
                    continue  
                now = time.time()
                # logger.info(f"[WD] Silence detection ON  | "f"bot_speaking={state['bot_speaking']}")

                # If no audio frames at all for 7 seconds
                if now - state["last_audio_frame_time"] > 7:
                    logger.info("watch_silence | No audio received for 10 seconds")
                    state["silence_triggered"] = True
                    state["last_audio_frame_time"] = now
                    await self.on_silence_detected(session_id)
        except Exception as e :
            logger.error(f"watch_silence | exception {e}")

    async def on_silence_detected(self, session_id):
        try:
            self.init_session(session_id)
            state = self.sessions[session_id]
            lang_used="en" if await r.get(f"language_id:{session_id}")=="lang_select" else await r.get(f"language_id:{session_id}") or "en"
            logger.info(f"on_silence_detected | language used is :{lang_used}")
            default_answer=await r.get(f"last_prompt:{session_id}") or silence_detect.get(lang_used,silence_detect["en"])
            # default_answer=await r.get(f"last_audio_path:{session_id}") or silence_detect.get(lang_used,silence_detect["en"])
            default_step=await r.get(f"last_step:{session_id}")
            current_step=default_step
            if session_id not in state["repeat_count"]:
                state["repeat_count"][session_id] = 0
                await r.set(f"repeat_count:{session_id}", 0)
            if current_step == default_step:
                if int(await r.get(f"repeat_count:{session_id}")) < 3:
                    default_answer=default_answer
                    state["repeat_count"][session_id]+=1
                    await r.set(f"repeat_count:{session_id}",state["repeat_count"][session_id])
                elif int(await r.get(f"repeat_count:{session_id}")) == 3:
                    if default_step == None:
                        self.agent_ref.call_hang_up(self.participantidentity)
                    state["repeat_count"][session_id] += 1
                    default_answer=repeat_count_answer.get(lang_used,"en")
                    # default_answer=repeat_count_audio.get(lang_used,"en")
                    await r.set(f"repeat_count:{session_id}",state["repeat_count"][session_id])
                else:
                    state["repeat_count"][session_id]  = 0
                    self.agent_ref.call_hang_up(self.participantidentity)
            else:
                await r.set(f"repeat_count:{session_id}",1)
                state["repeat_count"][session_id]=1
            logger.info(f"on_silence_detected | repeating_count is :{state['repeat_count'][session_id]}")
            await self.agent_ref.speak_from_stt(session_id, default_answer,lang_used)
        except Exception as e :
            logger.error(f"on_silence_detected | exception {e}")
    async def _recognize_impl(self, buffer: AudioBuffer, *, language: NotGivenOr[str] = NOT_GIVEN, conn_options: APIConnectOptions) -> SpeechEvent:
        # ✅ UPDATE LAST AUDIO RECEIVED TIME
        logger.info(f"_recognize_impl")
        self.init_session(self.sid)
        state = self.sessions[self.sid]
        repeat_count1 = int(await r.get(f"repeat_count:{self.sid}") or 0)
        if repeat_count1 >= 3:
            pass
        else:
            state["repeat_count"][self.sid]=0
            await r.set(f"repeat_count:{self.sid}", 0)
        # Get the stored value
        logger.info(f"_recognize_impl | repeating count after speaking: {repeat_count1}")
        state["last_audio_frame_time"] = time.time()
        state["silence_triggered"] = False
        # start_timeline(self.sid, "Audio received from LiveKit user")

        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path=AUDIO_PATH
            filename = os.path.join(path, f"input_{self.participantidentity}_{timestamp}_{uuid.uuid4().hex[:6]}.wav")
            os.makedirs(path, exist_ok=True)


            print(f"\n\nwhisper || {self.participantidentity}\n\n")
            with open(filename, "wb") as f:
                f.write(buffer.to_wav_bytes())
            self.last_audio_path=filename

             # ---  Log initial info ---
            input_sr = getattr(buffer, "sample_rate", 48000)
            # logger.info(f"[🎧] Input sample rate: {input_sr}")

            # ---  Convert memoryview or bytes to NumPy float32 array ---
            if isinstance(buffer.data, memoryview):
                raw_bytes = buffer.data.tobytes()
            else:
                raw_bytes = buffer.data
            try:
                # Try int16 first
                pcm_float32 = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            except Exception:
                # Fallback to float32
                pcm_float32 = np.frombuffer(raw_bytes, dtype=np.float32)

            # ---  Prepare parameters for API ---
            params = {
                "sid": self.sid,
                "sample_rate": getattr(buffer, "sample_rate", 48000),
                "bit_depth": "float32",
                "language": "en" if await r.get(f"language_id:{self.sid}")=="lang_select" else await r.get(f"language_id:{self.sid}") or "en"
            }
            # ---  Send to FastAPI Whisper endpoint ---
            # async with httpx.AsyncClient(timeout=60) as client:
            #     response = await client.post(
            response=requests.post(
                    WHISPER_URL,
                    data=pcm_float32.tobytes(),
                    params=params
                )
            logger.info(f"_recognize_impl | response from whisper : {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                text = data.get("text", "")
                language = data.get("session_language", "")
                logger.info(f"_recognize_impl | User spoke: {text}")
            else:
                text = "[error]"
                logger.error(f"_recognize_impl | Whisper server error: {response.status_code}")        
        except Exception as e:
            logger.error(f"_recognize_impl | [STT] Error during transcription: {e}")
            text = "[exception occurred]"
              
        
        duration = calculate_audio_duration(buffer)
        return SpeechEvent(
            type=SpeechEventType.FINAL_TRANSCRIPT,
            request_id="dummy-request-id",
            alternatives=[
                SpeechData(
                    language="en",
                    text=text,
                    confidence=0.95,
                    start_time=0.0,
                    end_time=duration,
                )
            ],
            recognition_usage=None,
        )

# ---------------------- Echo LLM ----------------------
class EchoLLM:
    @property
    def label(self):
        return "EchoLLM"

    @property
    def capabilities(self):
        return {"streaming": False}

    async def chat(self, chat_ctx: ChatContext):
        try:
            last_msg = chat_ctx.messages[-1].content
            return ChatMessage(role="assistant", content=f"Echo: {last_msg}")
        except Exception as e:
            logger.error(f"EchoLLM error: {e}")
            return ChatMessage(role="assistant", content="Error processing input.")

# ---------------------- Assistant ----------------------
class Assistant(Agent):
    def __init__(self,ctx:JobContext, vad,participant_identity=None,wssid = None,room_name=None):
        self.ctx = ctx
        self.participantidentity=participant_identity
        self.room_name=room_name
        try:
            stt_instance = WhisperSTT(vad, agent_ref=self,participant_identity=participant_identity,wssid = wssid)
            super().__init__(
                instructions="You are a voice assistant. Keep answers short and speak only when needed.",
                stt=stt_instance,
                llm=EchoLLM(),
            )
        except Exception as e:
            logger.error(f"Assistant init failed: {e}")

    async def speak_from_stt(self, session_id,text,lang, audio = None):
        
        logger.info(f"speak_from_stt | language used is :{lang}")
        logger.info(f"speak_from_stt | session id in silence detection:{session_id}")
        self.stt.init_session(session_id)
        state = self.stt.sessions[session_id]

        # Prevent overlapping in this session only
        state["bot_speaking"] = True
        state["silence_enabled"] = False

        try:
            logger.info("speak_from_stt | speaking from speak_from_stt try block")
            self.is_speaking=True
            logger.info("speak_from_stt | before speaking")
            await self.session.say(text=text,audio=text_to_audio_frames(text, lang=lang) if audio == None else audio)
            logger.info("speak_from_stt | after speaking")
            self.is_speaking=False
        except Exception as e:
            logger.error(f"speak_from_stt | Error speaking for session {session_id}: {e}")
        finally:
            state["bot_speaking"] = False
            state["silence_enabled"] = True
            state["last_audio_frame_time"] = time.time()
    
    async def on_exit(self):
        logger.info(f" on_exit | ☎ Participant disconnected: {self.participantidentity}")

        if self.stt:
            self.stt.stop_silence_watcher(self.stt.sid)
            
    async def on_enter(self):
        try:
            
            logger.info("on enter |")
            start_time = datetime.now()
            username = None

            # Try to parse JSON (works for Redis values with username/email)
            try:
                data = json.loads(self.room_name)
                username = data.get("username")
            except (json.JSONDecodeError, TypeError):
                # Not JSON (likely a "call_" room or plain string)
                pass

            if username:
                welcome_text = f"Hello {username}, welcome to Unified Reach . I am ziya. Which language would you like to speak : English, Hindi, Gujarati, swahili or Arabic ."
                welcome_text1=f"Hello {username}, welcome to Unified Reach . I am xia. Which language would you like to speak : English, Hindi, Gujarati, swahili or Arabic ."
            else:
                welcome_text = f"Welcome to Unified Reach . I am ziya. Which language would you like to speak : English, Hindi, Gujarati, swahili or Arabic ."
                welcome_text1=f"Welcome to Unified Reach . I am xia. Which language would you like to speak : English, Hindi, Gujarati, swahili or Arabic ."
            # Generate audio file
            await r.set(f"last_prompt:{self.stt.sid}", welcome_text)
            # await r.set(f"last_audio_path:{self.stt.sid}", "welcome.wav")
            insert_conversation(
                user_text="",
                bot_text=welcome_text1,
                audio_path="",
                participant_identity=self.participantidentity
            )
            # Play the welcome message
            self.is_speaking=True
            self.stt.init_session(self.stt.sid)
            state = self.stt.sessions[self.stt.sid]  # get the session state
            state["bot_speaking"] = True
            state["silence_enabled"] = False
            await self.session.say(
                text=welcome_text1,
                audio=text_to_audio_frames(welcome_text)
                # audio=text_to_audio_frames("welcome.wav")
            )
            end_time = datetime.now()
            self.is_speaking=False
            state["bot_speaking"]=False
            state["last_audio_frame_time"]=time.time()
            state["silence_enabled"]=True
            logger.info(f" on enter | function on enter message  {end_time-start_time} ::")

        except Exception as e:
            
            logger.error(f"on enter | Failed to play welcome message: {e}")
    

    def call_hang_up(self, participant_id):
        logger.info("call hangup |")
        params={"number":participant_id.removeprefix("sip_")}
        response = requests.get(GET_UUID, params=params)
        logger.info(f"call hangup | GET_UUID status_code={response.status_code}")
        data = response.json()
        uuid = data["matches"][0]["uuid"]
        logging.info(f"get uuid : {uuid}")
        payload = {
            "uuid": uuid,
        } 
        responses = requests.post(HANG_UP_CALL, json=payload)
        logger.info(f"call hangup | HANG_UP_CALL status_code={responses.status_code}")

    def has_contact_number(self, text: str) -> bool:
        # matches "sip_+919033332595" or "+919033332595" etc.
        pattern = re.compile(r'\b(?:sip_)?\+?\d{7,15}\b')
        return bool(pattern.search(text))


    async def on_user_turn_completed(self,chat_ctx: llm.ChatContext, new_message: llm.ChatMessage):
        try:
            start_time = datetime.now()

            sid = self.stt.sid
            participant_id = self.participantidentity
            audio_path_history = self.stt.last_audio_path

            lang = await r.get(f"language_id:{sid}") or "en"
            logger.info(f"on_user_turn_completed | Using language: {lang}")
            

            user_text = new_message.text_content.strip().lower().translate(str.maketrans('', '', string.punctuation))
            logger.info(f"on_user_turn_completed | Processed user text: {user_text}")

            current_step = None
            last_step = await r.get(f"last_step:{sid}") or None
            repeat_count=int(await r.get(f"repeat_count:{sid}")) 
            logger.info(f"on_user_turn_completed | repeat_count :- {repeat_count}")
            if repeat_count >= 3 or last_step == "empty":
                logger.info("on_user_turn_completed | entered in repeat cout elif")
                await r.set(f"repeat_count:{sid}", 0)
                if user_text in ["no","hapana","नहीं","لا",'ના']:
                    current_step="thank_you_end"
                elif user_text in ["yes","nadiyo","हाँ"]:
                    current_step="repeat_menu"           
                else:
                    current_step= None
                    logger.info (f"on_user_turn_completed | step when repeat count is more than 3:{last_step}")
            logger.info(f"on_user_turn_completed | current step before sending to api:{current_step}")


            # async with httpx.AsyncClient(timeout=60) as client:
            #     logic_start = time.time()
            #     response = await client.post(
            ivr_api_starttime=datetime.now()
            response=requests.post(
                    IVR_API_URL,
                    json={
                        "user_text": user_text,
                        "sid": sid,
                        "participant_identity":participant_id,
                        "lang": await r.get(f"language_id:{sid}") or "lang_select",
                        "last_answer": await r.get(f"last_answer:{sid}") or "",
                        "current_step":current_step
                    }
                )
                # logic_duration = (time.time() - logic_start) * 1000
                # start_timeline(sid, f"IVR logic handler: {logic_duration:.0f} ms")

            resp = response.json()
            ivr_api_endtime=datetime.now()
            logger.info(f"on_user_turn_completed | ivr api response time {ivr_api_endtime-ivr_api_starttime}")


            answer = resp.get("answer")
            lang_used = resp.get("lang_used", "en")
            audio_path = resp.get("audio_path")
            end=resp.get("end")
            action = resp.get("action")
            name=resp.get("name")
            last_prompt=resp.get("last_prompts")
            last_step=resp.get("last_step")
            logger.info(f"on_user_turn_completed | last_prompt: {last_prompt}")


            logger.info(f"on_user_turn_completed | Extracted - Answer: {answer}, Lang Used: {lang_used}, Audio Path: {audio_path}")
            await r.set(f"last_prompt:{sid}",last_prompt)
            await r.set(f"last_answer:{sid}", answer)
            # await r.set(f"last_audio_path:{sid}",audio_path)
            await r.set(f"language_id:{sid}", lang_used)
            await r.set(f"last_step:{sid}", last_step)
            logger.info(f"on_user_turn_completed | last_step,{last_step}")
            logger.info(f"on_user_turn_completed | action is :{action}")

            insert_conversation(user_text, answer, audio_path_history, participant_id)

            if audio_path is not None:
                logger.info(f"on_user_turn_completed | Using prerecorded audio: {audio_path}")
                try:
                    audio = text_to_audio_frames(audio_path, lang=lang_used)
                    await self.speak_from_stt(sid, answer, lang_used, audio)
                    logger.info(f"on_user_turn_completed | Audio frames successfully loaded from audio_path: {audio_path}")
                except Exception as e:
                    logger.error(f"on_user_turn_completed | Failed to load audio frames from audio_path: {e}")
                    raise e
            elif answer:
                logger.info("on_user_turn_completed | No prerecorded audio found, using text-to-audio fallback")
                try:
                    await self.speak_from_stt(sid, answer, lang_used)
                    logger.info("on_user_turn_completed | Audio frames generated from answer text")
                except Exception as e:
                    logger.error(f"on_user_turn_completed | Failed to convert answer to audio frames: {e}")
                    raise e
            else:
                logger.info("on_user_turn_completed | No valid response to speak. Staying silent.")
            try:
                if action == "transfer_agent" and self.has_contact_number(participant_id) :
                    logger.info("on_user_turn_completed | call transfer action")
                    logger.info(f"on_user_turn_completed | participant id is :{participant_id}")
                    if participant_id.startswith("sip_254"):
                        params = {"number": participant_id.removeprefix("sip_")}
                    else:    
                        params = {"number": participant_id.replace("sip_", "254")}
                    logger.info(f"params is: {params}")
		    	
                    response = requests.get(GET_UUID_KENYA, params=params)
                    data = response.json()
                    logger.info(f"on_user_turn_completed | response from transfer api:{data}")
                    uuid = data["matches"][0]["uuid"]
                    logging.info(f"get uuid : {uuid}")
                    if response.status_code == 200:
                        payload = {
                            "uuid": uuid,
                            "queue_name": name
                        }
                        responses = requests.post(CALL_TRANSFER_KENYA, json=payload)

                    else:
                        # await self.speak_from_stt(sid,agent_failure_audio.get(lang_used,"en"),lang_used)
                        await self.speak_from_stt(sid,agent_failure.get(lang_used,"en"),lang_used)

            except Exception as e:
                # await self.speak_from_stt(sid,agent_failure_audio.get(lang_used,"en"),lang_used)
                await self.speak_from_stt(sid,agent_failure.get(lang_used,"en"),lang_used)

                logger.error(f"on_user_turn_completed | Failed to connect agent due to: {e}")
            if end:
                self.call_hang_up(participant_id)
                
            end_time = datetime.now()
            logger.info(f"on_user_turn_completed | Completed on_user_turn_completed in {end_time - start_time}")

        except Exception as e:
            if isinstance(e, RuntimeError) and "AgentSession is closing" in str(e):
                logger.info("on_user_turn_completed | session is closed")
            else:
                logger.error(f"on_user_turn_completed | Error in on_user_turn_completed: {e}", exc_info=True)

        finally:
            raise StopResponse()


# ---------------------- Entrypoint ----------------------
def prewarm(proc: JobProcess):
    try:
        proc.userdata["vad"] = silero.VAD.load()
    except Exception as e:
        logger.error(f"prewarm | Prewarm failed: {e}")

async def entrypoint(ctx: JobContext):
    try:
        # await acquire_room_redis(ctx.room.name,r) 
        logger.info(f"entrypoint | Connecting to room: {ctx.room.name}")
        await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
        participant = await ctx.wait_for_participant()
        logger.info(f"entrypoint | Participant joined {participant.identity} {participant.sid}")
        try:
            print(f"\n\nParticipant joined: {participant.identity} ({participant.sid})\n\n")
        except Exception as er:
            logger.error(f"entrypoint | Error while fetching participant identity: {er}")
        # start_timeline(participant.sid, "Session started (LiveKit connected)")
        
        if ctx.room.name.startswith("call_"):
            room_name_for_assistant = ctx.room.name  # generic name for call rooms
        else:
            user_data_json = await r.hget(ctx.room.name, participant.identity)
            if user_data_json:
                try:
                    room_name_for_assistant = user_data_json
                except json.JSONDecodeError:
                    logger.warning(f"entrypoint | Failed to decode JSON for room {ctx.room.name}")
                    room_name_for_assistant = ctx.room.name
            else:
                room_name_for_assistant = ctx.room.name

        session = AgentSession(
            vad=ctx.proc.userdata["vad"],
            min_endpointing_delay=1.0,
            max_endpointing_delay=6.0,
            allow_interruptions=False
        )

        await session.start(
            room=ctx.room,
            agent=Assistant(ctx,ctx.proc.userdata["vad"],participant_identity=participant.identity,wssid=participant.sid,room_name=room_name_for_assistant),
            room_input_options=RoomInputOptions(noise_cancellation=None),
        )
        # async def on_shutdown(reason: str = ""):
        #     logger.info(f"🧹 Shutdown detected ({reason}), releasing room slot...")
        #     # await release_room_redis(ctx.room.name,r)

        # ctx.add_shutdown_callback(on_shutdown)
        
        
    except Exception as e:
        logger.error(f"entrypoint | Entrypoint error: {e}")

if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, prewarm_fnc=prewarm,agent_name="kenya-agent"))
