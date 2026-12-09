import os, json, time, base64, subprocess, asyncio, requests

UA = {"User-Agent": "story-channel-bot/1.0 (personal YouTube project)"}


def gemini(prompt, json_mode=False, retries=4):
    first = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
    models = [first] + [m for m in ("gemini-3.1-flash-lite", "gemini-2.5-flash-lite") if m != first]
    body = {"contents": [{"parts": [{"text": prompt}]}]}
    if json_mode:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    last = ""
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for i in range(retries if model == first else 2):
            try:
                r = requests.post(url, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, json=body, timeout=(20, 300))
            except requests.exceptions.RequestException as e:
                last = f"{model} {type(e).__name__}"
                print("Gemini error:", last, flush=True)
                time.sleep(15 * (i + 1))
                continue
            if r.status_code == 200:
                parts = r.json()["candidates"][0]["content"]["parts"]
                text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                return json.loads(text) if json_mode else text
            try:
                err = r.json().get("error", {})
                detail = f'{str(err.get("status", ""))[:40]} {str(err.get("message", ""))[:200]}'
            except Exception:
                detail = "no JSON error"
            last = f"{model} HTTP {r.status_code}: {detail}"
            print("Gemini error:", last, flush=True)
            if r.status_code in (429, 500, 503):
                time.sleep(20 * (i + 1))
                continue
            break
    raise RuntimeError("Gemini failed. Last error: " + last + " Run stopped, nothing was uploaded.")


def wikipedia_text(title):
    r = requests.get("https://en.wikipedia.org/w/api.php", headers=UA, timeout=60, params={
        "action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1,
        "format": "json", "titles": title})
    pages = r.json()["query"]["pages"]
    page = next(iter(pages.values()))
    if "missing" in page or not page.get("extract"):
        return None, None
    real = page["title"]
    return real, page["extract"][:14000]


def wiki_url(title):
    return "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")


def tts(text, path, voice="ar-EG-SalmaNeural"):
    import edge_tts
    last = None
    for i in range(4):
        try:
            asyncio.run(edge_tts.Communicate(text, voice).save(path))
            if os.path.getsize(path) > 1000:
                return
        except Exception as e:  # service is unofficial and flaky
            last = e
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"edge-tts failed for voice {voice}: {last}. Run stopped, no other voice was substituted.")


def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", path])
    return float(out)


def cf_image(prompt, path):
    acct, tok = os.environ["CF_ACCOUNT_ID"], os.environ["CF_API_TOKEN"]
    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    for i in range(3):
        try:
            r = requests.post(url, headers={"Authorization": f"Bearer {tok}"}, json={"prompt": prompt, "steps": 4}, timeout=120)
            img = r.json().get("result", {}).get("image") if r.status_code == 200 else None
            if img:
                open(path, "wb").write(base64.b64decode(img))
                return True
        except Exception:
            pass
        time.sleep(10 * (i + 1))
    return False


def pexels_image(query, path):
    # Stock-photo fallback is OFF: Pexels paused new API keys. Returning None makes the run stop
    # (nothing uploaded) if Cloudflare cannot make an image after 3 tries.
    return None

