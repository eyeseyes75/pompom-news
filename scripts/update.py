"""ポムポムプリンの新着を集めて docs/index.html を作るプログラム。

GitHub Actions から毎日1回動かす想定。いまは YouTube だけ対応。
"""
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.json"
ITEMS = ROOT / "data" / "items.json"
OUTPUT = ROOT / "docs" / "index.html"
JST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; pompom-news/1.0)"

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ja"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read().decode("utf-8", errors="replace")


def channel_id_from_url(url):
    """チャンネルURL（@名前 でも /channel/UC... でもOK）からチャンネルIDを取り出す。"""
    m = re.search(r"/channel/(UC[\w-]{22})", url)
    if m:
        return m.group(1)
    page = fetch(url)
    for pattern in (r'"externalId":"(UC[\w-]{22})"',
                    r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"',
                    r'"channelId":"(UC[\w-]{22})"'):
        m = re.search(pattern, page)
        if m:
            return m.group(1)
    raise ValueError(f"チャンネルIDが見つかりませんでした: {url}")


def parse_youtube_feed(xml_text, source_name):
    """YouTube の RSS（最新15本）を読んで、動画のリストにする。"""
    root = ET.fromstring(xml_text)
    videos = []
    for entry in root.findall("atom:entry", NS):
        video_id = entry.findtext("yt:videoId", default="", namespaces=NS)
        title = entry.findtext("atom:title", default="", namespaces=NS)
        published = entry.findtext("atom:published", default="", namespaces=NS)
        desc = entry.findtext("media:group/media:description", default="", namespaces=NS)
        videos.append({
            "id": f"youtube:{video_id}",
            "source": source_name,
            "title": title,
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "thumbnail": f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
            "published": published,
            "text": desc,
        })
    return videos


def is_pompompurin(item, keywords):
    target = item["title"] + "\n" + item.get("text", "")
    return any(k.lower() in target.lower() for k in keywords)


def collect_youtube(config):
    found = []
    for ch in config["youtube_channels"]:
        try:
            cid = channel_id_from_url(ch["url"])
            xml_text = fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}")
            videos = parse_youtube_feed(xml_text, ch["name"])
            hits = [v for v in videos if is_pompompurin(v, config["keywords"])]
            print(f"[YouTube] {ch['name']}: {len(videos)}本中 {len(hits)}本がプリン関連")
            found.extend(hits)
        except Exception as e:  # 1つ失敗しても全体は止めない
            print(f"[YouTube] {ch['name']} の取得に失敗: {e}", file=sys.stderr)
    return found


def merge(old_items, new_items):
    """前回までの記録に新着を足す（同じものは1つにまとめる）。"""
    by_id = {it["id"]: it for it in old_items}
    for it in new_items:
        it = {k: v for k, v in it.items() if k != "text"}  # 説明文は保存しない
        by_id.setdefault(it["id"], it)
    return sorted(by_id.values(), key=lambda it: it["published"], reverse=True)


def fmt_date(iso):
    try:
        return datetime.fromisoformat(iso).astimezone(JST).strftime("%Y/%m/%d")
    except ValueError:
        return ""


def render(items, updated_at):
    cards = []
    for it in items:
        thumb = (f'<img src="{html.escape(it["thumbnail"])}" alt="" loading="lazy">'
                 if it.get("thumbnail") else "")
        cards.append(f"""
    <a class="card" href="{html.escape(it['url'])}" target="_blank" rel="noopener">
      {thumb}
      <div class="body">
        <div class="meta"><span class="tag">{html.escape(it['source'])}</span>{fmt_date(it['published'])}</div>
        <div class="title">{html.escape(it['title'])}</div>
      </div>
    </a>""")
    if not cards:
        cards.append('<p class="empty">まだ新着はありません</p>')
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ポムポムプリン新着まとめ</title>
<style>
  body {{ margin: 0; font-family: -apple-system, "Hiragino Sans", sans-serif;
         background: #fff8e1; color: #4e342e; }}
  header {{ background: #ffd54f; padding: 16px; text-align: center; }}
  h1 {{ margin: 0; font-size: 1.3rem; }}
  .updated {{ font-size: .75rem; margin-top: 4px; }}
  main {{ max-width: 640px; margin: 0 auto; padding: 12px; }}
  .card {{ display: flex; gap: 10px; background: #fff; border-radius: 12px;
          padding: 10px; margin-bottom: 10px; text-decoration: none; color: inherit;
          box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
  .card img {{ width: 120px; height: 68px; object-fit: cover; border-radius: 8px; flex-shrink: 0; }}
  .meta {{ font-size: .75rem; color: #8d6e63; margin-bottom: 4px; }}
  .tag {{ background: #6d4c41; color: #fff; border-radius: 4px; padding: 1px 6px; margin-right: 6px; }}
  .title {{ font-size: .95rem; line-height: 1.4; }}
  .empty {{ text-align: center; color: #8d6e63; }}
</style>
</head>
<body>
<header>
  <h1>🍮 ポムポムプリン新着まとめ</h1>
  <div class="updated">最終チェック：{updated_at}</div>
</header>
<main>{''.join(cards)}
</main>
</body>
</html>
"""


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    old = json.loads(ITEMS.read_text(encoding="utf-8")) if ITEMS.exists() else []
    items = merge(old, collect_youtube(config))
    ITEMS.parent.mkdir(exist_ok=True)
    ITEMS.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    OUTPUT.parent.mkdir(exist_ok=True)
    now = datetime.now(JST).strftime("%Y/%m/%d %H:%M")
    OUTPUT.write_text(render(items, now), encoding="utf-8")
    print(f"{len(items)}件でページを作りました")


if __name__ == "__main__":
    main()
