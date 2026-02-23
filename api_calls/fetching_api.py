
from datetime import datetime
from api_calls.api_client import BillingAPIClient
import os
from dotenv import load_dotenv
import logging
from datetime import datetime
load_dotenv()
USERNAME=os.getenv("USERNAME_BILLING")
PASSWORD=os.getenv("PASSWORD_BILLING")
billing_client = BillingAPIClient(
    username=USERNAME,
    password=PASSWORD
)
def format_due_date(date_str: str) -> str:
    """
    Convert '2025-07-19T07:14:03' → '19 July 2025'
    """
    try:
        dt = datetime.fromisoformat(date_str)
        return dt.strftime("%d %B %Y")
    except Exception:
        return date_str
def clean_float(value):
    if value.is_integer():  # no decimal part
        return str(int(value))
    return str(value)
# async def fetch_billing_info(mobile: str):
#     account_no = billing_client.get_account_number(mobile)
#     due_details = billing_client.get_due_details(account_no)
#     raw_due_date = due_details["data"].get("dueDate", "unknown date")
#     formatted_due_date = format_due_date(raw_due_date)
#     return {
#         "account_no": account_no,
#         "amount" : due_details["data"].get("totalAmount", "unknown amount"),
#         "due_date" : formatted_due_date
#     }
async def fetch_billing_info(mobile: str):
    """Fetch all account numbers linked to the mobile number"""
    account_list = billing_client.get_account_numbers(mobile)
    return {"accounts": account_list}
async def fetch_due_details(account_no: str):
    """Fetch due date and amount for a specific account number"""
    starttime=datetime.now()
    due_details = billing_client.get_due_details(account_no)
    logging.info(due_details)
    if due_details["responseCode"] == 404:
        return {
        "account_no": account_no,
        "amount": None,
        "due_date": None,
        "response_code" : due_details["responseCode"] 
    }

    raw_due_date = due_details["data"].get("dueDate", "unknown date")
    formatted_due_date = format_due_date(raw_due_date)
    float_amount= due_details["data"].get("totalAmount", "unknown amount")
    format_float_amount=clean_float(float_amount)
    endtime=datetime.now()
    logging.info(f" :::: time taken to formate due details  {endtime-starttime}")
    return {
        "account_no": account_no,
        "amount": format_float_amount,
        "due_date": formatted_due_date,
        "response_code" : due_details["responseCode"] 
    }

