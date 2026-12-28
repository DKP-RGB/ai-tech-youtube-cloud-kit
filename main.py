import os, re, json, random, subprocess, textwrap, datetime, html
from pathlib import Path
from urllib.parse import quote
import requests
import feedparser
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT = Path(__file__).parent
OUT = Path(os.getenv("OUTPUT_DIR", "output"))
ASSETS = ROOT / "assets"
OUT.mkdir(exist_ok=True)
ASSETS.mkdir(exist_ok=True)

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.8-flash"
VOICE = ASSETS / "hi_IN-pratham-medium.onnx"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def run(cmd, input_text=None):
    p = subprocess.run(cmd, input=input_text, text=True, capture_output=True)
    if p.returncode:
        raise RuntimeError(f"Command failed: {' '.join(map(str, cmd))}\n{p.stderr[-3000:]}")
    return p.stdout

def get_news():
    # Google News RSS is used for topic discovery; the script prompt requires source-grounded claims.
    url = ("https://news.google.com/rss/search?q=" +
           quote('artificial intelligence OR AI tools OR technology when:7d') +
           "&hl=en-IN&gl=IN&ceid=IN:en")
    feed = feedparser.parse(url)
    items = []
    for e in feed.entries[:12]:
        items.append({
            "title": html.unescape(e.get("title", "")),
            "link": e.get("link", ""),
            "published": e.get("published", ""),
            "summary": re.sub("<[^>]+>", " ", e.get("summary", ""))[:500]
        })
    return items

def ask_gemini(news, kind):
    if kind == "short":
        target = "A 45-60 second YouTube Short, 110-145 spoken Hindi words."
    else:
        target = "A 4-6 minute YouTube video, 550-700 spoken Hindi words."
    topics = [
        "How AI agents actually work",
        "5 free AI tools for students and creators",
        "How to use AI to automate boring daily tasks",
        "What happens when AI can use a computer",
        "How to protect your data while using AI tools"
    ]
    prompt = f"""
You are the researcher and Hindi/Hinglish technology scriptwriter for an Indian YouTube channel.
Create ONE original, useful video. Format: {kind}. Length: {target}
Current date: {datetime.date.today().isoformat()}
Use the news items below only when relevant. Do not invent product launches, prices, benchmarks,
dates, features, or quotes. If a fact is uncertain, omit it or qualify it. Prefer evergreen topics
if the feed is weak. Do not copy article wording. Include source URLs in the output.
Use natural spoken Hindi/Hinglish in Devanagari script, with common product names in English.
Avoid fake urgency, exaggerated claims, copied listicles, and generic intros.
Structure: hook in first 2 seconds, clear explanation, practical example, concise conclusion.
Make narration sound conversational, energetic and easy to follow.
Return ONLY valid JSON with these keys:
title (Hindi/Hinglish, <= 70 chars),
script (spoken narration only),
description (include source links and a short AI-generated-content disclosure),
tags (array of 8-12 tags),
visual_search (short English Pexels search query),
sources (array of URLs used).
For Shorts, include #Shorts in description.
News items:
{json.dumps(news, ensure_ascii=False)}
If no suitable news, choose one evergreen topic from:
{json.dumps(topics, ensure_ascii=False)}
"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={GEMINI_KEY}"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.65, "responseMimeType": "application/json"}
    }
    r = requests.post(url, json=body, timeout=90)
    r.raise_for_status()
    data = r.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)

def make_voice(script, wav):
    if not VOICE.exists():
        raise FileNotFoundError(f"Missing Piper Hindi voice model: {VOICE}")
    run(["piper", "--model", str(VOICE), "--output_file", str(wav)], input_text=script)
    # Read actual duration using ffprobe.
    dur = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "default=noprint_wrappers=1:nokey=1", str(wav)]).strip())
    return dur

def get_pexels_clip(query, destination, orientation):
    key = os.getenv("PEXELS_API_KEY")
    if not key:
        return False
    r = requests.get("https://api.pexels.com/videos/search",
                     headers={"Authorization": key},
                     params={"query": query or "technology artificial intelligence",
                             "per_page": 10, "orientation": orientation},
                     timeout=30)
    r.raise_for_status()
    videos = r.json().get("videos", [])
    if not videos:
        return False
    # Prefer a reasonably sized MP4 file.
    choices = []
    for v in videos:
        for f in v.get("video_files", []):
            if f.get("file_type") == "video/mp4" and f.get("link"):
                choices.append((f.get("width", 0) * f.get("height", 0), f["link"]))
    if not choices:
        return False
    link = sorted(choices, reverse=True)[0][1]
    with requests.get(link, stream=True, timeout=90) as resp:
        resp.raise_for_status()
        with open(destination, "wb") as f:
            for chunk in resp.iter_content(1024 * 1024):
                if chunk:
                    f.write(chunk)
    return True

def make_srt(script, duration, path):
    # Approximate word-timed captions. Review Hindi line breaks before relying on them.
    words = script.split()
    chunks, buf = [], []
    limit = 7 if len(words) < 180 else 9
    for w in words:
        buf.append(w)
        if len(buf) >= limit:
            chunks.append(" ".join(buf)); buf = []
    if buf: chunks.append(" ".join(buf))
    weights = [max(1, len(c)) for c in chunks]
    total = sum(weights)
    t = 0.0
    lines = []
    for i, (chunk, weight) in enumerate(zip(chunks, weights), 1):
        span = duration * weight / total
        start, end = t, min(duration, t + span)
        def stamp(x):
            ms = int(x * 1000); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
            return f"{h:02}:{m:02}:{s:02},{ms:03}"
        lines.append(f"{i}\n{stamp(start)} --> {stamp(end)}\n{chunk}\n")
        t = end
    path.write_text("\n".join(lines), encoding="utf-8")

def render_video(script_data, kind, date_key):
    audio = OUT / "voice.wav"
    duration = make_voice(script_data["script"], audio)
    # Keep a Shorts narration under 59 seconds; if the voice exceeds it, stop rather than
    # silently uploading a video that doesn't match the chosen format.
    if kind == "short" and duration > 59:
        raise ValueError(f"Short narration is {duration:.1f}s; shorten the script to <=59s and rerun.")
    width, height = (1080, 1920) if kind == "short" else (1920, 1080)
    video = OUT / f"{date_key}_{kind}.mp4"
    clip = OUT / "stock.mp4"
    got_clip = get_pexels_clip(script_data.get("visual_search", "technology artificial intelligence"), clip,\n                               "portrait" if kind == "short" else "landscape")
    srt = OUT / "captions.srt"
    make_srt(script_data["script"], duration, srt)

    # Pexels stock footage is optional. If no API key/result is available, render a clean
    # animated-style dark background using FFmpeg's generated colour source.
    if got_clip:
        base = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(clip), "-i", str(audio),
                "-t", str(duration), "-vf",
                f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
                f"subtitles={srt}:force_style='FontName=Noto Sans Devanagari,FontSize=24,"
                "PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,BorderStyle=1,Outline=2,"
                "Shadow=0,Alignment=2,MarginV=100'",
                "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "ultrafast",
                "-crf", "27", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                "-shortest", str(video)]
    else:
        base = ["ffmpeg", "-y", "-f", "lavfi", "-i",
                f"color=c=#10182b:s={width}x{height}:r=25:d={duration}",
                "-i", str(audio), "-t", str(duration), "-vf",
                f"subtitles={srt}:force_style='FontName=Noto Sans Devanagari,FontSize=24,"
                "PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,BorderStyle=1,Outline=2,"
                "Shadow=0,Alignment=2,MarginV=100'",
                "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "ultrafast",
                "-crf", "27", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                "-shortest", str(video)]
    run(base)
    return video

def youtube_client():
    required = ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise RuntimeError("Missing GitHub secrets: " + ", ".join(missing))
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=SCOPES
    )
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)

def next_publish_time():
    # Schedule for 18:30 India time. Workflow runs at 15:30 IST.
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    india = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    local_now = now_utc.astimezone(india)
    publish = local_now.replace(hour=18, minute=30, second=0, microsecond=0)
    if publish <= local_now + datetime.timedelta(minutes=20):
        publish += datetime.timedelta(days=1)
    return publish.astimezone(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

def upload(video, data, kind):
    yt = youtube_client()
    desc = data.get("description", "")
    if kind == "short" and "#Shorts" not in desc:
        desc += "\n\n#Shorts"
    body = {
        "snippet": {
            "title": data["title"][:100],
            "description": desc[:4900],
            "tags": data.get("tags", [])[:15],
            "categoryId": "28",
            "defaultLanguage": "hi"
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": next_publish_time(),
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload(str(video), mimetype="video/mp4", resumable=True,
                            chunksize=8 * 1024 * 1024)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = req.next_chunk()
        if status:
            print(f"Upload progress: {int(status.progress() * 100)}%")
    print("Uploaded video:", "https://www.youtube.com/watch?v=" + response["id"])
    return response["id"]

def main():
    today = datetime.date.today()
    # Alternate one upload per day: even calendar day = Short; odd = long-form.
    kind = "short" if today.day % 2 == 0 else "long"
    print(f"Producing {kind} for {today.isoformat()}")
    news = get_news()
    data = ask_gemini(news, kind)
    if not data.get("script") or not data.get("title"):
        raise ValueError("Gemini returned incomplete video data.")
    (OUT / "script.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    video = render_video(data, kind, today.isoformat())
    upload(video, data, kind)

if __name__ == "__main__":
    main()
