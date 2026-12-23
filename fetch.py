import json, re, html, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

def google(site, lang):
    hl, ceid = ("bn", "BD:bn") if lang == "bn" else ("en-US", "US:en")
    q = urllib.parse.quote(f"site:{site} when:1d")
    return f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={ceid[:2]}&ceid={ceid}"

# প্রথম ঠিকানা কাজ না করলে পরেরটা চেষ্টা করা হয়। নতুন পত্রিকা এখানে যোগ করুন।
SOURCES = {
    "প্রথম আলো": ["https://www.prothomalo.com/feed", google("prothomalo.com", "bn")],
    "The Daily Star": ["https://www.thedailystar.net/frontpage/rss.xml", google("thedailystar.net", "en")],
    "Reuters": [google("reuters.com", "en")],
}

def parse(data, now):
    ns = "{http://www.w3.org/2005/Atom}"
    root = ET.fromstring(data.lstrip(b"\xef\xbb\xbf \r\n\t"))
    out = []
    for e in list(root.iter("item")) + list(root.iter(ns + "entry")):
        title = (e.findtext("title") or e.findtext(ns + "title") or "").strip()
        link = (e.findtext("link") or "").strip()
        if not link and e.find(ns + "link") is not None:
            link = e.find(ns + "link").get("href", "")
        raw = e.findtext("pubDate") or e.findtext(ns + "updated") or e.findtext(ns + "published")
        try:
            d = parsedate_to_datetime(raw) if "," in raw else datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        if not title or not link.startswith("http") or now - d > timedelta(hours=48):
            continue
        desc = e.findtext("description") or e.findtext(ns + "summary") or ""
        desc = re.sub(r"<[^>]+>", " ", html.unescape(desc))
        desc = " ".join(desc.split())[:200]
        if "news.google.com" in link:
            title, desc = title.rsplit(" - ", 1)[0], ""
        out.append({"title": title, "link": link, "summary": desc, "time": d.isoformat()})
    return sorted(out, key=lambda x: x["time"], reverse=True)[:60]

def main():
    now = datetime.now(timezone.utc)
    items = []
    for name, urls in SOURCES.items():
        for url in urls:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (news reader)"})
                found = parse(urllib.request.urlopen(req, timeout=30).read(), now)
            except Exception as err:
                print(name, "ব্যর্থ:", url, err)
                continue
            if found:
                print(name, len(found), url)
                items += [dict(x, source=name) for x in found]
                break
        else:
            print(name, "থেকে কোনো খবর পাওয়া যায়নি")
    if not items:
        raise SystemExit("কোনো খবর আসেনি, আগের সংস্করণ রাখা হলো")
    with open("news.json", "w", encoding="utf-8") as f:
        json.dump({"updated": now.isoformat(), "items": items}, f, ensure_ascii=False)

if __name__ == "__main__":
    main()
