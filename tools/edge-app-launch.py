"""用 Edge 的 --app 模式开独立窗口，并先关掉该 profile 的鼠标手势。

用法：py edge-app-launch.py <profile名> <URL>
例：  py edge-app-launch.py 3d-director-app file:///D:/x/3d-director.html
"""

import ctypes
import json
import os
import shutil
import subprocess
import sys
import time

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
CREATE_NO_WINDOW = 0x08000000


def disable_mouse_gesture(profile_dir):
    """关掉该 profile 的内置鼠标手势。

    真正的开关是 edge_mouse_gesture.enabled（默认 true，Edge 只在非默认值时才写
    进 Preferences）；只写 engaged=false 不算数——实测 Edge 启动后会把它重写成
    true。两个都写，engaged 只是记账。
    """
    pref = os.path.join(profile_dir, "Default", "Preferences")
    os.makedirs(os.path.dirname(pref), exist_ok=True)
    data = dict()
    if os.path.isfile(pref):
        try:
            with open(pref, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            data = dict()
        if not os.path.isfile(pref + ".bak"):
            try:
                shutil.copyfile(pref, pref + ".bak")
            except OSError:
                pass
    block = data.get("edge_mouse_gesture")
    if not isinstance(block, dict):
        block = dict()
    block["enabled"] = False
    block["engaged"] = False
    data["edge_mouse_gesture"] = block
    with open(pref, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)


def find_app_pid(profile_name, timeout=25.0):
    """返回 --app 窗口的浏览器主进程 PID。

    msedge.exe 只是启动器：交出 URL 后自己立刻退出（实测 <1s、rc=0），所以
    Popen 出来的那个进程不能代表窗口。
    """
    ps = (
        "Get-CimInstance Win32_Process | "
        "? { $_.Name -like 'msedge*' "
        "-and $_.CommandLine -like '*-app=*' "
        "-and $_.CommandLine -like '*" + profile_name + "*' "
        "-and $_.CommandLine -notlike '*--type=*' } | "
        "Select-Object -First 1 -ExpandProperty ProcessId"
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True, text=True, timeout=15,
                creationflags=CREATE_NO_WINDOW,
            )
            txt = out.stdout.strip()
            if txt:
                return int(txt.split()[0])
        except Exception:
            pass
        time.sleep(0.4)
    return None


def pid_alive(pid):
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "PID eq " + str(pid), "/NH"],
            capture_output=True, text=True, timeout=15,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        return False
    return str(pid) in out.stdout


def wait_window_closed(pid):
    """阻塞到窗口进程退出：先试内核句柄，拿不到句柄就轮询。"""
    handle = ctypes.windll.kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if handle:
        try:
            ctypes.windll.kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)  # INFINITE
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
        return
    while pid_alive(pid):
        time.sleep(1.0)


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: edge-app-launch.py <profile-name> <url>")
    profile_name, url = sys.argv[1], sys.argv[2]
    profile_dir = os.path.join(os.environ["LOCALAPPDATA"], profile_name)
    disable_mouse_gesture(profile_dir)
    launcher = subprocess.Popen(
        [
            EDGE,
            "--app=" + url,
            "--user-data-dir=" + profile_dir,
            "--window-size=1600,1000",
            "--no-first-run",
            "--no-default-browser-check",
        ]
    )
    launcher.wait()
    pid = find_app_pid(profile_name)
    if pid is None:
        print("没等到 Edge 的 --app 窗口进程：" + url, file=sys.stderr)
        sys.exit(1)
    wait_window_closed(pid)
    sys.exit(0)


if __name__ == "__main__":
    main()
