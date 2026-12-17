<<<<<<< HEAD
# Weather Agent

## Setup
1. Get API keys from console.groq.com and currentsapi.services, and a Gmail app password.
2. Create a private GitHub repository and push these files, including `.github`, to the default branch.
3. In Settings > Secrets and variables > Actions, add these secrets:
   `GROQ_API_KEY`, `CURRENTS_API_KEY`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`,
   `REPORT_RECEIVER`, `LATITUDE`, `LONGITUDE`.
4. Open Actions > Weather Agent > Run workflow. Tick dry run first, then run again without it.

```
git init -b main
git add .
git commit -m "Weather agent"
git remote add origin https://github.com/YOUR_NAME/weather-agent.git
git push -u origin main
```

## Schedule
Edit `cron` in `.github/workflows/weather-agent.yml` (default 06:30 Asia/Kolkata).
GitHub may start scheduled runs late, so the time is not exact.

## Run locally
`pip install -r requirements.txt`, set the variables above, then
`python weather_agent.py --dry-run`.
=======
# AI Weather Agent

A Python console application that fetches live weather data for your location, analyzes it with Groq AI, and emails you a professional weather report on a daily schedule.

## Features

- Live weather from the free Open-Meteo API (no key needed)
- AI recommendations: going outside, umbrella, car or bike, rain protection, outdoor activities, precautions
- HTML email report with a plain-text version, sent through Gmail
- Daily scheduling in Asia/Kolkata time, with one or more send times
- Retries on temporary failures and protection against duplicate scheduled emails
- All input is taken in the console; no `.env` file needed
- Logs stored in a JSON file

## Requirements

- Python 3.9 or newer
- Internet connection
- A Groq API key: https://console.groq.com/keys
- A Gmail account with 2-Step Verification and an App Password: https://myaccount.google.com/apppasswords

## Installation (Windows PowerShell)

Open PowerShell in the project folder:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install requests tzdata
```

If PowerShell blocks the activation script, run this and try again:

```powershell
Set-ExecutionPolicy -Scope Process RemoteSigned
```

## Usage

| Command | What it does |
|---|---|
| `python weather_agent.py --preview` | Shows the weather and AI report in the console. Sends nothing. |
| `python weather_agent.py --now` | Sends one email immediately. |
| `python weather_agent.py` | Asks for a time and sends the report daily. |
| `python weather_agent.py --time 07:30` | Sends the report daily at 07:30, without asking for the time. |

Press `Ctrl+C` to stop the application.

## What it asks you

| Prompt | Example | Notes |
|---|---|---|
| Latitude | `13.0827` | Between -90 and 90 |
| Longitude | `80.2707` | Between -180 and 180 |
| Altitude | `6.7` | In metres. Press Enter to auto-detect. |
| Place name | `Chennai` | Optional. Shown in the report. |
| Groq API key | `gsk_...` | Hidden while typing |
| Your Gmail address | `yourname@gmail.com` | Not asked in `--preview` |
| Gmail App Password | 16 letters | Hidden while typing. Not asked in `--preview`. |
| Receiver email | `a@example.com,b@example.com` | Separate several with commas. Not asked in `--preview`. |
| Daily send time | `07:30` or `07:30,18:00` | 24-hour format. Only asked for the daily schedule. |

To find your latitude and longitude, right-click your location in Google Maps and click the coordinates to copy them.

## How it works

1. Reads your input from the console.
2. Fetches current weather, the next 12 hours and a 3-day forecast from Open-Meteo.
3. Validates the data and sends it to Groq for analysis.
4. Builds the email report.
5. Sends it through Gmail SMTP.
6. In scheduled mode, waits for the next send time and repeats with fresh data.

## Scheduling rules

- The computer must be on, awake and online, with the app running.
- If a scheduled time is missed, the report is still sent if the app is running within 60 minutes of that time.
- A run that fails before sending is retried about every 5 minutes, up to 4 attempts, within that 60-minute window.
- If the connection drops during sending, the app does not retry, because Gmail may already have the email. Check your Sent folder.
- `--now` is a manual send and is not counted as a scheduled run.

## Files

| File | Purpose |
|---|---|
| `weather_agent.py` | The application |
| `weather_agent_log.json` | Activity and error log, created automatically (latest 2,000 entries) |
| `weather_agent_state.json` | Record of scheduled runs, created automatically. Deleting it can cause a duplicate email. |

## Configuration in the code

These constants are near the top of `weather_agent.py`:

| Constant | Default | Meaning |
|---|---|---|
| `TIMEZONE` | `Asia/Kolkata` | Timezone for the schedule and the report |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model used for the analysis |

## Troubleshooting

| Problem | Fix |
|---|---|
| `Missing package` | Run `pip install requests tzdata` |
| `Cannot load timezone` | Run `pip install tzdata` |
| Cannot paste the key or password | Right-click in PowerShell to paste. Nothing appears on screen; that is normal. |
| `Gmail rejected the login` | Use a Google App Password, not your normal Gmail password. |
| `Groq error, HTTP 401` | The API key is wrong or revoked. Create a new one. |
| Groq says the model is not found or decommissioned | Change `GROQ_MODEL` to a current model from https://console.groq.com/docs/models |
| `Another Weather Agent scheduler appears to be running` | Close the other window running the app. |
| Email not in the inbox | Check the Spam folder and `weather_agent_log.json`. |

## Security

- The API key and App Password are held in memory while the app runs and are not saved as settings.
- Never paste them into the code or commit them to Git.
>>>>>>> 121c4e021fe365f56172b729b9cafc4f9a1dee87
