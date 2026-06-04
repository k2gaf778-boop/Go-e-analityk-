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
        logger.info(f"Telegram: {r.status_code}")
    except Exception as e:
        logger.error(f"Telegram blad: {e}")

def morning_report():
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    weekdays = {0:"Poniedzialek",1:"Wtorek",2:"Sroda",3:"Czwartek",4:"Piatek",5:"Sobota",6:"Niedziela"}
    msg = f"PORANNY RAPORT GOLD\n{weekdays[now.weekday()]} {now.strftime('%d.%m.%Y')}\n\nSesje PL:\nAzja 02-09\nLondyn 09-17\nNY 14:30-20:00\n\nBot aktywny!"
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
    return "Gold Alert Bot dziala!", 200

@app.route("/test", methods=["GET"])
def test():
    secret = request.args.get("secret")
    if secret != WEBHOOK_SECRET:
        return "unauthorized", 401
    send_telegram("Test OK! Bot Gold Alert dziala!")
    return "OK", 200

@app.route("/webhook", methods=["POST"])
def webhook():
    secret = request.args.get("secret") or request.headers.get("X-Secret")
    if secret != WEBHOOK_SECRET:
        return "unauthorized", 401
    try:
        data = request.get_json(force=True) or {}
    except Exception:
        data = {"raw": request.data.decode("utf-8", errors="ignore")}
    send_telegram(f"Alert XAUUSD: {data}")
    return "OK", 200

if __name__ == "__main__":
    threading.Thread(target=scheduler_loop, daemon=True).start()
    port = int(os.environ.get("PORT", 3000))
logger.info(f"Startuje na porcie: {port}")
app.run(host="0.0.0.0", port=port)

    logger.info(f"Port: {port}")
    app.run(host="0.0.0.0", port=port, debug=False)
    
