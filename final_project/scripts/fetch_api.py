"""Download every Digimon from the Digimon API (https://digi-api.com).

Each record is cached in data/raw/api/, so a second run only downloads what is missing.
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

BASE = "https://digi-api.com/api/v1/digimon"
RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "api"
DETAIL = RAW / "digimon"
HEADERS = {"User-Agent": "DigivolutionsClassProject/1.0 (student course project)"}


def get_json(session, url, tries=4):
    for attempt in range(tries):
        try:
            r = session.get(url, headers=HEADERS, timeout=30)
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            pass
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"could not download {url}")


def main():
    DETAIL.mkdir(parents=True, exist_ok=True)
    session = requests.Session()

    listing = get_json(session, f"{BASE}?pageSize=2000&page=0")
    (RAW / "list.json").write_text(json.dumps(listing, ensure_ascii=False), encoding="utf-8")
    ids = [item["id"] for item in listing["content"]]
    print(f"{len(ids)} Digimon listed (API says {listing['pageable']['totalElements']})")

    todo = [i for i in ids if not (DETAIL / f"{i}.json").exists()]
    print(f"{len(todo)} still to download")

    def fetch(i):
        data = get_json(session, f"{BASE}/{i}")
        (DETAIL / f"{i}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        time.sleep(0.1)
        return i

    done = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _ in pool.map(fetch, todo):
            done += 1
            if done % 200 == 0:
                print(f"  {done}/{len(todo)}", flush=True)
    print("finished:", len(list(DETAIL.glob("*.json"))), "records cached")


if __name__ == "__main__":
    main()
