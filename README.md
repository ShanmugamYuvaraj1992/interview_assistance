# Interview Assistance

Interview prep copilot: human-sounding spoken scripts, resume context, and role research. Uses **free Gemini 2.5 Flash** (your API key from [Google AI Studio](https://aistudio.google.com/apikey)).

## Start servers (easiest — one command)

```bash
cd /Users/vignesh/Desktop/interview_assistance
source .venv/bin/activate
pip install -r requirements.txt
python run_dev.py
```

Or: `chmod +x dev.sh && ./dev.sh`

Open: **http://localhost:5500/interview_practice.html**

Press **Ctrl+C** to stop backend and frontend together.

## Answer speed: Fast vs Quality

| Mode | Behavior | Best for |
|------|----------|----------|
| **Fast** (default) | Streams words to the sidebar (~0.5–1.5s to first text); lean prompt; shorter answers | Live interviews |
| **Quality** | Full JSON prompt; waits for complete answer | Prep at home |

**Realistic timing (free Gemini, varies by network):**

- Fast: first words often under **1.5s**; short answers often **1.5–3s** total
- Quality: typically **3–8s**
- Hard **under 2s for every full answer** is not guaranteed for long behavioral questions

Toggle **Speed** on the Practice tab. Uses `POST /ask/stream` (Fast) or `POST /ask` (Quality).

## Do I need to restart after code changes?

| What changed | Backend (8001) | Frontend server (5500) | Browser |
|--------------|----------------|------------------------|---------|
| `*.py` files | **Auto-reloads** (Flask `debug=True`) | No restart | Refresh if needed |
| `interview_app.js`, `interview_practice.html` | No restart | No restart | **Normal refresh** (dev server sends no-cache) |
| First time / stuck / port in use | Restart `run_dev.py` | Restart `run_dev.py` | Hard refresh Cmd+Shift+R |

You only need a **manual backend restart** if you turned off debug mode or the process crashed.

## Start servers (two terminals) — alternative

### Terminal 1 — Backend

```bash
python backend.py
```

### Terminal 2 — Frontend

```bash
python3 serve_frontend.py
```

(You can also open **http://localhost:8001/** — Flask serves the same page.)

## Quick check

```bash
curl http://localhost:8001/health
```

## Usage

1. **Setup** — Add Gemini API key, fill role/company, read the screen-share checklist, analyze resume, fetch likely questions.
2. **Practice** — Speak or type the question → **Generate answer** → read the script in the **right sidebar** (does not block your IDE).
3. **Stealth** — Share only your **IDE window** in Zoom/Teams, not the whole screen. Press **Esc** to hide the answer panel instantly.
4. **Pop-out copilot** — Open answers in a small window on a second monitor.
5. **Voice** — Click mic (push-to-talk) or **hold Space** on Practice tab. Use **Call listen mode** only if the interviewer is on speaker.

## Screen share tips

- Second monitor: keep this app on monitor 2, share monitor 1 only.
- Headphones: mic hears only you — repeat or type the question (most reliable).
- Speaker: laptop mic may catch the interviewer; quality varies.

## Ethics

Use for **practice** and follow your employer’s interview rules.

## Phone / another device on same Wi‑Fi

Use your Mac’s IP instead of `localhost`, e.g. `http://192.168.x.x:5500/interview_practice.html` (backend must stay on port 8001).

## Port already in use?

```bash
lsof -ti :8001 | xargs kill
lsof -ti :5500 | xargs kill
```

## Deploy (free HTTPS URL — no domain purchase)

You get a public URL like `https://interview-assistance.onrender.com` from [Render](https://render.com) (free tier). No custom domain required.

### 1. Push to GitHub

Use a **private** repo if you prefer. Do not commit API keys (they stay in browser `localStorage` only).

```bash
cd /path/to/interview_assistance
git init
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/YOUR_USER/interview_assistance.git
git push -u origin main
```

### 2. Create Render Web Service

1. [render.com](https://render.com) → sign up → **New** → **Web Service** (or **Blueprint** if using [`render.yaml`](render.yaml)).
2. Connect your GitHub repo.
3. **Runtime:** Python 3.
4. **Build command:** `pip install -r requirements.txt`
5. **Start command:** `gunicorn backend:app --bind 0.0.0.0:$PORT`
6. Deploy and open the URL Render gives you (HTTPS).

### 3. Use the deployed app

1. Open your `https://….onrender.com` URL.
2. **Setup** → enter your Gemini API key and profile (same as local).
3. **Practice** as usual. Voice/mic works over HTTPS.

**Free tier:** The app may sleep after ~15 minutes idle; the first load after sleep can take 30–60 seconds. Open the URL a couple of minutes before a live interview.

### Local dev vs production

| Environment | How to run | URL |
|-------------|------------|-----|
| Local (dev) | `python run_dev.py` | http://localhost:5500/interview_practice.html |
| Local (API only) | `python backend.py` | http://localhost:8001/ |
| Production | Render runs gunicorn | `https://your-app.onrender.com/` |

### Privacy (deployed)

- API key and profile remain in **your browser** on that device unless you export them.
- Resume PDF goes through **your Render server** to Google when you analyze—use a private GitHub repo and do not share your public URL widely.

## Privacy

- Profile and API key stay in your browser (`localStorage`).
- Resume is sent to Google only when you click **Analyze resume**.
