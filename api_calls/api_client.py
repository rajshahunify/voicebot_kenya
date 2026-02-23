import requests
import urllib3
import os
import logging
from dotenv import load_dotenv
from datetime import datetime
# Suppress warnings for self-signed SSL certificates
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv()
LOGIN_URL= os.getenv("LOGIN_URL")
ACCOUNT_NO_URL=os.getenv("ACCOUNT_NO_URL")
DUE_DETAILS_URL=os.getenv("DUE_DETAILS_URL")
TOKEN_FILE= os.getenv("TOKEN_FILE")

logger=logging.getLogger("send_sms")
class BillingAPIClient:
    def __init__(self, username: str, password: str, otp: str = ""):
        self.username = username
        self.password = password
        self.otp = otp
        self.token = None


    def get_token(self, token_file: str = None) -> str:
        """Read access token from file or environment variable"""
        token_file = TOKEN_FILE
        try:
            starttime=datetime.now()
            with open(token_file, "r") as f:
                token = f.read().strip()

            if not token:
                raise ValueError("Token file is empty.")

            self.token = token
            endtime=datetime.now()
            logging.info(f" :::: time taken to read token from file  {endtime-starttime}")
            return token

        except FileNotFoundError:
            raise RuntimeError(f"Token file not found: {token_file}")
        except Exception as e:
            raise RuntimeError(f"Error reading token file: {e}")

    def get_account_numbers(self, mobile: str) -> str:
        """Fetch account number using mobile number"""
        if not self.token:
            self.get_token()

        url = ACCOUNT_NO_URL
        headers = {"Authorization": f"Bearer {self.token}"}
        payload = {
            "filters": [
                {
                    "filterDataType": "",
                    "filterValue": mobile,
                    "filterColumn": "mobile",
                    "filterOperator": "equalto",
                    "filterCondition": "and"
                }
            ],
            "page": 1,
            "pageSize": 20
        }
        try:
            starttime=datetime.now()
            response = requests.post(url, json=payload, headers=headers, verify=False)
            response.raise_for_status()
            data = response.json()
            customer_list = data.get("customerList", [])
            if not customer_list:
                raise ValueError(f"No accounts found for mobile {mobile}: {data}")
            endtime=datetime.now()
            logging.info(f" :::: time taken to get account numbers  {endtime-starttime}")
            return [c.get("acctno") for c in customer_list if c.get("acctno")]
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Error in get_account_number: {e}")

    def get_due_details(self, account_number: str) -> dict:
        """Fetch due date and payment details using account number"""
        if not self.token:
            self.get_token()

        url = DUE_DETAILS_URL
        headers = {"Authorization": f"Bearer {self.token}"}
        params = {"acctno": account_number}
        try:
            # starttime=datetime.now()
            response = requests.get(url, headers=headers, params=params, verify=False)
            if response.status_code == 404:
                return response.json()
            else:
                response.raise_for_status()
            # endtime=datetime.now()
            # logging.info(f" :::: time taken to get due details  {endtime-starttime}")
            return response.json()
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Error in get_due_details: {e}")
   