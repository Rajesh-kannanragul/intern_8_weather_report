"""
Weather agent: fixed coordinates -> Open-Meteo -> Groq -> Gmail report.

Install:  pip install requests tzdata
Run:      python weather_agent.py              (menu)
          python weather_agent.py --schedule   (start the daily timer directly)

Secrets are read from environment variables, or asked for at start-up:
GROQ_API_KEY, GMAIL_ADDRESS, GMAIL_APP_PASSWORD, REPORT_RECEIVER
"""

import json
import os
import smtplib
import sys
import time
from datetime import datetime, timedelta
from email.message import EmailMessage
from getpass import getpass
from html import escape
from zoneinfo import ZoneInfo

import requests

# ---------------------------------------------------------------- settings
LATITUDE = 11.0168          # replace with your exact spot
LONGITUDE = 76.9558
TIMEZONE = "Asia/Kolkata"
SEND_TIMES = ["06:30"]      # 24-hour clock, add more if needed: ["06:30", "17:00"]
PREPARE_SECONDS = 90        # start collecting data this long before send time
LATE_LIMIT_MINUTES = 15     # skip a run if the machine woke up later than this

# Tried in this order. Each one is tested against your account before use.
GROQ_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
GROQ_URL = "https://api.groq.com/openai/v1"

WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog", 51: "Light drizzle", 53: "Drizzle",
    55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain",
    67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow",
    77: "Snow grains", 80: "Light showers", 81: "Showers",
    82: "Violent showers", 85: "Snow showers", 86: "Snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail",
    99: "Thunderstorm with hail",
}

config = {}


def log(message):
    print(f"[{datetime.now():%H:%M:%S}] {message}")


def load_secrets():
    fields = [
        ("GROQ_API_KEY", "Groq API key", True),
        ("GMAIL_ADDRESS", "Your Gmail address", False),
        ("GMAIL_APP_PASSWORD", "Gmail app password", True),
        ("REPORT_RECEIVER", "Receiver email", False),
    ]
    for key, label, hidden in fields:
        value = os.getenv(key, "").strip()
        while not value:
            value = (getpass if hidden else input)(f"{label}: ").strip()
        config[key] = value


def request_json(method, url, attempts=3, **kwargs):
    for attempt in range(1, attempts + 1):
        try:
            response = requests.request(method, url, timeout=30, **kwargs)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as error:
            if attempt == attempts:
                raise
            log(f"Request failed ({error}). Retrying...")
            time.sleep(3 * attempt)


# ---------------------------------------------------------------- data
def place_name():
    try:
        data = request_json(
            "GET", "https://nominatim.openstreetmap.org/reverse",
            params={"lat": LATITUDE, "lon": LONGITUDE, "format": "jsonv2", "zoom": 16},
            headers={"User-Agent": "personal-weather-agent/1.0"},
        )
        return data.get("display_name") or f"{LATITUDE}, {LONGITUDE}"
    except (requests.RequestException, ValueError):
        return f"{LATITUDE}, {LONGITUDE}"


def fetch_weather():
    measures = "temperature_2m,precipitation,weather_code,wind_speed_10m"
    data = request_json(
        "GET", "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "timezone": TIMEZONE,
            "forecast_days": 2,
            "current": measures + ",apparent_temperature,relative_humidity_2m",
            "hourly": measures + ",precipitation_probability",
        },
    )
    now = data["current"]
    hourly = data["hourly"]
    start = next(i for i, t in enumerate(hourly["time"]) if t[:13] >= now["time"][:13])

    hours = []
    for i in range(start, min(start + 12, len(hourly["time"]))):
        hours.append({
            "time": hourly["time"][i][11:16],
            "sky": WEATHER_CODES.get(hourly["weather_code"][i], "Unknown"),
            "temp": hourly["temperature_2m"][i],
            "rain_chance": hourly["precipitation_probability"][i] or 0,
            "rain_mm": hourly["precipitation"][i] or 0,
            "wind": hourly["wind_speed_10m"][i],
        })

    current = {
        "Condition": WEATHER_CODES.get(now["weather_code"], "Unknown"),
        "Temperature": f"{now['temperature_2m']} °C",
        "Feels like": f"{now['apparent_temperature']} °C",
        "Humidity": f"{now['relative_humidity_2m']} %",
        "Rain now": f"{now['precipitation']} mm",
        "Wind": f"{now['wind_speed_10m']} km/h",
    }
    return {"observed": now["time"].replace("T", " "), "current": current, "hours": hours}


# ---------------------------------------------------------------- Groq
def groq_headers():
    return {"Authorization": f"Bearer {config['GROQ_API_KEY']}"}


def ask_model(model, prompt):
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "max_completion_tokens": 2000,
        "response_format": {"type": "json_object"},
    }
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    data = request_json("POST", f"{GROQ_URL}/chat/completions",
                        attempts=2, headers=groq_headers(), json=body)
    return json.loads(data["choices"][0]["message"]["content"])


def check_models():
    try:
        listed = request_json("GET", f"{GROQ_URL}/models", headers=groq_headers())
    except (requests.RequestException, ValueError) as error:
        log(f"Could not reach Groq: {error}")
        return []
    available = {item["id"] for item in listed["data"]}

    working = []
    for model in GROQ_MODELS:
        if model not in available:
            log(f"{model:<24} not listed for this key")
            continue
        try:
            ask_model(model, 'Reply with this JSON only: {"ok": true}')
            working.append(model)
            log(f"{model:<24} working")
        except (requests.RequestException, ValueError, KeyError) as error:
            log(f"{model:<24} failed: {error}")
    return working


def rule_based_advice(weather):
    chance = max(h["rain_chance"] for h in weather["hours"])
    wet = chance >= 40
    return {
        "summary": f"Highest rain chance in the next 12 hours is {chance}%.",
        "umbrella": "Carry an umbrella." if wet else "An umbrella is unlikely to be needed.",
        "vehicle": "Prefer the car." if wet else "Bike is reasonable.",
        "clothing": "Dress for the temperatures in the forecast table.",
        "tips": ["AI advice was unavailable, so this is a basic rule-based summary."],
    }


def get_advice(weather, models):
    prompt = (
        "You are a practical travel assistant. Using only the weather data below, "
        "advise someone about going out in the next 12 hours. Return JSON with keys "
        "summary, umbrella, vehicle (car or bike, with the reason), clothing "
        "(each a short plain sentence) and tips (list of up to 3 short strings). "
        "Mention times when they matter. No emojis. Do not invent data such as "
        "traffic or air quality.\n\n" + json.dumps(weather)
    )
    for model in models:
        try:
            advice = ask_model(model, prompt)
            if all(advice.get(k) for k in ("summary", "umbrella", "vehicle", "clothing")):
                log(f"Advice generated by {model}")
                return advice
            log(f"{model} returned an incomplete answer")
        except (requests.RequestException, ValueError, KeyError, AttributeError) as error:
            log(f"{model} failed: {error}")
    log("Using rule-based advice")
    return rule_based_advice(weather)


# ---------------------------------------------------------------- report
CELL = "padding:8px 10px;border:1px solid #d9dde1;text-align:left;vertical-align:top;"
HEAD = CELL + "background:#f1f3f5;font-weight:600;"


def table(rows, header=None):
    out = '<table style="border-collapse:collapse;width:100%;margin:0 0 20px;">'
    if header:
        out += "<tr>" + "".join(f'<th style="{HEAD}">{escape(h)}</th>' for h in header) + "</tr>"
    for row in rows:
        out += "<tr>" + "".join(f'<td style="{CELL}">{escape(str(v))}</td>' for v in row) + "</tr>"
    return out + "</table>"


def heading(text):
    return f'<h3 style="font-size:15px;margin:0 0 8px;color:#33414e;">{text}</h3>'


def build_report(place, weather, advice):
    plan = [
        ("Summary", advice["summary"]),
        ("Umbrella", advice["umbrella"]),
        ("Car or bike", advice["vehicle"]),
        ("Clothing", advice["clothing"]),
    ]
    tips = advice.get("tips") or []
    if isinstance(tips, str):
        tips = [tips]
    plan += [("Note", tip) for tip in tips[:3]]

    forecast = [
        (h["time"], h["sky"], f"{h['temp']} °C",
         f"{h['rain_chance']}% / {h['rain_mm']} mm", f"{h['wind']} km/h")
        for h in weather["hours"]
    ]

    page = (
        '<div style="font-family:Arial,sans-serif;font-size:14px;color:#2b2f33;'
        'background:#ffffff;max-width:640px;margin:auto;padding:16px;">'
        '<h2 style="font-size:19px;margin:0 0 4px;">Weather and travel report</h2>'
        f'<p style="color:#66707a;margin:0 0 20px;">{escape(place)}<br>'
        f'Data time: {weather["observed"]} ({TIMEZONE})</p>'
        + heading("Before you leave") + table(plan)
        + heading("Current conditions") + table(weather["current"].items())
        + heading("Next 12 hours")
        + table(forecast, ["Time", "Sky", "Temp", "Rain", "Wind"])
        + '<p style="font-size:12px;color:#66707a;">Weather: Open-Meteo.com. '
        "Location: OpenStreetMap contributors.</p></div>"
    )

    lines = ["WEATHER AND TRAVEL REPORT", place, f"Data time: {weather['observed']}", ""]
    lines += [f"{name:<12} {value}" for name, value in plan]
    lines.append("")
    lines += [f"{name:<12} {value}" for name, value in weather["current"].items()]
    lines += ["", f"{'Time':<7}{'Sky':<24}{'Temp':<9}{'Rain':<14}Wind"]
    lines += [f"{a:<7}{b:<24}{c:<9}{d:<14}{e}" for a, b, c, d, e in forecast]
    return "\n".join(lines), page


def create_report(models):
    log("Fetching weather...")
    weather = fetch_weather()
    log("Asking Groq for advice...")
    advice = get_advice(weather, models)
    return build_report(place_name(), weather, advice)


def send_mail(text, page):
    message = EmailMessage()
    message["Subject"] = f"Weather report - {datetime.now(ZoneInfo(TIMEZONE)):%d %b %Y, %H:%M}"
    message["From"] = config["GMAIL_ADDRESS"]
    message["To"] = config["REPORT_RECEIVER"]
    message.set_content(text)
    message.add_alternative(page, subtype="html")

    for attempt in range(1, 4):
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
                server.login(config["GMAIL_ADDRESS"],
                             config["GMAIL_APP_PASSWORD"].replace(" ", ""))
                server.send_message(message)
            log(f"Mail sent to {config['REPORT_RECEIVER']}")
            return
        except smtplib.SMTPAuthenticationError:
            log("Gmail rejected the login. Check the address and app password.")
            return
        except (smtplib.SMTPException, OSError) as error:
            log(f"Send attempt {attempt} failed: {error}")
            time.sleep(5 * attempt)
    log("Mail was not sent.")


# ---------------------------------------------------------------- scheduler
def next_run():
    now = datetime.now(ZoneInfo(TIMEZONE))
    candidates = []
    for value in SEND_TIMES:
        hour, minute = map(int, value.split(":"))
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        candidates.append(target)
    return min(candidates)


def wait_until(target):
    # Short sleeps keep the timing accurate even after the computer suspends.
    while True:
        remaining = (target - datetime.now(target.tzinfo)).total_seconds()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 1 if remaining < 60 else 30))


def run_scheduler(models):
    log("Scheduler started. Keep this window open. Ctrl+C to stop.")
    while True:
        target = next_run()
        log(f"Next mail: {target:%d %b %Y, %H:%M:%S}")
        wait_until(target - timedelta(seconds=PREPARE_SECONDS))
        try:
            report = create_report(models or check_models())
            wait_until(target)
            late = datetime.now(target.tzinfo) - target
            if late > timedelta(minutes=LATE_LIMIT_MINUTES):
                log("Run missed by too long, skipping it.")
                continue
            send_mail(*report)
        except Exception as error:  # one bad run must not stop the agent
            log(f"Run failed: {error}")
            wait_until(target)


# ---------------------------------------------------------------- console
def main():
    print("\nWEATHER AGENT")
    print(f"Location {LATITUDE}, {LONGITUDE} | Daily at {', '.join(SEND_TIMES)} {TIMEZONE}\n")
    load_secrets()
    log("Checking Groq models...")
    models = check_models()

    if "--schedule" in sys.argv:
        run_scheduler(models)

    while True:
        print("\n  1. Preview report\n  2. Send report now\n  3. Start scheduler"
              "\n  4. Recheck models\n  5. Exit")
        choice = input("Choose 1-5: ").strip()
        try:
            if choice == "1":
                print("\n" + create_report(models)[0])
            elif choice == "2":
                text, page = create_report(models)
                print("\n" + text + "\n")
                if input("Send this mail? (y/n): ").strip().lower() == "y":
                    send_mail(text, page)
            elif choice == "3":
                run_scheduler(models)
            elif choice == "4":
                models = check_models()
            elif choice == "5":
                return
            else:
                print("Please enter a number from 1 to 5.")
        except KeyboardInterrupt:
            print()
            log("Stopped. Back to menu.")
        except Exception as error:
            log(f"Something went wrong: {error}")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye.")
