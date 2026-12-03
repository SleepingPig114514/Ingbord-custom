"""Ingbord 独立窗口启动器（服务器与窗口解耦）。

起一个只绑本机的静态服务，把 /Ingbord/ 映射到 Ingbord-main/dist，再用 Edge 的
--app 模式开一个独立窗口。

服务器是**独立常驻进程**：本脚本第一次运行时用 --serve 把自己重新拉起（脱离控制台
和父进程），自己只负责探测端口、开窗口、退出。关掉窗口、关掉控制台都不会停服务器，
下次双击秒开。

--serve 模式只做一件事：绑 127.0.0.1:8731 并 serve_forever()。
"""

import http.server
import json
import os
import re
import socketserver
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(HERE, "Ingbord-main", "dist")
PORT = 8731
PREFIX = "/Ingbord"
PROFILE = "ingbord-app"

DETACHED = 0x00000008
NEW_GROUP = 0x00000200
BREAKAWAY = 0x01000000

DATA = os.path.join(HERE, "ingbord-data")
PROJECTS = os.path.join(DATA, "projects")
EXPORTS = os.path.join(DATA, "exports")
INDEX_FILE = os.path.join(DATA, "index.json")

_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_ILLEGAL = re.compile(r'[\\/:*?"<>|]')

# 用户经原生对话框亲自选过的路径（realpath）。只放这些加 DATA 以内。
_ALLOWED_PATHS = set()

# 有 Tk 的解释器：原生对话框必须在自己的进程里跑，服务器进程是 pythonw，
# 在服务线程里直接开 Tk 会卡住整个服务，所以另起一个短进程。
_DIALOG_PYTHON = "C:/Python314/python.exe"

# 在对话框进程里执行的脚本。结果写在 argv[1]，mode 在 argv[2]，
# 默认文件名在 argv[3]（可缺）。选中的路径原样落盘，取消就是空串。
_DIALOG_SCRIPT = r"""
import sys
import tkinter
from tkinter import filedialog

result_file = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 else "open"
default_name = sys.argv[3] if len(sys.argv) > 3 else ""

types = [
    ("Clapboard", "*.clapboard"),
    ("JSON", "*.json"),
    ("所有文件", "*.*"),
]

root = tkinter.Tk()
root.withdraw()
try:
    root.attributes("-topmost", True)
except Exception:
    pass
root.update()

chosen = ""
try:
    if mode == "save":
        chosen = filedialog.asksaveasfilename(
            title="另存为",
            initialfile=default_name,
            defaultextension=".clapboard",
            filetypes=types,
        )
    else:
        chosen = filedialog.askopenfilename(title="打开工程", filetypes=types)
finally:
    try:
        root.destroy()
    except Exception:
        pass

with open(result_file, "w", encoding="utf-8") as fh:
    fh.write(chosen or "")
"""


def _safe_under(base, target):
    """target 是否落在 base 之内（含 base 本身）。"""
    base_real = os.path.realpath(base)
    target_real = os.path.realpath(target)
    return target_real == base_real or target_real.startswith(base_real + os.sep)


def _ask_path(mode, default_name=""):
    """弹 Windows 原生文件对话框，返回选中路径；取消或出错返回空串。

    自己（pythonw 服务进程）不开 Tk，另起一个 python.exe 子进程跑对话框，
    用 CREATE_NO_WINDOW 避免闪黑框。结果经临时文件回传。
    """
    python = _DIALOG_PYTHON if os.path.isfile(_DIALOG_PYTHON) else sys.executable
    fd, result_file = tempfile.mkstemp(prefix="ingbord-dlg-", suffix=".txt")
    os.close(fd)
    try:
        subprocess.run(
            [
                python,
                "-c",
                _DIALOG_SCRIPT,
                result_file,
                str(mode or "open"),
                str(default_name or ""),
            ],
            creationflags=0x08000000,  # CREATE_NO_WINDOW
            timeout=120,
            check=False,
        )
        with open(result_file, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except Exception:
        return ""
    finally:
        try:
            os.remove(result_file)
        except Exception:
            pass


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = dict(http.server.SimpleHTTPRequestHandler.extensions_map)
    extensions_map.update(
        {
            ".js": "text/javascript",
            ".mjs": "text/javascript",
            ".glb": "model/gltf-binary",
            ".gltf": "model/gltf+json",
            ".wasm": "application/wasm",
        }
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIST, **kwargs)

    def log_message(self, fmt, *args):
        pass

    def translate_path(self, path):
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if clean.startswith(PREFIX):
            clean = clean[len(PREFIX):]
        if clean in ("", "/"):
            clean = "/index.html"
        return super().translate_path(clean)

    # ---------------- 本地工程库（/api/desktop/*） ----------------

    def _json(self, payload, status=200):
        try:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        except Exception as exc:  # 编码失败也不崩，退化成错误体
            body = json.dumps(
                {"ok": False, "error": "encode failed: " + str(exc)}
            ).encode("utf-8")
            status = 500
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _ensure_dirs(self):
        for d in (DATA, PROJECTS, EXPORTS):
            os.makedirs(d, exist_ok=True)

    def _read_index(self):
        try:
            with open(INDEX_FILE, "r", encoding="utf-8") as fh:
                rows = json.load(fh)
            return rows if isinstance(rows, list) else []
        except Exception:
            return []

    def _write_index(self, rows):
        self._ensure_dirs()
        tmp = INDEX_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, INDEX_FILE)

    def _list(self):
        return self._read_index()

    def _load(self, pid):
        pid = pid or ""
        if not _ID_RE.match(pid):
            return None
        target = os.path.join(PROJECTS, pid + ".json")
        if not _safe_under(DATA, target) or not os.path.isfile(target):
            return None
        try:
            with open(target, "r", encoding="utf-8") as fh:
                content = fh.read()
        except Exception:
            return None
        external_path = None
        for row in self._read_index():
            if isinstance(row, dict) and row.get("id") == pid:
                external_path = row.get("externalPath")
                break
        return {"content": content, "externalPath": external_path}

    def _read(self, file_path):
        if not file_path:
            raise ValueError("filePath required")
        real = os.path.realpath(file_path)
        if not _safe_under(DATA, real) and real not in _ALLOWED_PATHS:
            raise ValueError("path not allowed")
        if not os.path.isfile(real):
            raise ValueError("file not found")
        with open(real, "r", encoding="utf-8") as fh:
            return fh.read()

    def _upsert(self, body):
        if not isinstance(body, dict):
            return {"ok": False, "error": "bad body"}
        pid = body.get("id") or ""
        if not isinstance(pid, str) or not _ID_RE.match(pid):
            return {"ok": False, "error": "invalid id"}
        project_json = body.get("projectJson")
        if project_json is None:
            project_json = ""
        if not isinstance(project_json, str):
            try:
                project_json = json.dumps(project_json, ensure_ascii=False)
            except Exception:
                return {"ok": False, "error": "invalid projectJson"}
        target = os.path.join(PROJECTS, pid + ".json")
        if not _safe_under(DATA, target):
            return {"ok": False, "error": "invalid id"}
        try:
            self._ensure_dirs()
            tmp = target + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(project_json)
            os.replace(tmp, target)

            row = {
                "id": pid,
                "name": body.get("name") or "",
                "updatedAt": body.get("updatedAt"),
                "shotCount": body.get("shotCount"),
                "cover": body.get("cover") or "",
                "externalPath": body.get("externalPath") or "",
            }
            rows = self._read_index()
            out = []
            replaced = False
            for old in rows:
                if isinstance(old, dict) and old.get("id") == pid:
                    if not replaced:
                        out.append(row)
                        replaced = True
                else:
                    out.append(old)
            if not replaced:
                out.append(row)
            self._write_index(out)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _delete(self, body):
        if not isinstance(body, dict):
            return {"ok": False, "error": "bad body"}
        pid = body.get("id") or ""
        if not isinstance(pid, str) or not _ID_RE.match(pid):
            return {"ok": False, "error": "invalid id"}
        target = os.path.join(PROJECTS, pid + ".json")
        try:
            if _safe_under(DATA, target) and os.path.isfile(target):
                os.remove(target)
            rows = [
                r
                for r in self._read_index()
                if not (isinstance(r, dict) and r.get("id") == pid)
            ]
            self._write_index(rows)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _write(self, body):
        if not isinstance(body, dict):
            return {"ok": False, "error": "bad body"}
        file_path = body.get("filePath") or ""
        content = body.get("content")
        if not isinstance(file_path, str) or not file_path:
            return {"ok": False, "error": "filePath required"}
        if not isinstance(content, str):
            content = "" if content is None else str(content)
        real = os.path.realpath(file_path)
        if not _safe_under(DATA, real) and real not in _ALLOWED_PATHS:
            return {"ok": False, "error": "path not allowed"}
        try:
            parent = os.path.dirname(real)
            if parent:
                os.makedirs(parent, exist_ok=True)
            tmp = real + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(content)
            os.replace(tmp, real)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _save_dialog(self, body):
        if not isinstance(body, dict):
            body = {}
        name = body.get("defaultName") or "project"
        name = _ILLEGAL.sub("_", str(name)).strip()
        if not name:
            name = "project"
        if not name.lower().endswith(".clapboard"):
            name = name + ".clapboard"
        chosen = _ask_path("save", name)
        if not chosen:
            return {"canceled": True, "filePath": None}
        _ALLOWED_PATHS.add(os.path.realpath(chosen))
        return {"canceled": False, "filePath": chosen}

    def _open_dialog(self):
        chosen = _ask_path("open")
        if not chosen:
            return {"canceled": True, "filePath": None, "content": None}
        real = os.path.realpath(chosen)
        _ALLOWED_PATHS.add(real)
        try:
            with open(real, "r", encoding="utf-8") as fh:
                text = fh.read()
        except Exception as exc:
            return {
                "canceled": True,
                "filePath": chosen,
                "content": None,
                "error": str(exc),
            }
        return {"canceled": False, "filePath": chosen, "content": text}

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/desktop/list":
            return self._json(self._list())
        if path == "/api/desktop/load":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return self._json(self._load(qs.get("id", [""])[0]))
        if path == "/api/desktop/read":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            try:
                content = self._read(qs.get("filePath", [""])[0])
            except Exception as exc:
                return self._json({"content": None, "error": str(exc)}, 400)
            return self._json({"content": content})
        return super().do_GET()

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            body = json.loads(raw.decode("utf-8")) if raw else dict()
        except Exception:
            return self._json({"ok": False, "error": "bad json"}, 400)
        path = self.path.split("?")[0]
        if path == "/api/desktop/upsert":
            return self._json(self._upsert(body))
        if path == "/api/desktop/delete":
            return self._json(self._delete(body))
        if path == "/api/desktop/write":
            return self._json(self._write(body))
        if path == "/api/desktop/save-dialog":
            return self._json(self._save_dialog(body))
        if path == "/api/desktop/open-dialog":
            return self._json(self._open_dialog())
        return self._json({"ok": False, "error": "unknown"}, 404)


def ready():
    """服务器是否已经在 8731 上应答。"""
    probe = "http://127.0.0.1:" + str(PORT) + PREFIX + "/index.html"
    try:
        urllib.request.urlopen(probe, timeout=1).read(64)
        return True
    except Exception:
        return False


def start_server_detached():
    """用当前解释器以 --serve 把自己重新拉起成常驻进程。

    三个标志一起给是为了脱离控制台 + 独立进程组 + 允许脱离作业对象：只给
    DETACHED 时，某些父进程仍会在关闭时带走子进程。BREAKAWAY 在部分环境会
    OSError，退回两标志。
    """
    cmd = [sys.executable, os.path.abspath(__file__), "--serve"]
    try:
        subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=DETACHED | NEW_GROUP | BREAKAWAY,
            close_fds=True,
        )
    except OSError:
        subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=DETACHED | NEW_GROUP,
            close_fds=True,
        )


def serve():
    """常驻模式：只起服务；除了 bind 失败，不会再返回。"""
    for d in (DATA, PROJECTS, EXPORTS):
        os.makedirs(d, exist_ok=True)
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), Handler)
    httpd.daemon_threads = True
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()


def main():
    if not ready():
        if not os.path.isdir(DIST):
            sys.exit("dist 不存在：" + DIST + "\n先在 Ingbord-main 里跑 npm run build")
        start_server_detached()
        deadline = time.time() + 30
        while time.time() < deadline:
            if ready():
                break
            time.sleep(0.2)

    url = "http://127.0.0.1:" + str(PORT) + PREFIX + "/"
    launcher = os.path.join(HERE, "edge-app-launch.py")
    try:
        subprocess.Popen([sys.executable, launcher, PROFILE, url]).wait()
    except Exception:
        # 窗口起不来也不影响服务器：它是独立进程。
        pass


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve()
    else:
        main()
