import pyperclip
import pygetwindow as gw
import pyautogui
import time
import psutil
import subprocess
import win32gui
import win32con
import win32com.client
import ctypes
import cv2
import numpy as np
from PIL import Image, ImageGrab


def is_process_running(process_name):
    for prc in psutil.process_iter(["name"]):
        if prc.info["name"] and prc.info["name"].lower() == process_name.lower():
            return True
    return False


def wait_for_process(process_name, timeout=30, interval=0.5):
    start = time.time()
    while time.time() - start < timeout:
        if is_process_running(process_name):
            return True
        time.sleep(interval)
    return False


def wait_for_window(title, timeout=30, interval=0.5):
    start = time.time()
    while time.time() - start < timeout:
        windows = gw.getWindowsWithTitle(title)
        if windows:
            return windows[0]
        time.sleep(interval)
    return None


# ---------- login field detection ----------
# The reference image (assets/riot_username_field.png) is a screenshot of the
# French login form. Matching it as-is fails on other PCs: other client
# language (label text), other Windows display scaling, or the Riot Client
# sitting on a secondary monitor. So we:
#   - only keep the right part of the two fields (no label text -> any language),
#   - try many scales (any DPI / window size),
#   - search inside the Riot Client window, wherever it is (any monitor).
LOGIN_TEMPLATE = "assets/riot_username_field.png"
TEMPLATE_CROP_X = 170          # columns left of this contain the field labels
CLICK_IN_CROP = (60, 38)       # a point inside the username field, crop coords
MATCH_THRESHOLD = 0.75
COARSE_SCALES = [s / 100 for s in range(50, 251, 10)]  # 50% .. 250%

try:  # physical pixels everywhere, so screenshots and clicks line up
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

_template_gray = None


def _load_template():
    global _template_gray
    if _template_gray is None:
        img = Image.open(LOGIN_TEMPLATE).convert("L")
        img = img.crop((TEMPLATE_CROP_X, 0, img.width, img.height))
        _template_gray = np.array(img)
    return _template_gray


def find_riot_client_hwnd(title="Riot Client"):
    hwnd = win32gui.FindWindow(None, title)
    if hwnd:
        return hwnd
    matches = []

    def callback(h, extra):
        if win32gui.IsWindowVisible(h) and title.lower() in win32gui.GetWindowText(h).lower():
            extra.append(h)
        return True

    win32gui.EnumWindows(callback, matches)
    return matches[0] if matches else 0


def _best_match(screen, template, scale):
    """Best TM_CCOEFF_NORMED score of the template resized by `scale` -> (score, loc)."""
    th, tw = int(template.shape[0] * scale), int(template.shape[1] * scale)
    if th < 12 or tw < 12 or th > screen.shape[0] or tw > screen.shape[1]:
        return -1.0, None
    resized = cv2.resize(template, (tw, th), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    result = cv2.matchTemplate(screen, resized, cv2.TM_CCOEFF_NORMED)
    # flat areas (plain colour) give meaningless scores of 1.0: ignore any
    # spot whose contrast is far below the template's own contrast
    screen_f = screen.astype(np.float32)
    mean = cv2.boxFilter(screen_f, -1, (tw, th), normalize=True, borderType=cv2.BORDER_CONSTANT)
    mean_sq = cv2.boxFilter(screen_f * screen_f, -1, (tw, th), normalize=True, borderType=cv2.BORDER_CONSTANT)
    std = np.sqrt(np.maximum(mean_sq - mean * mean, 0))
    oy, ox = th // 2, tw // 2  # boxFilter is centred, matchTemplate is top-left
    std = std[oy:oy + result.shape[0], ox:ox + result.shape[1]]
    result = np.nan_to_num(result, nan=-1.0, posinf=-1.0, neginf=-1.0)
    result[std < resized.std() * 0.5] = -1.0
    _, score, _, loc = cv2.minMaxLoc(result)
    return score, loc


def locate_login_field(hwnd):
    """Return (x, y, score) of a point inside the username field, or (None, None, best_score)."""
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    if right - left < 50 or bottom - top < 50:
        return None, None, 0.0
    shot = ImageGrab.grab(bbox=(left, top, right, bottom), all_screens=True).convert("L")
    screen = np.array(shot)
    template = _load_template()

    # 1) coarse pass on a half-size screenshot, 2) refine around the best scale
    small = cv2.resize(screen, (screen.shape[1] // 2, screen.shape[0] // 2), interpolation=cv2.INTER_AREA)
    best = max(((*_best_match(small, template, s / 2), s) for s in COARSE_SCALES), key=lambda b: b[0])
    fine_scales = [best[2] + d / 100 for d in range(-8, 9, 2)]
    best = max(((*_best_match(screen, template, s), s) for s in fine_scales), key=lambda b: b[0])

    score, loc, scale = best
    if loc is None or score < MATCH_THRESHOLD:
        return None, None, max(score, 0.0)
    x = left + loc[0] + int(CLICK_IN_CROP[0] * scale)
    y = top + loc[1] + int(CLICK_IN_CROP[1] * scale)
    return x, y, score


def wait_for_login_field(timeout=40, interval=0.5, stop_process=None):
    start = time.time()
    best_score = 0.0
    while time.time() - start < timeout:
        if stop_process and is_process_running(stop_process):
            print(f"wait_for_login_field: {stop_process} started (already signed in?), stop waiting")
            return None
        hwnd = find_riot_client_hwnd()
        if hwnd:
            try:
                x, y, score = locate_login_field(hwnd)
            except Exception as e:
                print(f"wait_for_login_field: capture error: {e}")
                x = y = None
                score = 0.0
            best_score = max(best_score, score)
            if x is not None:
                print(f"wait_for_login_field: found (score={score:.2f})")
                return x, y
        time.sleep(interval)
    print(f"wait_for_login_field: not found, best match score={best_score:.2f} (needs {MATCH_THRESHOLD})")
    return None


def force_activate_win32(title):
    hwnd = win32gui.FindWindow(None, title)
    if hwnd == 0:
        def callback(h, extra):
            if title.lower() in win32gui.GetWindowText(h).lower():
                extra.append(h)
            return True
        matches = []
        win32gui.EnumWindows(callback, matches)
        if matches:
            hwnd = matches[0]

    if hwnd == 0:
        print(f"force_activate_win32: window '{title}' not found")
        return False

    try:
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        shell = win32com.client.Dispatch("WScript.Shell")
        shell.SendKeys('%')
        time.sleep(0.1)
        win32gui.SetForegroundWindow(hwnd)
        time.sleep(0.3)
        active_hwnd = win32gui.GetForegroundWindow()
        success = (active_hwnd == hwnd)
        print(f"force_activate_win32: success={success}")
        return success
    except Exception as e:
        print(f"force_activate_win32 error: {e}")
        return False


def copy_and_paste(username, password, stop_process=None):
    print("copy_and_paste: searching for Riot Client window...")
    riot_client_window = wait_for_window("Riot Client", timeout=40)
    if riot_client_window is None:
        print("Riot Client window not found, aborting login")
        return False

    print("copy_and_paste: window found, activating...")
    force_activate_win32("Riot Client")
    time.sleep(0.3)

    print("copy_and_paste: searching for login field image...")
    field_location = wait_for_login_field(timeout=40, stop_process=stop_process)
    if field_location is None:
        print("Login field never appeared, aborting login")
        return False

    # click inside the username field so the paste always lands there
    force_activate_win32("Riot Client")
    pyautogui.click(*field_location)
    time.sleep(0.2)

    print("copy_and_paste: typing username...")
    pyautogui.hotkey("ctrl", "a")
    pyperclip.copy(username)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    pyautogui.press("tab")
    time.sleep(0.2)

    print("copy_and_paste: typing password...")
    pyautogui.hotkey("ctrl", "a")
    pyperclip.copy(password)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    pyautogui.press("enter")

    print("copy_and_paste: done")
    return True


def script_launch(username, password, game):
    if game == "League of legends":
        client_process = "LeagueClientUx.exe"
        launch_args = [
            "C:\\Riot Games\\Riot Client\\RiotClientServices.exe",
            "--launch-product=league_of_legends",
            "--launch-patchline=live",
        ]
    elif game == "Valorant":
        client_process = "VALORANT.exe"
        launch_args = [
            "C:\\Riot Games\\Riot Client\\RiotClientServices.exe",
            "--launch-product=valorant",
            "--launch-patchline=live",
        ]
    else:
        print("Unknown game")
        return

    print(f"script_launch: checking if {client_process} is running...")
    if is_process_running(client_process):
        print(f"{game} is already running")
        return

    if is_process_running("RiotClientServices.exe"):
        print("script_launch: Riot Client already running, logging in directly")
        copy_and_paste(username, password, stop_process=client_process)
    else:
        print("script_launch: launching Riot Client...")
        subprocess.Popen(launch_args)
        if wait_for_process("RiotClientServices.exe", timeout=30):
            print("script_launch: process started, proceeding to login")
            copy_and_paste(username, password, stop_process=client_process)
        else:
            print("Riot Client failed to start in time")