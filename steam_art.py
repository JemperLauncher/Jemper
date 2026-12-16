import os
import re
import json
import time
import urllib.parse
import urllib.request

from settings import APP_DIR

ART_DIR = os.path.join(APP_DIR, "art")
os.makedirs(ART_DIR, exist_ok=True)

FILES = {"header": "header.jpg", "hero": "library_hero.jpg", "poster": "library_600x900.jpg"}
HOSTS = (
    "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/{file}",
    "https://cdn.akamai.steamstatic.com/steam/apps/{appid}/{file}",
    "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{appid}/{file}",
)
MISSING_TTL = 7 * 24 * 3600
UA = "Mozilla/5.0 (Jemper launcher)"


def _path(appid, kind):
    return os.path.join(ART_DIR, str(appid), FILES[kind])


def _missing_marker(appid, kind):
    return _path(appid, kind) + ".missing"


def cached(appid, kind):
    p = _path(appid, kind)
    return p if os.path.exists(p) and os.path.getsize(p) > 0 else None


def _http_get(url, timeout=8, limit=8_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(limit + 1)
    if len(data) > limit:
        raise ValueError("image too large")
    return data


def _looks_like_image(data):
    return data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"


def _store_header_url(appid):
    try:
        raw = _http_get(f"https://store.steampowered.com/api/appdetails?appids={appid}&filters=basic", limit=2_000_000)
        info = json.loads(raw.decode("utf-8")).get(str(appid), {})
        return (info.get("data") or {}).get("header_image")
    except Exception:
        return None


def fetch(appid, kind):
    appid = str(appid)
    have = cached(appid, kind)
    if have:
        return have
    marker = _missing_marker(appid, kind)
    try:
        if os.path.exists(marker) and time.time() - os.path.getmtime(marker) < MISSING_TTL:
            return None
    except OSError:
        pass

    urls = [h.format(appid=appid, file=FILES[kind]) for h in HOSTS]
    data = None
    for i, url in enumerate(urls + ([None] if kind == "header" else [])):
        if url is None:
            url = _store_header_url(appid)
            if not url:
                break
        try:
            blob = _http_get(url)
            if _looks_like_image(blob):
                data = blob
                break
        except Exception:
            continue

    dest = _path(appid, kind)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if data is None:
        try:
            with open(marker, "w") as f:
                f.write(str(int(time.time())))
        except OSError:
            pass
        return None
    tmp = dest + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, dest)
    return dest


def remove(appid, kind):
    for p in (_path(appid, kind), _missing_marker(appid, kind)):
        try:
            os.remove(p)
        except OSError:
            pass


def _norm(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def search_appid(name):
    try:
        url = ("https://store.steampowered.com/api/storesearch/?l=english&cc=US&term="
               + urllib.parse.quote(name))
        items = json.loads(_http_get(url, limit=1_000_000).decode("utf-8")).get("items", [])
    except Exception:
        return None
    want = _norm(name)
    for it in items:
        got = _norm(it.get("name"))
        if got == want or (want and (got.startswith(want) or want.startswith(got)) and len(got) >= 4):
            return str(it.get("id"))
    return "-"


def cache_size_bytes():
    total = 0
    for root, _d, files in os.walk(ART_DIR):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def clear_cache():
    import shutil
    shutil.rmtree(ART_DIR, ignore_errors=True)
    os.makedirs(ART_DIR, exist_ok=True)
