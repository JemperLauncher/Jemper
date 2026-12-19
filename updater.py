import json
import re
import hashlib
import urllib.request

import config
import settings

API = "https://api.github.com/repos/{repo}/releases?per_page=15"


def parse_version(text: str):
    text = (text or "").strip().lstrip("vV")
    main, _, pre = text.partition("-")
    nums = [int(n) for n in re.findall(r"\d+", main)][:4]
    nums += [0] * (4 - len(nums))
    pre_nums = tuple(int(n) for n in re.findall(r"\d+", pre))
    return (tuple(nums), 0 if pre else 1, pre_nums)


def is_newer(remote: str, local: str) -> bool:
    return parse_version(remote) > parse_version(local)


def signature(rel) -> str:
    assets = sorted((a.get("name", ""), a.get("size", 0), a.get("updated_at", ""), a.get("id", 0)) for a in rel.get("assets", []) or [])
    raw = json.dumps([rel.get("id"), rel.get("name"), (rel.get("body") or "").strip(), rel.get("published_at"), assets], sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def accept(info) -> None:
    if info and info.get("kind") == "revised":
        settings.set("release_seen", {"version": config.APP_VERSION, "sig": info["sig"]})


def repo() -> str:
    return (settings.get("github_repo", "") or config.GITHUB_REPO or "").strip().strip("/")


def _fetch_json(url: str):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{config.APP_NAME}/{config.APP_VERSION}",
    })
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check():
    r = repo()
    if not r:
        return None, "GITHUB_REPO not set"
    try:
        releases = _fetch_json(API.format(repo=r))
    except Exception as e:
        return None, str(e)

    best = None
    for rel in releases if isinstance(releases, list) else []:
        if rel.get("draft") or not rel.get("tag_name"):
            continue
        rank = (parse_version(rel["tag_name"]), rel.get("published_at") or "")
        if best is None or rank > best[0]:
            best = (rank, rel)
    if best is None:
        return None, None
    best = best[1]
    tag = best["tag_name"]
    sig = signature(best)
    if is_newer(tag, config.APP_VERSION):
        kind = "new_version"
    elif parse_version(tag) == parse_version(config.APP_VERSION):
        seen = settings.get("release_seen", {}) or {}
        if seen.get("version") != config.APP_VERSION:
            settings.set("release_seen", {"version": config.APP_VERSION, "sig": sig})
            return None, None
        if seen.get("sig") == sig:
            return None, None
        kind = "revised"
    else:
        return None, None

    download = ""
    for asset in best.get("assets", []):
        if asset.get("name", "").lower().endswith((".exe", ".zip", ".msi")):
            download = asset.get("browser_download_url", "")
            break
    return {
        "version": tag,
        "kind": kind,
        "sig": sig,
        "key": tag if kind == "new_version" else f"{tag}#{sig}",
        "name": best.get("name") or tag,
        "notes": (best.get("body") or "").strip(),
        "page_url": best.get("html_url", f"https://github.com/{r}/releases"),
        "download_url": download,
    }, None
