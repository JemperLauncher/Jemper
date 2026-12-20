import os
import json
import hashlib
import threading
import urllib.request
import urllib.error

import config

REWRITE = {}
UA = f"Jemper/{config.APP_VERSION} (github.com/{config.GITHUB_REPO})"


def _rewrite(url):
    for src, dst in REWRITE.items():
        if url.startswith(src):
            return dst + url[len(src):]
    return url


def request(url, data=None, headers=None, method=None, timeout=30):
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    if isinstance(data, (dict, list)):
        data = json.dumps(data).encode("utf-8")
        h.setdefault("Content-Type", "application/json")
    elif isinstance(data, str):
        data = data.encode("utf-8")
    req = urllib.request.Request(_rewrite(url), data=data, headers=h, method=method)
    return urllib.request.urlopen(req, timeout=timeout)


def get_json(url, data=None, headers=None, method=None, timeout=30):
    with request(url, data, headers, method, timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def post_form(url, form, timeout=30):
    import urllib.parse
    body = urllib.parse.urlencode(form).encode("ascii")
    try:
        with request(url, body, {"Content-Type": "application/x-www-form-urlencoded"}, "POST", timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except Exception:
            return {"error": f"http_{e.code}"}


def file_hash(path, algo="sha1"):
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest, sha1=None, sha512=None, size=None, progress=None, cancel=None):
    if os.path.isfile(dest):
        try:
            if sha1 and file_hash(dest, "sha1") == sha1:
                return dest
            if sha512 and file_hash(dest, "sha512") == sha512:
                return dest
            if not sha1 and not sha512 and (size is None or os.path.getsize(dest) == size):
                return dest
        except OSError:
            pass
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    last = None
    for attempt in range(3):
        try:
            h1 = hashlib.sha1()
            h5 = hashlib.sha512()
            with request(url, timeout=60) as r, open(tmp, "wb") as f:
                while True:
                    if cancel is not None and cancel.is_set():
                        raise InterruptedError("cancelled")
                    chunk = r.read(1 << 17)
                    if not chunk:
                        break
                    f.write(chunk)
                    h1.update(chunk)
                    h5.update(chunk)
                    if progress:
                        progress(len(chunk))
            if sha1 and h1.hexdigest() != sha1:
                raise IOError(f"sha1 mismatch for {os.path.basename(dest)}")
            if sha512 and h5.hexdigest() != sha512:
                raise IOError(f"sha512 mismatch for {os.path.basename(dest)}")
            os.replace(tmp, dest)
            return dest
        except InterruptedError:
            raise
        except Exception as e:
            last = e
    try:
        os.remove(tmp)
    except OSError:
        pass
    raise last


class Task:
    def __init__(self, tid, title):
        self.id = tid
        self.title = title
        self.pct = 0.0
        self.msg = ""
        self.done = False
        self.error = ""
        self.result = None
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        self._total = 0
        self._got = 0

    def set(self, pct=None, msg=None):
        if pct is not None:
            self.pct = max(0.0, min(100.0, pct))
        if msg is not None:
            self.msg = msg

    def add_total(self, n):
        with self.lock:
            self._total += n

    def add_bytes(self, n):
        with self.lock:
            self._got += n
            if self._total:
                self.pct = min(99.0, self._got * 100.0 / self._total)

    def view(self):
        return {"id": self.id, "title": self.title, "pct": round(self.pct, 1), "msg": self.msg,
                "done": self.done, "error": self.error}
