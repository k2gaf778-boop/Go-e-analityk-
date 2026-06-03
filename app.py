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
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        logger.error("Brak TELEGRAM_TOKEN lub TELEGRAM_CHAT_ID!")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        r = requests.post(url, json=payload, timeout=10)
        r.raise_for_status()
        logger.info("Telegram: wiadomosc wyslana OK")
    except Exception as e:
        logger.error(f"Telegram blad: {e}")

def get_forex_news():
    try:
        import urllib.request
        from html.parser import HTMLParser
        url = "https://www.forexfactory.com/calendar"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        if "Non-Farm" in html or "NFP" in html:
            return "🔴 Uwaga: Możliwe High Impact newsy dziś! Sprawdź Forex Factory."
        return "🟢 Brak danych FF (sprawdź ręcznie)"
    except Exception as e:
        return f"⚠️ FF niedostępne: {e}"

def morning_report():
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    today_str = now.strftime("%d.%m.%Y")
    weekdays = {0:"Poniedziałek",1:"Wtorek",2:"Środa",3:"Czwartek",4:"Piątek",5:"Sobota",6:"Niedziela"}
    weekday = weekdays[now.weekday()]
    ff_info = get_forex_news()

    msg = f"""🌅 <b>PORANNY RAPORT GOLD (XAUUSD)</b>
📅 {weekday}, {today_str}

{ff_info}

📊 <b>SESJE DZIŚ (PL czas):</b>
  🌏 Azja:    02:00 – 09:00
  🇬🇧 Londyn:  09:00 – 17:00
  🇺🇸 NY Open: 14:30 – 17:00 ← Kill Zone
  🇺🇸 NY Close: 20:00

⚡ Bot aktywny — czekam na sygnały z TradingView
──────────────────────"""
    send_telegram(msg)

def scheduler_loop():
    """Prosty scheduler bez bibliotek zewnętrznych."""
    while True:
        try:
            tz = pytz.timezone(TIMEZONE)
            now = datetime.now(tz)
            if now.hour == 10 and now.minute == 0:
                morning_report()
                time.sleep(61)  # czekaj minutę żeby nie wysłać dwa razy
            time.sleep(30)
        except Exception as e:
            logger.error(f"Scheduler blad: {e}")
            time.sleep(60)

ALERT_MAP = {
    "BOS_BULL":      ("📈", "BREAK OF STRUCTURE", "Bullish"),
    "BOS_BEAR":      ("📉", "BREAK OF STRUCTURE", "Bearish"),
    "CHOCH_BULL":    ("🔄", "CHoCH — Zmiana charakteru", "Bullish"),
    "CHOCH_BEAR":    ("🔄", "CHoCH — Zmiana charakteru", "Bearish"),
    "FVG_BULL":      ("⚡", "FAIR VALUE GAP", "Bullish"),
    "FVG_BEAR":      ("⚡", "FAIR VALUE GAP", "Bearish"),
    "OB_BULL":       ("🟩", "ORDER BLOCK", "Bullish"),
    "OB_BEAR":       ("🟥", "ORDER BLOCK", "Bearish"),
    "LIQ_HIGH":      ("💧", "LIQUIDITY SWEEP", "Buy-side"),
    "LIQ_LOW":       ("💧", "LIQUIDITY SWEEP", "Sell-side"),
    "PRICE_REACTION":("🎯", "REAKCJA CENY NA OB", ""),
}

def format_alert(data):
    alert_type = str(data.get("type", "UNKNOWN")).upper()
    price = data.get("price", "?")
    tf = data.get("tf", "?")
    extra = data.get("extra", "")
    emoji, label, direction = ALERT_MAP.get(alert_type, ("🔔", alert_type, ""))
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz).strftime("%H:%M:%S")
    lines = [
        f"{emoji} <b>XAUUSD — {label}</b>",
        f"🕐 {now} | TF: <b>{tf}</b>",
        f"💰 Cena: <b>{price}</b>",
    ]
    if direction:
        de = "🟢" if "bull" in direction.lower() or "buy" in direction.lower() else "🔴"
        lines.append(f"{de} Kierunek: <b>{direction}</b>")
    if extra:
        lines.append(f"📝 {extra}")
    lines.append("──────────────────────")
    lines.append("⚠️ <i>Nie jest poradą inwestycyjną.</i>")
    return "\n".join(lines)

@app.route("/", methods=["GET"])
def index():
    tz = pytz.timezone(TIMEZONE)
    return jsonify({"status": "running", "time": datetime.now(tz).isoformat()})

@app.route("/test", methods=["GET"])
def test():
    secret = request.args.get("secret")
    if secret != WEBHOOK_SECRET:
        return jsonify({"error": "unauthorized"}), 401
    send_telegram("✅ <b>Test OK!</b>\nBot Gold Alert działa poprawnie 🟢")
    return jsonify({"status": "test sent"})

@app.route("/morning-test", methods=["GET"])
def morning_test():
    secret = request.args.get("secret")
    if secret != WEBHOOK_SECRET:
        return jsonify({"error": "unauthorized"}), 401
    morning_report()
    return jsonify({"status": "morning report sent"})

@app.route("/webhook", methods=["POST"])
def webhook():
    secret = request.args.get("secret") or request.headers.get("X-Secret")
    if secret != WEBHOOK_SECRET:
        return jsonify({"error": "unauthorized"}), 401
    try:
        data = request.get_json(force=True) or {}
    except Exception:
        raw = request.data.decode("utf-8", errors="ignore").strip()
        data = {"type": raw, "price": "?", "tf": "?"}
    logger.info(f"Webhook: {data}")
    send_telegram(format_alert(data))
    return jsonify({"status": "ok"})

if __name__ == "__main__":
    t = threading.Thread(target=scheduler_loop, daemon=True)
    t.start()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
