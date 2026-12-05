#!/usr/bin/env python3
"""ICE & FIRE: IMDb lists from the IMDb non-commercial datasets (personal, non-commercial use).

Information courtesy of IMDb (https://www.imdb.com). Used with permission.

usage: build_lists.py <download dir with title.basics.tsv.gz + title.ratings.tsv.gz> <output data dir>
"""
import datetime
import gzip
import json
import os
import sys
import time
import urllib.request

# [app slug, IMDb dataset genre, minimum votes]  (same list as the TV app)
GENRES = [
    ("horror", "Horror", 25000), ("sci-fi", "Sci-Fi", 25000), ("crime", "Crime", 25000), ("thriller", "Thriller", 25000),
    ("mystery", "Mystery", 25000), ("animation", "Animation", 25000), ("comedy", "Comedy", 25000), ("drama", "Drama", 50000),
    ("action", "Action", 25000), ("adventure", "Adventure", 25000), ("fantasy", "Fantasy", 25000), ("romance", "Romance", 25000),
    ("war", "War", 10000), ("western", "Western", 10000), ("history", "History", 10000), ("biography", "Biography", 25000),
    ("family", "Family", 25000), ("music", "Music", 10000), ("sport", "Sport", 10000), ("documentary", "Documentary", 5000),
]
GENRE_TOP = 1000
BOTTOM_MIN_VOTES = 10000
ENGLISH_MIN_VOTES = 25000
EN_COUNTRIES = {"United States", "United Kingdom", "Canada", "Australia", "Ireland", "New Zealand"}
CINEMETA = "https://v3-cinemeta.strem.io/meta/movie/%s.json"


def rows(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        next(f)
        for line in f:
            yield line.rstrip("\n").split("\t")


def num(s, cast):
    try:
        return cast(s)
    except (TypeError, ValueError):
        return None


def load(dl):
    ratings = {}
    for r in rows(os.path.join(dl, "title.ratings.tsv.gz")):
        v = num(r[2], int)
        if v and v >= 1000:
            ratings[r[0]] = (num(r[1], float), v)
    movies = {}
    for r in rows(os.path.join(dl, "title.basics.tsv.gz")):
        if r[1] != "movie" or r[0] not in ratings or r[4] == "1":
            continue
        rt, v = ratings[r[0]]
        movies[r[0]] = {"id": r[0], "t": r[2], "o": r[3], "y": num(r[5], int), "g": set(r[8].split(",")) if r[8] != "\\N" else set(), "r": rt, "v": v}
    return movies


def item(m):
    return [m["id"], m["t"], m["y"], m["r"], m["v"]]


def write(out, name, items, extra=None):
    doc = {"updated": datetime.date.today().isoformat(), "source": "IMDb non-commercial datasets", "items": items}
    if extra:
        doc.update(extra)
    with open(os.path.join(out, name), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))


def country_of(tt, cache):
    if tt in cache:
        return cache[tt]
    c = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(CINEMETA % tt, headers={"User-Agent": "ice-fire-data/1.0 (personal TV app)"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                c = (json.load(resp).get("meta") or {}).get("country") or ""
            break
        except Exception as e:  # network hiccup: retry, then give up for this run
            print("cinemeta", tt, e, file=sys.stderr)
            time.sleep(1 + attempt)
    if c is not None:
        cache[tt] = c
    time.sleep(0.15)
    return c


def load_block(out):
    """Hint yapimlari (build_block.py): bu listelerde hic gosterilmez"""
    try:
        with open(os.path.join(out, "block-in.json"), encoding="utf-8") as f:
            ids = json.load(f).get("ids") or ""
    except (OSError, ValueError):
        return set()
    s, v = set(), 0
    for d in ids.split(","):
        if d:
            v += int(d, 36)
            s.add("tt%07d" % v if v < 10000000 else "tt%d" % v)
    return s


def main(dl, out):
    os.makedirs(out, exist_ok=True)
    movies = load(dl)
    block = load_block(out)
    for tt in list(movies):
        if tt in block:
            del movies[tt]
    print("movies with >=1000 votes:", len(movies), "(blocked Indian titles: %d)" % len(block))
    for slug, g, mv in GENRES:
        # 1000'e kadar: az oylu ama yuksek puanli basliklar one gecmesin diye IMDb Top 250 gibi agirlikli puan
        floor = 1000 if g == "Documentary" else 3000
        l = [m for m in movies.values() if g in m["g"] and m["v"] >= floor]
        if l:
            c = sum(m["r"] for m in l) / len(l)
            l.sort(key=lambda m: -((m["v"] / (m["v"] + mv)) * m["r"] + (mv / (m["v"] + mv)) * c))
        write(out, "genre-%s.json" % slug, [item(m) for m in l[:GENRE_TOP]], {"genre": g, "minVotes": floor, "weightVotes": mv})
    b = [m for m in movies.values() if m["v"] >= BOTTOM_MIN_VOTES]
    b.sort(key=lambda m: (m["r"], -m["v"]))
    write(out, "bottom.json", [item(m) for m in b[:100]], {"minVotes": BOTTOM_MIN_VOTES})
    # top English-language movies: IMDb-style weighted rating, first production country English-speaking
    cand = [m for m in movies.values() if m["v"] >= ENGLISH_MIN_VOTES]
    if cand:
        c = sum(m["r"] for m in cand) / len(cand)
        k = ENGLISH_MIN_VOTES
        for m in cand:
            m["w"] = (m["v"] / (m["v"] + k)) * m["r"] + (k / (m["v"] + k)) * c
        cand.sort(key=lambda m: -m["w"])
    cache_path = os.path.join(out, "_country.json")
    try:
        with open(cache_path, encoding="utf-8") as f:
            cache = json.load(f)
    except (OSError, ValueError):
        cache = {}
    eng = []
    for m in cand:
        if len(eng) >= 250:
            break
        cs = country_of(m["id"], cache)
        if cs is None:
            continue
        first = cs.split(",")[0].strip()
        if first in EN_COUNTRIES and "India" not in cs:
            eng.append(m)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    write(out, "english.json", [item(m) for m in eng], {"minVotes": ENGLISH_MIN_VOTES})
    print("english:", len(eng), "bottom:", len(b[:100]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
