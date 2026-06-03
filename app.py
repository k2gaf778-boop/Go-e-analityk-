import os
import json
import logging
import requests
from flask import Flask, request, jsonify
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime, date
import pytz
import re
from bs4 import BeautifulSoup

# ──────────────────────────────────────────────
#  CONFIG  (ustaw przez zmienne środowiskowe na Render)
# ──────────────────────────────────────────────
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "WSTAW_TOKEN_BOTA")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "WSTAW_CHAT_ID")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "gold2024secret")
TIMEZONE = "Europe/Warsaw"

# ──────────────────────────────────────────────
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
scheduler = BackgroundScheduler(timezone=TIMEZONE)


# ══════════════════════════════════════════════
#  TELEGRAM
# ══════════════════════════════════════════════
def send_telegram(message: str):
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
        logger.info("Telegram: wiadomość wysłana")
    except Exception as e:
        logger.error(f"Telegram błąd: {e}")


# ══════════════════════════════════════════════
#  FOREX FACTORY SCRAPER
# ══════════════════════════════════════════════
def get_forex_factory_news() -> dict:
    """Pobiera dzisiejsze newsy i bank holidays z Forex Factory."""
    today = date.today()
    url = "https://www.forexfactory.com/calendar"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }

    result = {"high_impact": [], "medium_impact": [], "bank_holidays": [], "error": None}

    try:
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Szukamy wierszy kalendarza
        rows = soup.select("tr.calendar__row")
        if not rows:
            rows = soup.select("tr[data-eventid]")

        current_date_str = ""
        for row in rows:
            # Wyciągnij datę z wiersza (jeśli jest)
            date_cell = row.select_one("td.calendar__date")
            if date_cell and date_cell.get_text(strip=True):
                current_date_str = date_cell.get_text(strip=True)

            # Sprawdź impact
            impact_el = row.select_one("td.calendar__impact span")
            if not impact_el:
                continue

            impact_class = " ".join(impact_el.get("class", []))
            currency_el = row.select_one("td.calendar__currency")
            event_el = row.select_one("td.calendar__event")
            time_el = row.select_one("td.calendar__time")

            if not event_el:
                continue

            currency = currency_el.get_text(strip=True) if currency_el else ""
            event_name = event_el.get_text(strip=True)
            event_time = time_el.get_text(strip=True) if time_el else "All Day"

            # Bank holidays
            if "holiday" in event_name.lower() or "bank holiday" in event_name.lower():
                result["bank_holidays"].append(f"🏦 {currency} — {event_name}")
                continue

            # High impact (czerwony)
            if "high" in impact_class or "red" in impact_class:
                result["high_impact"].append(
                    {"time": event_time, "currency": currency, "event": event_name}
                )
            # Medium impact (pomarańczowy)
            elif "medium" in impact_class or "orange" in impact_class:
                result["medium_impact"].append(
                    {"time": event_time, "currency": currency, "event": event_name}
                )

    except Exception as e:
        logger.error(f"FF scraper błąd: {e}")
        result["error"] = str(e)

    return result


# ══════════════════════════════════════════════
#  PORANNY RAPORT (10:00)
# ══════════════════════════════════════════════
def morning_report():
    logger.info("Generuję poranny raport...")
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    today_str = now.strftime("%d.%m.%Y")
    weekday = now.strftime("%A")

    weekdays_pl = {
        "Monday": "Poniedziałek", "Tuesday": "Wtorek", "Wednesday": "Środa",
        "Thursday": "Czwartek", "Friday": "Piątek", "Saturday": "Sobota", "Sunday": "Niedziela"
    }
    weekday_pl = weekdays_pl.get(weekday, weekday)

    # Forex Factory
    ff = get_forex_factory_news()

    # Buduj wiadomość
    lines = [
        f"🌅 <b>PORANNY RAPORT GOLD (XAUUSD)</b>",
        f"📅 {weekday_pl}, {today_str}",
        "",
    ]

    # Weekend ostrzeżenie
    if weekday in ("Saturday", "Sunday"):
        lines.append("⚠️ <b>WEEKEND</b> — rynek zamknięty lub niska płynność!\n")

    # Bank Holidays
    if ff["bank_holidays"]:
        lines.append("🏦 <b>BANK HOLIDAYS DZIŚ:</b>")
        for h in ff["bank_holidays"]:
            lines.append(f"  {h}")
        lines.append("")

    # High impact newsy
    if ff["high_impact"]:
        lines.append("🔴 <b>HIGH IMPACT NEWS DZIŚ:</b>")
        for n in ff["high_impact"]:
            lines.append(f"  ⏰ {n['time']} | {n['currency']} | {n['event']}")
        lines.append("")
    else:
        lines.append("🟢 <b>Brak High Impact newsów dziś</b>\n")

    # Medium impact
    if ff["medium_impact"]:
        lines.append("🟠 <b>MEDIUM IMPACT NEWS:</b>")
        for n in ff["medium_impact"][:5]:  # max 5
            lines.append(f"  ⏰ {n['time']} | {n['currency']} | {n['event']}")
        lines.append("")

    if ff["error"]:
        lines.append(f"⚠️ Nie udało się pobrać FF: {ff['error']}\n")

    # Przypomnienia ICT
    lines += [
        "──────────────────────",
        "📊 <b>SESJE DZIŚ (PL czas):</b>",
        "  🌏 Azja:    02:00 – 09:00",
        "  🇬🇧 Londyn:  09:00 – 17:00",
        "  🇺🇸 NY Open: 14:30 – 17:00  ← Kill Zone",
        "  🇺🇸 NY Close: 20:00",
        "",
        "⚡ Bot aktywny — czekam na sygnały z TradingView",
        "──────────────────────",
    ]

    send_telegram("\n".join(lines))


# ══════════════════════════════════════════════
#  WEBHOOK — odbiera alerty z TradingView
# ══════════════════════════════════════════════
ALERT_EMOJIS = {
    "BOS_BULL":     ("📈", "BREAK OF STRUCTURE", "Bullish"),
    "BOS_BEAR":     ("📉", "BREAK OF STRUCTURE", "Bearish"),
    "CHOCH_BULL":   ("🔄", "CHoCH — Change of Character", "Bullish"),
    "CHOCH_BEAR":   ("🔄", "CHoCH — Change of Character", "Bearish"),
    "FVG_BULL":     ("⚡", "FAIR VALUE GAP", "Bullish"),
    "FVG_BEAR":     ("⚡", "FAIR VALUE GAP", "Bearish"),
    "OB_BULL":      ("🟩", "ORDER BLOCK", "Bullish"),
    "OB_BEAR":      ("🟥", "ORDER BLOCK", "Bearish"),
    "LIQ_HIGH":     ("💧", "LIQUIDITY SWEEP", "Buy-side (wicks above)"),
    "LIQ_LOW":      ("💧", "LIQUIDITY SWEEP", "Sell-side (wicks below)"),
    "PRICE_REACTION":("🎯", "PRICE REACTION", ""),
}

def format_alert(data: dict) -> str:
    alert_type = data.get("type", "UNKNOWN").upper()
    price = data.get("price", "?")
    timeframe = data.get("tf", "?")
    extra = data.get("extra", "")

    emoji, label, direction = ALERT_EMOJIS.get(
        alert_type, ("🔔", alert_type.replace("_", " "), "")
    )

    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz).strftime("%H:%M:%S")

    lines = [
        f"{emoji} <b>XAUUSD — {label}</b>",
        f"🕐 {now} | TF: <b>{timeframe}</b>",
        f"💰 Cena: <b>{price}</b>",
    ]
    if direction:
        dir_emoji = "🟢" if "bull" in direction.lower() or "buy" in direction.lower() else "🔴"
        lines.append(f"{dir_emoji} Kierunek: <b>{direction}</b>")
    if extra:
        lines.append(f"📝 {extra}")

    lines.append("──────────────────────")
    lines.append("⚠️ <i>Nie jest poradą inwestycyjną. DYOR.</i>")

    return "\n".join(lines)


@app.route("/webhook", methods=["POST"])
def webhook():
    # Weryfikacja sekretu
    secret = request.args.get("secret") or request.headers.get("X-Secret")
    if secret != WEBHOOK_SECRET:
        logger.warning("Webhook: nieprawidłowy sekret")
        return jsonify({"error": "unauthorized"}), 401

    try:
        data = request.get_json(force=True)
    except Exception:
        raw = request.data.decode("utf-8", errors="ignore")
        # TradingView może wysyłać plain text, próbujemy sparsować
        data = {"type": raw.strip(), "price": "?", "tf": "?"}

    logger.info(f"Webhook otrzymany: {data}")
    message = format_alert(data)
    send_telegram(message)
    return jsonify({"status": "ok"}), 200


# ══════════════════════════════════════════════
#  HEALTH CHECK
# ══════════════════════════════════════════════
@app.route("/", methods=["GET"])
def index():
    return jsonify({
        "status": "running",
        "bot": "XAUUSD Alert Bot",
        "time": datetime.now(pytz.timezone(TIMEZONE)).isoformat(),
    })


@app.route("/test", methods=["GET"])
def test_message():
    """Endpoint do testowania — wyślij testową wiadomość na Telegram."""
    secret = request.args.get("secret")
    if secret != WEBHOOK_SECRET:
        return jsonify({"error": "unauthorized"}), 401
    send_telegram("✅ <b>Test OK!</b>\nBot działa poprawnie 🟢")
    return jsonify({"status": "test sent"})


@app.route("/morning-test", methods=["GET"])
def morning_test():
    """Ręczne wywołanie porannego raportu."""
    secret = request.args.get("secret")
    if secret != WEBHOOK_SECRET:
        return jsonify({"error": "unauthorized"}), 401
    morning_report()
    return jsonify({"status": "morning report sent"})


# ══════════════════════════════════════════════
#  START
# ══════════════════════════════════════════════
if __name__ == "__main__":
    # Scheduler — poranny raport 10:00 PL czas
    scheduler.add_job(
        morning_report,
        CronTrigger(hour=10, minute=0, timezone=TIMEZONE),
        id="morning_report",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler uruchomiony — raport o 10:00 PL")

    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
