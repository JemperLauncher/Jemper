import os
import sys
import platform

import config
import settings
from backend import Backend, API_METHODS

IS_WINDOWS = platform.system() == "Windows"


def log_error(name):
    import time
    import traceback
    try:
        with open(os.path.join(settings.APP_DIR, "jemper.log"), "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {name}\n{traceback.format_exc()}\n")
    except OSError:
        pass


def make_api(backend):
    class Api:
        pass
    for name in API_METHODS:
        def bind(n):
            def call(self, *args):
                try:
                    return getattr(backend, n)(*args)
                except Exception:
                    log_error(n)
                    return None
            call.__name__ = n
            return call
        setattr(Api, name, bind(name))
    return Api()


def fix_taskbar_icon():
    if not IS_WINDOWS:
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Jemper.Launcher")
    except Exception:
        pass


def main():
    import webview
    fix_taskbar_icon()
    backend = Backend()
    api = make_api(backend)
    web_dir = config.resource_path("web")
    frameless = not settings.get("native_titlebar", False)
    backend.frameless = frameless
    window = webview.create_window(
        f"{config.APP_NAME} {config.APP_VERSION}", os.path.join(web_dir, "index.html"),
        js_api=api, width=1280, height=780, min_size=(980, 620), background_color="#0a0c10",
        frameless=frameless, easy_drag=False)
    backend.attach(window)
    try:
        window.events.minimized += backend.on_minimized
    except Exception:
        pass
    icon = config.resource_path("iconstandart.ico")
    webview.start(icon=icon if os.path.exists(icon) else None, debug="--debug" in sys.argv)


if __name__ == "__main__":
    main()
