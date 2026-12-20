# Weekly Multi-Agent Planner

A LangGraph-based planning system with goals, meetings, and fitness agents that debate and create a balanced weekly plan.

## Run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env
notepad .env
# Set OPENAI_API_KEY to your key, then save and close Notepad.

python -m uvicorn app.main:app --reload --env-file .env
```

Create an API key in your OpenAI account and put it only in `.env`, for example:

```text
OPENAI_API_KEY=your-key
OPENAI_MODEL=gpt-5-mini
```

Keep `.env` private; do not share or commit it. Restart the API after changing it.
Without an API key, the planner still works but skips the OpenAI review.

Open `http://127.0.0.1:8000/docs` for the API.

In another terminal:

```powershell
streamlit run app/ui.py
```

Open `http://localhost:8501`.

## API

- `POST /plans` generates a weekly plan.
- `GET /plans/{plan_id}` retrieves a saved plan.
- `GET /plans` lists saved plans.
