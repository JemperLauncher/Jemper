import json
import re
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
        if best is None or parse_version(rel["tag_name"]) > parse_version(best["tag_name"]):
            best = rel
    if best is None:
        return None, None
    if not is_newer(best["tag_name"], config.APP_VERSION):
        return None, None

    download = ""
    for asset in best.get("assets", []):
        if asset.get("name", "").lower().endswith((".exe", ".zip", ".msi")):
            download = asset.get("browser_download_url", "")
            break
    return {
        "version": best["tag_name"],
        "name": best.get("name") or best["tag_name"],
        "notes": (best.get("body") or "").strip(),
        "page_url": best.get("html_url", f"https://github.com/{r}/releases"),
        "download_url": download,
    }, None
