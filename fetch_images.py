#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
1001outdoor 配图管线：为每项户外运动抓取真实代表照片，下载到 images/{id}.jpg。
主源 Wikipedia pageimages（按 name_en 取词条主图，redirects=1 跟随重定向，pithumbsize=800 直接要 800px 宽缩略图）。
兜底① Wikipedia 搜索：generator=search 找最相关词条再取其主图（应对 name_en 非精确词条名）。
兜底② Wikimedia Commons 文件搜索（filetype:bitmap "name_en"），取首个位图。
消歧义防误配：跳过 type=disambiguation 的词条；主图缺失即换下一候选。
生成 _images.json 清单 {id:{ok,source,src,title,bytes}}；匹配不到留空 → 前端走 emoji 兜底。
用法: python fetch_images.py            # 全量（跳过已下载）
      python fetch_images.py --force    # 重下全部
      python fetch_images.py --ids 5,7  # 只处理指定 id
"""
import json, os, re, sys, time, urllib.parse, urllib.request, urllib.error

for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass

ROOT = os.path.dirname(os.path.abspath(__file__))
IMG_DIR = os.path.join(ROOT, "images")
MANIFEST = os.path.join(ROOT, "_images.json")
UA = "1001outdoor/1.0 (educational bilingual outdoor-sports gallery; contact popstudy@gmail.com)"
WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_REST = "https://en.wikipedia.org/api/rest_v1/page/summary/"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"

# 人工复核判为"无干净对应词条/必然误配"的 id —— 拉黑走 emoji 兜底（干净且诚实）
BAD_IDS = {
    9,    # High-altitude trekking：无专属词条
    11,   # Desert trekking：无专属词条
    13,   # Volcano hiking：无专属词条
    93,   # Canyon swing：无专属词条
    124,  # Jungle expedition：搜索误配 Jungle Cruise 游乐设施
    125,  # Astro camping：搜索误配棒球运动员
    138,  # Speed alpinism：无专属词条
    141,  # SUP yoga：无专属词条
    149,  # Glacier trekking：仅得冰爪特写/无好图
    151,  # Night hiking：搜索误配 Dyatlov 山难
    152,  # Mountain marathon：无专属词条
    175,  # Shortboarding：无专属词条（并入冲浪）
    190,  # Marathon ice skating：仅得室内竞速滑冰/无天然冰好图
    192,  # Reindeer sledding：搜索误配圣诞驯鹿
}

# name_en → 精确 Wikipedia 词条名（对经复核会误配的项覆盖；summary-first 取该词条自身主图，正题）
OVERRIDES = {
    "Longboarding": "Longboard (surfboard)",       # 48：冲浪长板≠滑板长板
    "Longlining": "Slacklining",                   # 219：长扁带≠远洋延绳钓
    "Island survival": "Survival skills",           # 226
    "Wildlife trekking": "Walking safari",          # 228：≠电视主持人肖像
    "Pump track riding": "Pump track",              # 203：≠州立公园航拍
    "MTB orienteering": "Mountain bike orienteering",  # 214
    "Backpacking": "Backpacking (wilderness)",      # 2：≠背包产品照
    "Pilgrimage trekking": "Camino de Santiago",    # 10
    "Polar trekking": "Polar exploration",          # 12：≠阿蒙森肖像
    "Ultra trail": "Ultra-Trail du Mont-Blanc",     # 5
    "SUP touring": "Standup paddleboarding",        # 46
    "Whitewater SUP": "Standup paddleboarding",     # 134
    "Offshore sailing": "The Ocean Race",           # 142
    "Enduro MTB": "Enduro (mountain biking)",       # 102
    "Desert ultra": "Marathon des Sables",          # 113
    "Fissure diving": "Silfra",                     # 182
    "Splitboarding": "Splitboard",                  # 186
    "Aerobatic flying": "Aerobatics",               # 195
    "Off-road inline skating": "Inline skating",    # 209
    "Horseback trekking": "Trail riding",           # 129：≠山峰风景
    "Microlight flying": "Ultralight aviation",     # 194
    "Downhill MTB": "Downhill mountain biking",     # 96
    "ATV riding": "All-terrain vehicle",            # 104
    "Trials riding": "Mountain bike trials",        # 105
    "Ironman": "Ironman Triathlon",                 # 108
    "Freeride MTB": "Mountain biking",              # 106
    "Hydrofoil surfing": "Foilboard",               # 55
    "Kite foiling": "Kiteboarding",                 # 174
    "Cliff diving": "High diving",                  # 135
    "Muck diving": "Muck diving",                   # 181：≠减压病
    "Dragon boat": "Dragon boat",                   # 40：≠古画（summary 取词条主图）
    "River tubing": "Tubing (recreation)",          # 44
    "Cenote diving": "Cenote",                      # 67
    "Serac climbing": "Serac",                      # 160
    "Packrafting": "Packraft",                      # 161
    "Snowshoe racing": "Snowshoe running",          # 154
    "Powder skiing": "Backcountry skiing",          # 77
}

def load_sports():
    txt = open(os.path.join(ROOT, "sports.js"), encoding="utf-8").read()
    arr = txt[txt.index("["): txt.rindex("]") + 1]
    arr = re.sub(r"/\*.*?\*/", "", arr, flags=re.S)      # 去块注释
    arr = re.sub(r"//[^\n]*", "", arr)                    # 去行注释（分区标题）
    # JS 对象字面量键无引号 → 给已知键补双引号，转为合法 JSON
    keys = "id|name_en|name|cat|disc_en|disc|gear_en|gear|diff|terrain_en|terrain|desc_en|desc"
    arr = re.sub(r"([{,]\s*)(%s)\s*:" % keys, r'\1"\2":', arr)
    arr = re.sub(r",\s*]", "]", arr)                      # 去尾逗号
    return json.loads(arr)

def http_json(url, retries=3):
    last = None
    for a in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503) and a < retries:
                time.sleep(2.0 * (a + 1)); continue
            raise
        except Exception as e:
            last = e
            if a < retries:
                time.sleep(1.5 * (a + 1)); continue
            raise
    raise last

def _first_pageimage(pages):
    """从 pages dict 取首个带 thumbnail 的页（按 index 排序）。返回 (url,title) 或 None。"""
    for p in sorted(pages.values(), key=lambda x: x.get("index", 0)):
        thumb = (p.get("thumbnail") or {}).get("source")
        title = p.get("title", "")
        if thumb and not thumb.lower().endswith(".svg"):
            return thumb, title
    return None

def wiki_pageimage(title):
    """精确词条主图（跟随重定向）。先查是否消歧义，是则放弃。"""
    q = urllib.parse.urlencode({
        "action": "query", "redirects": 1, "titles": title,
        "prop": "pageimages|pageprops", "piprop": "thumbnail",
        "pithumbsize": 800, "ppprop": "disambiguation", "format": "json",
    })
    d = http_json(WIKI_API + "?" + q)
    pages = (d.get("query", {}).get("pages") or {})
    for p in pages.values():
        if "disambiguation" in (p.get("pageprops") or {}):
            return None                                   # 消歧义页 → 放弃
    return _first_pageimage(pages)

def wiki_summary_image(title):
    """REST 摘要主图：取该词条自身的 lead image（补 pageimages 未分配主图的词条，避免搜索漂移）。
    跳过消歧义页；缩略图把宽度令牌改写为 800px 拉高清；跳过 svg。返回 (url,title) 或 None。"""
    try:
        enc = urllib.parse.quote(title.replace(" ", "_"), safe="")
        d = http_json(WIKI_REST + enc)
    except Exception:
        return None
    if d.get("type") == "disambiguation":
        return None
    # 用原始有效 URL，勿改写宽度（Wikimedia 仅允许特定缩略宽度，改写会 400）
    orig = (d.get("originalimage") or {}).get("source")
    thumb = (d.get("thumbnail") or {}).get("source")
    url = orig or thumb
    if not url or url.lower().endswith(".svg"):
        return None
    return url, d.get("title", title)

def wiki_search_pageimage(query):
    """搜索最相关词条再取主图（应对 name_en 非精确词条名）。"""
    q = urllib.parse.urlencode({
        "action": "query", "generator": "search",
        "gsrsearch": query, "gsrlimit": 3, "gsrnamespace": 0,
        "prop": "pageimages|pageprops", "piprop": "thumbnail",
        "pithumbsize": 800, "ppprop": "disambiguation", "format": "json",
    })
    d = http_json(WIKI_API + "?" + q)
    pages = (d.get("query", {}).get("pages") or {})
    # 去掉消歧义页
    pages = {k: v for k, v in pages.items() if "disambiguation" not in (v.get("pageprops") or {})}
    return _first_pageimage(pages)

def commons_image(name_en):
    """Commons 位图兜底：文件标题须含 name_en 的某个实词。"""
    toks = [t for t in re.sub(r"[^a-zA-Z ]", " ", name_en.lower()).split() if len(t) >= 4]
    q = urllib.parse.urlencode({
        "action": "query", "generator": "search",
        "gsrsearch": '%s filetype:bitmap' % name_en,
        "gsrnamespace": 6, "gsrlimit": 12,
        "prop": "imageinfo", "iiprop": "url|mime", "iiurlwidth": 800, "format": "json",
    })
    d = http_json(COMMONS_API + "?" + q)
    pages = sorted((d.get("query", {}).get("pages") or {}).values(),
                   key=lambda p: p.get("index", 99))
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        mime = ii.get("mime", "")
        if not mime.startswith("image/") or "svg" in mime:
            continue
        title = re.sub(r"^file:", "", (p.get("title", "") or "").lower())
        if toks and not any(t in title for t in toks):
            continue                                      # 须含实词，降误配
        url = ii.get("thumburl") or ii.get("url")
        if url:
            return url, p.get("title", "")
    return None

def download(url, dest, retries=4):
    last = None
    for a in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                blob = r.read()
            if len(blob) < 2500:
                raise ValueError("image too small (%d bytes)" % len(blob))
            with open(dest, "wb") as f:
                f.write(blob)
            return len(blob)
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 429 and a < retries:
                time.sleep(4.0 * (a + 1)); continue      # 限流退避
            raise
    raise last

def candidates(s):
    name = s["name_en"]
    # 有 override 时【只用】override（原名会误配，如 Longboarding→滑板；不再回退原名）
    base = OVERRIDES.get(name, name)
    cands = [base]
    if "-" in base:
        cands.append(base.replace("-", " "))
    seen, out = set(), []
    for c in cands:
        if c not in seen:
            seen.add(c); out.append(c)
    return out

def main():
    force = "--force" in sys.argv
    only = None
    if "--ids" in sys.argv:
        only = set(int(x) for x in sys.argv[sys.argv.index("--ids") + 1].split(","))
    os.makedirs(IMG_DIR, exist_ok=True)
    sports = load_sports()
    manifest = {}
    if os.path.exists(MANIFEST):
        manifest = json.load(open(MANIFEST, encoding="utf-8"))

    ok = fail = skip = 0
    fails = []
    for s in sports:
        sid = s["id"]
        if only and sid not in only:
            continue
        dest = os.path.join(IMG_DIR, "%d.jpg" % sid)
        if sid in BAD_IDS:
            if os.path.exists(dest): os.remove(dest)
            manifest[str(sid)] = {"ok": False, "blacklisted": True}
            continue
        if not force and os.path.exists(dest) and os.path.getsize(dest) > 2500:
            skip += 1
            if str(sid) not in manifest or not manifest[str(sid)].get("ok"):
                manifest[str(sid)] = {"ok": True, "source": "disk", "bytes": os.path.getsize(dest)}
            continue
        got = None; source = None
        cands = candidates(s)
        # 主源：pageimages 取词条主图（跟随重定向/override，干净 800px、URL 合法）
        for c in cands:
            try:
                got = wiki_pageimage(c)
                if got: source = "wiki"; break
            except Exception as e:
                print("  wiki err [%s] %s: %s" % (sid, c, e))
            time.sleep(0.6)
        # 兜底①：REST 摘要主图 —— 取该词条自身 lead image（补 pageimages 未分配主图的词条），正题
        if not got:
            for c in cands:
                try:
                    got = wiki_summary_image(c)
                    if got: source = "wiki-summary"; break
                except Exception as e:
                    print("  summary err [%s] %s: %s" % (sid, c, e))
                time.sleep(0.6)
        # 兜底②：搜索（末位，易漂移；仅在前两步全失手时用）
        if not got:
            try:
                got = wiki_search_pageimage(s["name_en"])
                if got: source = "wiki-search"
            except Exception as e:
                print("  search err [%s] %s: %s" % (sid, s["name_en"], e))
            time.sleep(0.6)
        # 兜底③：Commons
        if not got:
            try:
                got = commons_image(s["name_en"])
                if got: source = "commons"
            except Exception as e:
                print("  commons err [%s] %s: %s" % (sid, s["name_en"], e))
            time.sleep(0.6)
        if not got:
            fail += 1; fails.append((sid, s["name_en"]))
            manifest[str(sid)] = {"ok": False, "name": s["name_en"]}
            print("  MISS %-4d %s" % (sid, s["name_en"]))
            continue
        img_url, wtitle = got
        try:
            size = download(img_url, dest)
            ok += 1
            manifest[str(sid)] = {"ok": True, "source": source, "src": img_url,
                                  "title": wtitle, "bytes": size}
            print("  OK   %-4d %-28s [%s] <- %s" % (sid, s["name_en"], source, wtitle))
        except Exception as e:
            fail += 1; fails.append((sid, s["name_en"]))
            manifest[str(sid)] = {"ok": False, "name": s["name_en"], "err": str(e)}
            print("  DLERR %-4d %s: %s" % (sid, s["name_en"], e))
        time.sleep(0.8)

    json.dump(manifest, open(MANIFEST, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("\n=== done: %d ok, %d fail, %d skip (total %d) ===" % (ok, fail, skip, len(sports)))
    if fails:
        print("misses:", ", ".join("%d(%s)" % (i, n) for i, n in fails))

if __name__ == "__main__":
    main()
