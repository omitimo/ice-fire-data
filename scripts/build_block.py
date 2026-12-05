#!/usr/bin/env python3
"""ICE & FIRE: list of Indian productions (Bollywood, Tollywood, ...) to hide in the TV app.

Source: TMDB API (origin country India or an Indian original language), IMDb ids via TMDB external ids.
Needs the TMDB_KEY secret. Output: data/block-in.json  {"ids": "<base36 deltas of sorted IMDb numbers>"}
"""
import concurrent.futures
import datetime
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

KEY = os.environ.get("TMDB_KEY", "").strip()
API = "https://api.themoviedb.org/3/"
LANGS = "hi|ta|te|ml|kn|bn|mr|pa|gu|or|as|bho"
OUT = sys.argv[1] if len(sys.argv) > 1 else "data"
_lock = threading.Lock()
_last = [0.0]


def get(path, **q):
    q["api_key"] = KEY
    url = API + path + "?" + urllib.parse.urlencode(q)
    for attempt in range(6):
        with _lock:  # ~35 requests per second at most
            wait = _last[0] + 1 / 35.0 - time.time()
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ice-fire-data/1.0"}), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {}
            time.sleep(2 + attempt * 2)
        except Exception:
            time.sleep(2 + attempt * 2)
    return {}


def discover(media, extra):
    ids, page, total = set(), 1, 1
    while page <= total and page <= 500:
        j = get("discover/" + media, page=page, **extra)
        total = j.get("total_pages") or 0
        for r in j.get("results") or []:
            ids.add(r["id"])
        page += 1
    return ids


def main():
    if not KEY:
        print("TMDB_KEY yok: Hint listesi atlandi")
        return
    os.makedirs(OUT, exist_ok=True)
    cache_path = os.path.join(OUT, "_inmap.json")
    try:
        with open(cache_path, encoding="utf-8") as f:
            cache = json.load(f)
    except (OSError, ValueError):
        cache = {}
    cache.setdefault("movie", {})
    cache.setdefault("tv", {})
    year_now = datetime.date.today().year
    found = {"movie": set(), "tv": set()}
    jobs = []
    for y in range(1913, year_now + 2):
        for extra in ({"with_origin_country": "IN"}, {"with_original_language": LANGS}):
            e = dict(extra, primary_release_year=y, **{"vote_count.gte": 1})
            jobs.append(("movie", e))
    for extra in ({"with_origin_country": "IN"}, {"with_original_language": LANGS}):
        jobs.append(("tv", dict(extra, **{"vote_count.gte": 1})))
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        for (media, _), ids in zip(jobs, ex.map(lambda j: discover(*j), jobs)):
            found[media] |= ids
    print("movies:", len(found["movie"]), "series:", len(found["tv"]))
    todo = [(m, i) for m in ("movie", "tv") for i in found[m] if str(i) not in cache[m]]
    print("new external ids:", len(todo))

    def ext(job):
        m, i = job
        j = get("%s/%d/external_ids" % (m, i))
        imdb = j.get("imdb_id") or ""
        return m, i, int(imdb[2:]) if imdb.startswith("tt") and imdb[2:].isdigit() else 0

    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        for n, (m, i, num) in enumerate(ex.map(ext, todo)):
            cache[m][str(i)] = num
            if n and n % 2000 == 0:
                print("..", n)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, separators=(",", ":"), sort_keys=True)
    nums = sorted({v for m in ("movie", "tv") for k, v in cache[m].items() if v and int(k) in found[m]})
    deltas, prev = [], 0
    for v in nums:
        deltas.append(base36(v - prev))
        prev = v
    with open(os.path.join(OUT, "block-in.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": datetime.date.today().isoformat(), "source": "TMDB (origin country India or Indian original language)",
                   "n": len(nums), "ids": ",".join(deltas)}, f, separators=(",", ":"))
    print("blocked IMDb ids:", len(nums))


def base36(n):
    s = ""
    while True:
        n, r = divmod(n, 36)
        s = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + s
        if not n:
            return s


if __name__ == "__main__":
    main()
