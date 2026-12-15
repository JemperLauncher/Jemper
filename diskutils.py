import os
import string
import time
import platform

IS_WINDOWS = platform.system() == "Windows"

SKIP_DIR_NAMES = {
    "$recycle.bin", "system volume information", "windows", "programdata",
    "node_modules", ".git", "appdata", "temp", "tmp", "recovery",
    "msocache", "perflogs", "boot", "config.msi", "$windows.~bt",
    "$windows.~ws", "hiberfil.sys", "pagefile.sys",
}

_DRIVE_REMOVABLE, _DRIVE_FIXED = 2, 3


def list_all_drives():
    if IS_WINDOWS:
        import ctypes
        drives = []
        kernel32 = ctypes.windll.kernel32
        bitmask = kernel32.GetLogicalDrives()
        for i, letter in enumerate(string.ascii_uppercase):
            if bitmask & (1 << i):
                drive = f"{letter}:\\"
                if kernel32.GetDriveTypeW(drive) in (_DRIVE_REMOVABLE, _DRIVE_FIXED):
                    drives.append(drive)
        return drives

    drives = ["/"]
    for base in ("/mnt", "/media", "/Volumes", "/run/media"):
        if os.path.isdir(base):
            for entry in os.listdir(base):
                p = os.path.join(base, entry)
                if os.path.isdir(p) and p not in drives:
                    drives.append(p)
    return drives


def safe_walk(root, max_depth=6, deadline=None):
    try:
        root_depth = root.rstrip(os.sep).count(os.sep)
    except Exception:
        return
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, onerror=lambda e: None):
        if deadline is not None and time.time() > deadline:
            return
        depth = dirpath.rstrip(os.sep).count(os.sep) - root_depth
        if depth >= max_depth:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIR_NAMES and not d.startswith('.')]
        yield dirpath, dirnames, filenames


def find_file_on_all_drives(filename, max_depth=6, per_drive_seconds=8,
                            global_deadline=None, progress_cb=None):
    target = filename.lower()
    for drive in list_all_drives():
        if global_deadline is not None and time.time() > global_deadline:
            if progress_cb:
                progress_cb("Time limit reached, skipping remaining drives...")
            return None
        if progress_cb:
            progress_cb(f"Scanning {drive} for {filename}...")
        drive_deadline = time.time() + per_drive_seconds
        if global_deadline is not None:
            drive_deadline = min(drive_deadline, global_deadline)
        for dirpath, _dirnames, filenames in safe_walk(drive, max_depth=max_depth, deadline=drive_deadline):
            for f in filenames:
                if f.lower() == target:
                    return os.path.join(dirpath, f)
    return None


def find_dir_on_all_drives(dirname, has_subdir=None, max_depth=4, per_drive_seconds=6,
                           global_deadline=None, progress_cb=None):
    target = dirname.lower()
    for drive in list_all_drives():
        if global_deadline is not None and time.time() > global_deadline:
            return None
        if progress_cb:
            progress_cb(f"Looking for {dirname} on {drive}...")
        drive_deadline = time.time() + per_drive_seconds
        if global_deadline is not None:
            drive_deadline = min(drive_deadline, global_deadline)
        for dirpath, dirnames, _files in safe_walk(drive, max_depth=max_depth, deadline=drive_deadline):
            if os.path.basename(dirpath).lower() == target:
                if has_subdir is None or has_subdir.lower() in [d.lower() for d in dirnames]:
                    return dirpath
    return None
