import httpx
import logging
import json
import os
from dotenv import load_dotenv

# from db import insert_sms_log      # <-- from your db file

load_dotenv()

class SendSMSAPI:

    def __init__(self):
        self.sms_url = os.getenv("SMS_URL")
        self.api_key = os.getenv("SMS_API_KEY")
        self.client_id = os.getenv("SMS_CLIENT_ID")
        self.access_key = os.getenv("SMS_ACCESS_KEY")
        self.sender_id = os.getenv("SMS_SENDER_ID")

        self.vendor = "ONFON"   # static for now, can be changed later

    def log_sms(self, number, message, payload, status, result, http_status):
        """save into db"""
        # insert_sms_log(
        #     vendor=self.vendor,
        #     phone_number=number,
        #     message=message,
        #     request_payload=payload,
        #     status=status,
        #     api_response=result,
        #     http_status=http_status
        # )

    async def send_sms(self, number: str, message: str):
        """
        Send SMS and log results to DB (postgres).
        """

        payload = {
            "SenderId": self.sender_id,
            "IsUnicode": False,
            "IsFlash": False,
            "ScheduleDateTime": None,
            "MessageParameters": [
                {
                    "Number": str(number).replace("+", ""),
                    "Text": message
                }
            ],
            "ApiKey": self.api_key,
            "ClientId": self.client_id
        }

        headers = {
            "Content-Type": "application/json",
            "AccessKey": self.access_key
        }

        logging.info(f"📤 Sending SMS payload: {json.dumps(payload)}")

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(self.sms_url, json=payload, headers=headers)

            http_status = response.status_code
            result = response.json()

            # Determine status correctly
            data_level = result["Data"][0] if isinstance(result.get("Data"), list) and result["Data"] else {}

            if result.get("ErrorCode") == 0 and data_level.get("MessageErrorCode") == 0:
                status = "success"
            else:
                status = "gateway_error"

            # save log
            self.log_sms(number, message, payload, status, result, http_status)

            return {"status": status, "response": result}

        except httpx.HTTPStatusError as e:
            self.log_sms(number, message, payload, "http_error", e.response.text, e.response.status_code)
            return {"status": "error", "message": e.response.text}

        except Exception as e:
            self.log_sms(number, message, payload, "exception", str(e), None)
            return {"status": "error", "message": str(e)}
