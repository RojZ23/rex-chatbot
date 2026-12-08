# Rex: the blunt film critic
 
A small website with an AI chatbot named **Rex**, a blunt film and TV critic who judges every genre on story, plot, characters, acting, pacing and craft. Built with **Flask** (Python), the **Google Gemini API**, **TMDB** for live movie data and **Supabase** for logins and saved chats, with a sci-fi terminal-style chat UI. No frameworks and no build step.
 
## Video demo
 
Watch Rex in action: https://youtu.be/xwVW1BoTNDc
 
## Features
 
- Rex always takes a side and backs it with a specific craft reason (story, plot, characters, acting, pacing...)
- Short answers under 100 words, or a full review ("Verdict: X/10") up to 150 words when you ask for one
- Persona, rules, facts and example answers live in one easy-to-edit file (`persona.py`)
- **Live movie and TV data** from TMDB: release dates, cast, directors, ratings, seasons, what's in cinemas, best-rated titles by genre
- **Posters and actor photos** shown under Rex's replies when he looks up a title or a list
- **Accounts and saved chats** (optional): sign up, log in, reopen or delete past chats, and **reset a forgotten password** by email
- Each user can only ever see their own chats, enforced by the database (Row Level Security)
- Your API keys stay on the server and are never put in the frontend
- Friendly error messages (missing key, rate limit, network failure) instead of crashes
- Basic protection: messages are limited to 1000 characters and history is trimmed to the last 20 messages
- Mobile-friendly chat UI with a typing indicator, typewriter replies, starter prompts, a chat history sidebar and a "Clear chat" button
- Ready to deploy free on Vercel
 
## Project structure
 
```
rex-chatbot/
├── app.py              Flask server: serves the page, chat endpoint, saved-chat endpoints
├── persona.py          Rex's personality, rules, facts and examples (edit this!)
├── movies.py           Live movie & TV data from TMDB (tools Gemini can call)
├── requirements.txt    Python packages
├── vercel.json         Makes sure templates/ and persona.py ship with the deploy
├── .gitignore          Keeps your keys and junk files out of GitHub
├── README.md           This file
└── templates/
    └── index.html      The chat UI + login screen (HTML + CSS + JavaScript in one file)
```
 
## Environment variables
 
| Name | Required? | What it is |
|---|---|---|
| `GEMINI_API_KEY` | Yes | Your Google Gemini key |
| `TMDB_READ_ACCESS_TOKEN` | Optional | Turns on live movie and TV lookups |
| `SUPABASE_URL` | Optional | Your Supabase Project URL, like `https://abcd1234.supabase.co` (nothing after `.supabase.co`) |
| `SUPABASE_ANON_KEY` | Optional | Your Supabase **anon / publishable** key (never the `service_role` key) |
 
If the two Supabase variables are not set, the app still works, just without logins or saved chats.
 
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
# optional extras:
export TMDB_READ_ACCESS_TOKEN="your-token"
export SUPABASE_URL="https://your-project.supabase.co"
export SUPABASE_ANON_KEY="your-anon-key"
python app.py
```
 
Open **http://localhost:5000** and chat with Rex.
 
**Don't want to install anything?** Upload the project to Replit, add the variables above under **Secrets**, and set the run command to `python app.py`. Keep `index.html` inside the `templates/` folder.
 
## 3. Live movie and TV data (TMDB)
 
Rex can look up real, current data from **TMDB**. It is optional: without a TMDB token, Rex simply uses the `FACTS` list.
 
Gemini can call three tools (in `movies.py`):
 
- `lookup_title`: one movie or series (release date, director or creator, cast, rating, genres, plot, seasons, next episode)
- `whats_new`: trending, now playing, upcoming, or series currently airing
- `top_rated_by_genre`: the best-rated movies or series in a genre
 
Setup:
 
1. Create a free account at https://www.themoviedb.org, then go to **Settings, API** and request an API key (choose the non-commercial/personal option).
2. Copy the **API Read Access Token** (the long one, not the short API Key).
3. Set it as an environment variable named `TMDB_READ_ACCESS_TOKEN`:
   - Locally: `export TMDB_READ_ACCESS_TOKEN="your-token"`
   - Vercel: **Settings, Environment Variables**, then **redeploy**.
4. Ask Rex "Who directed The Fly?", "Is Stranger Things still airing?", "What's in cinemas?" or "Best horror films?".
 
**Pictures:** when Rex looks up a title, the page shows its poster and photos of the top 3 actors under his reply. For lists ("best horror films", "what's in cinemas") it shows a row of posters, up to 8 pictures per reply. The tools collect the image links from TMDB and the server sends them to the page separately, so Gemini never writes image links itself. Pictures only appear while the TMDB token is set, and they are not saved with old chats: reopening a saved chat brings back the text only.
 
TMDB answers are cached for 10 minutes to save requests. TMDB is free for non-commercial use. Commercial use needs its own agreement. The site must show TMDB's credit line (already included at the bottom of the chat).
 
## 4. Accounts and saved chats (Supabase)
 
Optional. This adds sign up, log in, password reset and a sidebar of saved chats.
 
### Create the project and tables
 
1. Create a free project at **https://supabase.com**.
2. Open **SQL Editor** and run this once (it creates the tables and the rules that keep each user's chats private):
 
```sql
create table conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  title text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
 
create table messages (
  id bigint generated always as identity primary key,
  conversation_id uuid not null references conversations(id) on delete cascade,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  created_at timestamptz not null default now()
);
 
alter table conversations enable row level security;
alter table messages enable row level security;
 
create policy "own conversations" on conversations
  for all using (user_id = auth.uid()) with check (user_id = auth.uid());
 
create policy "own messages" on messages
  for all
  using (exists (select 1 from conversations c
                 where c.id = messages.conversation_id and c.user_id = auth.uid()))
  with check (exists (select 1 from conversations c
                      where c.id = messages.conversation_id and c.user_id = auth.uid()));
```
 
**Never turn Row Level Security off.** The anon key is public by design. RLS is what stops one user from reading another's chats.
 
### Get your URL and key
 
- Click the green **Connect** button at the top of your project, or open **Project Settings, Data API** and **API Keys**.
- Copy the **Project URL** into `SUPABASE_URL`.
- Copy the **anon / publishable** key into `SUPABASE_ANON_KEY`.
- On Vercel, add both under **Settings, Environment Variables**, then **redeploy**.
 
### Set the redirect URLs (needed for password reset and email confirmation)
 
Go to **Authentication, URL Configuration** in Supabase:
 
- **Site URL:** your live address, like `https://rex-chatbot.vercel.app`
- **Redirect URLs:** add the same address, plus `http://localhost:5000` if you test locally
 
Without this, links in emails send people to the wrong place.
 
### Email confirmation
 
By default, new users must click a confirmation link in their email before they can log in. While testing you can turn this off under **Authentication, Providers, Email, Confirm email**.
 
### How password reset works
 
1. On the login screen, the user types their email and clicks **Forgot password?**
2. Supabase emails them a reset link.
3. The link opens the site on a **new password** screen.
4. After saving, they are logged in and sent to the chat.
 
The page always says "If that email has an account..." whether or not the account exists, so nobody can use the form to discover who has signed up. Supabase's built-in email sender is limited to a few emails per hour on free projects. If you hit that limit, wait a bit or set up your own SMTP under **Authentication, Emails**.
 
## 5. Deploy free on Vercel
 
1. Create a GitHub repo and push the project (make sure no key is in any file):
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
4. Open **Environment Variables** and add `GEMINI_API_KEY` (just the key: no quotes, no spaces), plus the optional TMDB and Supabase variables from the table above.
5. Click **Deploy**. You'll get a URL like `rex-chatbot.vercel.app`.
 
**Important:** environment variables only apply to *new* deployments. If you add or change any variable later, go to **Deployments, the three dots, Redeploy**.
 
You can also deploy with the CLI:
 
```bash
npm i -g vercel
vercel                          # accept the defaults
vercel env add GEMINI_API_KEY   # paste your key
vercel --prod
```
 
## How it works
 
1. The browser loads the page. Flask passes it the public Supabase URL and key (or tells it accounts are off).
2. If accounts are on, the user logs in through Supabase. The browser then sends their login token with every request in an `Authorization: Bearer ...` header.
3. `POST /chat` receives `{"message": "...", "history": [...], "conversation_id": "..."}`.
   - **Logged in:** the server ignores the browser's history and loads the real history from the database, so it can't be faked.
   - **Not using accounts:** the server uses the history the browser sends.
4. The server checks the input, trims the history to the last 20 messages and calls Gemini with Rex's persona as the `system_instruction`. If TMDB is on, Gemini can call the movie tools (up to 4 calls per question). If the tool request is rejected, the server retries once without tools.
5. Logged-in users: the exchange is saved to the database. If saving fails, the reply is still shown.
6. The server returns `{"reply": "...", "conversation_id": "...", "saved": true, "images": [...]}`. The page types out the reply, then shows any `images` (TMDB posters and actor photos) under it.
 
### Endpoints
 
| Method and path | What it does |
|---|---|
| `GET /` | The chat page |
| `POST /chat` | Send a message, get Rex's reply |
| `GET /api/conversations` | List the logged-in user's saved chats |
| `GET /api/conversations/<id>/messages` | Load one saved chat |
| `DELETE /api/conversations/<id>` | Delete one saved chat |
 
The three `/api/` endpoints need a login. Every database call is made with the user's own token, so Row Level Security applies.
 
## Troubleshooting
 
| Message you see | What to do |
|---|---|
| "Server setup problem: GEMINI_API_KEY is not set." | Add the variable in Vercel (**Settings, Environment Variables**), then **redeploy**. |
| "Google says the API key is invalid." | Check the name is exactly `GEMINI_API_KEY`, the value has no quotes or spaces, and the key still exists at aistudio.google.com. Create a new key if unsure, then redeploy. |
| "Google refused the request (403)." | The key may be restricted or disabled. Create a fresh key. |
| "Google rejected the request (400)." | Open **Vercel, your project, Logs** to read the exact Google error. |
| "Model '...' wasn't found." | Change `MODEL` at the top of `app.py` (see below). |
| "Too many requests..." | You hit the free rate limit. Wait a minute and try again. |
| "Failed to fetch" on sign up or log in | `SUPABASE_URL` is wrong (it must be exactly `https://xxxx.supabase.co`), the Supabase project is **paused** (free projects pause when idle, so click Restore), or you changed a variable and did not redeploy. In the browser console, type `CONFIG` to see what the page received. |
| "Please log in again." / "Your session expired." | The login token expired. Log in again. |
| "Database problem. Check the Vercel logs." | Usually the tables or policies are missing. Re-run the SQL in section 4 and read the exact error in **Vercel, Logs**. |
| "That chat wasn't found." | The chat was deleted, or it belongs to another account. |
| Replies show but chats don't appear in the sidebar | The save failed (the reply still shows). Check the SQL tables and **Vercel, Logs**. |
| No posters or actor photos | `TMDB_READ_ACCESS_TOKEN` is missing (then redeploy), or the question didn't make Rex look anything up. Try "Tell me about The Thing". Pictures also don't come back when you reopen an old saved chat. |
| Reset or confirmation link goes to the wrong site | Fix **Site URL** and **Redirect URLs** in Supabase, **Authentication, URL Configuration**. |
| No reset email arrives | Check spam, and remember the free email limit of a few per hour. |
| `TemplateNotFound: index.html` | The folder must be named exactly `templates`, and `vercel.json` should be present. |
| `ModuleNotFoundError: persona` | `persona.py` must be in the repo root next to `app.py`. |
| `ModuleNotFoundError: movies` | `movies.py` must be in the repo root next to `app.py`. If it only fails on Vercel, add `movies.py` to `includeFiles` in `vercel.json`. |
| Whole site shows 404 | `app.py` must be in the repo root and define `app = Flask(...)`. |
 
The real errors are printed to the server logs, so Vercel's **Logs** tab is the best place to look when something breaks.
 
## Changing the model
 
Google retires model names over time. The old `gemini-2.5-flash` no longer works, so this project uses:
 
```python
MODEL = "gemini-3.5-flash-lite"   # in app.py
```
 
For smarter (but slower) replies, try `"gemini-3.6-flash"`. The current list is at https://ai.google.dev/gemini-api/docs/models.
 
**Note:** Gemini 3.x models ignore the `temperature` setting, and the old `thinking_budget` setting is no longer valid, so neither is used. Rex's style comes from the persona and the example answers in `persona.py`.
 
## Customize Rex
 
1. **Change his personality.** Edit `PERSONALITY` in `persona.py`. Make Rex a sci-fi snob, a rom-com cynic or a grumpy anime fan.
2. **Add facts.** Add lines to the `FACTS` list (directors, release years, your favorite films). Rex will use them when TMDB is off or has no answer.
3. **Rewrite the examples.** Edit `EXAMPLES` to change his tone, such as sarcastic, poetic or extra short. The model copies these closely.
4. **Change the rules.** Edit `RULES`, for example to allow 150 words or two reasons.
5. **Re-theme the site.** In `templates/index.html`, edit the color variables at the top of the `<style>` block. For example, `--rex: #39ff88` gives a green terminal. You can also edit the starter prompts in the `#chips` block and the tagline in the header.
 
## Safety notes
 
- Never put your Gemini key, TMDB token or Supabase `service_role` key in `index.html`, `app.py` or GitHub. Only set them as environment variables or secrets.
- The Supabase URL and anon key are public by design (the page needs them). Your data is protected by Row Level Security, so keep it switched on for both tables.
- Anyone who can create an account can use your Gemini quota. Free keys have rate limits, so watch your usage at aistudio.google.com if you share the link widely.
 
## License
 
Use it, change it, learn from it.
 
