# db.py
import psycopg2
import json
def get_db_connection():
    """Returns a new connection to the PostgreSQL database"""
    conn = psycopg2.connect(
        host="localhost",
        database="voicebot",
        user="voicebotuser",
        password="root",
        port=5432
    )
    print("Connected to the database successfully")
    return conn


def insert_conversation(user_text=None, bot_text=None, audio_path=None, participant_identity=None):
    """
    Insert a conversation record dynamically.
    Only the provided fields will be inserted.
    Timestamp will use the database default (CURRENT_TIMESTAMP).
    """
    conn, cur = None, None
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        # Build dynamic SQL based on provided fields
        fields = []
        values = []
        if user_text is not None:
            fields.append("user_text")
            values.append(user_text)
        if bot_text is not None:
            fields.append("bot_text")
            values.append(bot_text)
        if audio_path is not None:
            fields.append("audio_path")
            values.append(audio_path)
        if participant_identity is not None:
            fields.append("participant_identity")
            values.append(participant_identity)

        # Use database default for timestamp; do not include it in INSERT
        sql = f"INSERT INTO conversations ({', '.join(fields)}) VALUES ({', '.join(['%s'] * len(values))})"

        cur.execute(sql, values)
        conn.commit()
        print("Record inserted successfully")

    except Exception as e:
        print(f"DB insert error: {e}")
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()

def insert_sms_log(vendor, phone_number, message, request_payload, status, api_response, http_status):
    conn, cur = None, None
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        sql = """
        INSERT INTO sms_logs (vendor, phone_number, message, request_payload, status, api_response, http_status)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
        """

        cur.execute(sql, (
            vendor,
            phone_number,
            message,
            json.dumps(request_payload),
            status,
            json.dumps(api_response),
            http_status
        ))

        conn.commit()
        print("SMS Log inserted successfully")

    except Exception as e:
        print("DB SMS Log insert error:", e)
    finally:
        if cur: cur.close()
        if conn: conn.close()

