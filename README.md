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
