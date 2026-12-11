# -*- coding: utf-8 -*-
r"""全城去处大赏 · 桌面版构建脚本（可重复执行）

在项目根目录执行：

    python 源码\打包\build.py            全量构建：重新出 exe + 拷数据
    python 源码\打包\build.py --同步      只刷新数据（改了前端/加了条目用，不用重打包）
    python 源码\打包\build.py --link      数据用目录联接指回项目目录，改了立刻生效
    python 源码\打包\build.py --清空      只删掉产物和中间文件

产物：服务\全城去处\全城去处.exe
中间文件（build、spec、构建记录）都留在 源码\打包\ 里，不会散到项目别处。

成品是自包含的：exe、_internal、前端 web\、知识库副本、llm_call.py、
知识库定位.json、模型配置.yaml（只有占位符）都在同一个文件夹里，
整包拷到别的盘、别的电脑，双击就能用。

明确不进成品的（按用户决定）：
  * 字体分片 assets/fonts/*.woff2 —— 字体是爱给网下载件，只留本地；
    fonts.css 保留，缺字体时前端按字体栈落回系统字体，布局不塌。
  * 验收目录与验收截图、运行日志 server.log、启动日志.txt、edge-profile。
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

这里 = os.path.dirname(os.path.abspath(__file__))          # 源码\打包
源码目录 = os.path.dirname(这里)                             # 源码
项目根 = os.path.dirname(源码目录)
知识库目录 = os.path.join(项目根, "知识库")

产物目录 = os.path.join(项目根, "服务")
产物名 = "全城去处"
产物根 = os.path.join(产物目录, 产物名)
中间目录 = os.path.join(这里, "build")
构建记录 = os.path.join(这里, "构建记录.json")

# exe 同级要有的数据（server.py 按「exe 所在目录」解析，所以必须摆成一样的结构）
要拷的单文件 = [
    (os.path.join(源码目录, "index.html"), "index.html"),
    (os.path.join(源码目录, "llm_call.py"), "llm_call.py"),
    (os.path.join(这里, "怎么用.md"), "怎么用.md"),
]
要拷的目录 = [
    (os.path.join(源码目录, "web"), "web"),
    (知识库目录, "知识库"),
]

# 成品根目录里由脚本生成的两个文件
定位文件内容 = {
    "知识库根": "知识库",
    "说明": "成品形态的显式定位文件。值相对本文件自身所在目录解析，"
            "所以整包拷到任意盘符、任意路径都不用改。",
}
模型配置模板 = """# 全城去处大赏 · 模型配置（模板）
#
# 这个文件只放占位符，不含任何真实密钥。留空时程序按默认行为运行：
#   模型走本机 Mavis 登录态，接口地址走内置默认值。
# 想改的话，把下面三项填上；填了就以这里为准。
#
# base_url  模型接口根地址，例如 https://api.example.com/v1
# model     模型名，例如 minimax/MiniMax-M4
# api_key   你的密钥；只在本机内存里用，不会写进日志、不会回显给网页

base_url:
model:
api_key:
"""


def 打印(消息):
    print(消息, flush=True)


def 哈希(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest()


def 是联接(path):
    try:
        if os.path.islink(path):
            return True
        if hasattr(os.path, "isjunction") and os.path.isjunction(path):
            return True
    except Exception:
        pass
    return False


def 安全删除(path):
    """删目录时遇到目录联接只摘链接，绝不跟进到目标目录里去删用户的库。"""
    if not os.path.lexists(path):
        return
    if 是联接(path):
        os.rmdir(path)
        return
    if os.path.isdir(path):
        for name in os.listdir(path):
            安全删除(os.path.join(path, name))
        os.rmdir(path)
    else:
        os.remove(path)


def 排除规则(源根):
    """copytree 用的 ignore 回调：把不该进成品的东西挡在门外。"""

    def 忽略(目录, 名字列表):
        相对 = os.path.relpath(目录, 源根).replace(os.sep, "/")
        出 = []
        for 名 in 名字列表:
            if 名 == "__pycache__" or 名.endswith((".pyc", ".pyo", ".log")):
                出.append(名)
            elif 名 in ("启动日志.txt", "edge-profile", "验收", "截图"):
                出.append(名)
            elif 相对 == "assets/fonts" and 名 != "fonts.css":
                # 字体分片与字体自检产物只留本地；fonts.css 的字体栈声明要留着
                出.append(名)
        return 出

    return 忽略


def 拷目录(源, 目标):
    安全删除(目标)
    shutil.copytree(源, 目标, ignore=排除规则(源))


def 建联接(源, 目标):
    安全删除(目标)
    os.makedirs(os.path.dirname(目标), exist_ok=True)
    r = subprocess.run(["cmd", "/c", "mklink", "/J", 目标, 源],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("建目录联接失败：%s / %s" % (目标, (r.stdout or "") + (r.stderr or "")))


def 数文件(目录):
    n = 0
    for _dp, _dn, fn in os.walk(目录):
        n += len(fn)
    return n


def 同步数据(用联接=False):
    os.makedirs(产物根, exist_ok=True)
    for 源, 相对 in 要拷的单文件:
        if not os.path.isfile(源):
            raise RuntimeError("缺文件：%s" % 源)
        目标 = os.path.join(产物根, 相对)
        os.makedirs(os.path.dirname(目标), exist_ok=True)
        shutil.copy2(源, 目标)
    for 源, 相对 in 要拷的目录:
        if not os.path.isdir(源):
            raise RuntimeError("缺目录：%s" % 源)
        目标 = os.path.join(产物根, 相对)
        if 用联接:
            建联接(源, 目标)
        else:
            拷目录(源, 目标)

    with open(os.path.join(产物根, "知识库定位.json"), "w", encoding="utf-8") as f:
        json.dump(定位文件内容, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(os.path.join(产物根, "模型配置.yaml"), "w", encoding="utf-8") as f:
        f.write(模型配置模板)

    打印("数据已就位：%s" % 产物根)
    打印("  web 文件数：%d" % 数文件(os.path.join(产物根, "web")))
    # 逐城报数：成品里的知识库是整份拷过去的，新增城市不用改这里
    知识库产物 = os.path.join(产物根, "知识库")
    for 名 in sorted(os.listdir(知识库产物)):
        路径 = os.path.join(知识库产物, 名)
        if os.path.isdir(路径) and 名 != "工具":
            打印("  知识库\\%s 文件数：%d" % (名, 数文件(路径)))
    字体目录 = os.path.join(产物根, "web", "assets", "fonts")
    字体文件数 = 数文件(字体目录) if os.path.isdir(字体目录) else 0
    有fonts = os.path.isfile(os.path.join(字体目录, "fonts.css"))
    打印("  字体分片数（应为 0）：%d；fonts.css 在位：%s" % (字体文件数 - (1 if 有fonts else 0), 有fonts))
    源哈希 = 哈希(os.path.join(知识库目录, "工具", "search.py"))
    目标哈希 = 哈希(os.path.join(产物根, "知识库", "工具", "search.py"))
    打印("  知识库/工具/search.py 与项目一致：%s" % (源哈希 == 目标哈希))
    if 源哈希 != 目标哈希:
        raise RuntimeError("拷过去的 search.py 和项目里的不一致，拒绝继续")


def 校验vendor副本():
    r"""vendored 的 源码/llm_call.py 与本机内置脚本的差异，只允许是显式 UTF-8 那一处。"""
    vendor = os.path.join(源码目录, "llm_call.py")
    内置 = os.path.join(os.path.expanduser("~"), ".minimax", ".builtin-skills",
                        "llm-call", "scripts", "llm_call.py")
    if not os.path.isfile(内置):
        打印("  （本机没有内置 llm_call.py，跳过 vendor 差异核对）")
        return ""
    import difflib
    with open(vendor, encoding="utf-8") as f:
        a = f.read().splitlines()
    with open(内置, encoding="utf-8") as f:
        b = f.read().splitlines()
    差异 = [l for l in difflib.unified_diff(b, a, "内置", "vendor", lineterm="", n=0)
            if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))]
    打印("  vendor llm_call.py 与内置脚本的差异行数：%d" % len(差异))
    for l in 差异:
        打印("    " + l.strip())
    return "\n".join(差异)


def 跑PyInstaller():
    exe = os.path.join(产物根, 产物名 + ".exe")
    参数 = [
        sys.executable, "-m", "PyInstaller",
        "--noconsole", "--onedir", "--noconfirm",
        "--name", 产物名,
        "--distpath", 产物目录,
        "--workpath", 中间目录,
        "--specpath", 这里,
        "--paths", 源码目录,
        "--hidden-import", "server",
        "--hidden-import", "httpx",
        "--hidden-import", "httpcore",
        "--hidden-import", "yaml",
        "--hidden-import", "certifi",
        "--hidden-import", "h11",
        "--hidden-import", "idna",
        "--hidden-import", "anyio",
        "--hidden-import", "sniffio",
        "--collect-all", "yaml",
        "--collect-all", "httpx",
        "--collect-all", "certifi",
        # search.py 必须在运行时从 知识库\工具\ 里加载：
        # 它自己按 locate.py 定位知识库，打进包就会指到解压目录去。
        "--exclude-module", "search",
        "--exclude-module", "locate",
        os.path.join(这里, "launcher.py"),
    ]
    打印("开始 PyInstaller（onedir / 无控制台）…")
    r = subprocess.run(参数, cwd=这里, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    尾部 = (r.stdout or "").splitlines()[-15:]
    for l in 尾部:
        打印("  " + l)
    if r.returncode != 0:
        打印((r.stderr or "")[-3000:])
        raise RuntimeError("PyInstaller 失败，退出码 %s" % r.returncode)
    if not os.path.isfile(exe):
        raise RuntimeError("没找到产物 exe：%s" % exe)
    return exe


def 写构建记录(额外):
    记录 = {
        "时间": time.strftime("%Y-%m-%d %H:%M:%S"),
        "python": sys.version.split()[0],
        "exe": os.path.join(产物根, 产物名 + ".exe"),
    }
    记录.update(额外)
    with open(构建记录, "w", encoding="utf-8") as f:
        json.dump(记录, f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--同步", action="store_true", help="只刷新数据，不重打包")
    ap.add_argument("--link", action="store_true", help="数据用目录联接指回项目目录")
    ap.add_argument("--清空", action="store_true", help="删掉产物和中间文件")
    args = ap.parse_args()

    if args.清空:
        安全删除(产物根)
        安全删除(中间目录)
        spec = os.path.join(这里, 产物名 + ".spec")
        if os.path.isfile(spec):
            os.remove(spec)
        打印("已清空产物与中间文件。")
        return 0

    if args.同步:
        if not os.path.isdir(产物根):
            打印("还没有产物，先跑一次全量构建。")
            return 1
        同步数据(args.link)
        写构建记录({"模式": "同步数据", "用联接": bool(args.link)})
        return 0

    # 全量构建
    for 源, _相对 in 要拷的单文件:
        if not os.path.isfile(源):
            打印("缺文件：%s" % 源)
            return 1
    try:
        import PyInstaller
        pyi版本 = PyInstaller.__version__
    except Exception:
        打印("没装 PyInstaller。先执行：python -m pip install pyinstaller")
        return 1
    打印("PyInstaller %s / Python %s" % (pyi版本, sys.version.split()[0]))
    打印("核对 vendor 副本：")
    差异 = 校验vendor副本()

    安全删除(产物根)
    安全删除(中间目录)
    exe = 跑PyInstaller()
    同步数据(args.link)
    写构建记录({
        "模式": "全量构建",
        "用联接": bool(args.link),
        "pyinstaller": pyi版本,
        "vendor差异": 差异,
        "exe大小": os.path.getsize(exe),
    })
    打印("=" * 60)
    打印("构建完成：%s" % exe)
    打印("双击它就能开一个独立 App 窗口；说明见同目录的 怎么用.md")
    打印("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
