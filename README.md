# Weekly Multi-Agent Planner

A LangGraph-based planning system with goals, meetings, and fitness agents that debate and create a balanced weekly plan.

## Run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
# Set OPENAI_API_KEY to your key, then save and close Notepad.

python -m uvicorn app.main:app --reload --env-file .env --port 8001
```

Create an API key in your OpenAI account and put it only in `.env`, for example:

```text
OPENAI_API_KEY=your-key
OPENAI_MODEL=gpt-6-luna
```

Keep `.env` private; do not share or commit it. Restart the API after changing it.
Without an API key, the planner still works but skips the OpenAI review.

Open `http://127.0.0.1:8001/docs` for the API.

In another terminal:

```powershell
streamlit run app/ui.py
```

Open `http://localhost:8501`. The UI uses the local API at `http://127.0.0.1:8001` by default, which is required for the desktop Google OAuth flow. If you intentionally want to use another API for planning, set `PLANNER_API_URL` before starting Streamlit; Google Calendar OAuth requires the API to run on the same machine as the browser.

## Google Calendar

1. In Google Cloud Console, create a project, enable the Google Calendar API, and configure the OAuth consent screen. For personal testing, add your Google account as a test user if the app is in testing mode.
2. Create an OAuth client ID with application type **Desktop app** and download its JSON file.
3. Save that file as `credentials.json` in the project root. It is ignored by Git.
4. Restart the API, open the Streamlit app, and choose **Connect Google Calendar**. Complete the Google consent flow in the browser.
5. Choose **Import this week's calendar events** before building a plan. After reviewing the result, choose **Add plan events to Google Calendar** to publish it. Meetings imported from Google Calendar are not copied back, and repeated syncs skip events already created for that plan.

The app requests the `calendar.events` scope to read and create events. The OAuth token is stored locally in `token.json`, which is also ignored by Git. Never commit or share either Google credential file.
Choose a Monday as the plan's start date so imported events and published plan events line up with the week.

## API

- `POST /plans` generates a weekly plan.
- `GET /plans/{plan_id}` retrieves a saved plan.
- `GET /plans` lists saved plans.
- `GET /calendar/status` checks OAuth setup and connection state.
- `POST /calendar/connect` starts Google OAuth in the browser.
- `GET /calendar/events?week_start=YYYY-MM-DD` imports a week's events.
- `POST /plans/{plan_id}/calendar-sync` publishes the plan's non-meeting events.
