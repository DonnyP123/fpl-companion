"""Thin client for the unofficial FPL API.

Set FPL_FIXTURE_DIR to read saved JSON files instead of the network (used by tests).
File names mirror the URL path with "/" replaced by "__", e.g. entry__123__history.json.
"""
import json
import os
import time

import requests

BASE = "https://fantasy.premierleague.com/api/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                  "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
    "Accept": "application/json",
}


class FPL:
    def __init__(self, fixture_dir=None, pause=0.25):
        self.fixture_dir = fixture_dir or os.environ.get("FPL_FIXTURE_DIR")
        self.pause = pause
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self._cache = {}
        self.calls = 0

    def get(self, path, query=""):
        path = path.strip("/") + "/" + (("?" + query) if query else "")
        if path in self._cache:
            return self._cache[path]
        if self.fixture_dir:
            key = path.split("?")[0].strip("/").replace("/", "__")
            if query:
                key += "__" + query.replace("=", "_").replace("&", "_")
            fname = os.path.join(self.fixture_dir, key + ".json")
            if not os.path.exists(fname):
                raise FileNotFoundError(fname)
            with open(fname) as f:
                data = json.load(f)
        else:
            data = self._fetch(path)
        self._cache[path] = data
        return data

    def _fetch(self, path, tries=4):
        last = None
        for i in range(tries):
            try:
                r = self.session.get(BASE + path, timeout=30)
                self.calls += 1
                if r.status_code == 200:
                    time.sleep(self.pause)
                    return r.json()
                if r.status_code == 404:
                    raise FileNotFoundError(path)
                last = f"HTTP {r.status_code}: {r.text[:160].strip()!r}"
            except requests.RequestException as e:  # network hiccup
                last = str(e)
            print(f"  retry {i + 1} for {path}: {last}")
            time.sleep(2 * (i + 1))
        raise RuntimeError(f"FPL API failed for {path}: {last}")

    # convenience wrappers -------------------------------------------------
    def bootstrap(self):
        return self.get("bootstrap-static")

    def fixtures(self):
        return self.get("fixtures")

    def entry(self, tid):
        return self.get(f"entry/{tid}")

    def history(self, tid):
        return self.get(f"entry/{tid}/history")

    def transfers(self, tid):
        return self.get(f"entry/{tid}/transfers")

    def picks(self, tid, gw):
        return self.get(f"entry/{tid}/event/{gw}/picks")

    def live(self, gw):
        return self.get(f"event/{gw}/live")

    def element_summary(self, pid):
        return self.get(f"element-summary/{pid}")

    def league(self, lid):
        results, page, name = [], 1, None
        while True:
            d = self.get(f"leagues-classic/{lid}/standings",
                         f"page_standings={page}" if page > 1 else "")
            name = d.get("league", {}).get("name", name)
            st = d.get("standings", {})
            results.extend(st.get("results", []))
            if not st.get("has_next") or page >= 20:
                break
            page += 1
        return {"name": name, "results": results}
