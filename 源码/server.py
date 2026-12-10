#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""
全城去处大赏 · 本地知识库问答服务
================================
* 只用 Python 标准库，不需要 pip 安装任何东西。
* 检索逻辑直接复用 工具/search.py（只 import，不修改它）。
* 每次提问都实时读盘，不做条目快照。
* 模型调用复用本机 llm_call.py；凭据从本机登录态里读，只在内存里用，
  不写进任何项目文件、不写进日志、不回显给网页。

启动（在项目根目录）：
    python 源码\server.py
    python 源码\server.py --port 8899
    python 源码\server.py --no-open

环境变量：
    KB_PORT   端口（默认 8787）
    KB_MODEL  模型名（默认 minimax/MiniMax-M4）
    KB_CITY   城市（默认 绍兴）

接口：
    GET  /                 聊天界面
    GET  /api/health       健康检查（带条目总数）
    GET  /api/search?q=问题&top=8      纯检索
    POST /api/ask          {"问题": "...", "top": 8, "只检索": false}
"""
import argparse
import contextlib
import io
import json
import os
import re
import socket
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from urllib.parse import unquote

# ---------- 0. 强制 UTF-8（Windows 默认 GBK 会让中文和 yaml 读取出错） ----------
# 打包成 exe 后不能再走下面的 os.execve 重执行：那时 sys.executable 就是 exe 自己，
# 重执行会变成 exe 无限重启。所以 frozen 时只设环境变量（给子进程用），不重执行；
# 本进程自己读的每个文件都显式写了 encoding="utf-8"，不依赖 UTF-8 模式。
if getattr(sys, "frozen", False):
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("KB_NO_REEXEC", "1")
elif sys.flags.utf8_mode == 0 and os.environ.get("KB_NO_REEXEC") != "1":
    _env = dict(os.environ)
    _env["PYTHONUTF8"] = "1"
    _env["KB_NO_REEXEC"] = "1"
    try:
        os.execve(sys.executable,
                  [sys.executable, "-X", "utf8", os.path.abspath(__file__)] + sys.argv[1:],
                  _env)
    except Exception:
        pass

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# ---------- 1. 路径与常量 ----------
# 定位规则（完整说明见 知识库\工具\locate.py）：
#   知识库根 = 环境变量 KB_ROOT → 程序目录下的 知识库定位.json → 相对自身路径兜底
#   工具目录 = 知识库根\工具（search.py 就在里面，它自己按同一套规则再定位一次）
#   项目根   = 知识库根的上一级，条目「文件」字段相对它算，所以两种形态口径一致
# 打包成 exe 后 __file__ 指向 PyInstaller 的解压目录（_MEIPASS），那里没有知识库和前端，
# 所以 frozen 时「程序目录」一律按 exe 所在目录解析：exe 同级的 web\、知识库\ 才是真数据，
# 用户改了前端或加了条目，exe 直接生效，不必重新打包。
# 两种形态都只认「相对自身」的路径：绝不依赖当前工作目录，也不写任何本机绝对路径。
if getattr(sys, "frozen", False):
    程序目录 = os.path.dirname(os.path.abspath(sys.executable))
else:
    程序目录 = os.path.dirname(os.path.abspath(__file__))


def _读显式知识库根(目录):
    """读程序目录下的 知识库定位.json；值相对该文件自身所在目录解析。"""
    路径 = os.path.join(目录, "知识库定位.json")
    if not os.path.isfile(路径):
        return ""
    try:
        with open(路径, "r", encoding="utf-8") as f:
            数据 = json.load(f)
    except Exception:
        return ""
    值 = 数据.get("知识库根")
    if not 值 or not isinstance(值, str):
        return ""
    return os.path.normpath(os.path.join(目录, 值))


显式知识库根 = _读显式知识库根(程序目录)
# 显式定位文件优先：把它翻译成 KB_ROOT 交给 search.py 走同一套定位规则，
# 这样成品根目录的 知识库定位.json 是权威来源，兜底只在它缺失或指错时才生效。
if 显式知识库根 and not os.environ.get("KB_ROOT"):
    os.environ["KB_ROOT"] = 显式知识库根


def _找工具目录(起点):
    r"""按相对自身的位置找 工具\search.py；找不到返回 None。"""
    候选 = []
    if 显式知识库根:
        候选.append(os.path.join(显式知识库根, "工具"))
    for 相对 in (("工具",), ("知识库", "工具"), ("..", "工具"),
                 ("..", "知识库", "工具"), ("..", "..", "知识库", "工具")):
        候选.append(os.path.normpath(os.path.join(起点, *相对)))
    for 目录 in 候选:
        if os.path.isfile(os.path.join(目录, "search.py")):
            return 目录
    return None


工具目录 = _找工具目录(程序目录)
if 工具目录 is None:
    raise SystemExit(
        "找不到 工具\\search.py（从 %s 出发找过 工具\\、知识库\\工具\\、上级目录）。\n"
        "确认 知识库\\工具\\search.py 在位，或用环境变量 KB_ROOT 指路。" % 程序目录)
if 工具目录 not in sys.path:
    sys.path.insert(0, 工具目录)

import search  # noqa: E402  复用检索逻辑，只读不改

知识库根 = search.知识库根
项目根 = search.项目根
定位来源 = search.定位来源

# ---------- 1b. 模型配置（成品里的 模型配置.yaml，模板只有占位符） ----------
模型配置文件 = os.path.join(程序目录, "模型配置.yaml")


def _读模型配置(路径):
    """读一个极简 yaml：只认顶层「键: 值」和 # 注释，空值当没写。

    不引入 pyyaml —— server.py 保持只用标准库。模板里三项都留空时行为与没这个文件完全一样。
    """
    配置 = {}
    if not os.path.isfile(路径):
        return 配置
    try:
        with open(路径, "r", encoding="utf-8") as f:
            for 行 in f:
                行 = 行.split("#", 1)[0].rstrip()
                if not 行.strip() or 行[0] in (" ", "\t"):
                    continue
                if ":" not in 行:
                    continue
                键, _, 值 = 行.partition(":")
                配置[键.strip()] = 值.strip().strip('"').strip("'")
    except Exception:
        return {}
    return 配置


_模型配置 = _读模型配置(模型配置文件)
配置模型 = _模型配置.get("model", "").strip()
配置base_url = _模型配置.get("base_url", "").strip()
配置api_key = _模型配置.get("api_key", "").strip()

默认城市 = os.environ.get("KB_CITY", "绍兴")
默认端口 = int(os.environ.get("KB_PORT", "8787") or 8787)
默认模型 = os.environ.get("KB_MODEL", "").strip() or 配置模型 or "minimax/MiniMax-M4"
默认top = 8
最大top = 20
日志文件 = os.path.join(程序目录, "server.log")
首页文件 = os.path.join(程序目录, "index.html")

# 前端拆成多文件后，/web/... 需要静态资源类型；只服务 程序目录/web/ 下的文件
静态类型 = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
}
# 模型调用脚本：优先用项目里 vendor 的副本（程序目录\llm_call.py），找不到再回退到本机内置脚本。
# 打包后 程序目录 = exe 所在目录，所以 vendor 副本要跟着放进产物目录。
_内置LLM脚本 = os.path.join(os.path.expanduser("~"), ".minimax", ".builtin-skills",
                          "llm-call", "scripts", "llm_call.py")
_项目LLM脚本 = os.path.join(程序目录, "llm_call.py")
LLM脚本 = _项目LLM脚本 if os.path.exists(_项目LLM脚本) else _内置LLM脚本


def _llm脚本候选():
    """按优先级列出可用的 llm_call.py：项目内 vendor 副本在前，本机内置脚本在后。"""
    候选 = []
    for p in (_项目LLM脚本, _内置LLM脚本):
        if os.path.exists(p) and p not in 候选:
            候选.append(p)
    return 候选 or [_项目LLM脚本]
登录态文件 = os.environ.get("KB_AUTH_FILE") or os.path.join(
    os.path.expanduser("~"), ".minimax", "auth", "prod", "cn", "mcode-public", "auth.json")

# ---------- 2. 日志 ----------
_日志锁 = threading.Lock()


def 写日志(级别, 消息, 控制台=False):
    行 = "%s [%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), 级别, 消息)
    with _日志锁:
        try:
            with open(日志文件, "a", encoding="utf-8") as f:
                f.write(行 + "\n")
        except Exception:
            pass
    if 控制台:
        try:
            print(行, flush=True)
        except Exception:
            pass


def 脱敏(s):
    """把可能带密钥的片段抹掉，日志和给网页看的报错都要过这一道。"""
    if not s:
        return ""
    s = str(s)
    s = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}", r"\1<已隐藏>", s)
    s = re.sub(r"(?i)(x-api-key\s*[:=]\s*)\S+", r"\1<已隐藏>", s)
    s = re.sub(r"(?i)(api[_-]?key[\"']?\s*[:=]\s*[\"']?)[^\"'\s,}]+", r"\1<已隐藏>", s)
    s = re.sub(r"\b[A-Za-z0-9_\-]{40,}\b", "<已隐藏>", s)
    return s.strip()[:400]


# ---------- 3. 提问条件解析（在 search.解析提问 之上补两处） ----------
# search.py 的类型词里没有「午餐/晚餐」这类说法，这里补上；只补多字词，避免误伤。
补充类型词 = {
    "餐饮": ["午餐", "早餐", "晚餐", "夜宵", "火锅", "烧烤", "面馆", "餐厅", "饭店",
             "聚餐", "下馆子", "早茶"],
    "咖啡馆": ["咖啡店", "咖啡厅"],
    "书店": ["书城", "独立书店", "旧书店"],
    "博物馆与展馆": ["美术馆", "陈列馆", "科技馆", "文化馆", "规划馆"],
    "古镇与街区": ["历史街区", "步行街"],
    "公园与自然": ["湿地", "绿道", "植物园", "动物园"],
    "体验": ["采摘", "露营", "骑行", "手作"],
}

# 只有这些词才允许把「类型」当硬条件过滤；单字词（湖、船）太容易误伤，不算。
硬类型词 = set()
for _t, _ws in search.类型词.items():
    for _w in _ws:
        if len(_w) >= 2:
            硬类型词.add(_w)
for _t, _ws in 补充类型词.items():
    硬类型词.update(_ws)

# 场景同理：只有多字场景词（下雨、周末、拍照…）才当硬条件；
# 「古」「逛」「夜」「餐」这类单字词太容易误伤，只参与排序不过滤。
硬场景词 = set()
for _s, _ws in search.场景词.items():
    for _w in _ws:
        if len(_w) >= 2:
            硬场景词.add(_w)


def 解析条件(问题):
    """把自然语言问题拆成硬条件。预算/人群/场景/区域/类型用 search.py 的口径，
    热度在这里补上（search.py 里热度是命令行参数，不是从问题里读的）。"""
    cond = search.解析提问(问题)
    命中类型词 = []
    类型集合 = list(cond["类型"])
    for t, words in list(search.类型词.items()) + list(补充类型词.items()):
        for w in words:
            if w in 问题:
                命中类型词.append((t, w))
                if t not in 类型集合:
                    类型集合.append(t)
    cond["类型"] = 类型集合
    cond["命中类型词"] = 命中类型词
    cond["类型可硬过滤"] = bool(命中类型词) and all(w in 硬类型词 for _, w in 命中类型词)
    命中场景词 = []
    for s, words in search.场景词.items():
        for w in words:
            if w in 问题:
                命中场景词.append((s, w))
    cond["命中场景词"] = 命中场景词
    cond["场景可硬过滤"] = bool(命中场景词) and all(w in 硬场景词 for _, w in 命中场景词)
    热词 = [w for w in search.热度意图词 if w in 问题]
    cond["热词"] = 热词
    cond["热度"] = "有" if 热词 else None
    return cond


# 判断问题是不是「这个库能回答的」：库里出现过的类型/场景/区域/人群词、预算、热度词，
# 或者直接点名了某个条目，才算在域内。否则直接判无结果，不硬凑。
领域词 = set(search.词典) | set(search.热度意图词)
for _d in (search.类型词, search.场景词, search.区域词, search.人群词, 补充类型词):
    for _ws in _d.values():
        领域词.update(_ws)

外地城市词 = ["北京", "上海", "广州", "深圳", "杭州", "成都", "重庆", "武汉", "西安", "南京",
              "苏州", "天津", "青岛", "长沙", "郑州", "合肥", "宁波", "温州", "金华", "义乌",
              "香港", "澳门", "台北", "东京", "首尔", "巴黎", "伦敦", "纽约"]


def 域外判断(问题, 全部条目):
    命中领域 = [w for w in 领域词 if w in 问题]
    命中名称 = [e["名称"] for e in 全部条目 if len(e["名称"]) >= 3 and e["名称"] in 问题]
    外地 = [w for w in 外地城市词 if w in 问题]
    return 命中领域, 命中名称, 外地


def 条件人话(cond):
    def 或空(v):
        return "、".join(v) if v else "没说"
    行 = [
        "预算：%s" % ("%g 元以内" % cond["预算"] if cond["预算"] is not None else "没说"),
        "人群：%s" % 或空(cond["人群"]),
        "场景：%s" % 或空(cond["场景"]),
        "区域：%s" % 或空(cond["区域"]),
        "类型：%s" % 或空(cond["类型"]),
        "热度：%s" % ("只看有客观热度数字的条目" if cond.get("热度") == "有" else "没说（不过滤）"),
    ]
    return 行


# ---------- 4. 条目补充信息（search.载入 不含「补充来源」，这里按需再读一次盘） ----------
def 取段落(正文, 标题):
    m = re.search(r"^##\s*%s\s*$" % re.escape(标题), 正文, re.M)
    if not m:
        return ""
    start = m.end()
    nxt = re.search(r"^##\s+", 正文[start:], re.M)
    seg = 正文[start:start + nxt.start()] if nxt else 正文[start:]
    return seg.strip()


def 截断(s, n):
    s = (s or "").strip()
    return s if len(s) <= n else s[:n].rstrip() + "…"


def 读补充来源(e):
    try:
        path = os.path.join(项目根, e["文件"].replace("/", os.sep))
        fm, _ = search.读frontmatter(path)
        v = fm.get("补充来源")
        return search.转列表(v)
    except Exception:
        return []


def 条目卡片(e, reasons, 总分):
    h = e["热度解析"]
    return {
        "名称": e["名称"],
        "类型": e["类型"],
        "区域": e["区域"],
        "地址": e["地址"],
        "人均预算": e["人均预算"],
        "预算数值": e["预算数值"],
        "建议停留时长": e["建议停留时长"],
        "适合场景": e["适合场景"],
        "推荐理由": e["推荐理由"],
        "来源链接": e["来源链接"],
        "补充来源": 读补充来源(e),
        "来源平台": e["来源平台"],
        "内容日期": e["内容日期"],
        "热度": h["原文"],
        "热度有数据": h["有数据"],
        "热度数字": h["数字"],
        "热度量纲": h["类别"],
        "热度来源": h["链接"],
        "匹配理由": reasons,
        "总分": round(总分, 3),
        "状态": e["状态"],
        "文件": e["文件"],
        "来源原文摘录": 截断(取段落(e["正文"], "来源原文摘录"), 420),
        "实用信息": 截断(取段落(e["正文"], "实用信息"), 260),
    }


def 取前N(候选, top, 区域列表):
    """取前 top 条。问到多个区域时按区域轮流取，避免某一个区域刷屏。"""
    if len(区域列表) < 2 or len(候选) <= top:
        return 候选[:top]
    分组 = {}
    for x in 候选:
        键 = ""
        for r in 区域列表:
            if r[:2] in x[3]["区域"]:
                键 = r
                break
        分组.setdefault(键, []).append(x)
    轮流 = []
    while len(轮流) < top and any(分组.values()):
        for 键 in list(分组.keys()):
            if 分组[键] and len(轮流) < top:
                轮流.append(分组[键].pop(0))
    return 轮流


# ---------- 5. 检索 ----------
def 检索(问题, 城市=默认城市, top=默认top, 含待核验=False):
    全部 = search.载入(城市, True)
    名称索引 = {e["名称"]: e for e in 全部}
    entries = 全部 if 含待核验 else [e for e in 全部 if e["状态"] == "正式"]
    结果 = {
        "问题": 问题, "城市": 城市, "库内条目数": len(entries),
        "库内待核验数": len(全部) - len([e for e in 全部 if e["状态"] == "正式"]),
        "条目": [], "条件": None, "条件说明": [], "候选总数": 0,
        "是否回退": False, "回退说明": "", "名称索引": 名称索引,
    }
    if not entries:
        结果["提示"] = "知识库目录「%s」里没有可用条目。" % 城市
        return 结果

    命中领域, 命中名称, 外地 = 域外判断(问题, 全部)
    if 外地 and 城市 == "绍兴":
        结果["外地提示"] = ("你问到了%s，本库目前只有绍兴；成都、杭州的库还没开始建，"
                            "所以只能给你绍兴的结果。" % "、".join(外地))
    if not 命中领域 and not 命中名称:
        结果["条目"] = []
        结果["提示"] = ("库里没有能对上这个问题的条目：问题里没有出现库里有的场所、"
                        "类型、区域或场景。")
        return 结果

    cond = 解析条件(问题)
    结果["条件"] = {
        "预算": cond["预算"], "人群": cond["人群"], "场景": cond["场景"],
        "区域": cond["区域"], "类型": cond["类型"], "热度": cond.get("热度"),
        "类型可硬过滤": cond["类型可硬过滤"], "场景可硬过滤": cond["场景可硬过滤"],
    }
    结果["条件说明"] = 条件人话(cond)

    含热度 = bool(cond["热词"])
    docs_tokens = [search.切词(search.文档文本(e, 含热度)) for e in entries]
    q_tokens = search.切词(问题)
    raw = search.bm25打分(docs_tokens, q_tokens)
    mx = max(raw) if raw else 0.0
    文本分 = [s / mx if mx > 0 else 0.0 for s in raw]

    打分 = []
    for i, e in enumerate(entries):
        bonus, reasons = search.评估(e, cond, 文本分[i])
        if 含热度:
            r = search.热度理由(e, cond["热词"])
            if r:
                reasons.append(r)
        打分.append((文本分[i] * 4.0 + bonus, 文本分[i], bonus, e, reasons))
    打分.sort(key=lambda x: x[0], reverse=True)
    # 热度分层：有可核热度数字的排前面；热度数字本身不参与排序（口径照搬 search.py）
    打分.sort(key=lambda x: 0 if x[3]["热度解析"]["有数据"] else 1)

    候选 = 打分
    过滤说明 = []
    if cond.get("热度") == "有":
        候选 = [x for x in 候选 if x[3]["热度解析"]["有数据"]]
        过滤说明.append("只看有客观热度数字的条目")
    if cond["区域"]:
        候选 = [x for x in 候选
                if any(r[:2] in x[3]["区域"] for r in cond["区域"])]
        过滤说明.append("只看区域：%s" % "、".join(cond["区域"]))
    if cond["类型"] and cond["类型可硬过滤"]:
        候选 = [x for x in 候选 if x[3]["类型"] in cond["类型"]]
        过滤说明.append("只看类型：%s" % "、".join(cond["类型"]))
    if cond["预算"] is not None:
        B = cond["预算"]
        候选 = [x for x in 候选
                if x[3]["预算数值"] is None or x[3]["预算数值"] <= B]
        过滤说明.append("剔除明确超出预算 %g 元的条目" % B)

    # 场景硬条件：库里标明适合这个场景的条目够多才过滤，太少就放宽并说明
    结果["放宽说明"] = ""
    if cond["场景"] and cond["场景可硬过滤"]:
        场景集 = set(cond["场景"])
        带场景 = [x for x in 候选
                  if any(s in x[3]["适合场景"] or s in x[3]["tags"] for s in 场景集)]
        if len(带场景) >= 5:
            候选 = 带场景
            过滤说明.append("只看标明适合「%s」的条目" % "、".join(cond["场景"]))
        elif 带场景:
            结果["放宽说明"] = ("库里标明适合「%s」的条目只有 %d 条，"
                                "已放宽为条件内最相关的条目。" % ("、".join(cond["场景"]), len(带场景)))
        else:
            结果["放宽说明"] = ("库里没有标明适合「%s」的条目，"
                                "已放宽为条件内最相关的条目。" % "、".join(cond["场景"]))

    if not 候选 and 过滤说明:
        结果["是否回退"] = True
        结果["回退说明"] = "库里没有同时满足「%s」的条目，下面是最接近的结果。" % "；".join(过滤说明)
        候选 = 打分
    结果["候选总数"] = len(候选)
    结果["过滤说明"] = 过滤说明
    结果["条目"] = [条目卡片(x[3], x[4], x[0]) for x in 取前N(候选, top, cond["区域"])]
    return 结果


# ---------- 6. 提示词 ----------
系统提示 = """你是「全城去处大赏」的本地问答助手。你只能根据下面「检索到的条目」回答用户问题。

必须遵守的规则：
1. 只使用条目里写到的信息。条目里没写的，直接说「库里没写，我不确定」，不要猜。
2. 禁止编造价格、营业时间、评分、人数、地址、电话。条目写「来源未提及」「未获取」就照实这么说。
3. 每说完一个结论，立刻用方括号写上条目名作为来源，例如：……适合雨天慢慢逛[仓桥直街]。
4. 只能引用「检索到的条目」里出现过的条目名，名字一个字都不要改，也不要自己加新名字。
5. 优先推荐有客观热度数字、来源链接能打开的条目；热度只引用条目原文，
   不要把不同量纲的数字拿来比大小（小红书互动数、官方接待量、活动场次、规模数量不能混着比）。
6. 全市或全省的网点总数、称号、评定年份不算热度。
7. 如果检索到的条目不满足用户的条件（预算、区域、场景、热度），要直接说不满足，并说明差在哪。
8. 用中文口语回答：先给结论，再按条目分段，每段一两句；最后加一句「去之前建议点开来源链接再确认一次」。
9. 不要写代码块，不要写表格。"""


def 构造用户内容(问题, 检索结果):
    行 = ["用户问题：%s" % 问题, ""]
    行.append("我把这个问题理解成这些条件：")
    for c in 检索结果["条件说明"]:
        行.append("  " + c)
    if 检索结果.get("过滤说明"):
        行.append("  已经按这些条件筛过：%s" % "；".join(检索结果["过滤说明"]))
    if 检索结果.get("是否回退"):
        行.append("  注意：%s" % 检索结果["回退说明"])
    if 检索结果.get("放宽说明"):
        行.append("  注意：%s" % 检索结果["放宽说明"])
    if 检索结果.get("外地提示"):
        行.append("  注意：%s" % 检索结果["外地提示"])
    行.append("")
    条目 = 检索结果["条目"]
    行.append("检索到的条目（共 %d 条，全库 %d 条）：" % (len(条目), 检索结果["库内条目数"]))
    for i, e in enumerate(条目, 1):
        行.append("")
        行.append("【%d】名称：%s" % (i, e["名称"]))
        行.append("类型：%s ｜ 区域：%s ｜ 地址：%s" % (e["类型"], e["区域"], e["地址"]))
        行.append("人均预算：%s ｜ 建议停留：%s" % (e["人均预算"], e["建议停留时长"]))
        行.append("适合场景：%s" % ("、".join(e["适合场景"]) or "未填"))
        if e["热度有数据"]:
            行.append("热度：%s（量纲：%s；数字：%s）" % (
                e["热度"], e["热度量纲"], "、".join(e["热度数字"]) or "无"))
        else:
            行.append("热度：%s" % (e["热度"] or "未获取"))
        行.append("推荐理由：%s" % e["推荐理由"])
        行.append("来源链接：%s" % (e["来源链接"] or "无"))
        if e["来源原文摘录"]:
            行.append("来源原文摘录：%s" % e["来源原文摘录"])
        if e["实用信息"]:
            行.append("实用信息：%s" % e["实用信息"])
        if e["匹配理由"]:
            行.append("本次为什么匹配：%s" % "；".join(e["匹配理由"]))
    行.append("")
    行.append("请按系统提示回答。")
    return "\n".join(行)


# M4 强制自适应思考，实测会把输出额度全花在思考块上、正文只剩几十个字；
# 加这一句能把思考压下来。备用模型 M3 会直接关掉思考。
加急提示 = ("\n\n补充：这是检索结果汇总题，不需要长时间推演。"
            "请直接按条目写答案，控制在 600 字以内。")
备用模型 = "minimax/MiniMax-M3"


def 模型配置(模型名):
    """M3 可以关掉思考（4 秒出答案）；M4 强制自适应思考，只能靠提示词压，额度给 4000。"""
    if 模型名.endswith("/MiniMax-M3"):
        return {"thinking": {"type": "disabled"}}, 3000
    return None, 6000


def 疑似截断(文本):
    """M4 思考超额度时正文会被截断，表现为方括号不配对或短得离谱。"""
    if not 文本:
        return True
    if 文本.count("[") != 文本.count("]"):
        return True
    return len(文本) < 60


# ---------- 7. 模型调用（复用 llm_call.py，凭据只在内存里注入） ----------
_llm模块缓存 = {}
_llm模块锁 = threading.Lock()


def 设置请求体字段(mod, 额外):
    """在内存里给 llm_call.py 的 anthropic 请求体加字段（比如关掉思考），不改任何文件。"""
    proto = mod.PROTOCOLS.get("anthropic")
    if proto is None:
        return
    原 = getattr(proto, "_kb_原build", None)
    if 原 is None:
        原 = proto.build_request
        proto._kb_原build = 原
    if not 额外:
        proto.build_request = 原
        return

    def 新(base_url, model_id, messages, **kw):
        url, headers, body = 原(base_url, model_id, messages, **kw)
        body.update(额外)
        return url, headers, body

    proto.build_request = 新


def _载入llm模块(路径):
    with _llm模块锁:
        if 路径 not in _llm模块缓存:
            import importlib.util
            spec = importlib.util.spec_from_file_location("mavis_llm_call", 路径)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _llm模块缓存[路径] = mod
    return _llm模块缓存[路径]


def 读取登录态():
    """返回 (token, 提示)。token 只在内存里用；提示是给人看的警告。"""
    路径 = 登录态文件
    if not os.path.exists(路径):
        根 = os.path.join(os.path.expanduser("~"), ".minimax", "auth")
        路径 = ""
        for dp, dn, fn in os.walk(根):
            if "auth.json" in fn:
                路径 = os.path.join(dp, "auth.json")
                break
        if not 路径:
            return None, "找不到本机登录态文件（%s）" % 登录态文件
    try:
        with open(路径, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        return None, "读取本机登录态失败：%s" % type(e).__name__
    记录 = data.get("records") or {}
    最好 = None
    for _k, v in 记录.items():
        tok = v.get("accessToken")
        if not tok:
            continue
        exp = v.get("expiresAtMs") or 0
        if 最好 is None or exp > (最好[1] or 0):
            最好 = (tok, exp)
    if not 最好:
        return None, "本机登录态里没有可用 token"
    提示 = ""
    if 最好[1] and 最好[1] / 1000.0 < time.time():
        提示 = "本机登录态已过期，请打开 Mavis 客户端重新登录后再试"
    return 最好[0], 提示


def 调用模型(系统, 用户, 模型名=None, 超时=180.0, body额外=None, max_tokens=4096):
    """返回 (文本, 错误原因)。错误原因已脱敏，可以写日志、可以给网页看。"""
    模型名 = 模型名 or 默认模型
    候选脚本 = _llm脚本候选()
    if not os.path.exists(候选脚本[0]):
        return None, "找不到本机模型调用脚本：%s" % 候选脚本[0]
    token, 提示 = 读取登录态()
    if not token and 配置api_key:
        token, 提示 = 配置api_key, ""
    if not token:
        return None, "凭据不可用：%s" % 提示
    mod = None
    加载错误 = []
    for 路径 in 候选脚本:
        try:
            mod = _载入llm模块(路径)
            break
        except Exception as e:
            加载错误.append("%s（%s: %s）" % (os.path.basename(路径), type(e).__name__, 脱敏(str(e))))
    if mod is None:
        return None, ("模型调用脚本加载失败：%s。llm_call.py 需要 httpx 和 pyyaml，"
                      "本机没装的话执行：python -m pip install httpx pyyaml"
                      % "；".join(加载错误))
    try:
        caller = mod.LLMCaller()
    except SystemExit as e:
        return None, "读取模型配置失败（退出码 %s）" % e.code
    except Exception as e:
        return None, "读取模型配置失败：%s: %s" % (type(e).__name__, 脱敏(str(e)))

    provider_id = 模型名.split("/", 1)[0] if "/" in 模型名 else ""
    prov = caller.providers.get(provider_id)
    if prov is None:
        return None, "配置里没有「%s」这个模型供应商（可用：%s）" % (
            provider_id, "、".join(sorted(caller.providers.keys())) or "无")
    opts = prov.setdefault("options", {})
    opts["apiKey"] = token
    if 配置base_url:
        opts["baseURL"] = 配置base_url
    # 网关只认 Authorization: Bearer <登录态 token>，llm_call.py 的 anthropic 协议默认发 x-api-key，
    # 所以这里在内存里补一个 Authorization 头（不落盘）。
    头 = dict(opts.get("headers") or {})
    头["Authorization"] = "Bearer " + token
    头.setdefault("anthropic-version", "2023-06-01")
    opts["headers"] = 头

    设置请求体字段(mod, body额外)
    buf_out, buf_err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
            文本 = caller.call(
                模型名,
                [{"role": "system", "content": 系统},
                 {"role": "user", "content": 用户}],
                max_tokens=max_tokens,
                temperature=0.2,
                stream=False,
                timeout=超时,
            )
    except SystemExit as e:
        原因 = 脱敏(buf_err.getvalue().strip()) or ("退出码 %s" % e.code)
        return None, "模型调用失败：%s" % 原因
    except Exception as e:
        return None, "模型调用失败：%s: %s" % (type(e).__name__, 脱敏(str(e)))
    文本 = (文本 or "").strip()
    if not 文本:
        return None, "模型返回了空内容"
    if 提示:
        写日志("警告", 提示)
    return 文本, ""


# ---------- 8. 引用校验 ----------
def 规范化(s):
    """比条目名时把空格和标点去掉：模型常把「北纬 30° 展示馆」写成「北纬30°展示馆」。"""
    return re.sub(r"[\s·・（）()【】\[\]°°、,，.。\-—_]+", "", s or "").lower()


# 模型常把链接写成 [来源](http://...)、[原文](http://...) 这种通用标签，它们不是场所名，不参与核对
通用标签 = {"来源", "原文", "链接", "来源原文", "来源链接", "笔记", "参考", "点击",
            "这里", "详情", "官网", "地址", "地图", "图片", "视频"}


def 校验引用(答案, 检索结果):
    """把答案里方括号里的条目名逐个对回库里，防止模型编造场所。
    两种写法都认：裸的 [条目名] 和带链接的 [条目名](http://...)。"""
    名称索引 = 检索结果.get("名称索引") or {}
    本次 = {e["名称"]: e for e in 检索结果["条目"]}
    引用 = []
    警告 = []
    见过 = set()
    模式 = re.compile(r"[\[【]([^\]】]{1,40})[\]】](?:\((https?://[^\s)]+)\))?")
    for 名称, 链接 in 模式.findall(答案):
        名称 = 名称.strip()
        if not 名称 or 名称 in 见过 or 名称 in 通用标签 or 名称.startswith("http"):
            continue
        见过.add(名称)
        条目 = 本次.get(名称)
        状态 = "本次检索命中"
        if 条目 is None:
            近似 = [n for n in 名称索引 if 名称 in n or n in 名称]
            if not 近似:
                规范 = 规范化(名称)
                近似 = [n for n in 名称索引
                        if 规范化(n) == 规范 or 规范 in 规范化(n) or 规范化(n) in 规范]
            if len(近似) == 1:
                条目 = 名称索引[近似[0]]
                状态 = "库里存在（本次未检索到）"
                警告.append("答案里提到「%s」，它在库里但不在本次检索结果里，请以卡片为准。" % 名称)
            elif len(近似) > 1:
                状态 = "库里有多条相近名称"
                警告.append("答案里提到「%s」，库里有多个相近名称，请自己核对。" % 名称)
            else:
                状态 = "库里没有这个条目"
                警告.append("答案里提到「%s」，但知识库里没有这个条目，可能是模型编的，别当真。" % 名称)
        if 条目 and 链接:
            已知 = set()
            if 条目.get("来源链接"):
                已知.add(条目["来源链接"])
            for u in (条目.get("补充来源") or []):
                已知.add(u)
            for u in (条目.get("热度来源") or []):
                已知.add(u)
            for u in ((条目.get("热度解析") or {}).get("链接") or []):
                已知.add(u)
            if 链接 not in 已知:
                状态 = 状态 + "；链接和库里记的来源不一致"
                警告.append("答案里「%s」带的链接和库里记的来源不一样，请以卡片上的链接为准。" % 名称)
        引用.append({"名称": 名称, "状态": 状态,
                     "对应条目": 条目["名称"] if 条目 else "",
                     "文件": 条目["文件"] if 条目 else "",
                     "链接": 链接 or ""})
    return 引用, 警告


# ---------- 9. 问答 ----------
无结果建议 = [
    "把条件放宽一点：先去掉区域或预算，只说「周末去哪」",
    "换成场景词再问：下雨天、拍照、安静看书、亲子、夜晚、慢生活",
    "按类型问：咖啡馆、书店、博物馆与展馆、古镇与街区、公园与自然、体验、餐饮",
    "按区域问：越城区、柯桥区、上虞区、诸暨市、嵊州市、新昌县",
    "想看有热度的，直接说「有热度的咖啡馆」这种问法",
]


def 问答(问题, top=默认top, 只检索=False, 城市=默认城市, 含待核验=False, 模型名=None):
    开始 = time.time()
    检索结果 = 检索(问题, 城市, top, 含待核验)
    响应 = {
        "问题": 问题,
        "城市": 城市,
        "库内条目数": 检索结果["库内条目数"],
        "候选总数": 检索结果["候选总数"],
        "条件": 检索结果["条件"],
        "条件说明": 检索结果["条件说明"],
        "过滤说明": 检索结果.get("过滤说明", []),
        "是否回退": 检索结果["是否回退"],
        "回退说明": 检索结果["回退说明"],
        "放宽说明": 检索结果.get("放宽说明", ""),
        "外地提示": 检索结果.get("外地提示", ""),
        "条目": 检索结果["条目"],
        "模式": "",
        "答案": "",
        "引用": [],
        "引用警告": [],
        "模型": 模型名 or 默认模型,
        "错误": "",
    }
    if not 检索结果["条目"]:
        响应["模式"] = "无结果"
        响应["提示"] = 检索结果.get("提示") or "库里没有找到能对上这个问题的条目。"
        响应["建议"] = 无结果建议
        响应["耗时秒"] = round(time.time() - 开始, 2)
        写日志("问答", "问题=%s｜无结果｜条件=%s" % (问题, "；".join(检索结果["条件说明"])))
        return 响应

    if 只检索:
        响应["模式"] = "纯检索"
        响应["提示"] = "已按你的问题检索到 %d 条（本次只显示检索结果，没有调用模型）。" % len(检索结果["条目"])
        响应["耗时秒"] = round(time.time() - 开始, 2)
        写日志("问答", "问题=%s｜纯检索（开关）｜命中=%d" % (问题, len(检索结果["条目"])))
        return 响应

    用户内容 = 构造用户内容(问题, 检索结果)
    # 显式指定了模型（环境变量或接口参数）就只试这一个，不做自动回退；
    # 用默认模型时先试 M4，不行再退到关掉思考的 M3，两个都不行才降级成纯检索。
    if 模型名:
        模型链 = [(模型名,) + 模型配置(模型名)]
    else:
        模型链 = [(默认模型,) + 模型配置(默认模型),
                  (备用模型,) + 模型配置(备用模型)]
    文本 = None
    错误 = ""
    for 尝试模型, 额外, mt in 模型链:
        文本, 错误 = 调用模型(系统提示 + 加急提示, 用户内容, 尝试模型,
                            body额外=额外, max_tokens=mt)
        if 文本 and not 疑似截断(文本):
            响应["模型"] = 尝试模型
            break
        写日志("警告", "问题=%s｜模型 %s 不可用：%s" % (
            问题, 尝试模型, 错误 or "返回内容疑似被截断"))
        文本 = None
        错误 = 错误 or "返回内容疑似被截断"
    if not 文本:
        响应["模式"] = "纯检索"
        响应["错误"] = 错误
        响应["提示"] = "模型调用失败，当前只显示检索结果。"
        响应["耗时秒"] = round(time.time() - 开始, 2)
        写日志("错误", "问题=%s｜模型调用失败｜%s" % (问题, 错误), 控制台=True)
        return 响应

    引用, 警告 = 校验引用(文本, 检索结果)
    响应["模式"] = "模型"
    响应["答案"] = 文本
    响应["引用"] = 引用
    响应["引用警告"] = 警告
    响应["耗时秒"] = round(time.time() - 开始, 2)
    写日志("问答", "问题=%s｜模型作答｜命中=%d｜引用=%d｜警告=%d｜耗时=%ss" % (
        问题, len(检索结果["条目"]), len(引用), len(警告), 响应["耗时秒"]))
    for w in 警告:
        写日志("警告", "问题=%s｜%s" % (问题, w))
    return 响应


# ---------- 10. HTTP ----------
def 健康(城市=默认城市):
    try:
        全部 = search.载入(城市, True)
        正式 = [e for e in 全部 if e["状态"] == "正式"]
        有热度 = [e for e in 正式 if e["热度解析"]["有数据"]]
        token, 提示 = 读取登录态()
        return {
            "status": "ok",
            "城市": 城市,
            "条目总数": len(正式),
            "待核验条目数": len(全部) - len(正式),
            "有热度数字的条目数": len(有热度),
            "知识库目录": os.path.join(知识库根, 城市),
            "模型": 默认模型,
            "模型凭据": "可用" if token else "不可用",
            "模型凭据提示": 提示,
            "模型脚本": LLM脚本,
            "时间": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
    except Exception as e:
        return {"status": "error", "错误": "%s: %s" % (type(e).__name__, 脱敏(str(e)))}


class 处理器(BaseHTTPRequestHandler):
    server_version = "QuanchuKB/1.0"

    def log_message(self, fmt, *args):
        写日志("访问", "%s %s" % (self.address_string(), fmt % args))

    def _发JSON(self, 数据, 状态=200):
        字节 = json.dumps(数据, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(状态)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(字节)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(字节)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _发文件(self, 路径, 类型):
        try:
            with open(路径, "rb") as f:
                字节 = f.read()
        except Exception:
            self._发JSON({"错误": "找不到界面文件：%s" % os.path.basename(路径)}, 404)
            return
        try:
            self.send_response(200)
            self.send_header("Content-Type", 类型)
            self.send_header("Content-Length", str(len(字节)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(字节)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _发静态(self, 路径):
        """把 /web/... 映射到 程序目录/web/ 下的文件。
        只服务这一个目录：路径穿越、目录、未知后缀一律 404，
        免得把项目里的其他文件（条目、凭据）顺着 URL 读出去。"""
        相对 = unquote(路径[len("/web/"):]).replace("\\", "/")
        片段 = [p for p in 相对.split('/') if p]
        if not 片段 or any(p in ('.', '..') for p in 片段):
            self._发JSON({"错误": "没有这个文件：%s" % 路径}, 404)
            return
        根目录 = os.path.normpath(os.path.join(程序目录, "web"))
        目标 = os.path.normpath(os.path.join(根目录, *片段))
        if not 目标.startswith(根目录 + os.sep):
            self._发JSON({"错误": "没有这个文件：%s" % 路径}, 404)
            return
        类型 = 静态类型.get(os.path.splitext(目标)[1].lower())
        if not 类型 or not os.path.isfile(目标):
            self._发JSON({"错误": "没有这个文件：%s" % 路径}, 404)
            return
        self._发文件(目标, 类型)

    def do_GET(self):
        u = urlparse(self.path)
        路径 = u.path
        参数 = parse_qs(u.query)
        try:
            if 路径 in ("/", "/index.html"):
                self._发文件(首页文件, "text/html; charset=utf-8")
            elif 路径 == "/api/health":
                城市 = (参数.get("city") or [默认城市])[0]
                self._发JSON(健康(城市))
            elif 路径 == "/api/search":
                q = (参数.get("q") or 参数.get("问题") or [""])[0].strip()
                if not q:
                    self._发JSON({"错误": "缺少参数 q（问题）"}, 400)
                    return
                top = min(最大top, max(1, int((参数.get("top") or [默认top])[0])))
                r = 检索(q, (参数.get("city") or [默认城市])[0], top,
                        (参数.get("含待核验") or ["0"])[0] == "1")
                r.pop("名称索引", None)
                r["模式"] = "纯检索"
                self._发JSON(r)
            elif 路径 == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
            elif 路径.startswith("/web/"):
                self._发静态(路径)
            else:
                self._发JSON({"错误": "没有这个接口：%s" % 路径}, 404)
        except Exception as e:
            写日志("错误", "GET %s 失败：%s: %s" % (路径, type(e).__name__, 脱敏(str(e))), 控制台=True)
            self._发JSON({"错误": "%s: %s" % (type(e).__name__, 脱敏(str(e)))}, 500)

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/api/ask":
            self._发JSON({"错误": "没有这个接口：%s" % u.path}, 404)
            return
        try:
            长度 = int(self.headers.get("Content-Length") or 0)
            if 长度 > 200000:
                self._发JSON({"错误": "请求体太大"}, 413)
                return
            原始 = self.rfile.read(长度) if 长度 else b"{}"
            try:
                数据 = json.loads(原始.decode("utf-8"))
            except Exception:
                self._发JSON({"错误": "请求体不是合法 JSON"}, 400)
                return
            问题 = str(数据.get("问题") or 数据.get("question") or 数据.get("q") or "").strip()
            if not 问题:
                self._发JSON({"错误": "缺少「问题」字段"}, 400)
                return
            if len(问题) > 500:
                问题 = 问题[:500]
            top = 数据.get("top") or 默认top
            try:
                top = min(最大top, max(1, int(top)))
            except Exception:
                top = 默认top
            只检索 = bool(数据.get("只检索") or 数据.get("retrieval_only"))
            城市 = str(数据.get("城市") or 数据.get("city") or 默认城市)
            含待核验 = bool(数据.get("含待核验"))
            模型名 = 数据.get("模型") or None
            self._发JSON(问答(问题, top, 只检索, 城市, 含待核验, 模型名))
        except Exception as e:
            写日志("错误", "POST /api/ask 失败：%s: %s" % (type(e).__name__, 脱敏(str(e))), 控制台=True)
            self._发JSON({"错误": "%s: %s" % (type(e).__name__, 脱敏(str(e)))}, 500)


# ---------- 11. 启动 ----------
def 端口被占用(端口):
    s = socket.socket()
    s.settimeout(0.4)
    try:
        s.connect(("127.0.0.1", 端口))
        return True
    except OSError:
        return False
    finally:
        s.close()


def 选端口(首选, 明确指定):
    if not 端口被占用(首选):
        return 首选
    if 明确指定:
        print("端口 %d 已经被占用了。" % 首选)
        print("换一个端口再启动，例如：")
        print("    python 源码\\server.py --port %d" % (首选 + 1))
        return None
    for p in range(首选 + 1, 首选 + 21):
        if not 端口被占用(p):
            print("端口 %d 已经被占用，自动改用 %d。" % (首选, p))
            return p
    print("端口 %d 到 %d 都被占用了，请用 --port 指定一个空闲端口。" % (首选, 首选 + 20))
    return None


def main():
    ap = argparse.ArgumentParser(description="全城去处大赏 · 本地知识库问答服务")
    ap.add_argument("--port", type=int, default=None, help="端口，默认 8787（也可用环境变量 KB_PORT）")
    ap.add_argument("--no-open", action="store_true", help="启动后不要自动打开浏览器")
    ap.add_argument("--host", default="127.0.0.1", help="监听地址，默认只监听本机 127.0.0.1")
    args = ap.parse_args()

    明确指定 = args.port is not None or bool(os.environ.get("KB_PORT"))
    首选 = args.port or 默认端口
    端口 = 选端口(首选, 明确指定)
    if 端口 is None:
        raise SystemExit(1)

    try:
        服务器 = ThreadingHTTPServer((args.host, 端口), 处理器)
    except OSError as e:
        print("端口 %d 启动失败：%s" % (端口, e))
        print("换一个端口再试：--port %d" % (端口 + 1))
        raise SystemExit(1)
    服务器.daemon_threads = True

    地址 = "http://%s:%d" % ("127.0.0.1" if args.host in ("0.0.0.0", "") else args.host, 端口)
    h = 健康()
    print("=" * 60)
    print("  全城去处大赏 · 本地知识库问答服务已启动")
    print("  浏览器打开 %s" % 地址)
    print("  城市：%s　｜　库内正式条目：%s 条　｜　模型：%s（凭据：%s）" % (
        h.get("城市"), h.get("条目总数"), 默认模型, h.get("模型凭据")))
    if h.get("模型凭据提示"):
        print("  提示：%s" % h["模型凭据提示"])
    print("  按 Ctrl+C 停止服务")
    print("=" * 60, flush=True)
    写日志("启动", "监听 %s｜城市=%s｜条目=%s｜模型=%s" % (
        地址, h.get("城市"), h.get("条目总数"), 默认模型), 控制台=False)

    if not args.no_open:
        threading.Timer(0.8, lambda: _打开浏览器(地址)).start()
    try:
        服务器.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。")
    finally:
        服务器.server_close()


def _打开浏览器(地址):
    try:
        webbrowser.open(地址)
    except Exception:
        pass


if __name__ == "__main__":
    main()
