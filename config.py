import os
import sys

APP_NAME = "Jemper"
APP_VERSION = "0.5.2-beta"
GITHUB_REPO = "JemperLauncher/Jemper"


def resource_path(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)
