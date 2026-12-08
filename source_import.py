"""Import sources through publisher-authorized APIs using a one-time user token."""
import json
import re
from html import unescape
from urllib.parse import quote, unquote, urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from intelligence import NoRedirect

LIMIT = 512_000


def get(url, token, headers=None):
    request = Request(url, headers={"Authorization": "Bearer " + token, **(headers or {})})
    with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=12) as response:
        raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("Source response is too large.")
    return raw.decode("utf-8-sig")


def youtube_transcript(url, token, track):
    parts = urlsplit(url)
    video = re.fullmatch(r"v=([A-Za-z0-9_-]{11})", parts.query)
    if parts.hostname != "www.youtube.com" or parts.path != "/watch" or not video:
        raise ValueError("Use a YouTube video link.")
    if track and not re.fullmatch(r"[A-Za-z0-9_-]{1,240}", track):
        raise ValueError("Invalid caption track.")
    base = "https://www.googleapis.com/youtube/v3/captions"
    query = {"part":"snippet","videoId":video[1]}
    if track:
        query["id"] = track
    tracks = json.loads(get(base+"?"+urlencode(query),token)).get("items",[])
    choices = [entry for entry in tracks if entry.get("snippet",{}).get("videoId")==video[1]
               and entry["snippet"].get("status")=="serving" and not entry["snippet"].get("isDraft")
               and re.fullmatch(r"[A-Za-z0-9_-]{1,240}",str(entry.get("id","")))]
    if track:
        choices = [entry for entry in choices if entry["id"]==track]
    if not choices:
        raise ValueError("No authorized caption track is available.")
    selected = min(choices,key=lambda entry:(entry["snippet"].get("language")!="en", entry["snippet"].get("trackKind")=="ASR"))
    caption_url = base+"/"+quote(selected["id"],safe="")+"?tfmt=vtt"
    raw = get(caption_url,token)
    if not raw.startswith("WEBVTT"):
        raise ValueError("No VTT transcript was returned.")
    lines = []
    for cue in re.split(r"\r?\n\s*\r?\n",raw)[1:]:
        cue_lines = cue.splitlines()
        timing = next((i for i,line in enumerate(cue_lines) if re.match(r"^(?:\d+:)?\d{2}:\d{2}\.\d{3}\s+-->",line)),None)
        if timing is None:
            continue
        line = unescape(re.sub(r"<[^>]+>",""," ".join(cue_lines[timing+1:])))
        if line.strip():
            lines.append(f"[{cue_lines[timing].split()[0]}] {line.strip()}")
    if not lines:
        raise ValueError("The caption track contains no source text.")
    return "authorized transcript", "\n".join(lines)[:30000], url, ""


def linkedin_post(url, token, version):
    parts = urlsplit(url)
    match = re.fullmatch(r"/feed/update/(urn:li:(?:share|ugcPost):\d{1,30})/?",unquote(parts.path))
    if parts.hostname not in {"linkedin.com","www.linkedin.com"} or not match or not re.fullmatch(r"20\d{2}(?:0[1-9]|1[0-2])",version):
        raise ValueError("Use a LinkedIn feed update link with a share or ugcPost identifier and a supported API version.")
    raw = get("https://api.linkedin.com/rest/posts/"+quote(match[1],safe=""),token,
              {"Linkedin-Version":version,"X-Restli-Protocol-Version":"2.0.0"})
    data = json.loads(raw)
    if data.get("id")!=match[1] or data.get("visibility")!="PUBLIC" or data.get("lifecycleState")!="PUBLISHED":
        raise ValueError("Only matching, published public posts can be imported.")
    body = data.get("commentary") or ""
    article = (data.get("content") or {}).get("article") or {}
    title = article.get("title") or ""
    text = "\n\n".join(part for part in [body, article.get("description")] if isinstance(part,str) and part.strip())
    if not text:
        raise ValueError("The post has no accessible text.")
    return "authorized post",text[:30000],url,title[:200] if isinstance(title,str) else ""


def instagram_caption(url, token, media):
    parts = urlsplit(url)
    path = re.fullmatch(r"/(?:p|reels?)/([A-Za-z0-9_-]+)/?",parts.path)
    if parts.hostname not in {"instagram.com","www.instagram.com"} or not path or not re.fullmatch(r"\d{4,30}",media):
        raise ValueError("Use an Instagram post or reel with its authorized media ID.")
    query = urlencode({"fields":"id,caption,permalink"})
    data = json.loads(get(f"https://graph.instagram.com/v27.0/{media}?"+query,token))
    permalink = urlsplit(data.get("permalink") or "")
    matched = re.fullmatch(r"/(?:p|reels?)/([A-Za-z0-9_-]+)/?",permalink.path)
    if data.get("id")!=media or permalink.scheme!="https" or permalink.hostname not in {"instagram.com","www.instagram.com"} or not matched or matched[1]!=path[1]:
        raise ValueError("The authorized media must match the saved post.")
    caption = data.get("caption")
    if not isinstance(caption,str) or not caption.strip():
        raise ValueError("The media has no accessible caption.")
    return "authorized caption",caption.strip()[:30000],url,""
