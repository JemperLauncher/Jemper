import sys
import time
import asyncio
import threading

import settings

try:
    from pypresence import Presence
    _HAS_PYPRESENCE = True
except ImportError:
    _HAS_PYPRESENCE = False

DISCORD_CLIENT_ID = "1497558598664982698"

JEMPER_LOGO_KEY = "jemper"
GAME_ASSETS = {
    "roblox": {"key": "roblox_icon", "label": "Roblox"},
    "minecraft": {"key": "minecraft_icon", "label": "Minecraft"},
}


def client_id():
    return (settings.get("discord_client_id", "") or DISCORD_CLIENT_ID or "").strip() or None


class DiscordActivity:
    def __init__(self):
        self._rpc = None
        self._connected = False
        self._lock = threading.Lock()
        self._start_time = None
        self._current = ("In launcher", JEMPER_LOGO_KEY, "Jemper")
        self.last_error = ""
        self._wanted = False
        self._loop = None

    @property
    def available(self) -> bool:
        return _HAS_PYPRESENCE and bool(client_id())

    @property
    def connected(self) -> bool:
        return self._connected

    def start(self):
        self._wanted = True
        threading.Thread(target=self._retry_loop, daemon=True).start()

    def _retry_loop(self):
        while self._wanted and not self._connected:
            self._start_blocking()
            if self._connected:
                return
            for _ in range(20):
                if not self._wanted:
                    return
                time.sleep(1)

    @staticmethod
    def _new_loop():
        if sys.platform == "win32":
            return asyncio.ProactorEventLoop()
        return asyncio.new_event_loop()

    def _start_blocking(self):
        with self._lock:
            if self._connected:
                return
            if not _HAS_PYPRESENCE:
                self.last_error = "pypresence is not installed"
                return
            if not client_id():
                self.last_error = "Discord Client ID is not set"
                return
            try:
                self._loop = self._new_loop()
                asyncio.set_event_loop(self._loop)
                self._rpc = Presence(client_id(), loop=self._loop)
                self._rpc.connect()
                self._start_time = int(time.time())
                self._connected = True
                self.last_error = ""
            except Exception as e:
                self._rpc = None
                try:
                    if self._loop is not None:
                        self._loop.close()
                except Exception:
                    pass
                self._loop = None
                self.last_error = f"Can't connect to Discord: {e}"
                return
        self._push(*self._current)

    def set_idle(self):
        self._push("In launcher", JEMPER_LOGO_KEY, "Jemper")

    def set_playing(self, game: str, name: str = ""):
        asset = GAME_ASSETS.get(game)
        if asset:
            self._push(f"Playing {asset['label']}", asset["key"], asset["label"])
        else:
            title = name or game
            self._push(f"Playing {title}", JEMPER_LOGO_KEY, title)

    def _push(self, details, large_key, large_text):
        self._current = (details, large_key, large_text)
        if not self._connected or not self._rpc:
            return
        try:
            kw = dict(details=details, state="Launched using Jemper", start=self._start_time,
                      large_image=large_key, large_text=large_text)
            if large_key != JEMPER_LOGO_KEY:
                kw.update(small_image=JEMPER_LOGO_KEY, small_text="Jemper")
            self._rpc.update(**kw)
        except Exception as e:
            self.last_error = f"update failed: {e}"
            self._connected = False

    def stop(self):
        self._wanted = False
        with self._lock:
            if self._connected and self._rpc:
                try:
                    self._rpc.clear()
                    self._rpc.close()
                except Exception:
                    pass
            self._connected = False
            self._rpc = None


discord_activity = DiscordActivity()
