import os
import threading

import config

try:
    import pystray
    from PIL import Image
except Exception:
    pystray = None
    Image = None


class Tray:
    def __init__(self, on_show, on_quit):
        self.on_show = on_show
        self.on_quit = on_quit
        self.icon = None
        self.lock = threading.Lock()

    @property
    def available(self):
        return pystray is not None

    def start(self):
        if not self.available:
            return False
        with self.lock:
            if self.icon is not None:
                return True
            path = config.resource_path("logo.png")
            try:
                img = Image.open(path).convert("RGBA").resize((64, 64))
            except Exception:
                img = Image.new("RGBA", (64, 64), (51, 181, 229, 255))
            menu = pystray.Menu(
                pystray.MenuItem("Show Jemper", lambda icon, item: self.on_show(), default=True),
                pystray.MenuItem("Quit", lambda icon, item: self.on_quit()))
            self.icon = pystray.Icon("Jemper", img, config.APP_NAME, menu)
            try:
                self.icon.run_detached()
            except Exception:
                self.icon = None
                return False
        return True

    def stop(self):
        with self.lock:
            ic, self.icon = self.icon, None
        if ic is not None:
            try:
                ic.stop()
            except Exception:
                pass
