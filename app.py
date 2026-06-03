import os
import logging
import requests
from flask import Flask, request, jsonify
from datetime import datetime
import pytz
import threading
import time

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "gold2024secret")
TIMEZONE = "Europe/Warsaw"

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
    try:
        r = requests.post(url, json=payload, timeout=10)
        logger.info(f"Telegram status: {r.status_code} {r.text}")
    except Exception as e:
        logger.error(f"Telegram blad: {e}")

def morning_report():
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    weekdays = {0:"Poniedzialek",1:"Wtorek",2:"Sroda",3:"Czwartek",4:"Piatek",5:"Sobota",6:"Niedziela"}
    msg = f"""PORANNY RAPORT GOLD (XAUUSD)
Data: {weekdays[now.weekday()]}, {now.strftime('%d.%m.%Y')}

SESJE (PL czas):
Azja:    02:00-09:00
Londyn:  09:00-17:00
NY Open: 14:30-17:00
NY Close: 20:00

Bot aktywny!"""
    send_telegram(msg)

def scheduler_loop():
    while True:
        try:
            tz = pytz.timezone(TIMEZONE)
            now = datetime.now(tz)
            if now.hour == 10 and now.minute == 0:
                morning_report()
                time.sleep(61)
            time.sleep(30)
        except Exception as e:
            logger.error(f"Scheduler: {e}")
            time.sleep(60)

@app.route("/", methods=["GET"])
def index():
    return jsonify({"status": "running", "bot": "XAUUSD Gold Alert"})

@app.route("/test", methods=["GET"])
def test():
    secret = request.args.get("secret")
    if secret != WEBHOOK_SECRET:
        return jsonify({"error": "unauthorized"}), 401
    send_telegram("Test OK! Bot Gold Alert dziala poprawnie!")
    return jsonify({"status": "test sent"})

@app.route("/webhook", methods=["POST"])
def webhook():
    secret = request.args.get("secret") or request.headers.get("X-Secret")
    if secret != WEBHOOK_SECRET:
        return jsonify({"error": "unauthorized"}), 401
    try:
        data = request.get_json(force=True) or {}
    except Exception:
        data = {"type": request.data.decode("utf-8", errors="ignore").strip()}
    send_telegram(f"Alert: {data}")
    return jsonify({"status": "ok"})

if __name__ == "__main__":
    t = threading.Thread(target=scheduler_loop, daemon=True)
    t.start()
    port = int(os.environ.get("PORT", 8080))
    logger.info(f"Startuje na porcie {port}")
    app.run(host="0.0.0.0", port=port)
    
