# -*- coding: utf-8 -*-
r"""全城去处大赏 · 桌面启动器（PyInstaller 入口）

双击 exe 之后发生的事：
  1. 在后台线程里起本地服务（源码\server.py 的逻辑已经打进 exe）
  2. 轮询 /api/health，等它返回 200
  3. 用系统自带 Edge 的「应用模式」打开一个独立窗口：没有地址栏、没有标签页
  4. 守着这个窗口；窗口关掉 → 进程退出 → 本地服务跟着停、端口释放

找不到 Edge 时依次退到 Chrome、默认浏览器；用默认浏览器时没法感知窗口关闭，
就弹一个提示框顶住，点了「确定」服务才停。

命令行（调试/验收用）：
  全城去处.exe --port 8899        指定端口（默认 8787，被占用自动顺延）
  全城去处.exe --no-open          只起服务，不开窗口
  全城去处.exe --调试端口 9333    给浏览器加 --remote-debugging-port，验收时用
"""
import argparse
import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser

窗口标题关键字 = "全城去处大赏"


# ---------- 路径 ----------
def 根目录():
    r"""exe 所在目录（打包后）或 源码\ 目录（源码运行时）。启动日志与浏览器临时配置都放这里。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def 写启动日志(消息):
    行 = "%s [启动器] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), 消息)
    try:
        with open(os.path.join(根目录(), "启动日志.txt"), "a", encoding="utf-8") as f:
            f.write(行 + "\n")
    except Exception:
        pass
    try:
        if sys.stdout is not None:
            print(行, flush=True)
    except Exception:
        pass


def 提示框(标题, 正文, 图标=0x40):
    """windowed 模式下没有控制台，出错必须弹框，否则用户只看到「双击没反应」。"""
    try:
        ctypes.windll.user32.MessageBoxW(None, 正文, 标题, 图标)
    except Exception:
        pass


# ---------- 端口 ----------
def 端口空闲(端口):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 端口))
        return True
    except OSError:
        return False
    finally:
        s.close()


def 选端口(首选):
    for p in range(首选, 首选 + 21):
        if 端口空闲(p):
            return p
    return None


# ---------- 窗口 ----------
def 找我们的窗口(pid):
    """返回「我们自己启动的那个浏览器进程」名下的可见窗口 [(句柄, 标题)]。

    不能按标题全屏找：用户自己开着的浏览器里也可能有一个同名标签页，
    按标题找会把别人的窗口当成我们的，「窗口关了」就会误判。
    只按进程号找，就不会认错。"""
    结果 = []
    try:
        user32 = ctypes.windll.user32
        回调类型 = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def 回调(hwnd, _lparam):
            if user32.IsWindowVisible(hwnd):
                拥有者 = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(拥有者))
                if 拥有者.value == pid:
                    长度 = user32.GetWindowTextLengthW(hwnd)
                    if 长度 > 0:
                        buf = ctypes.create_unicode_buffer(长度 + 1)
                        user32.GetWindowTextW(hwnd, buf, 长度 + 1)
                        结果.append((hwnd, buf.value))
            return True

        user32.EnumWindows(回调类型(回调), 0)
    except Exception:
        pass
    return 结果


def _注册表路径(名字):
    try:
        import winreg
        键 = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\%s" % 名字
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 键) as k:
            return winreg.QueryValue(k, None) or ""
    except Exception:
        return ""


def 浏览器候选():
    """先 Edge 后 Chrome；环境变量路径和注册表都查一遍。"""
    候选 = []
    根列表 = [os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""),
             os.environ.get("LOCALAPPDATA", "")]
    for 根 in 根列表:
        if 根:
            候选.append(os.path.join(根, "Microsoft", "Edge", "Application", "msedge.exe"))
    候选.append(_注册表路径("msedge.exe"))
    for 根 in 根列表:
        if 根:
            候选.append(os.path.join(根, "Google", "Chrome", "Application", "chrome.exe"))
    候选.append(_注册表路径("chrome.exe"))
    去重 = []
    for p in 候选:
        if p and p not in 去重 and os.path.isfile(p):
            去重.append(p)
    return 去重


def 建临时配置目录():
    """每次启动用一个独立的浏览器配置目录。

    这样浏览器一定会另起一个进程（而不是把窗口交给已经在跑的那个），
    我们才能靠「那个进程退出了」判断窗口被关掉了。"""
    根 = os.path.join(根目录(), "edge-profile")
    try:
        os.makedirs(根, exist_ok=True)
    except Exception:
        根 = os.path.join(tempfile.gettempdir(), "quanchu-edge-profile")
        os.makedirs(根, exist_ok=True)
    目录 = os.path.join(根, "run-%s" % time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(目录, exist_ok=True)
    return 目录


def 清旧配置目录():
    """清掉 6 小时以前遗留的临时配置目录（上次异常退出留下的）。"""
    根 = os.path.join(根目录(), "edge-profile")
    try:
        现在 = time.time()
        for name in os.listdir(根):
            if not name.startswith("run-"):
                continue
            p = os.path.join(根, name)
            try:
                if 现在 - os.path.getmtime(p) > 6 * 3600:
                    shutil.rmtree(p, ignore_errors=True)
            except Exception:
                pass
    except Exception:
        pass


def 打开应用窗口(地址, 调试端口=None):
    """返回 (进程, 临时配置目录, 浏览器路径)；一个浏览器都找不到时返回 (None, "", "")。"""
    候选 = 浏览器候选()
    if not 候选:
        return None, "", ""
    exe = 候选[0]
    配置目录 = 建临时配置目录()
    参数 = [
        exe,
        "--app=" + 地址,
        "--user-data-dir=" + 配置目录,
        "--no-first-run",
        "--no-default-browser-check",
        "--window-size=1280,880",
        "--window-position=60,40",
    ]
    if 调试端口:
        参数.append("--remote-debugging-port=%d" % 调试端口)
        参数.append("--remote-allow-origins=*")
    try:
        proc = subprocess.Popen(参数, close_fds=True)
    except Exception as e:
        写启动日志("启动浏览器失败（%s）：%s: %s" % (exe, type(e).__name__, e))
        return None, 配置目录, exe
    return proc, 配置目录, exe


# ---------- 服务 ----------
def 起服务线程(端口):
    """在后台线程里跑 server.main()。用 sys.argv 传参，不改 server.py 的 main 签名。"""
    os.environ["KB_NO_REEXEC"] = "1"  # 源码运行时也别让 server.py 重执行，否则启动器会被顶掉

    def 跑():
        try:
            import server
            sys.argv = ["server.py", "--port", str(端口), "--no-open", "--host", "127.0.0.1"]
            server.main()
        except SystemExit as e:
            写启动日志("服务退出，退出码 %s" % e.code)
        except Exception as e:
            写启动日志("服务线程异常：%s: %s" % (type(e).__name__, e))

    线程 = threading.Thread(target=跑, name="kb-server", daemon=True)
    线程.start()
    return 线程


def 等健康(端口, 线程, 超时秒=120):
    地址 = "http://127.0.0.1:%d/api/health" % 端口
    截止 = time.time() + 超时秒
    while time.time() < 截止:
        try:
            with urllib.request.urlopen(地址, timeout=10) as r:
                if r.status == 200:
                    return json.loads(r.read().decode("utf-8"))
        except Exception:
            pass
        if not 线程.is_alive():
            return None
        time.sleep(0.3)
    return None


def 记录解析到的路径():
    """把 frozen 下真实解析到的路径写进日志，验收时用来确认没走 _MEIPASS。"""
    try:
        import server
        import search
        写启动日志("程序目录=%s" % server.程序目录)
        写启动日志("项目根=%s" % server.项目根)
        写启动日志("工具目录=%s" % server.工具目录)
        写启动日志("知识库根=%s" % server.知识库根)
        写启动日志("定位来源=%s" % server.定位来源)
        写启动日志("search 模块=%s" % os.path.abspath(search.__file__))
        写启动日志("模型脚本=%s" % server.LLM脚本)
    except Exception as e:
        写启动日志("记录路径失败：%s: %s" % (type(e).__name__, e))


def main():
    ap = argparse.ArgumentParser(description="全城去处大赏 · 桌面启动器")
    ap.add_argument("--port", type=int, default=None, help="端口，默认 8787，被占用自动顺延")
    ap.add_argument("--no-open", action="store_true", help="只起服务，不开窗口")
    ap.add_argument("--调试端口", type=int, default=None, help="给浏览器加远程调试端口，验收用")
    args = ap.parse_args()

    写启动日志("启动器开始运行；exe=%s；frozen=%s" % (sys.executable, bool(getattr(sys, "frozen", False))))
    清旧配置目录()

    首选 = args.port or int(os.environ.get("KB_PORT", "8787") or 8787)
    端口 = 选端口(首选)
    if 端口 is None:
        提示框("全城去处大赏", "端口 %d 到 %d 都被占用了。\n\n"
               "关掉占端口的程序再双击一次，或者用 --port 指定一个空闲端口。" % (首选, 首选 + 20), 0x10)
        写启动日志("没有空闲端口，退出")
        return 1
    if 端口 != 首选:
        写启动日志("端口 %d 被占用，自动改用 %d" % (首选, 端口))

    线程 = 起服务线程(端口)
    记录解析到的路径()

    健康 = 等健康(端口, 线程)
    if 健康 is None:
        提示框("全城去处大赏", "本地服务没能起来（等了 2 分钟）。\n\n"
               "看一下 exe 同级的 启动日志.txt 和 server.log。", 0x10)
        写启动日志("健康检查超时，退出")
        return 1
    写启动日志("健康检查通过：%s" % json.dumps(健康, ensure_ascii=False))

    if args.no_open:
        写启动日志("--no-open：只起服务，端口 %d，进程结束即停止" % 端口)
        try:
            while 线程.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        return 0

    地址 = "http://127.0.0.1:%d" % 端口
    proc, 配置目录, 浏览器 = 打开应用窗口(地址, args.调试端口)
    if proc is None:
        写启动日志("没有找到 Edge/Chrome，改用默认浏览器")
        try:
            webbrowser.open(地址)
        except Exception as e:
            写启动日志("默认浏览器也打不开：%s: %s" % (type(e).__name__, e))
        提示框("全城去处大赏",
               "已在默认浏览器里打开：\n%s\n\n"
               "这台电脑没找到 Edge 或 Chrome 的应用模式，所以没法感知窗口关闭。\n"
               "点「确定」就会停掉本地服务。" % 地址)
        写启动日志("用户确认后停止服务")
        return 0

    写启动日志("已用应用模式打开窗口：%s" % 浏览器)

    # 等窗口真的出现（最多 30 秒）
    出现 = False
    截止 = time.time() + 30
    while time.time() < 截止:
        if proc.poll() is not None:
            break
        if 找我们的窗口(proc.pid):
            出现 = True
            break
        time.sleep(0.25)
    if not 出现:
        if proc.poll() is not None:
            提示框("全城去处大赏", "浏览器没能打开窗口。\n\n"
                   "服务已经停了。看看同目录的 启动日志.txt。", 0x10)
            写启动日志("浏览器进程提前退出（退出码 %s），没等到窗口" % proc.returncode)
            return 1
        # 浏览器进程还活着，只是没找到属于它的窗口：不能因此判定失败，继续守着
        写启动日志("30 秒内没找到属于本浏览器进程的窗口，但浏览器还活着；继续守着")
    else:
        窗口 = 找我们的窗口(proc.pid)
        写启动日志("应用窗口已出现：%s" % "；".join("%s(%s)" % (h, t) for h, t in 窗口))

    # 守着窗口：浏览器进程退出，或它名下的窗口连续 3 秒都不在了，就认为用户关掉了窗口
    连续不见 = 0
    while True:
        if proc.poll() is not None:
            写启动日志("浏览器进程已退出（退出码 %s）" % proc.returncode)
            break
        if 找我们的窗口(proc.pid):
            连续不见 = 0
        else:
            连续不见 += 1
            if 连续不见 >= 6:
                写启动日志("应用窗口已关闭")
                break
        time.sleep(0.5)

    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
    except Exception:
        pass
    if 配置目录:
        shutil.rmtree(配置目录, ignore_errors=True)
    写启动日志("服务停止，端口 %d 释放" % 端口)
    return 0


if __name__ == "__main__":
    sys.exit(main())
