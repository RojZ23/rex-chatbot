# app.py
import os
from flask import Flask, request, jsonify, render_template
from google import genai
from google.genai import types, errors

from persona import SYSTEM_PROMPT
from movies import MOVIE_TOOLS      # live movie data from TMDB

# Use an absolute path to the templates folder so it works on Vercel too
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "templates"))

MODEL = "gemini-3.5-flash-lite"   # fast + cheap. For smarter replies try "gemini-3.6-flash"
MAX_MESSAGE_LENGTH = 1000    # characters
MAX_HISTORY = 20             # messages kept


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


@app.route("/")
def home():
    # Serve the chat page from templates/index.html
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
def chat():
    # 1. Read and validate the incoming JSON
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    history = data.get("history", [])

    if not message:
        return jsonify(reply="You said nothing. Bold choice. Try again."), 400
    if len(message) > MAX_MESSAGE_LENGTH:
        return jsonify(reply=f"Too long. Keep it under {MAX_MESSAGE_LENGTH} characters."), 400

    # 2. Read the API key from the environment (never from frontend code)
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip().strip('"').strip("'")
    if not api_key:
        return jsonify(reply="Server setup problem: GEMINI_API_KEY is not set."), 500

    # 3. Convert the history to Gemini's format (roles: "user" / "model")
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

    # Add the new message at the end
    contents.append(types.Content(role="user", parts=[types.Part(text=message)]))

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

        reply = (response.text or "").strip()
        if not reply:
            reply = "I've got nothing. Even I'm speechless. Ask me something else."
        return jsonify(reply=reply)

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


if __name__ == "__main__":
    # Local development only. Vercel runs the `app` object above by itself.
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
