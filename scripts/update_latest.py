#!/usr/bin/env python3
"""Fetch the channel's YouTube RSS feed and write assets/latest.json.

Keeps the newest long-form videos (Shorts are skipped) so the homepage can
show a "just uploaded" row without anyone editing index.html.
Run by .github/workflows/update-latest.yml; safe to run by hand too.
"""
import json
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

CHANNEL_ID = "UCSKjTVVAAJ8VhWMrOR_bMUQ"
# "UULF" + channel id without its "UC" prefix is YouTube's long-form-only uploads
# playlist. The plain channel feed lists only the newest 15 uploads of any kind,
# which on this channel are often all Shorts.
FEED = "https://www.youtube.com/feeds/videos.xml?playlist_id=UULF" + CHANNEL_ID[2:]
OUT = Path(__file__).resolve().parent.parent / "assets" / "latest.json"
KEEP = 6
# "UUSH" + id = the channel's Shorts-only uploads playlist
SHORTS_FEED = "https://www.youtube.com/feeds/videos.xml?playlist_id=UUSH" + CHANNEL_ID[2:]
KEEP_SHORTS = 12
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
UA = {"User-Agent": "Mozilla/5.0 (compatible; site-updater)"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def is_short(video_id, title):
    """A Short answers 200 at /shorts/<id>; a normal video redirects to /watch."""
    if "#shorts" in title.lower():
        return True
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request("https://www.youtube.com/shorts/" + video_id, headers=UA, method="HEAD")
    try:
        with opener.open(req, timeout=20) as r:
            return r.status == 200
    except urllib.error.HTTPError as e:
        return False if e.code in (301, 302, 303, 307, 308) else False
    except OSError:
        return False


def parse(xml_text):
    root = ET.fromstring(xml_text)
    items = []
    for e in root.findall("a:entry", NS):
        vid = e.findtext("yt:videoId", default="", namespaces=NS)
        title = (e.findtext("a:title", default="", namespaces=NS) or "").strip()
        published = e.findtext("a:published", default="", namespaces=NS)
        if vid and title:
            items.append({"id": vid, "title": title, "published": published})
    items.sort(key=lambda v: v["published"], reverse=True)
    return items


def main():
    if len(sys.argv) > 1:  # local test: python3 update_latest.py feed.xml
        xml_text = Path(sys.argv[1]).read_text(encoding="utf-8")
        check = lambda v: "#shorts" in v["title"].lower()
    else:
        req = urllib.request.Request(FEED, headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            xml_text = r.read().decode("utf-8")
        check = lambda v: is_short(v["id"], v["title"])

    videos = []
    for v in parse(xml_text):
        if not check(v):
            videos.append(v)
        if len(videos) == KEEP:
            break
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    try:
        prev = json.loads(old) if old else {}
    except ValueError:
        prev = {}
    if not videos:
        print("no long-form videos in feed; keeping previous list")
        videos = prev.get("videos", [])

    # Shorts: the UUSH playlist lists public Shorts only, newest first
    shorts = prev.get("shorts", [])
    if len(sys.argv) == 1:
        try:
            req = urllib.request.Request(SHORTS_FEED, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                got = parse(r.read().decode("utf-8"))[:KEEP_SHORTS]
            if got:
                shorts = got
        except (OSError, ET.ParseError) as e:
            print("shorts feed failed, keeping previous list:", e)
    if not videos and not shorts:
        print("nothing to write; leaving latest.json untouched")
        return
    new = json.dumps({"videos": videos, "shorts": shorts}, ensure_ascii=False, indent=2) + "\n"
    if new != old:
        OUT.write_text(new, encoding="utf-8")
        print("updated", OUT.name, "->", videos[0]["title"])
    else:
        print("no change")


if __name__ == "__main__":
    main()
