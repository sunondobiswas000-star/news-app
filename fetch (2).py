import json, re, html, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

def google(site, lang, days=1):
    hl, ceid = ("bn", "BD:bn") if lang == "bn" else ("en-US", "US:en")
    q = urllib.parse.quote(f"site:{site} when:{days}d")
    return f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={ceid[:2]}&ceid={ceid}"

# প্রথম ঠিকানা কাজ না করলে পরেরটা চেষ্টা করা হয়। নতুন পত্রিকা এখানে যোগ করুন।
SOURCES = {
    "প্রথম আলো": ["https://www.prothomalo.com/feed", google("prothomalo.com", "bn")],
    "The Daily Star": ["https://www.thedailystar.net/frontpage/rss.xml", google("thedailystar.net", "en")],
    "Reuters": [google("reuters.com", "en")],
}

# সম্পাদকীয় রোজ অল্প কয়েকটা আসে, তাই গত ৪ দিনেরটা রাখা হয়।
EDITORIALS = {
    "প্রথম আলো": [google("prothomalo.com/opinion/editorial", "bn", 4)],
    "The Daily Star": ["https://www.thedailystar.net/opinion/editorial/rss.xml",
                       google("thedailystar.net/opinion/editorial", "en", 4)],
}
# বিসিএস বিজ্ঞপ্তি ও পরীক্ষার খবর (সব পত্রিকা থেকে)
BCS_NEWS = "https://news.google.com/rss/search?q=" + urllib.parse.quote("বিসিএস পিএসসি when:7d") + "&hl=bn&gl=BD&ceid=BD:bn"

# চাকরির বিজ্ঞপ্তির খবর (গত ৭ দিন)
JOBS = ["সরকারি চাকরি নিয়োগ বিজ্ঞপ্তি", "ব্যাংক নিয়োগ বিজ্ঞপ্তি", "শিক্ষক নিয়োগ বিজ্ঞপ্তি"]

def jobs(now):
    out = []
    for q in JOBS:
        url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:7d")
               + "&hl=bn&gl=BD&ceid=BD:bn")
        out += [dict(x, source="চাকরির খবর", job=True) for x in fetch(q, [url], now, 168)]
    return out

# বিষয় চেনার শব্দ। দরকার মতো শব্দ যোগ করুন।
BCS = {
    "বিসিএস ও পিএসসি": "বিসিএস|পিএসসি|কর্ম কমিশন|\\bBCS\\b|Public Service Commission",
    "সংবিধান ও সুশাসন": "সংবিধান|সংসদ|অধ্যাদেশ|হাইকোর্ট|আপিল বিভাগ|নির্বাচন কমিশন|দুর্নীতি দমন|মানবাধিকার|constitution|parliament|ordinance|High Court|Election Commission|\\bACC\\b|human rights",
    "অর্থনীতি": "বাজেট|জিডিপি|মূল্যস্ফীতি|রপ্তানি|রিজার্ভ|রেমিট্যান্স|বাংলাদেশ ব্যাংক|রাজস্ব|budget|\\bGDP\\b|inflation|export|reserves|remittance|Bangladesh Bank|\\bIMF\\b|World Bank",
    "আন্তর্জাতিক": "জাতিসংঘ|সার্ক|আসিয়ান|ব্রিকস|ন্যাটো|শীর্ষ সম্মেলন|চুক্তি|United Nations|\\bUN\\b|SAARC|ASEAN|BRICS|NATO|summit|treaty",
    "বিজ্ঞান ও প্রযুক্তি": "বিজ্ঞানী|মহাকাশ|স্যাটেলাইট|কৃত্রিম বুদ্ধিমত্তা|সাইবার|টিকা|scientist|space|satellite|\\bAI\\b|cyber|vaccine",
    "পরিবেশ ও দুর্যোগ": "জলবায়ু|পরিবেশ|ঘূর্ণিঝড়|বন্যা|ভূমিকম্প|দূষণ|climate|environment|cyclone|flood|earthquake|pollution",
}

def subject(text):
    for name, words in BCS.items():
        if re.search(words, text, re.I):
            return name
    return ""

def parse(data, now, hours=48):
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
        if not title or not link.startswith("http") or now - d > timedelta(hours=hours):
            continue
        desc = e.findtext("description") or e.findtext(ns + "summary") or ""
        desc = re.sub(r"<[^>]+>", " ", html.unescape(desc))
        desc = " ".join(desc.split())[:200]
        if "news.google.com" in link:
            title, desc = title.rsplit(" - ", 1)[0], ""
        out.append({"title": title, "link": link, "summary": desc, "time": d.isoformat()})
    return sorted(out, key=lambda x: x["time"], reverse=True)[:60]

def fetch(name, urls, now, hours=48):
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (news reader)"})
            found = parse(urllib.request.urlopen(req, timeout=30).read(), now, hours)
        except Exception as err:
            print(name, "ব্যর্থ:", url, err)
            continue
        if found:
            print(name, len(found), url)
            return [dict(x, source=name) for x in found]
    print(name, "থেকে কোনো খবর পাওয়া যায়নি")
    return []

def main():
    now = datetime.now(timezone.utc)
    items = []
    for name, urls in EDITORIALS.items():
        items += [dict(x, editorial=True) for x in fetch(name, urls, now, 96)]
    for name, urls in SOURCES.items():
        items += fetch(name, urls, now)
    items += fetch("বিসিএস খবর", [BCS_NEWS], now, 168)

    items += jobs(now)

    unique = {}
    for x in items:  # সম্পাদকীয় আগে থাকায় একই লেখা দুবার আসে না
        if "/opinion/editorial" in x["link"]:
            x["editorial"] = True
        x["bcs"] = "বিসিএস ও পিএসসি" if x["source"] == "বিসিএস খবর" else subject(x["title"] + " " + x["summary"])
        kept = unique.setdefault(x["title"].lower(), x)
        if x.get("job"):
            kept["job"] = True
    items = list(unique.values())
    if not items:
        raise SystemExit("কোনো খবর আসেনি, আগের সংস্করণ রাখা হলো")
    with open("news.json", "w", encoding="utf-8") as f:
        json.dump({"updated": now.isoformat(), "items": items}, f, ensure_ascii=False)

if __name__ == "__main__":
    main()
