import os, sys, json, random, hashlib
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from assemble import make_clip, assemble
from youtube import yt_client, upload_private

kind = sys.argv[1] if len(sys.argv) > 1 else "short"
assert kind in ("long", "short")
OUT = "out"
os.makedirs(OUT, exist_ok=True)
W, H = (1920, 1080) if kind == "long" else (1080, 1920)
HIST = "data/history.json"
history = json.load(open(HIST))  # list of SHA-256 hashes of used topics only


def h(t):
    return hashlib.sha256(t.strip().lower().encode("utf-8")).hexdigest()


REGIONS = ["Europe", "Asia", "Africa", "the Middle East", "the Americas", "Oceania", "the Arctic or sea"]
ERAS = ["before 1500", "1500 to 1800", "1800 to 1900", "1900 to 1950", "1950 to 2000"]
KINDS = ["a disappearance", "an unexplained sound or light", "a strange epidemic or behaviour", "a bizarre crime", "an odd coincidence", "a hoax that fooled people", "a survival against the odds"]

# 1) Pick a new real, documented, strange story that has a Wikipedia article.
story = None
for attempt in range(10):
    pick = gemini(
        "Suggest ONE true, well-documented, genuinely strange or mysterious historical event or phenomenon "
        "that has an English Wikipedia article. It must be a real event, not a legend invented for fiction. "
        f"Prefer lesser-known stories. Focus: {random.choice(KINDS)}, from {random.choice(REGIONS)}, "
        f"{random.choice(ERAS)}. "
        'Reply as JSON: {"wikipedia_title": "exact English Wikipedia article title"}', json_mode=True)
    title, text = wikipedia_text(pick["wikipedia_title"])
    if title and h(title) not in history:
        story = (title, text)
        break
if not story:
    raise SystemExit("Could not find a usable new story. Nothing uploaded.")
wtitle, source_text = story
print("Story chosen.")

if kind == "long":
    spec = ("Length: 850 to 1000 Arabic words, 14 to 18 scenes. Structure: gripping hook, background, the strange events "
            "in order, the theories or explanations, a closing twist or open question.")
else:
    spec = ("Length: 120 to 150 Arabic words, 6 to 8 scenes. Hook in the first sentence, one clear mini-story, "
            "ending with a question for the viewer.")


def write_script(problems=None):
    extra = ("\nA fact-checker found these problems in the previous draft. Fix them, and remove any claim "
             "the source does not support:\n" + json.dumps(problems, ensure_ascii=False)) if problems else ""
    return gemini(
        "You write a narrated Arabic YouTube story for a channel of true strange stories. "
        "Use ONLY facts found in the SOURCE below. Do not invent names, dates, quotes or numbers. "
        "If the source is uncertain about something, say it is uncertain. Retell in your own words, not copied.\n"
        f"{spec}\nLanguage: clear Modern Standard Arabic, vivid but sober. Write the narration with FULL tashkeel "
        "(diacritics) on every word, and write numbers as words. Vary the structure and opening so episodes do not feel templated.\n"
        "Each scene has narration (2 to 4 sentences max) and an image_prompt in English: an illustration in a painterly "
        "style, no text, no logos, no real people's faces, relevant to that scene. Also give stock_query: 2 to 3 English "
        "words for a generic stock photo of that scene.\n"
        'Reply as JSON: {"title": "Arabic title under 70 chars, no clickbait lies", "description": "2 to 3 Arabic sentences", '
        '"tags": ["..."], "scenes": [{"narration": "...", "image_prompt": "...", "stock_query": "..."}]}'
        f"{extra}\n\nSOURCE ({wtitle}, Wikipedia):\n{source_text}", json_mode=True)


def fact_check(script):
    narr = " ".join(s["narration"] for s in script["scenes"])
    return gemini(
        "You are a strict fact-checker. Compare the Arabic script with the SOURCE. List every claim in the script that "
        "the source does not clearly support, or that contradicts it. Reply as JSON: "
        '{"ok": true/false, "problems": ["..."]}. ok is true only if there are no unsupported claims.\n\n'
        f"SCRIPT:\n{narr}\n\nSOURCE:\n{source_text}", json_mode=True)


script = write_script()
check = fact_check(script)
if not check.get("ok"):
    script = write_script(check.get("problems"))
    check = fact_check(script)
if not check.get("ok"):
    raise SystemExit("Fact-check failed twice. Nothing uploaded.")

# 2) Voice, images, video.
clips, credits = [], []
for i, sc in enumerate(script["scenes"]):
    aud, img, clip = f"{OUT}/a{i}.mp3", f"{OUT}/i{i}.jpg", f"{OUT}/c{i}.mp4"
    tts(sc["narration"], aud)
    if not cf_image(sc["image_prompt"], img):
        credit = pexels_image(sc.get("stock_query", "mystery"), img)
        if not credit:
            raise SystemExit("No image for a scene. Nothing uploaded.")
        credits.append(credit)
    make_clip(img, aud, clip, W, H, i)
    clips.append(clip)
video = f"{OUT}/video.mp4"
assemble(clips, video)
length = duration(video)
print("Video built.")
if kind == "short" and length > 175:
    raise SystemExit("Short is too long. Nothing uploaded.")

# 3) Upload as PRIVATE.
desc = (script["description"] + "\n\nالمصدر: " + wiki_url(wtitle) + " (ويكيبيديا، رخصة CC BY-SA)\n"
        + "\n".join(sorted(set(credits)))
        + "\n\nتنبيه: الصوت والصور في هذا الفيديو مولَّدة بالذكاء الاصطناعي."
        + ("\n#Shorts" if kind == "short" else ""))
meta = {"title": script["title"][:95] + (" #Shorts" if kind == "short" else ""), "description": desc,
        "tags": script.get("tags", [])[:15]}
vid = upload_private(yt_client(), video, meta)

# 4) Remember only a hash of the topic (for dedupe). No titles, scripts or video IDs leave this machine.
history.append(h(wtitle))
json.dump(history, open(HIST, "w"), indent=1)
print("Uploaded one PRIVATE video. Review and publish it yourself in YouTube Studio.")
