from api_calls.fetching_api import fetch_billing_info
from api_calls.fetching_api import fetch_due_details
import logging
import requests
import os
import re
from dotenv import load_dotenv
from api_calls.api_answer import build_billing_response
from api_calls.send_sms_api import SendSMSAPI
from datetime import datetime
load_dotenv()
GET_UUID=os.getenv("GET_UUID")
CALL_TRANSFER=os.getenv("CALL_TRANSFER")
TRY_COUNT= os.getenv("TRY_COUNT")

no_accounts={
    "en":"No accounts found for this mobile number.",
    "hi":"इस मोबाइल नंबर के लिए कोई खाता नहीं मिला।",
    "sw":"Hakuna akaunti zilizopatikana kwa nambari hii ya simu.",
    "ar":"لم يتم العثور على أي حساب لهذا رقم الهاتف",
    "gu":"આ મોબાઇલ નંબર માટે કોઈ ખાતા મળ્યા નથી."
     
}

api_failure={
    "en":"Your account has no due amount and due date",
    "hi":"आपके खाते में कोई देय राशि या देय तिथि नहीं है।",
    "sw":"Akaunti yako haina kiasi kinachodaiwa wala tarehe ya mwisho",
    "ar":"حسابك لا يحتوي على مبلغ مستحق أو تاريخ استحقاق",
    "gu":"તમારા ખાતામાં કોઈ બાકી રકમ અથવા બાકી તારીખ નથી."
}


AccountsMsg = {
    "en": "I found {count} accounts linked to your number. Please say the last four digits of your account: {readable}.",
    "hi": "आपके नंबर से {count} खाते जुड़े हैं। कृपया अपने खाते के अंतिम चार अंक बताएं: {readable}।",
    "sw": "Nimepata akaunti {count} zilizounganishwa na nambari yako. Tafadhali sema tarakimu nne za mwisho za akaunti yako: {readable}.",
    "ar": "لقد وجدت {count} حسابات مرتبطة برقمك. من فضلك قل آخر أربعة أرقام من حسابك: {readable}.",
    "gu": "તમારા નંબર સાથે {count} ખાતા જોડાયેલા છે. કૃપા કરીને તમારા ખાતાના છેલ્લાં ચાર અંક જણાવો: {readable}."
}
messages = {
    "en": "Sorry, I couldn't find an account with those digits. Please repeat the last four digits.",
    "sw": "Samahani, siwezi kupata akaunti yenye nambari hizo. Tafadhali rudia tarakimu nne za mwisho.",
    "ar": "عذرًا، لم أتمكن من العثور على حساب بهذه الأرقام. من فضلك أعد إدخال آخر أربعة أرقام.",
    "hi": "क्षमा करें, मैं उन अंकों के साथ कोई खाता नहीं ढूँढ सकी। कृपया अंतिम चार अंक दोहराएं।",
    "gu": "માફ કરશો, હું તે અંકો સાથે કોઈ ખાતું શોધી શક્યો નથી. કૃપા કરીને છેલ્લાં ચાર અંક ફરીથી કહો."
}

sms_success_msg = {
    "en": "Your SMS has been sent successfully. Thank you for your patience.",
    "hi": "आपका एसएमएस सफलतापूर्वक भेज दिया गया है। आपके धैर्य के लिए धन्यवाद।",
    "sw": "Ujumbe wako umetumwa kwa mafanikio. Asante kwa uvumilivu wako.",
    "ar": "تم إرسال رسالتك بنجاح. شكرًا لك على صبرك.",
    "gu": "તમારું SMS સફળતાપૂર્વક મોકલવામાં આવ્યું છે. તમારા ધીરજ માટે આભાર."
}


sms_failed_msg = {
    "en": "Apologies, your SMS could not be sent at the moment. I will now connect you to an agent who can assist you further.",
    "hi": "क्षमा करें, आपका एसएमएस इस समय भेजा नहीं जा सका। मैं आपको अब एक एजेंट से जोड़ती हूँ जो आपकी आगे मदद कर सकता है।",
    "sw": "Samahani, ujumbe wako haukutumwa kwa sasa. Nitakuunganisha na wakala atakayekusaidia zaidi.",
    "ar": "عذراً، لم نتمكن من إرسال رسالتك الآن. سأقوم بتحويلك إلى وكيل يمكنه مساعدتك أكثر.",
    "gu": "માફ કરશો, તમારું SMS હાલમાં મોકલી શકાતું નથી. હું તમને હવે એજન્ટ સાથે જોડું છું જે તમારી વધુ મદદ કરી શકે."
}


class ActionHandler:
    def __init__(self, session_states,last_prompts, steps):
        self.session_states = session_states
        self.last_prompts=last_prompts
        self.steps = steps
    async def run(self, action, step_config, sid, lang, user_text):
        # Dynamically find and call the action method
        starttime=datetime.now()
        method = getattr(self, f"action_{action}", None)
        if not method:
            logging.warning(f"No handler defined for action: {action}")
            return "Sorry, this action is not supported yet.", step_config.get("next", sid)
        endtime=datetime.now()
        logging.info(f" :::: time taken to run hendler method {endtime-starttime}")
        return await method(step_config, sid, lang, user_text)


    async def action_get_billing_info(self, step_config, sid, lang, user_text):
        try:
            starttime=datetime.now()
            billing_data = await fetch_billing_info(user_text)  # user_text = phone number
            accounts = billing_data.get("accounts", [])
            logging.info(f"account lenghth is {accounts}")
            next_step_go1=step_config.get("next", "thank_you")
            if not accounts:
                return no_accounts.get(lang,no_accounts["en"]), next_step_go1

            if len(accounts) == 1:
                # Directly fetch details for the only account
                
                details = await fetch_due_details(accounts[0])
                starttime=datetime.now()
                answer_text = build_billing_response(details, lang)
                self.last_prompts[sid]=answer_text
                endtime=datetime.now()
                logging.info(f" :::: time taken to build billing response  {endtime-starttime}")
                next_step = step_config.get("next", "thank_you")
                try:
                    response_code = details.get("response_code")
                    account_number = details.get("account_no", accounts[0])
                    due_amount = details.get("amount", 0)
                    due_date =details.get("due_date","unknown date")
                    logging.info(f"response code is {response_code} account number is {account_number}  and due amount is {due_amount} and due date is {due_date} ")
   
                    if response_code == 200:
                            sms_text = (
                                f"Your Acc: {account_number} is due on {due_date}.Top up KES{due_amount} & enjoy unlimited internet. M-Pesa Paybill 5515216 or Airtel Money Business Name Unified Reach."
                            
                            )
                    else:
                            sms_text = (
                                f"Your Acc: {account_number} is no due.Top up KES0.00 & enjoy unlimited internet. M-Pesa Paybill 5515216 or Airtel Money Business Name Unified Reach."
                            )


                    logging.info("📨 Initiating SMS API call...")
                    sms_config = {"message": sms_text, "next": "thank_you"}

                    sms_result, sms_next = await self.action_send_sms(
                        step_config=sms_config,
                        sid=sid,
                        lang=lang,
                        user_text="254712146256"
                    )

                    logging.info(f"✅ SMS sent: {sms_text}")
                    logging.info(f"📩 SMS API Response: {sms_result}")
                    
                except Exception as sms_err:
                    logging.error(f"❌ SMS sending failed: {sms_err}")
                if sms_next == "confirm_agent_transfer":
                    # confirm_prompt = self.steps["confirm_agent_transfer"]["prompt"]
                    confirm_prompt=f"{answer_text} {sms_result}"
                    logging.info(f"Returning confirm prompt: {confirm_prompt}")
                    return confirm_prompt, "confirm_agent_transfer"
                return answer_text, sms_next

            # If multiple accounts, ask user to choose
            readable = ", ".join([a[-4:] for a in accounts])


            # Save accounts temporarily in session state
            self.session_states[sid]["accounts"] = accounts
            msg_template = AccountsMsg.get(lang, AccountsMsg["en"])
            msg = msg_template.format(count=len(accounts), readable=readable)
            self.last_prompts[sid]=msg
            next_step = step_config.get("multi_account_next", "thank_you")
            logging.info(next_step)

            endtime=datetime.now()
            logging.info(f" :::: time taken to get billing info  {endtime-starttime}")
            return msg, next_step

        except Exception as e:
            logging.error(f"Billing info error: {e}")
            msg=api_failure.get(lang,api_failure["en"])
            self.last_prompts[sid]=msg
            return msg, "thank_you"        


    def convert_to_digits(self,user_text):
        w2d = {'zero':'0','oh':'0','one':'1','two':'2','to':'2','too':'2','three':'3',
            'four':'4','for':'4','five':'5','six':'6','seven':'7','eight':'8','ate':'8','nine':'9',    'शून्य': '0', 'zero': '0',
    'एक': '1', 'ek': '1',
    'दो': '2', 'do': '2',
    'तीन': '3', 'teen': '3',
    'चार': '4', 'chaar': '4',
    'पाँच': '5', 'पांच': '5', 'paanch': '5',
    'छह': '6', 'chhah': '6', 'cheh': '6',
    'सात': '7', 'saat': '7',
    'आठ': '8', 'aath': '8',
    'नौ': '9', 'nau': '9'
}
        mult = {'double':2,'triple':3,'quadruple':4}
        t = user_text.lower()
        tokens = re.findall(r"[a-z]+|\d+", t)
        out = []
        i = 0
        while i < len(tokens):
            if tokens[i] in mult and i+1 < len(tokens):
                nxt = tokens[i+1]
                if nxt in w2d: out.append(w2d[nxt]*mult[tokens[i]])
                elif nxt.isdigit(): out.append(nxt*mult[tokens[i]])
                i += 2
            else:
                if tokens[i] in w2d: out.append(w2d[tokens[i]])
                elif tokens[i].isdigit(): out.append(tokens[i])
                i += 1
        m = ''.join(out)
        return re.findall(r"\d+", m)[0] if re.search(r"\d+", m) else user_text
    
    async def action_choose_account(self, step_config, sid, lang, user_text):
        try:
            

            accounts = self.session_states[sid].get("accounts", [])
            user_text = self.convert_to_digits(user_text)
            chosen = next((a for a in accounts if a.endswith(user_text.strip())), None)
            logging.info(f"[{sid}] User spoke digits: {user_text}")
            logging.info(f"[{sid}] Matched account: {chosen}")

            # --- Initialize retry counter structure safely ---
            retry_count = self.session_states[sid].setdefault("retry_count", {"choose_account": 0})

            if not isinstance(retry_count, dict):
                retry_count = {"choose_account": 0}
                self.session_states[sid]["retry_count"] = retry_count

            # --- Handle invalid input ---
            if not chosen:
                retry_count["choose_account"] += 1
                logging.info(f"[{sid}] Invalid input count: {retry_count['choose_account']}")

                if retry_count["choose_account"] < int(TRY_COUNT):
                    msg = messages.get(lang, messages["en"])
                    self.last_prompts[sid]=msg
                    next_step = step_config.get("next_account", "retry_choose_account")
                else:
                    # Exceeded max retries → connect to agent
                    msg = messages.get(lang, messages["en"])
                    self.last_prompts[sid]=msg
                    next_step = "last_retry"
                    retry_count["choose_account"] = 0  # reset
                    self.session_states[sid]["step"]="last_retry"
                return msg, next_step

            # --- Valid account found ---
            retry_count["choose_account"] = 0  # reset counter on success
            details = await fetch_due_details(chosen)
            answer_text = build_billing_response(details, lang)
            self.last_prompts[sid]=answer_text
            next_step = step_config.get("next", "thank_you")
            try:
                    response_code = details.get("response_code")
                    account_number = details.get("account_no", accounts[0])
                    due_amount = details.get("amount", 0)
                    due_date =details.get("due_date","unknown date")
                    logging.info(f"response code is {response_code} account number is {account_number}  and due amount is {due_amount} and due date is {due_date} ")
   
                    if response_code == 200:
                            sms_text = (
                                f"Your Acc: {account_number} is due on {due_date}.Top up KES{due_amount} & enjoy unlimited internet. M-Pesa Paybill 5515216 or Airtel Money Business Name Unified Reach "
                            
                            )
                    else:
                            sms_text = (
                                f"Your Acc: {account_number} is no due.Top up KES0.00 & enjoy unlimited internet. M-Pesa Paybill 5515216 or Airtel Money Business Name Unified Reach"
                            )

                    logging.info("📨 Initiating SMS API call...")
                    sms_config = {"message": sms_text, "next": "thank_you"}

                    sms_result, sms_next = await self.action_send_sms(
                        step_config=sms_config,
                        sid=sid,
                        lang=lang,
                        user_text="254712146256"
                    )

                    logging.info(f"✅ SMS sent: {sms_text}")
                    logging.info(f"📩 SMS API Response: {sms_result}")
            except Exception as sms_err:
                    logging.error(f"❌ SMS sending failed: {sms_err}") 
            if sms_next == "confirm_agent_transfer":
                    # confirm_prompt = self.steps["confirm_agent_transfer"]["prompt"]
                    confirm_prompt=f"{answer_text} {sms_result}"
                    logging.info(f"Returning confirm prompt: {confirm_prompt}")
                    return confirm_prompt, "confirm_agent_transfer"
            return answer_text, sms_next

        except Exception as e:
            logging.error(f"[{sid}] Account selection error: {e}")
            msg=api_failure.get(lang,api_failure["en"])
            self.last_prompts[sid]=msg
            return msg, "thank_you"
    #  your file

    # Inside ActionHandler class
    async def action_send_sms(self, step_config, sid, lang, user_text):
        """
        Send SMS using SendSMSAPI
        - number: from session["mobile"] or step_config["number"]
        - message: from step_config["message"] or session key
        """
        try:
    

            # Get message
            message = step_config.get("message")
            if not message:
                msg_key = step_config.get("message_key")
                if msg_key:
                    message = self.session_states[sid].get(msg_key)
                if not message:
                    message = "Thank you for using our service."

            # Send SMS
            sms_api = SendSMSAPI()
            result = await sms_api.send_sms(number=254712146256, message=message)
            response = result.get("response", result)
            next_step=step_config.get("next","thank_you")
            if (response.get("ErrorCode") == 0 and response.get("Data") and response["Data"][0].get("MessageErrorCode") == 0):
                logging.info("SMS sent successfully.")
                msg = sms_success_msg.get(lang, sms_success_msg["en"])
                return msg,next_step
            else:
                logging.error(f":x: SMS Gateway Error: {result}")
                self.session_states[sid]["step"]="confirm_agent_transfer"
                msg = sms_failed_msg.get(lang, sms_failed_msg["en"])
                # confirm_prompt = ivr_flow["steps"]["confirm_agent_transfer"]["prompt"]
                confirm_prompt = self.steps["confirm_agent_transfer"]["prompt"]
                # confirm_prompt = step_config.get("prompt")
                logging.info(f"Returning confirm prompt: {confirm_prompt}")
                return confirm_prompt,"confirm_agent_transfer"

        except Exception as e:
            logging.error(f"[{sid}] send_sms_action error: {e}")
            next_step=step_config.get("next","thank_you")
            return "SMS error.", next_step
    async def action_transfer_agent(self, step_config, sid, lang, user_text):
        logging.info("call transfer action")
        
        params={"number":user_text}
        response = requests.get(GET_UUID, params=params)
        data = response.json()
        uuid = data["matches"][0]["uuid"]
        logging.info(f"get uuid : {uuid}")
        
        payload = {
            "uuid": uuid,
            "queue_name":self.session_states[sid]["previous_step"]
        } 
        responses = requests.post(CALL_TRANSFER, json=payload)
        return "connected to agent","thank_you"