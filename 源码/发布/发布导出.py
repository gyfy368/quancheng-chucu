# -*- coding: utf-8 -*-
r"""全城去处大赏 · 公开版发布导出（可重复执行，结果逐字节稳定）

一键运行（在项目根目录，或直接双击 源码\发布\导出.bat）：

    python 源码\发布\发布导出.py
    python 源码\发布\发布导出.py --输出 ..\导出预览

做什么：
  1. 逐文件拷贝 知识库\ 与 源码\ 到导出目录，按下面写死的排除清单过滤（不做整目录拷贝）；
  2. 根目录补 README.md / LICENSE / requirements.txt / .gitignore（内容来自 模板\）；
  3. 根目录补 AGENTS.md / CLAUDE.md / GEMINI.md（项目根的接手入口）：其中涉及私有仓库、
     调研\、源码\验收\ 的段落按「公开版改写表」换成中性说明；改写后这三个文件里不许再出现
     这些字样，也不许出现本机绝对路径与用户名；
  4. 服务\ 目录只放成品 zip 与使用说明——散装成品不进公开版；
  5. 同步 源码\打包\基线\受保护文件.sha256.json：剔除被排除文件的条目；
  6. 在导出目录里跑 源码\打包\基线校验.py --核对，必须 0 改动 / 0 新增 / 0 缺失；
  7. 扫描导出目录里每个 .py 的真实 import，核对 requirements.txt 有没有漏写；
  8. 自检：本机绝对路径 0、用户名 0、私有仓库名 0、字体分片 0、调研区 0、源码\验收 0；
  9. 把同一份 zip 另存到 源码\发布\Releases\，供上传 GitHub Releases 用。

幂等：先在 <输出>.tmp 里生成，全部检查通过后才整体换掉 <输出>；
      zip 用固定时间戳 + 排序条目，成品内容不变时两次导出的 zip 逐字节一致。

只读私有仓库里被排除的区域，绝不改私有仓库的任何文件；不推送、不建仓、不动远端。
"""
import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

这里 = os.path.dirname(os.path.abspath(__file__))        # 源码\发布
源码目录 = os.path.dirname(这里)                          # 源码
项目根 = os.path.dirname(源码目录)
模板目录 = os.path.join(这里, "模板")
默认输出 = os.path.join(这里, "公开版")
Releases目录 = os.path.join(这里, "Releases")
成品源 = os.path.join(项目根, "服务", "全城去处")
成品顶层名 = "全城去处"
zip文件名 = "全城去处-成品.zip"

导出区 = ["知识库", "源码"]
根文件映射 = [
    ("README.md", "README.md"),
    ("LICENSE", "LICENSE"),
    ("requirements.txt", "requirements.txt"),
    ("gitignore.txt", ".gitignore"),
]
服务说明源 = "服务说明.md"
服务说明目标 = "服务/使用说明.md"

# ---------------------------------------------------------------- 根级 AI 入口
入口文件 = ["AGENTS.md", "CLAUDE.md", "GEMINI.md"]

# 私有版入口文档里，凡涉及私有仓库、调研\、源码\验收\ 的段落，用
#     <!-- 公开版改写:编号 --> … <!-- /公开版改写 -->
# 整段标出；导出时整段换成下面表里的中性说明。改写表里的编号必须全部命中；
# 出现未知编号、标记没被处理或表里有编号没命中，导出直接失败
# （防止私有文档改了结构、公开版悄悄跟着变）。
改写标记 = re.compile(r"<!-- 公开版改写:([^\s>]+) -->(.*?)<!-- /公开版改写 -->", re.S)
公开版改写表 = {
    "私有区说明": "本仓库不含采集日志与验收记录，需要时向上游仓库索取。",
    "约定-发版": "**本仓库是导出产物：改动请在上游仓库做完后重新导出，不要直接改这里。**",
    "工作流-发版": "本仓库由上游仓库导出生成；需要改动时请在上游仓库修改并重新导出。",
    "工作流-验收复跑": "本仓库不含验收脚本、截图与验收记录，需要时向上游仓库索取。",
    "验收-清单依据": "验收清单与历次验收记录不在本仓库，需要时向上游仓库索取。",
    "风险-来源依据": "依据：第五轮来源严审按第 4 节第 5 条撤销了 143 条不合格的补充来源，明细在上游采集日志里，本仓库不含。",
    "风险-嵊州依据": "依据：第五轮补库定的覆盖目标，记在上游采集日志里，本仓库不含。",
    "风险-日志快照": "**上游采集日志里的一份历史快照仍写「343 条正式条目」**，合并金石学馆后当前是 342 条；本仓库不含采集日志，需要时向上游仓库索取。",
    "索引-验收": "本仓库不含验收脚本、截图与验收记录，需要时向上游仓库索取。",
    "索引-调研": "本仓库不含采集日志与验收记录，需要时向上游仓库索取。",
}
# 改写后这三个文件里不许再出现的字样（公开版不得留私有痕迹）；
# 私有仓库名不在脚本里写死，改由 私有仓库名候选() 从 git 远端推导后检查
入口禁词 = ("调研", "源码\\验收", "源码/验收", "私有仓库")

# ---------------------------------------------------------------- 排除清单
# 1) 整个区 / 整个目录不导出（相对项目根，正斜杠）
排除路径 = [
    "调研",                          # 采集过程材料整个区
    "源码/验收",                     # 验收脚本、截图、验收记录整个区
    "源码/打包/验收",                # 打包验收产物与截图
    "源码/打包/build",               # PyInstaller 中间文件（含本机路径）
    "服务/全城去处",                 # 散装成品：公开版改成 zip 交付
    "源码/发布/公开版",              # 本脚本自己的导出产物
    "源码/发布/Releases",            # 供上传 Releases 的 zip 暂存
]
# 2) 具体文件不导出
排除文件 = [
    "源码/打包/基线/server.py.原逻辑",        # 旧布局快照
    "源码/打包/基线/server.py.改动.diff",     # 旧布局差异
    "源码/打包/server.py.改动.diff",
    "源码/打包/构建记录.json",                # 含本机绝对路径
    "源码/打包/全城去处.spec",                # PyInstaller 生成的 spec（含本机路径）
    "源码/打包/生成差异.py",                  # 依赖私有仓库才有的打包前快照，只用于私有仓库的差异比对
    "源码/web/assets/fonts/fonts-manifest.json",   # 含本机源字体路径
    "源码/web/assets/fonts/selfcheck-report.md",   # 字体自检产物，只留本地
]
# 3) 名字 / 后缀规则（导出目录与成品 zip 共用）
排除目录名 = {"__pycache__", "edge-profile", "截图", "验收", "build"}
排除文件名 = {"启动日志.txt", "Thumbs.db", ".DS_Store", "desktop.ini"}
排除后缀 = (".woff2", ".log", ".pyc", ".pyo", ".spec")

# ---------------------------------------------------------------- 自检口径
绝对路径正则 = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]")
二进制后缀 = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff2", ".woff",
              ".ttf", ".otf", ".zip", ".exe", ".dll", ".pyd", ".so", ".pdf", ".mp3", ".mp4")
文本后缀 = (".md", ".py", ".json", ".yaml", ".yml", ".css", ".js", ".html", ".txt", ".bat", ".mjs")
依赖名映射 = {
    "yaml": "pyyaml",
    "fonttools": "fonttools",
    "sentence_transformers": "sentence-transformers",
    "pyinstaller": "pyinstaller",
}


def 候选用户名():
    r"""从环境变量推导本机用户名，不在脚本里写死任何机器用户名。"""
    出 = set()
    for 键 in ("USERNAME", "USER"):
        值 = os.environ.get(键, "").strip()
        if 值:
            出.add(值)
    档案 = os.environ.get("USERPROFILE", "").strip()
    if 档案:
        出.add(os.path.basename(档案.rstrip("\\/")))
    return {x for x in 出 if len(x) >= 3}


def 私有仓库名候选():
    r"""从 git 远端推导私有仓库名，不在脚本里写死任何仓库名；拿不到就返回空集。"""
    出 = set()
    try:
        r = subprocess.run(["git", "remote", "get-url", "origin"], cwd=项目根,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        地址 = (r.stdout or "").strip()
    except Exception:
        地址 = ""
    if 地址:
        名 = 地址.rstrip("/").split("/")[-1]
        if 名.endswith(".git"):
            名 = 名[:-4]
        if len(名) >= 3:
            出.add(名)
    return 出


def 打印(消息):
    print(消息, flush=True)


def 规范化(p):
    return p.replace(os.sep, "/")


def 拼(目录, 名):
    if not 目录 or 目录 == ".":
        return 名
    return 目录 + os.sep + 名


def 名字被排除(名, 是目录):
    if 是目录:
        return 名 in 排除目录名 or 名.endswith(".tmp")
    return 名 in 排除文件名 or 名.endswith(排除后缀)


def 路径被排除(rel):
    rel = 规范化(rel)
    for p in 排除路径:
        if rel == p or rel.startswith(p + "/"):
            return True
    for p in 排除文件:
        if rel == p:
            return True
    return False


def 被排除(rel, 名, 是目录):
    return 路径被排除(rel) or 名字被排除(名, 是目录)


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
    r"""删目录时遇到目录联接只摘链接，绝不跟进到目标目录里去删用户的数据。"""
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


def 哈希(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest()


def 树哈希(根):
    h = hashlib.sha256()
    条目 = []
    for dp, dn, fn in os.walk(根):
        dn.sort()
        for name in sorted(fn):
            p = os.path.join(dp, name)
            条目.append((规范化(os.path.relpath(p, 根)), os.path.getsize(p), 哈希(p)))
    for rel, 大小, sha in sorted(条目):
        h.update(("%s\t%d\t%s\n" % (rel, 大小, sha)).encode("utf-8"))
    return h.hexdigest(), len(条目)


def 拷区(源根, 区名, 目标根, 统计):
    源 = os.path.join(源根, 区名)
    if not os.path.isdir(源):
        raise RuntimeError("缺目录：%s" % 源)
    for dp, dn, fn in os.walk(源):
        相对目录 = os.path.relpath(dp, 源根)
        dn[:] = sorted(x for x in dn if not 被排除(拼(相对目录, x), x, True))
        for name in sorted(fn):
            rel = 拼(相对目录, name)
            if 被排除(rel, name, False):
                统计["跳过"].append(规范化(rel))
                continue
            目标 = os.path.join(目标根, rel)
            os.makedirs(os.path.dirname(目标), exist_ok=True)
            shutil.copy2(os.path.join(dp, name), 目标)
            统计["文件数"] += 1


def 写根文件(目标根):
    for 源名, 目标名 in 根文件映射:
        源 = os.path.join(模板目录, 源名)
        if not os.path.isfile(源):
            raise RuntimeError("缺模板：%s" % 源)
        shutil.copy2(源, os.path.join(目标根, 目标名))


def 写入口文件(目标根):
    """拷根级 AI 入口文件，并把私有段落按改写表换成中性说明。

    任何一项不过就抛 RuntimeError：缺文件、未知编号、标记残留、改写后仍有禁词、
    仍有本机绝对路径或用户名、改写表里有编号没命中。
    """
    用到的 = set()
    用户名 = 候选用户名()
    仓库名 = 私有仓库名候选()
    for 名 in 入口文件:
        源 = os.path.join(项目根, 名)
        if not os.path.isfile(源):
            raise RuntimeError("缺根级入口文件：%s" % 名)
        with open(源, "r", encoding="utf-8") as f:
            文本 = f.read()

        def 替换(m, 名=名):
            编号 = m.group(1)
            if 编号 not in 公开版改写表:
                raise RuntimeError("%s 里的改写编号 %s 不在公开版改写表里" % (名, 编号))
            用到的.add(编号)
            return 公开版改写表[编号]

        新 = 改写标记.sub(替换, 文本)
        if 改写标记.search(新):
            raise RuntimeError("%s 里还有没处理的改写标记" % 名)
        for 词 in 入口禁词:
            if 词 in 新:
                raise RuntimeError("%s 改写后仍出现「%s」" % (名, 词))
        for u in 用户名:
            if u in 新:
                raise RuntimeError("%s 改写后仍出现本机用户名" % 名)
        for 仓 in 仓库名:
            if 仓 in 新:
                raise RuntimeError("%s 改写后仍出现私有仓库名" % 名)
        for i, line in enumerate(新.splitlines(), 1):
            if 绝对路径正则.search(line):
                raise RuntimeError("%s 第 %d 行有本机绝对路径：%s" % (名, i, line.strip()[:80]))
        with open(os.path.join(目标根, 名), "w", encoding="utf-8", newline="\n") as f:
            f.write(新)
    未用 = sorted(set(公开版改写表) - 用到的)
    if 未用:
        raise RuntimeError("公开版改写表里有没命中的编号：%s" % "、".join(未用))


def 打zip(源根, zip路径):
    r"""确定性 zip：条目排序 + 固定时间戳，内容不变则逐字节一致。"""
    条目 = []
    for dp, dn, fn in os.walk(源根):
        相对目录 = os.path.relpath(dp, 源根)
        dn[:] = sorted(x for x in dn if not 名字被排除(x, True))
        for name in sorted(fn):
            if 名字被排除(name, False):
                continue
            条目.append(拼(相对目录, name))
    条目.sort()
    固定时间 = (1980, 1, 1, 0, 0, 0)
    os.makedirs(os.path.dirname(zip路径), exist_ok=True)
    with zipfile.ZipFile(zip路径, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in 条目:
            zi = zipfile.ZipInfo(成品顶层名 + "/" + 规范化(rel), date_time=固定时间)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o100644 << 16
            with open(os.path.join(源根, rel), "rb") as f:
                z.writestr(zi, f.read(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return len(条目)


def 同步基线(导出根):
    r"""剔除基线里指向被排除文件的条目，并按同一算法重算文件数与总哈希。"""
    路径 = os.path.join(导出根, "源码", "打包", "基线", "受保护文件.sha256.json")
    with open(路径, "r", encoding="utf-8") as f:
        数据 = json.load(f)
    原 = 数据["文件"]
    保留, 剔除 = {}, []
    for rel, 项 in 原.items():
        if os.path.isfile(os.path.join(导出根, *rel.split("/"))):
            保留[rel] = 项
        else:
            剔除.append(rel)
    h = hashlib.sha256()
    for rel in sorted(保留):
        项 = 保留[rel]
        h.update(("%s\t%s\t%s\n" % (rel, 项.get("大小", ""), 项.get("sha256", "缺失"))).encode("utf-8"))
    数据["文件"] = 保留
    数据["文件数"] = len(保留)
    数据["总哈希"] = h.hexdigest()
    数据["公开版同步"] = {
        "剔除条目数": len(剔除),
        "说明": "公开版导出时按排除清单剔除被排除文件的条目；其余条目与私有仓库基线逐条一致。",
    }
    with open(路径, "w", encoding="utf-8") as f:
        json.dump(数据, f, ensure_ascii=False, indent=1, sort_keys=True)
    return 剔除, len(保留)


def 核对基线(导出根):
    脚本 = os.path.join(导出根, "源码", "打包", "基线校验.py")
    r = subprocess.run([sys.executable, "-X", "utf8", 脚本, "--核对"], cwd=导出根,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    数 = {}
    for 名 in ("被改动", "新增", "缺失"):
        m = re.search(r"%s：(\d+)" % 名, out)
        数[名] = int(m.group(1)) if m else -1
    return r.returncode, 数, out


def 扫导入(导出根):
    r"""返回 {第三方模块: [用到它的文件]}；本地模块与标准库不算。"""
    py文件 = []
    本地模块 = set()
    for dp, dn, fn in os.walk(导出根):
        dn[:] = [x for x in dn if x != "__pycache__"]
        for name in fn:
            if name.endswith(".py"):
                py文件.append(os.path.join(dp, name))
                本地模块.add(os.path.splitext(name)[0])
    标准库 = set(sys.stdlib_module_names)
    表 = {}
    for p in sorted(py文件):
        try:
            tree = ast.parse(open(p, encoding="utf-8").read())
        except Exception as e:
            raise RuntimeError("解析不了 %s：%s" % (p, e))
        模块 = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    模块.add(a.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    模块.add(node.module.split(".")[0])
        for m in sorted(模块):
            if m in 标准库 or m in 本地模块:
                continue
            表.setdefault(m, []).append(规范化(os.path.relpath(p, 导出根)))
    return 表


def 核对依赖(导出根, 导入表):
    路径 = os.path.join(导出根, "requirements.txt")
    文本 = open(路径, encoding="utf-8").read().lower()
    问题 = []
    for 模块, 文件 in sorted(导入表.items()):
        键 = 模块.lower().replace("_", "-")
        候选 = {键, 依赖名映射.get(模块.lower(), 键)}
        if not any(c in 文本 for c in 候选):
            问题.append("%s（用在 %s）没写进 requirements.txt" % (模块, "、".join(文件)))
    return 问题


def 自检扫描(根):
    用户名 = 候选用户名()
    仓库名 = 私有仓库名候选()
    结果 = {"绝对路径": [], "用户名": [], "私有仓库名": [], "字体分片": [],
            "调研区": os.path.isdir(os.path.join(根, "调研")),
            "源码验收": os.path.isdir(os.path.join(根, "源码", "验收")),
            "扫描用户名": sorted(用户名), "扫描仓库名": sorted(仓库名)}
    for dp, dn, fn in os.walk(根):
        dn.sort()
        for name in sorted(fn):
            p = os.path.join(dp, name)
            rel = 规范化(os.path.relpath(p, 根))
            if name.endswith(".woff2"):
                结果["字体分片"].append(rel)
            try:
                数据 = open(p, "rb").read()
            except OSError:
                continue
            for u in 用户名:
                if u.encode("utf-8") in 数据:
                    结果["用户名"].append("%s（命中 %s）" % (rel, u))
            for n in 仓库名:
                if n.encode("utf-8") in 数据:
                    结果["私有仓库名"].append("%s（命中 %s）" % (rel, n))
            if name.endswith(二进制后缀):
                continue
            try:
                文本 = 数据.decode("utf-8")
            except UnicodeDecodeError:
                continue
            for i, line in enumerate(文本.splitlines(), 1):
                if 绝对路径正则.search(line):
                    结果["绝对路径"].append("%s:%d  %s" % (rel, i, line.strip()[:120]))
    return 结果


def 扫zip(zip路径):
    用户名 = 候选用户名()
    仓库名 = 私有仓库名候选()
    结果 = {"条目数": 0, "用户名": [], "私有仓库名": [], "绝对路径": [], "字体分片": [],
            "日志": [], "禁目录": []}
    with zipfile.ZipFile(zip路径) as z:
        for zi in z.infolist():
            名 = zi.filename
            结果["条目数"] += 1
            if 名.endswith(".woff2"):
                结果["字体分片"].append(名)
            if 名.endswith(".log"):
                结果["日志"].append(名)
            for 段 in 名.split("/"):
                if 段 in ("edge-profile", "验收", "截图", "__pycache__"):
                    结果["禁目录"].append(名)
            数据 = z.read(zi)
            for u in 用户名:
                if u.encode("utf-8") in 数据:
                    结果["用户名"].append("%s（命中 %s）" % (名, u))
            for n in 仓库名:
                if n.encode("utf-8") in 数据:
                    结果["私有仓库名"].append("%s（命中 %s）" % (名, n))
            if 名.endswith(文本后缀):
                try:
                    文本 = 数据.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                for i, line in enumerate(文本.splitlines(), 1):
                    if 绝对路径正则.search(line):
                        结果["绝对路径"].append("%s:%d  %s" % (名, i, line.strip()[:120]))
    return 结果


def 清缓存(根):
    for dp, dn, fn in os.walk(根):
        for name in list(dn):
            if name == "__pycache__":
                安全删除(os.path.join(dp, name))
                dn.remove(name)
        for name in list(fn):
            if name.endswith((".pyc", ".pyo")):
                os.remove(os.path.join(dp, name))


def main():
    ap = argparse.ArgumentParser(description="全城去处大赏 · 公开版发布导出")
    ap.add_argument("--输出", default=默认输出, help="导出目录（默认 源码\发布\公开版）")
    args = ap.parse_args()

    输出 = os.path.abspath(args.输出)
    暂存 = 输出 + ".tmp"
    失败 = []

    for 源 in (成品源, 模板目录):
        if not os.path.isdir(源):
            打印("缺目录：%s" % 源)
            return 2

    打印("=" * 68)
    打印("公开版发布导出")
    打印("  私有仓库：%s" % 项目根)
    打印("  导出到  ：%s" % 输出)
    打印("=" * 68)

    安全删除(暂存)
    os.makedirs(暂存, exist_ok=True)

    统计 = {"文件数": 0, "跳过": []}
    for 区 in 导出区:
        拷区(项目根, 区, 暂存, 统计)
    打印("逐文件拷贝：%d 个文件；按排除清单跳过 %d 个" % (统计["文件数"], len(统计["跳过"])))

    写根文件(暂存)
    打印("根文件已补：%s" % "、".join(目标 for _, 目标 in 根文件映射))

    try:
        写入口文件(暂存)
    except RuntimeError as e:
        打印("入口文件处理失败，导出中止（现有导出目录保持不变）：%s" % e)
        return 1
    打印("根级入口文件已补：%s（私有段落已按改写表换成中性说明）" % "、".join(入口文件))

    zip路径 = os.path.join(暂存, "服务", zip文件名)
    zip条目数 = 打zip(成品源, zip路径)
    说明源 = os.path.join(模板目录, 服务说明源)
    if not os.path.isfile(说明源):
        打印("缺模板：%s" % 说明源)
        return 2
    说明目标 = os.path.join(暂存, *服务说明目标.split("/"))
    os.makedirs(os.path.dirname(说明目标), exist_ok=True)
    shutil.copy2(说明源, 说明目标)
    zip大小 = os.path.getsize(zip路径)
    zip哈希 = 哈希(zip路径)
    打印("成品 zip：%s" % zip路径)
    打印("  条目 %d 个　体积 %d 字节（%.2f MB）　sha256 %s" % (zip条目数, zip大小, zip大小 / 1048576, zip哈希[:16]))

    剔除, 保留数 = 同步基线(暂存)
    打印("基线同步：保留 %d 条，剔除 %d 条%s" % (保留数, len(剔除), ("（%s）" % "、".join(剔除)) if 剔除 else ""))

    码, 数, 基线输出 = 核对基线(暂存)
    打印("基线核对（导出目录内实跑 --核对）：退出码 %d　被改动 %d　新增 %d　缺失 %d"
         % (码, 数["被改动"], 数["新增"], 数["缺失"]))
    if 码 != 0 or 数["被改动"] or 数["新增"] or 数["缺失"]:
        失败.append("基线核对未通过")
        打印(基线输出)

    导入表 = 扫导入(暂存)
    打印("import 扫描：第三方模块 %d 个" % len(导入表))
    for 模块, 文件 in sorted(导入表.items()):
        打印("  %s ← %s" % (模块, "、".join(文件)))
    依赖问题 = 核对依赖(暂存, 导入表)
    if 依赖问题:
        失败.extend(依赖问题)
        for 问题 in 依赖问题:
            打印("  [缺] " + 问题)

    扫描 = 自检扫描(暂存)
    打印("自检扫描（扫描用户名：%s；扫描私有仓库名：%s）"
         % ("、".join(扫描["扫描用户名"]) or "无", "、".join(扫描["扫描仓库名"]) or "无"))
    for 键 in ("绝对路径", "用户名", "私有仓库名", "字体分片"):
        打印("  %s：%d" % (键, len(扫描[键])))
        for 条 in 扫描[键][:20]:
            打印("      " + 条)
    打印("  调研区目录：%s　源码\验收 目录：%s" % ("在（不该在）" if 扫描["调研区"] else "无",
                                            "在（不该在）" if 扫描["源码验收"] else "无"))
    if (扫描["绝对路径"] or 扫描["用户名"] or 扫描["私有仓库名"] or 扫描["字体分片"]
            or 扫描["调研区"] or 扫描["源码验收"]):
        失败.append("导出目录自检未通过")

    zip扫 = 扫zip(zip路径)
    打印("zip 内容扫描：条目 %d　用户名 %d　私有仓库名 %d　绝对路径 %d　字体分片 %d　日志 %d　禁目录 %d"
         % (zip扫["条目数"], len(zip扫["用户名"]), len(zip扫["私有仓库名"]), len(zip扫["绝对路径"]),
            len(zip扫["字体分片"]), len(zip扫["日志"]), len(zip扫["禁目录"])))
    for 键 in ("用户名", "私有仓库名", "绝对路径", "字体分片", "日志", "禁目录"):
        for 条 in zip扫[键][:20]:
            打印("      %s: %s" % (键, 条))
    if (zip扫["用户名"] or zip扫["私有仓库名"] or zip扫["绝对路径"] or zip扫["字体分片"]
            or zip扫["日志"] or zip扫["禁目录"]):
        失败.append("成品 zip 自检未通过")

    清缓存(暂存)

    if 失败:
        打印("-" * 68)
        打印("导出中止，未替换现有导出目录：")
        for 项 in 失败:
            打印("  - " + 项)
        return 1

    安全删除(输出)
    os.replace(暂存, 输出)

    os.makedirs(Releases目录, exist_ok=True)
    发布zip = os.path.join(Releases目录, zip文件名)
    shutil.copy2(os.path.join(输出, "服务", zip文件名), 发布zip)

    总哈希, 文件数 = 树哈希(输出)
    打印("-" * 68)
    打印("导出完成：%s" % 输出)
    打印("  文件数 %d　目录树哈希 %s" % (文件数, 总哈希[:16]))
    打印("  成品 zip（公开版内）：%s" % os.path.join(输出, "服务", zip文件名))
    打印("  成品 zip（Releases 用）：%s" % 发布zip)
    打印("  两者同一份：%s" % (哈希(发布zip) == zip哈希))
    打印("=" * 68)
    return 0


if __name__ == "__main__":
    sys.exit(main())
