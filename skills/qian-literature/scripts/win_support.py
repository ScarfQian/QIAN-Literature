"""Native Windows browser discovery and opt-in, per-user Chrome registration."""

import os
from pathlib import Path


# Look up actual, named executables. Never execute a URL association command from the registry.
BINARIES = {
    "chrome": ("Google/Chrome/Application/chrome.exe",),
    "edge": ("Microsoft/Edge/Application/msedge.exe",),
    "firefox": ("Mozilla Firefox/firefox.exe",),
    "brave": ("BraveSoftware/Brave-Browser/Application/brave.exe",),
    "chromium": ("Chromium/Application/chrome.exe",),
    "opera": (
        "Opera/launcher.exe",
        "Opera/opera.exe",
        "Programs/Opera/opera.exe",
        "Programs/Opera/launcher.exe",
    ),
    "vivaldi": ("Vivaldi/Application/vivaldi.exe",),
    "arc": ("Microsoft/WindowsApps/Arc.exe",),
}


def app_path(name):
    import winreg

    key = "Software\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + name
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as handle:
                    value, kind = winreg.QueryValueEx(handle, None)
                if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                    continue
                location = Path(os.path.expandvars(value.strip().strip('"')))
                if (
                    location.is_absolute()
                    and len(location.drive) == 2
                    and location.name.casefold() == name.casefold()
                    and location.is_file()
                ):
                    return location
            except OSError:
                continue
    return None


def browsers():
    roots = (
        os.environ.get(key)
        for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
    )
    roots = list(dict.fromkeys(Path(s) for s in roots if s and Path(s).is_absolute()))
    found = {}
    for key, suffixes in BINARIES.items():
        choices = (root / tail for root in roots for tail in suffixes)
        selected = next((path for path in choices if path.is_file()), None)
        if selected is None and key not in {"chromium", "arc"}:
            name = "opera.exe" if key == "opera" else Path(suffixes[0]).name
            selected = app_path(name)
            if key == "chrome" and selected and "chromium" in (p.casefold() for p in selected.parts):
                selected = None
        if selected:
            found[key] = selected
    return found


def registration(host, manifest, action):
    """Only operate on this host's default value. Never overwrite a different registration."""
    import winreg

    key = "Software\\Google\\Chrome\\NativeMessagingHosts\\" + host
    hive = winreg.HKEY_CURRENT_USER
    try:
        with winreg.OpenKey(hive, key) as handle:
            current, kind = winreg.QueryValueEx(handle, None)
            if kind != winreg.REG_SZ or Path(current) != manifest:
                raise ValueError("Chrome 已有其他接收程序使用此名称，未更改登记。")
            children, values, _ = winreg.QueryInfoKey(handle)
    except FileNotFoundError:
        if action != "install":
            return False
        with winreg.CreateKeyEx(hive, key, 0, winreg.KEY_SET_VALUE) as handle:
            winreg.SetValueEx(handle, None, 0, winreg.REG_SZ, str(manifest))
        return True
    if action == "remove":
        if children or values != 1:
            raise ValueError("Chrome 登记中有其他设置，未删除。")
        winreg.DeleteKey(hive, key)
        return False
    return True
