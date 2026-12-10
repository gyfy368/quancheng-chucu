# -*- coding: utf-8 -*-
r"""受保护文件基线哈希：写入 / 核对。

用法（在项目根目录执行）：
    python 源码\打包\基线校验.py --写入
    python 源码\打包\基线校验.py --核对

受保护范围（打包任务不得改动）：
    知识库\工具\ 下的检索与自检脚本（search.py / 自检.py / 生成索引.py / locate.py）
    知识库\绍兴\ 下全部文件
    源码\web\ 下全部文件（不含 assets/fonts/ —— 字体分片只留本地，不入库也不进成品）
"""
import argparse
import hashlib
import json
import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))          # 源码\打包
项目根 = os.path.dirname(os.path.dirname(这里))
基线文件 = os.path.join(这里, "基线", "受保护文件.sha256.json")

受保护单文件 = [
    os.path.join("知识库", "工具", "search.py"),
    os.path.join("知识库", "工具", "自检.py"),
    os.path.join("知识库", "工具", "生成索引.py"),
    os.path.join("知识库", "工具", "locate.py"),
]
受保护目录 = [
    os.path.join("知识库", "绍兴"),
    os.path.join("源码", "web"),
]
# 字体分片是本地生成物，不入库也不进成品，所以不进基线
排除相对前缀 = (
    os.path.join("源码", "web", "assets", "fonts"),
)


def 哈希(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for 块 in iter(lambda: f.read(1 << 20), b""):
            h.update(块)
    return h.hexdigest()


def 收集():
    清单 = {}
    for rel in 受保护单文件:
        p = os.path.join(项目根, rel)
        if os.path.isfile(p):
            清单[rel.replace(os.sep, "/")] = {"大小": os.path.getsize(p), "sha256": 哈希(p)}
        else:
            清单[rel.replace(os.sep, "/")] = {"缺失": True}
    for d in 受保护目录:
        根 = os.path.join(项目根, d)
        for dp, dn, fn in os.walk(根):
            dn.sort()
            dn[:] = [x for x in dn if x != "__pycache__"]
            for name in sorted(fn):
                p = os.path.join(dp, name)
                rel = os.path.relpath(p, 项目根)
                if any(rel == 前缀 or rel.startswith(前缀 + os.sep) for 前缀 in 排除相对前缀):
                    continue
                清单[rel.replace(os.sep, "/")] = {"大小": os.path.getsize(p), "sha256": 哈希(p)}
    return 清单


def 总哈希(清单):
    h = hashlib.sha256()
    for rel in sorted(清单):
        项 = 清单[rel]
        h.update(("%s\t%s\t%s\n" % (rel, 项.get("大小", ""), 项.get("sha256", "缺失"))).encode("utf-8"))
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--写入", action="store_true")
    ap.add_argument("--核对", action="store_true")
    args = ap.parse_args()
    if not (args.写入 or args.核对):
        ap.error("要 --写入 或 --核对")

    现在 = 收集()
    现在总 = 总哈希(现在)

    if args.写入:
        os.makedirs(os.path.dirname(基线文件), exist_ok=True)
        数据 = {
            "说明": "打包任务开始前写入的受保护文件基线；核对时逐文件比对。"
                    "范围：知识库\\工具\\ 检索与自检脚本、知识库\\绍兴\\ 全部、源码\\web\\ 全部"
                    "（不含 assets/fonts/ 字体分片）。",
            "文件数": len(现在),
            "总哈希": 现在总,
            "文件": 现在,
        }
        with open(基线文件, "w", encoding="utf-8") as f:
            json.dump(数据, f, ensure_ascii=False, indent=1, sort_keys=True)
        print("已写入基线：%s" % 基线文件)
        print("文件数：%d　总哈希：%s" % (len(现在), 现在总))
        return 0

    if not os.path.exists(基线文件):
        print("没有基线文件，先跑 --写入：%s" % 基线文件)
        return 2
    with open(基线文件, "r", encoding="utf-8") as f:
        基线 = json.load(f)
    旧 = 基线["文件"]
    改动, 新增, 缺失 = [], [], []
    for rel in sorted(set(旧) | set(现在)):
        if rel not in 现在:
            缺失.append(rel)
        elif rel not in 旧:
            新增.append(rel)
        elif 旧[rel] != 现在[rel]:
            改动.append(rel)
    print("基线文件数：%d　当前文件数：%d" % (len(旧), len(现在)))
    print("基线总哈希：%s" % 基线["总哈希"])
    print("当前总哈希：%s" % 现在总)
    for 名称, 列表 in (("被改动", 改动), ("新增", 新增), ("缺失", 缺失)):
        print("%s：%d" % (名称, len(列表)))
        for rel in 列表[:50]:
            print("    " + rel)
    if 改动 or 新增 or 缺失:
        return 1
    print("结论：受保护文件与基线完全一致。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
