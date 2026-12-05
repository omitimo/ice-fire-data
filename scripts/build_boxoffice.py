#!/usr/bin/env python3
"""ICE & FIRE: box office page data.

- weekend: last weekend's US box office top 10 (Box Office Mojo; fallback The Numbers)
- now:     films in US theaters now (TMDB now_playing)
- soon:    upcoming US theatrical releases with a YouTube trailer (TMDB discover)
Every film carries TMDB id, IMDb id, poster/backdrop path and a YouTube trailer id.
Indian productions are left out (same rule as block-in.json).
Needs the TMDB_KEY secret. Output: data/boxoffice.json
"""
import datetime
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

KEY = os.environ.get("TMDB_KEY", "").strip()
API = "https://api.themoviedb.org/3/"
OUT = sys.argv[1] if len(sys.argv) > 1 else "data"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
IN_LANGS = {"hi", "ta", "te", "ml", "kn", "bn", "mr", "pa", "gu", "or", "as", "bho"}
TODAY = datetime.date.today()


def web(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml", "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def tm(path, **q):
    q["api_key"] = KEY
    url = API + path + "?" + urllib.parse.urlencode(q)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ice-fire-data/1.0"}), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {}
            time.sleep(2 + attempt * 3)
        except Exception:
            time.sleep(2 + attempt * 3)
    return {}


def text(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).replace("\xa0", " ").strip()


def money(s):
    m = re.search(r"\$\s*([\d,]+)", s or "")
    return int(m.group(1).replace(",", "")) if m else 0


def table_rows(page):
    """[(header names), [cells...] per row] for the first data table"""
    t = re.search(r"<table[^>]*>(.*?)</table>", page, re.S)
    if not t:
        return [], []
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", t.group(1), re.S)
    heads, out = [], []
    for r in rows:
        th = re.findall(r"<th[^>]*>(.*?)</th>", r, re.S)
        if th and not heads:
            heads = [text(x) for x in th]
            continue
        td = re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)
        if td:
            out.append(td)
    return heads, out


def col(heads, *names):
    for i, h in enumerate(heads):
        for n in names:
            if h.lower().startswith(n.lower()):
                return i
    return -1


def bom_weekend():
    idx = web("https://www.boxofficemojo.com/weekend/by-year/%d/" % TODAY.year)
    weeks = re.findall(r'href="(/weekend/(\d{4})W(\d{2})/)', idx)
    if not weeks:
        idx = web("https://www.boxofficemojo.com/weekend/by-year/%d/" % (TODAY.year - 1))
        weeks = re.findall(r'href="(/weekend/(\d{4})W(\d{2})/)', idx)
    if not weeks:
        raise RuntimeError("bom: no weekends")
    link = max(weeks, key=lambda w: (int(w[1]), int(w[2])))[0]
    page = web("https://www.boxofficemojo.com" + link)
    title = text((re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S) or re.search(r"<title>(.*?)</title>", page, re.S)).group(1))
    heads, rows = table_rows(page)
    ci = {"rank": col(heads, "Rank"), "rel": col(heads, "Release"), "gross": col(heads, "Gross"), "total": col(heads, "Total Gross"), "weeks": col(heads, "Weeks"), "th": col(heads, "Theaters")}
    out = []
    for td in rows[:10]:
        rl = re.search(r'href="(/release/rl\d+/)', td[ci["rel"]] if ci["rel"] >= 0 else "")
        name = text(td[ci["rel"]]) if ci["rel"] >= 0 else ""
        tt = ""
        if rl:
            try:
                m = re.search(r"/title/(tt\d+)/", web("https://www.boxofficemojo.com" + rl.group(1)))
                tt = m.group(1) if m else ""
            except Exception as e:
                print("release page:", name, e)
            time.sleep(0.6)
        out.append({"rank": len(out) + 1, "title": name, "tt": tt,
                    "wk": money(td[ci["gross"]]) if ci["gross"] >= 0 else 0,
                    "tot": money(td[ci["total"]]) if ci["total"] >= 0 else 0,
                    "weeks": int(re.sub(r"\D", "", text(td[ci["weeks"]])) or 0) if ci["weeks"] >= 0 else 0})
    if len(out) < 5:
        raise RuntimeError("bom: table parse (%d rows)" % len(out))
    return {"source": "Box Office Mojo", "label": re.sub(r"^\s*Domestic\s*", "", title).replace(" Box Office", "").strip(), "items": out}


def numbers_weekend():
    page = web("https://www.the-numbers.com/weekend-box-office-chart")
    title = text((re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S) or re.search(r"<title>(.*?)</title>", page, re.S)).group(1))
    out = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        td = re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)
        mv = re.search(r'href="/movie/[^"]*\((\d{4})\)[^"]*"[^>]*>(.*?)</a>', r, re.S)
        if not td or not mv:
            continue
        cash = [money(x) for x in td if "$" in x]
        out.append({"rank": len(out) + 1, "title": text(mv.group(2)), "year": int(mv.group(1)), "tt": "",
                    "wk": cash[0] if cash else 0, "tot": cash[-1] if len(cash) > 1 else 0, "weeks": 0})
        if len(out) == 10:
            break
    if len(out) < 5:
        raise RuntimeError("the-numbers: table parse (%d rows)" % len(out))
    return {"source": "The Numbers", "label": title.replace("Weekend Box Office Chart for", "").strip(), "items": out}


def pick_trailer(videos):
    vs = [v for v in (videos or {}).get("results", []) if v.get("site") == "YouTube" and re.match(r"^[A-Za-z0-9_-]{11}$", v.get("key", ""))]
    if not vs:
        return ""
    def score(v):
        return ((v.get("type") == "Trailer") * 8 + (v.get("type") == "Teaser") * 3 + bool(v.get("official")) * 4 +
                (v.get("iso_639_1") in ("en", None)) * 2 + (int(v.get("size") or 0) >= 1080), v.get("published_at") or "")
    return max(vs, key=score)["key"]


_seen = {}


def film(tmdb_id, extra=None):
    """TMDB details -> compact film dict (None if Indian / unusable)"""
    if tmdb_id in _seen:
        f = _seen[tmdb_id]
    else:
        d = tm("movie/%d" % tmdb_id, language="en-US", append_to_response="videos,external_ids,release_dates")
        f = None
        if d and d.get("id"):
            ctry = set(d.get("origin_country") or []) | {c.get("iso_3166_1") for c in d.get("production_countries") or []}
            if d.get("original_language") not in IN_LANGS and "IN" not in (d.get("origin_country") or []) and not (ctry == {"IN"}):
                yt = pick_trailer(d.get("videos"))
                if not yt:  # some films only have trailers listed without a language filter
                    yt = pick_trailer(tm("movie/%d/videos" % tmdb_id))
                rd = d.get("release_date") or ""
                for c in (d.get("release_dates") or {}).get("results", []):
                    if c.get("iso_3166_1") == "US":
                        ds = sorted(x.get("release_date", "")[:10] for x in c.get("release_dates", []) if x.get("type") in (2, 3))
                        if ds:
                            rd = ds[0]
                f = {"tm": d["id"], "tt": (d.get("external_ids") or {}).get("imdb_id") or d.get("imdb_id") or "", "t": d.get("title") or "",
                     "y": (rd or "")[:4], "rd": rd, "pp": d.get("poster_path") or "", "bp": d.get("backdrop_path") or "",
                     "r": round(float(d.get("vote_average") or 0), 1), "vc": int(d.get("vote_count") or 0), "g": [x.get("name") for x in d.get("genres") or []][:3],
                     "rt": int(d.get("runtime") or 0), "ov": (d.get("overview") or "")[:400], "yt": yt, "pop": round(float(d.get("popularity") or 0), 1)}
        _seen[tmdb_id] = f
    if f and extra:
        f = dict(f, **extra)
    return f


def main():
    if not KEY:
        sys.exit("TMDB_KEY missing")
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "boxoffice.json")
    old = {}
    try:
        old = json.load(open(path))
    except Exception:
        pass
    # 1) weekend top 10
    wk = None
    for fn in (numbers_weekend, bom_weekend):
        try:
            wk = fn()
            print("weekend from", wk["source"], "-", wk["label"], len(wk["items"]))
            break
        except Exception as e:
            print("weekend source failed:", fn.__name__, e)
    weekend = []
    if wk:
        for it in wk["items"]:
            tid = 0
            if it["tt"]:
                r = tm("find/" + it["tt"], external_source="imdb_id")
                mr = r.get("movie_results") or []
                tid = mr[0]["id"] if mr else 0
            if not tid:
                r = tm("search/movie", query=it["title"], **({"primary_release_year": it["year"]} if it.get("year") else {}))
                rs = r.get("results") or []
                tid = rs[0]["id"] if rs else 0
            f = film(tid, {"rank": it["rank"], "wk": it["wk"], "tot": it["tot"], "weeks": it["weeks"]}) if tid else None
            if f:
                if not f["tt"]:
                    f["tt"] = it["tt"]
                weekend.append(f)
            else:
                print("weekend: no TMDB match for", it["title"])
    elif old.get("weekend"):
        weekend, wk = old["weekend"], {"source": old.get("weekendSource", ""), "label": old.get("weekendLabel", "")}
    top_ids = {f["tm"] for f in weekend}
    # 2) in theaters now
    now, ids = [], []
    for pg in (1, 2, 3):
        r = tm("movie/now_playing", region="US", language="en-US", page=pg)
        ids += [x["id"] for x in r.get("results", []) if x.get("original_language") not in IN_LANGS]
    for i in ids:
        if i in top_ids or any(n["tm"] == i for n in now):
            continue
        f = film(i)
        # yeniden gosterimler (eski filmler) haric: son ~5 ayda vizyona girenler
        if f and f["pp"] and (TODAY - datetime.timedelta(days=160)).isoformat() <= (f["rd"] or "0") <= TODAY.isoformat():
            now.append(f)
    now.sort(key=lambda f: -f["pop"])
    now = now[:30]
    # 3) coming soon (US theatrical, next ~8 months), only with a trailer
    soon, seen = [], set()
    lo, hi = (TODAY + datetime.timedelta(days=1)).isoformat(), (TODAY + datetime.timedelta(days=240)).isoformat()
    for pg in range(1, 9):
        r = tm("discover/movie", region="US", language="en-US", sort_by="popularity.desc", with_release_type="2|3",
               **{"release_date.gte": lo, "release_date.lte": hi, "page": pg})
        for x in r.get("results", []):
            if x["id"] in seen or x.get("original_language") in IN_LANGS:
                continue
            seen.add(x["id"])
            f = film(x["id"])
            if f and f["yt"] and f["pp"] and f["rd"] and f["rd"] > TODAY.isoformat() and f["pop"] >= 3:
                soon.append(f)
        if r.get("total_pages", 0) <= pg or len(soon) >= 70:
            break
    soon.sort(key=lambda f: (f["rd"], -f["pop"]))
    wdate = ""
    m = re.search(r"([A-Z][a-z]+ \d{1,2}, \d{4})", (wk or {}).get("label", ""))
    if m:
        try:
            wdate = datetime.datetime.strptime(m.group(1), "%B %d, %Y").date().isoformat()
        except ValueError:
            pass
    data = {"updated": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), "weekendSource": wk["source"] if wk else "",
            "weekendLabel": wk["label"] if wk else "", "weekendDate": wdate or old.get("weekendDate", ""), "weekend": weekend, "now": now, "soon": soon}
    json.dump(data, open(path, "w"), ensure_ascii=False, separators=(",", ":"))
    print("weekend %d | now %d | soon %d | %d bytes" % (len(weekend), len(now), len(soon), os.path.getsize(path)))


if __name__ == "__main__":
    main()
