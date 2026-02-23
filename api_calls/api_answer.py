def build_billing_response(billing_data: dict, lang: str) -> str:
    acct = billing_data["account_no"]
    due = billing_data["due_date"]
    amt = billing_data["amount"]
    if due == None and amt == None:
            if lang == "hi":
                return f"आपका खाता नंबर {acct} है। अंतिम तिथि {due} है और देय राशि {amt} रुपये है।"
            elif lang == "en":
                return f"there is no due date or due amount for account {acct}"
            elif lang == "sw":
                return f"Nambari yako ya akaunti ni {acct}. Tarehe ya mwisho ya malipo ni {due} na kiasi cha kulipa ni {amt}."
            elif lang == "ar":
                return f"رقم حسابك هو {acct}. تاريخ الاستحقاق هو {due} والمبلغ المستحق هو {amt}."
            elif lang == "gu":
                return f"તમારું ખાતા નંબર {acct} છે. આ ખાતામાં કોઈ બાકી રકમ અથવા ચુકવણીની તારીખ નથી."
            else:
                return f"Account: {acct}, Due date: {due}, Amount: {amt}"
    else:


        if lang == "hi":
            return f"आपका खाता नंबर {acct} है। अंतिम तिथि {due} है और देय राशि {amt} रुपये है।"
        elif lang == "en":
            return f"Your account number is {acct}. The due date is {due} and the outstanding amount is {amt} rupees."
        elif lang == "sw":
            return f"Nambari yako ya akaunti ni {acct}. Tarehe ya mwisho ya malipo ni {due} na kiasi cha kulipa ni {amt}."
        elif lang == "ar":
            return f"رقم حسابك هو {acct}. تاريخ الاستحقاق هو {due} والمبلغ المستحق هو {amt}."
        elif lang == "gu":
            return f"તમારું ખાતા નંબર {acct} છે. ચુકવણીની અંતિમ તારીખ {due} છે અને બાકી રકમ {amt} રૂપિયા છે."
        else:
            return f"Account: {acct}, Due date: {due}, Amount: {amt}"
