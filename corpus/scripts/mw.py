# -*- coding: utf-8 -*-
"""THBWiki API 客户端：限速、重试、continue 翻页、磁盘缓存。"""
import hashlib
import json
import os
import time

import requests

API = "https://thwiki.cc/api.php"
UA = "TouhouCorpusBuilder/0.1 (corpus build; contact: local@example.com)"
CACHE_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "cache")


class MWError(RuntimeError):
    pass


class MW:
    def __init__(self, api=API, ua=UA, min_interval=0.8, cache=True):
        self.api = api
        self.ua = ua
        self.min_interval = min_interval
        self.cache = cache
        self._last = 0.0
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": ua})
        self.requests_made = 0
        if cache:
            os.makedirs(CACHE_DIR, exist_ok=True)

    def _wait(self):
        gap = time.time() - self._last
        if gap < self.min_interval:
            time.sleep(self.min_interval - gap)
        self._last = time.time()

    def _cache_path(self, params):
        key = json.dumps(params, sort_keys=True, ensure_ascii=False)
        h = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
        return os.path.join(CACHE_DIR, f"{h}.json")

    def call(self, retries=3, **params):
        params["format"] = "json"
        params["formatversion"] = "2"
        path = self._cache_path(params) if self.cache else None

        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)

        last_err = None
        for attempt in range(retries):
            self._wait()
            try:
                r = self._session.get(self.api, params=params, timeout=60)
                self.requests_made += 1
                if r.status_code == 429:
                    time.sleep(5 * (attempt + 1))
                    continue
                r.raise_for_status()
                j = r.json()
                if "error" in j:
                    raise MWError(j["error"])
                if path:
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(j, f, ensure_ascii=False)
                return j
            except MWError:
                raise
            except Exception as e:
                last_err = e
                time.sleep(2 * (attempt + 1))
        raise MWError(f"request failed after {retries}: {last_err}")

    # ---- 语义化封装 ----

    def embedded_in(self, template, ns=0, limit=500):
        """列出所有引用了某模板的页面（比 allpages 精确得多）。"""
        out, cont = [], {}
        while True:
            j = self.call(action="query", list="embeddedin",
                          eititle=f"Template:{template}", einamespace=ns,
                          eilimit=limit, **cont)
            out += [p["title"] for p in j["query"]["embeddedin"]]
            if "continue" not in j:
                break
            cont = j["continue"]
        return out

    def pages_wikitext(self, titles, chunk=50):
        out = {}
        for i in range(0, len(titles), chunk):
            batch = titles[i:i + chunk]
            j = self.call(action="query", prop="revisions",
                          titles="|".join(batch),
                          rvprop="content|timestamp", rvslots="main")
            for pg in j["query"]["pages"]:
                if "revisions" not in pg:
                    continue
                rev = pg["revisions"][0]
                out[pg["title"]] = {
                    "text": rev["slots"]["main"].get("content", ""),
                    "ts": rev["timestamp"],
                    "pageid": pg["pageid"],
                }
        return out

    def search(self, q, limit=10, ns=0):
        j = self.call(action="query", list="search", srsearch=q,
                      srlimit=limit, srnamespace=ns)
        return j["query"]["search"]


def parse_infobox(wikitext, template):
    """解析 {{template|k=v|k=v}} 顶层参数。返回 dict。"""
    start = wikitext.find("{{" + template)
    if start < 0:
        return {}
    body = extract_balanced(wikitext, start)
    if body is None:
        return {}
    inner = body[2:-2]
    parts = split_top_level(inner, "|")
    out = {}
    for p in parts[1:]:
        if "=" not in p:
            continue
        k, v = p.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def extract_balanced(s, start):
    """从 start 处的 {{ 开始，返回配平的整个 {{...}}；失败返回 None。"""
    if not s.startswith("{{", start):
        return None
    depth = 0
    i = start
    n = len(s)
    while i < n - 1:
        pair = s[i:i + 2]
        if pair == "{{":
            depth += 1
            i += 2
            continue
        if pair == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return s[start:i]
            continue
        i += 1
    return None


def split_top_level(s, sep):
    """按顶层分隔符切分，忽略 {{...}} [[...]] 内部的分隔符。"""
    out, buf, i = [], [], 0
    depth_brace = depth_brack = 0
    n = len(s)
    while i < n:
        pair = s[i:i + 2]
        if pair == "{{":
            depth_brace += 1
            buf.append(pair)
            i += 2
            continue
        if pair == "}}":
            depth_brace -= 1
            buf.append(pair)
            i += 2
            continue
        if pair == "[[":
            depth_brack += 1
            buf.append(pair)
            i += 2
            continue
        if pair == "]]":
            depth_brack -= 1
            buf.append(pair)
            i += 2
            continue
        if s[i] == sep and depth_brace == 0 and depth_brack == 0:
            out.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(s[i])
        i += 1
    out.append("".join(buf))
    return out
