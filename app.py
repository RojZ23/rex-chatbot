# app.py
import os
import uuid
from datetime import datetime, timezone

import requests
from flask import Flask, request, jsonify, render_template
from google import genai
from google.genai import types, errors

from persona import SYSTEM_PROMPT
from movies import MOVIE_TOOLS, start_image_collection, collected_images   # live movie data + pictures from TMDB

# Use an absolute path to the templates folder so it works on Vercel too
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "templates"))

MODEL = "gemini-3.5-flash-lite"   # fast + cheap. For smarter replies try "gemini-3.6-flash"
MAX_MESSAGE_LENGTH = 1000    # characters
MAX_HISTORY = 20             # messages kept

# --- Accounts + saved chats (Supabase) -----------------------
# If these two variables are NOT set, the app still works, just without logins or saved chats.
SUPABASE_URL = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
SUPABASE_KEY = (os.environ.get("SUPABASE_ANON_KEY") or "").strip()   # the public "anon"/"publishable" key
ACCOUNTS_ENABLED = bool(SUPABASE_URL and SUPABASE_KEY)


class AuthError(Exception):
    """The visitor is not logged in, or their login expired."""


class DBError(Exception):
    """Something went wrong talking to the database."""


@app.errorhandler(AuthError)
def handle_auth_error(e):
    return jsonify(reply="Please log in again.", error="auth"), 401


@app.errorhandler(DBError)
def handle_db_error(e):
    return jsonify(reply=str(e), error="db"), 502


def get_token():
    """Read the visitor's login token from the 'Authorization: Bearer ...' header."""
    header = request.headers.get("Authorization", "")
    return header[7:].strip() if header.startswith("Bearer ") else None


def valid_uuid(value):
    """Return the value as a clean UUID string, or None if it isn't one."""
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError):
        return None


def db(method, table, token, params=None, body=None, prefer=None):
    """Talk to Supabase AS THE LOGGED-IN USER.
    Because we send the user's own token, the database's Row Level Security rules
    guarantee they can only ever see and change their own rows."""
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    try:
        r = requests.request(method, f"{SUPABASE_URL}/rest/v1/{table}",
                             headers=headers, params=params, json=body, timeout=8)
    except requests.RequestException as e:
        print(f"Supabase network error: {e}", flush=True)
        raise DBError("Couldn't reach the database. Try again.")
    if r.status_code == 401:
        raise AuthError()
    if r.status_code >= 400:
        print(f"Supabase error {r.status_code}: {r.text[:300]}", flush=True)  # see Vercel > Logs
        raise DBError("Database problem. Check the Vercel logs.")
    return r.json() if r.text else []


def to_contents(history, message):
    """Turn [{"role","content"}, ...] + the new message into Gemini's format."""
    contents = []
    if isinstance(history, list):
        for item in history[-MAX_HISTORY:]:          # keep last 20 only
            if not isinstance(item, dict):
                continue
            text = str(item.get("content", ""))[:MAX_MESSAGE_LENGTH].strip()
            if not text:
                continue
            role = "model" if item.get("role") == "assistant" else "user"
            contents.append(types.Content(role=role, parts=[types.Part(text=text)]))
    # Gemini wants the conversation to start with a user turn
    while contents and contents[0].role == "model":
        contents.pop(0)
    contents.append(types.Content(role="user", parts=[types.Part(text=message)]))
    return contents


def tmdb_enabled():
    """Movie lookups only switch on if you set TMDB_READ_ACCESS_TOKEN."""
    return bool((os.environ.get("TMDB_READ_ACCESS_TOKEN") or "").strip())


def make_config(use_tools):
    """Build the Gemini settings. With use_tools=True, Gemini may call the TMDB functions."""
    settings = dict(
        system_instruction=SYSTEM_PROMPT,   # Rex's persona
        max_output_tokens=1024,             # headroom so replies are never cut off
    )
    if use_tools:
        settings["tools"] = MOVIE_TOOLS
        # The SDK runs the functions for us and feeds the results back to Gemini
        settings["automatic_function_calling"] = types.AutomaticFunctionCallingConfig(
            maximum_remote_calls=4
        )
    return types.GenerateContentConfig(**settings)


# ---------------------------------------------------------------
# Pages
# ---------------------------------------------------------------
@app.route("/")
def home():
    # These two values are PUBLIC by design. Row Level Security protects the data.
    config = {"enabled": ACCOUNTS_ENABLED, "url": SUPABASE_URL, "key": SUPABASE_KEY}
    return render_template("index.html", config=config)


# ---------------------------------------------------------------
# Saved chats (only for logged-in users)
# ---------------------------------------------------------------
@app.route("/api/conversations", methods=["GET"])
def list_conversations():
    token = get_token()
    if not token:
        raise AuthError()
    rows = db("GET", "conversations", token, params={
        "select": "id,title,updated_at", "order": "updated_at.desc", "limit": "50"})
    return jsonify(conversations=rows)


@app.route("/api/conversations/<conv_id>/messages", methods=["GET"])
def get_messages(conv_id):
    token = get_token()
    if not token:
        raise AuthError()
    cid = valid_uuid(conv_id)
    if not cid:
        return jsonify(error="bad id"), 400
    rows = db("GET", "messages", token, params={
        "conversation_id": f"eq.{cid}", "select": "role,content",
        "order": "id.asc", "limit": "500"})
    return jsonify(messages=rows)


@app.route("/api/conversations/<conv_id>", methods=["DELETE"])
def delete_conversation(conv_id):
    token = get_token()
    if not token:
        raise AuthError()
    cid = valid_uuid(conv_id)
    if not cid:
        return jsonify(error="bad id"), 400
    db("DELETE", "conversations", token, params={"id": f"eq.{cid}"})
    return jsonify(ok=True)


# ---------------------------------------------------------------
# Chat
# ---------------------------------------------------------------
@app.route("/chat", methods=["POST"])
def chat():
    # 1. Read and validate the incoming JSON
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    history = data.get("history", [])

    # When accounts are on, you must be logged in to chat
    token = get_token()
    if ACCOUNTS_ENABLED and not token:
        raise AuthError()

    if not message:
        return jsonify(reply="You said nothing. Bold choice. Try again."), 400
    if len(message) > MAX_MESSAGE_LENGTH:
        return jsonify(reply=f"Too long. Keep it under {MAX_MESSAGE_LENGTH} characters."), 400

    # 2. Read the API key from the environment (never from frontend code)
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip().strip('"').strip("'")
    if not api_key:
        return jsonify(reply="Server setup problem: GEMINI_API_KEY is not set."), 500

    # 3. Logged-in users: check the login and load history from the DATABASE
    conversation_id = None
    is_new_chat = False
    if ACCOUNTS_ENABLED:
        cid = valid_uuid(data.get("conversation_id"))
        if cid:
            rows = db("GET", "messages", token, params={
                "conversation_id": f"eq.{cid}", "select": "role,content",
                "order": "id.desc", "limit": str(MAX_HISTORY)})
            if not rows:   # not yours, or doesn't exist (Row Level Security hides other people's chats)
                return jsonify(reply="That chat wasn't found.", error="notfound"), 404
            history = list(reversed(rows))
            conversation_id = cid
        else:
            db("GET", "conversations", token, params={"select": "id", "limit": "1"})  # checks the login
            history = []
            is_new_chat = True

    contents = to_contents(history, message)
    start_image_collection()      # the movie tools drop poster/actor photo links here

    # 4. Call Gemini, with friendly handling for common failures
    try:
        client = genai.Client(api_key=api_key)
        use_tools = tmdb_enabled()
        try:
            response = client.models.generate_content(
                model=MODEL, contents=contents, config=make_config(use_tools))
        except errors.APIError as e:
            # If the tool-calling request is rejected (400), retry once without tools
            if use_tools and getattr(e, "code", None) == 400:
                print(f"Tool call failed, retrying without tools: {e}", flush=True)
                response = client.models.generate_content(
                    model=MODEL, contents=contents, config=make_config(False))
            else:
                raise

        images = collected_images() if use_tools else []
        reply = (response.text or "").strip()
        if not reply:
            reply = "I've got nothing. Even I'm speechless. Ask me something else."

    except errors.APIError as e:
        code = getattr(e, "code", None)
        detail = str(getattr(e, "message", "") or e)
        # Print the real error so you can read it in Vercel > Logs
        print(f"Gemini API error {code}: {detail}", flush=True)
        low = detail.lower()
        if code == 429:
            msg = "Too many requests. Even critics need a breather. Try again in a minute."
        elif "api key" in low or code == 401:
            msg = "Google says the API key is invalid. Check GEMINI_API_KEY, then redeploy."
        elif "location" in low:
            msg = "Google says the Gemini API isn't available from this server's region."
        elif code == 403:
            msg = "Google refused the request (403). The key may be restricted or disabled."
        elif code == 404:
            msg = f"Model '{MODEL}' wasn't found. Change MODEL in app.py."
        elif code == 400:
            msg = "Google rejected the request (400). Check the Vercel logs for details."
        else:
            msg = "Gemini had a hiccup. Try again shortly."
        return jsonify(reply=msg), 502

    except Exception as e:
        # Network failures and anything unexpected
        print(f"Unexpected error: {e}", flush=True)
        return jsonify(reply="Couldn't reach the AI. Check your connection and try again."), 502

    # 5. Save the exchange (logged-in users only). If saving fails, still show the reply.
    if ACCOUNTS_ENABLED:
        try:
            if is_new_chat:
                rows = db("POST", "conversations", token,
                          body={"title": message[:40]}, prefer="return=representation")
                conversation_id = rows[0]["id"]
            db("POST", "messages", token, body=[
                {"conversation_id": conversation_id, "role": "user", "content": message},
                {"conversation_id": conversation_id, "role": "assistant", "content": reply},
            ])
            db("PATCH", "conversations", token, params={"id": f"eq.{conversation_id}"},
               body={"updated_at": datetime.now(timezone.utc).isoformat()})
        except (DBError, AuthError) as e:
            print(f"Could not save chat: {e}", flush=True)
            return jsonify(reply=reply, conversation_id=conversation_id, saved=False, images=images)

    return jsonify(reply=reply, conversation_id=conversation_id, saved=True, images=images)


if __name__ == "__main__":
    # Local development only. Vercel runs the `app` object above by itself.
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
