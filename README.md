# Rex: the blunt film critic
 
A small website with an AI chatbot named **Rex**, a blunt film and TV critic who judges every genre on story, plot, characters, acting, pacing and craft. Built with **Flask** (Python) and the **Google Gemini API**, with a sci-fi terminal-style chat UI. No frameworks and no build step.
 
## Features
 
- Rex always takes a side and backs it with a specific craft reason (story, plot, characters, acting, pacing...)
- Short answers under 100 words, or a full review ("Verdict: X/10") up to 150 words when you ask for one
- Persona, rules, facts and example answers live in one easy-to-edit file (`persona.py`)
- Single endpoint: `POST /chat`
- Your API key stays on the server and is never put in the frontend
- Friendly error messages (missing key, rate limit, network failure) instead of crashes
- Basic protection: messages are limited to 1000 characters and history is trimmed to the last 20 messages
- Mobile-friendly chat UI with a typing indicator, typewriter replies, starter prompts and a "Clear chat" button
- Ready to deploy free on Vercel
 
## Project structure
 
```
rex-chatbot/
├── app.py              Flask server: serves the page and handles POST /chat
├── persona.py          Rex's personality, rules, facts and examples (edit this!)
├── movies.py           Live movie & TV data from TMDB (tools Gemini can call)
├── requirements.txt    Python packages
├── vercel.json         Makes sure templates/ and persona.py ship with the deploy
├── .gitignore          Keeps your key and junk files out of GitHub
├── README.md           This file
└── templates/
    └── index.html      The chat UI (HTML + CSS + JavaScript in one file)
```
 
## 1. Get a free Gemini API key
 
1. Go to **https://aistudio.google.com** and sign in with a Google account.
2. Click **Get API key**, then **Create API key**.
3. Copy the key (it starts with `AIza`) and keep it private. Never paste it into `index.html` or commit it to GitHub.
 
## 2. Run it on your computer
 
You need Python 3.9 or newer.
 
```bash
cd rex-chatbot
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt
 
export GEMINI_API_KEY="your-key-here"       # Windows PowerShell: $env:GEMINI_API_KEY="your-key-here"
python app.py
```
 
Open **http://localhost:5000** and chat with Rex.
 
**Don't want to install anything?** Upload the project to Replit, add `GEMINI_API_KEY` under **Secrets**, and set the run command to `python app.py`. Keep `index.html` inside the `templates/` folder.
 
## 3. Deploy free on Vercel
 
1. Create a GitHub repo and push the project (make sure no API key is in any file):
```bash
git init
git add .
git commit -m "Rex chatbot"
git branch -M main
git remote add origin https://github.com/YOUR-NAME/rex-chatbot.git
git push -u origin main
```
2. Go to **vercel.com**, sign in with GitHub and click **Add New, Project**.
3. Import your `rex-chatbot` repo. Vercel should detect **Flask**. Leave the build settings alone.
4. Open **Environment Variables** and add:
   - **Name:** `GEMINI_API_KEY`
   - **Value:** your key (just the key: no quotes, no spaces)
5. Click **Deploy**. You'll get a URL like `rex-chatbot.vercel.app`.
 
**Important:** environment variables only apply to *new* deployments. If you add or change `GEMINI_API_KEY` later, go to **Deployments, the three dots, Redeploy**.
 
You can also deploy with the CLI:
 
```bash
npm i -g vercel
vercel                          # accept the defaults
vercel env add GEMINI_API_KEY   # paste your key
vercel --prod
```
 
## Live movie and TV data (TMDB)
 
Rex can look up real, current data (release dates, cast, directors, ratings, seasons, what's in cinemas or trending) from **TMDB**. It is optional: without a TMDB token, Rex simply uses the `FACTS` list.
 
1. Create a free account at https://www.themoviedb.org, then go to **Settings, API** and request an API key (choose the non-commercial/personal option).
2. Copy the **API Read Access Token** (the long one, not the short API Key).
3. Set it as an environment variable named `TMDB_READ_ACCESS_TOKEN`:
   - Locally: `export TMDB_READ_ACCESS_TOKEN="your-token"`
   - Vercel: **Settings, Environment Variables**, then **redeploy**.
4. Ask Rex "Who directed The Fly?", "Is Stranger Things still airing?" or "What's in cinemas?".
 
TMDB is free for non-commercial use. Commercial use needs its own agreement. The site must show TMDB's credit line (already included at the bottom of the chat).
 
## How it works
 
1. The browser keeps the conversation in a JavaScript array and sends it with every message.
2. `POST /chat` receives `{"message": "...", "history": [{"role": "user" | "assistant", "content": "..."}]}`.
3. The server checks the input, trims the history to the last 20 messages and calls Gemini with Rex's persona as the `system_instruction`.
4. The server returns `{"reply": "..."}` and the page types it out.
 
## Troubleshooting
 
| Message you see | What to do |
|---|---|
| "Server setup problem: GEMINI_API_KEY is not set." | Add the variable in Vercel (**Settings, Environment Variables**), then **redeploy**. |
| "Google says the API key is invalid." | Check the name is exactly `GEMINI_API_KEY`, the value has no quotes or spaces, and the key still exists at aistudio.google.com. Create a new key if unsure, then redeploy. |
| "Google refused the request (403)." | The key may be restricted or disabled. Create a fresh key. |
| "Google rejected the request (400)." | Open **Vercel, your project, Logs** to read the exact Google error. |
| "Model '...' wasn't found." | Change `MODEL` at the top of `app.py` (see below). |
| "Too many requests..." | You hit the free rate limit. Wait a minute and try again. |
| `TemplateNotFound: index.html` | The folder must be named exactly `templates`, and `vercel.json` should be present. |
| `ModuleNotFoundError: persona` | `persona.py` must be in the repo root next to `app.py`. |
| Whole site shows 404 | `app.py` must be in the repo root and define `app = Flask(...)`. |
 
The real Google error is printed to the server logs, so Vercel's **Logs** tab is the best place to look when something breaks.
 
## Changing the model
 
Google retires model names over time. The old `gemini-2.5-flash` no longer works, so this project uses:
 
```python
MODEL = "gemini-3.5-flash-lite"   # in app.py
```
 
For smarter (but slower) replies, try `"gemini-3.6-flash"`. The current list is at https://ai.google.dev/gemini-api/docs/models.
 
**Note:** Gemini 3.x models ignore the `temperature` setting, and the old `thinking_budget` setting is no longer valid, so neither is used. Rex's style comes from the persona and the example answers in `persona.py`.
 
## Customize Rex
 
1. **Change his personality.** Edit `PERSONALITY` in `persona.py`. Make Rex a sci-fi snob, a rom-com cynic or a grumpy anime fan.
2. **Add facts.** Add lines to the `FACTS` list (directors, release years, your favorite films). Rex will use them.
3. **Rewrite the examples.** Edit `EXAMPLES` to change his tone, such as sarcastic, poetic or extra short. The model copies these closely.
4. **Change the rules.** Edit `RULES`, for example to allow 150 words or two reasons.
5. **Re-theme the site.** In `templates/index.html`, edit the color variables at the top of the `<style>` block. For example, `--rex: #39ff88` gives a green terminal. You can also edit the starter prompts in the `#chips` block and the tagline in the header.
 
## Safety notes
 
- Never put your API key in `index.html`, `app.py` or GitHub. Only set it as an environment variable or secret.
- Anyone with your site's URL can use your Gemini quota. Free keys have rate limits, so watch your usage at aistudio.google.com if you share the link widely.
 
## License
 
Use it, change it, learn from it.
 
