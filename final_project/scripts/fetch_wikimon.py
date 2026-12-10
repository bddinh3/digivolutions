"""Save the Wikimon (https://wikimon.net) page of every Digimon, for English names and levels.

Requests are 61 seconds apart, as Wikimon's robots.txt asks, so a full run takes about
35 minutes. Everything is cached in data/raw/wikimon/, so a second run only fetches what
is missing.

Matching a Digimon to a page:
  1. a page titled exactly like the API name
  2. otherwise, a page whose title is the same once spaces, punctuation and capitals are
     ignored, e.g. "Lucemon(Falldown Mode)" -> "Lucemon: Falldown Mode"
  3. otherwise, ask Wikimon to follow a redirect from the API name
Anything still unmatched is listed for review by clean.py.
"""
import json
import re
import time
from pathlib import Path

import requests

API_URL = "https://wikimon.net/api.php"
HEADERS = {"User-Agent": "DigivolutionsClassProject/1.0 (student course project)"}
DELAY = 61  # seconds between requests, per wikimon.net/robots.txt

ROOT = Path(__file__).resolve().parent.parent
API_LIST = ROOT / "data" / "raw" / "api" / "list.json"
OUT = ROOT / "data" / "raw" / "wikimon"
BATCHES = OUT / "batches"

_last_call = 0.0


def call(params):
    global _last_call
    wait = DELAY - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    for _ in range(4):
        try:
            _last_call = time.time()
            r = requests.get(API_URL, params={**params, "format": "json", "formatversion": 2},
                             headers=HEADERS, timeout=120)
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            pass
        time.sleep(DELAY)
    raise RuntimeError(f"Wikimon request failed: {params}")


def key(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def category_titles():
    path = OUT / "category.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    titles, cont = [], {}
    while True:
        data = call({"action": "query", "list": "categorymembers", "cmtitle": "Category:Digimon",
                     "cmlimit": 500, "cmnamespace": 0, **cont})
        titles += [m["title"] for m in data["query"]["categorymembers"]]
        print(f"  category: {len(titles)} titles", flush=True)
        if "continue" not in data:
            break
        cont = {"cmcontinue": data["continue"]["cmcontinue"]}
    path.write_text(json.dumps(titles, ensure_ascii=False), encoding="utf-8")
    return titles


def main():
    BATCHES.mkdir(parents=True, exist_ok=True)
    api_names = [d["name"] for d in json.loads(API_LIST.read_text(encoding="utf-8"))["content"]]

    titles = category_titles()
    title_set = set(titles)
    by_key = {}
    for t in titles:
        by_key.setdefault(key(t), []).append(t)

    # Steps 1 and 2: match against the category list without any extra requests.
    match = {}
    for name in api_names:
        if name in title_set:
            match[name] = {"title": name, "method": "exact"}
        elif len(by_key.get(key(name), [])) == 1:
            match[name] = {"title": by_key[key(name)][0], "method": "spelling"}
        else:
            match[name] = {"title": None, "method": None}

    # Step 3: fetch page text in batches of 50. Unmatched names are sent as-is so Wikimon
    # can follow a redirect for them.
    wanted = sorted({m["title"] or n for n, m in match.items()})
    batches = [wanted[i:i + 50] for i in range(0, len(wanted), 50)]
    print(f"{len(api_names)} Digimon, {len(wanted)} titles, {len(batches)} batches", flush=True)

    pages, resolve = {}, {}
    for i, batch in enumerate(batches):
        path = BATCHES / f"batch_{i:03d}.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            data = call({"action": "query", "prop": "revisions", "rvprop": "content",
                         "rvslots": "main", "redirects": 1, "titles": "|".join(batch)})
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            print(f"  batch {i + 1}/{len(batches)}", flush=True)
        q = data.get("query", {})
        for x in q.get("normalized", []) + q.get("redirects", []):
            resolve[x["from"]] = x["to"]
        for p in q.get("pages", []):
            if not p.get("missing") and p.get("revisions"):
                pages[p["title"]] = p["revisions"][0]["slots"]["main"]["content"]

    def final(title):
        seen = set()
        while title in resolve and title not in seen:
            seen.add(title)
            title = resolve[title]
        return title

    for name, m in match.items():
        if m["title"] is None:
            t = final(name)
            if t in pages:
                m.update(title=t, method="redirect")
        elif m["title"] not in pages:
            t = final(m["title"])
            m["title"] = t if t in pages else None
            if m["title"] is None:
                m["method"] = None

    (OUT / "pages.json").write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
    (OUT / "match.json").write_text(json.dumps(match, ensure_ascii=False, indent=1), encoding="utf-8")
    counts = {}
    for m in match.values():
        counts[m["method"]] = counts.get(m["method"], 0) + 1
    print("match methods:", counts, flush=True)


if __name__ == "__main__":
    main()
