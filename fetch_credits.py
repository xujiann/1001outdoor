#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
为 _images.json 里每张真实图补【署名】：作者 + 许可证(+URL) + 文件页链接。
从图片 src URL 还原 Commons/Wikipedia 文件名，查 imageinfo extmetadata。
写回 _images.json 每条的 credit 字段：{author,license,licenseUrl,page}。
用法: python fetch_credits.py [--force]
"""
import json, os, re, sys, time, html, urllib.parse, urllib.request, urllib.error

for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass

import fetch_images as FI                                # 复用 wiki_pageimage 还原 src

ROOT = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(ROOT, "_images.json")
UA = "1001outdoor/1.0 (educational bilingual outdoor-sports gallery; contact popstudy@gmail.com)"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
ENWIKI_API = "https://en.wikipedia.org/w/api.php"

def http_json(url, retries=4):
    last = None
    for a in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503) and a < retries:
                time.sleep(3.0 * (a + 1)); continue
            raise
        except Exception as e:
            last = e
            if a < retries:
                time.sleep(2.0 * (a + 1)); continue
            raise
    raise last

def file_title_and_api(src):
    """从图片 URL 还原 File:名 + 该走哪个 API（commons 或 en.wikipedia 本地文件）。
    缩略图 URL 结构 .../thumb/h/hh/<真名>/<宽度>px-... → 取【倒数第二段】才是真实文件名，
    这样对 svg/webp/tif/webm 等（缩略图会加渲染后缀或双横线）也能拿到正确原名。"""
    path = src.split("?")[0]
    if "/thumb/" in path:
        segs = path.split("/thumb/")[1].split("/")
        realname = segs[2] if len(segs) >= 4 else segs[-1]
    else:
        realname = path.split("/")[-1]
    title = "File:" + urllib.parse.unquote(realname)
    api = ENWIKI_API if "/wikipedia/en/" in src else COMMONS_API
    return title, api

TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")
def clean(s):
    if not s: return ""
    s = html.unescape(TAG.sub(" ", s))
    s = s.replace("‎", "").replace("‏", "")
    return WS.sub(" ", s).strip()

def get_credit(src):
    title, api = file_title_and_api(src)
    q = urllib.parse.urlencode({
        "action": "query", "titles": title,
        "prop": "imageinfo", "iiprop": "extmetadata|url", "format": "json",
    })
    d = http_json(api + "?" + q)
    pages = (d.get("query", {}) or {}).get("pages") or {}
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        em = ii.get("extmetadata") or {}
        author = clean((em.get("Artist") or {}).get("value", ""))
        # 作者过长（含机构长串）截断
        if len(author) > 80: author = author[:77] + "…"
        lic = clean((em.get("LicenseShortName") or {}).get("value", ""))
        licurl = (em.get("LicenseUrl") or {}).get("value", "") or ""
        page = ii.get("descriptionurl", "") or ""
        if not (author or lic or page):
            return None
        return {"author": author or "—", "license": lic or "—",
                "licenseUrl": licurl, "page": page}
    return None

def resolve_src(v):
    """返回图片 src；disk 条目无 src → 用其 title 还原（File: 直取，文章名走 pageimages）。"""
    if v.get("src"):
        return v["src"]
    t = (v.get("title") or "").strip()
    if not t:
        return None
    if t.lower().startswith("file:"):
        q = urllib.parse.urlencode({"action": "query", "titles": t,
            "prop": "imageinfo", "iiprop": "url", "iiurlwidth": 800, "format": "json"})
        d = http_json(COMMONS_API + "?" + q)
        for p in ((d.get("query", {}) or {}).get("pages") or {}).values():
            ii = (p.get("imageinfo") or [{}])[0]
            return ii.get("thumburl") or ii.get("url")
        return None
    g = FI.wiki_pageimage(t)                              # 文章名 → 主图 URL
    return g[0] if g else None

def main():
    force = "--force" in sys.argv
    man = json.load(open(MANIFEST, encoding="utf-8"))
    ok = fail = skip = 0
    for sid, v in man.items():
        if not v.get("ok"):
            continue
        if not force and v.get("credit"):
            skip += 1; continue
        src = None
        try:
            src = resolve_src(v)
        except Exception as e:
            print("  SRC ERR %-4s %s" % (sid, str(e)[:40]))
        if not src:
            v["credit"] = {"author": "—", "license": "—", "licenseUrl": "", "page": ""}
            fail += 1; print("  MISS %-4s (no src)" % sid); continue
        if not v.get("src"):
            v["src"] = src                                # 回填 src
        try:
            c = get_credit(src)
        except Exception as e:
            print("  ERR %-4s %s" % (sid, str(e)[:50])); c = None
        if c:
            v["credit"] = c; ok += 1
            print("  OK  %-4s %-22s [%s]" % (sid, c["author"][:22], c["license"]))
        else:
            v["credit"] = {"author": "—", "license": "—", "licenseUrl": "", "page": ""}
            fail += 1
            print("  MISS %-4s" % sid)
        time.sleep(0.5)
    json.dump(man, open(MANIFEST, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("\n=== credits: %d ok, %d miss, %d skip ===" % (ok, fail, skip))

if __name__ == "__main__":
    main()
