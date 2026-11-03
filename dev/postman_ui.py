"""Scoped Postman UI actions. Never type into another foreground application.

Keeps normal zoom. Screenshots are refused if Postman loses foreground.
This operator helper does not read credentials or change Postman data directly.
"""
import argparse
import ctypes
from ctypes import wintypes
from pathlib import Path
import time

import pyautogui

ROOT = Path(__file__).resolve().parents[1]
u = ctypes.windll.user32
u.GetForegroundWindow.restype = wintypes.HWND
u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
k = ctypes.windll.kernel32
k.OpenProcess.restype = wintypes.HANDLE
k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
k.CloseHandle.argtypes = [wintypes.HANDLE]


def is_postman(window):
    process_id = wintypes.DWORD()
    u.GetWindowThreadProcessId(window._hWnd, ctypes.byref(process_id))
    handle = k.OpenProcess(0x1000, False, process_id.value)
    if not handle:
        return False
    try:
        size = wintypes.DWORD(32768)
        name = ctypes.create_unicode_buffer(size.value)
        return bool(k.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size))) and name.value.lower().endswith("\\postman.exe")
    finally:
        k.CloseHandle(handle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["capture", "click", "keys", "move", "scroll"])
    parser.add_argument("--x", type=int, default=0)
    parser.add_argument("--y", type=int, default=0)
    parser.add_argument("--double", action="store_true")
    parser.add_argument("--amount", type=int, default=0)
    parser.add_argument("--keys", default="")
    parser.add_argument("--capture", required=True)
    args = parser.parse_args()
    # Opening the import modal changes Electron's native title to just 'Import'.
    # Verify the owning executable instead of trusting a mutable window title.
    windows = [w for w in pyautogui.getAllWindows() if is_postman(w)]
    if not windows:
        raise RuntimeError("Postman main window unavailable")
    window = next((w for w in windows if w._hWnd == u.GetForegroundWindow()), max(windows, key=lambda w: w.width*w.height))
    pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(window._hWnd, ctypes.byref(pid))
    if window.isMinimized:
        u.ShowWindow(window._hWnd, 9)
        time.sleep(.3)
    if u.GetForegroundWindow() != window._hWnd:
        u.SetForegroundWindow(window._hWnd)
        time.sleep(.2)
    if u.GetForegroundWindow() != window._hWnd:
        raise RuntimeError("Postman not foreground; no input/capture performed")
    if args.action == "click":
        if not 0 <= args.x < window.width or not 0 <= args.y < window.height:
            raise ValueError("Click outside Postman")
        pyautogui.click(window.left + args.x, window.top + args.y, clicks=2 if args.double else 1, interval=.1)
    elif args.action == "scroll":
        if not 0 <= args.x < window.width or not 0 <= args.y < window.height or abs(args.amount) > 100:
            raise ValueError("Scroll outside Postman or excessive amount")
        pyautogui.scroll(args.amount, x=window.left + args.x, y=window.top + args.y)
    elif args.action == "move":
        if not 0 <= args.x < window.width or not 0 <= args.y < window.height:
            raise ValueError("Pointer move outside Postman")
        pyautogui.moveTo(window.left + args.x, window.top + args.y)
    elif args.action == "keys":
        keys = args.keys.split("+")
        if not keys or any(k not in {"ctrl", "shift", "alt", "o", "escape", "tab", "enter", "end", "home"} for k in keys):
            raise ValueError("Unsupported shortcut; zoom keys are deliberately not permitted")
        pyautogui.hotkey(*keys)
    if args.action != "capture":
        time.sleep(.5)
    current_pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(current_pid))
    if current_pid.value != pid.value:
        raise RuntimeError("Postman lost foreground; no screenshot of another application was taken")
    destination = ROOT / "dev/logs" / args.capture
    if destination.name != args.capture or destination.suffix != ".png":
        raise ValueError("Capture must be a PNG filename")
    pyautogui.screenshot(region=(window.left, window.top, window.width, window.height)).save(str(destination))
    print("Postman capture:", destination.relative_to(ROOT))


if __name__ == "__main__":
    main()
