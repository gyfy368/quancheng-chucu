# -*- coding: utf-8 -*-
r"""
自检：检查知识库里每个条目字段齐不齐、链接有没有填
------------------------------------------------------------
    python 工具\自检.py        （在 知识库\ 目录下跑）
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from search import 载入, 知识库根  # noqa: E402
from locate import 城市列表 as _城市目录  # noqa: E402

必填 = ["名称", "类型", "区域", "地址", "人均预算", "建议停留时长", "适合场景",
        "推荐理由", "来源链接", "来源平台", "内容日期", "tags"]
已知类型 = {"咖啡馆", "书店", "博物馆与展馆", "古镇与街区", "公园与自然", "体验", "餐饮"}


def main():
    城市列表 = _城市目录(知识库根)
    问题 = []
    条目数 = 0
    for 城市 in 城市列表:
        for e in 载入(城市, 含待核验=True):
            条目数 += 1
            标记 = "%s / %s" % (城市, e["名称"])
            if e["类型"] not in 已知类型:
                问题.append("%s：类型「%s」不在已知类型里" % (标记, e["类型"]))
            if not e["来源链接"].startswith("http"):
                问题.append("%s：来源链接不是 http 链接" % 标记)
            if e["状态"] == "正式" and "待核验" in e["文件"]:
                问题.append("%s：状态是正式，但文件在待核验目录里" % 标记)
            if e["状态"] != "正式" and "待核验" not in e["文件"]:
                问题.append("%s：状态是待核验，但文件不在待核验目录里" % 标记)
            # 必填字段从原始 frontmatter 再查一遍（载入时部分字段可能为空字符串）
            path = os.path.join(知识库根, e["文件"].replace("知识库/", "", 1))
            with open(path, encoding="utf-8") as f:
                raw = f.read()
            fm = raw.split("\n---")[0]
            for k in 必填:
                if not re.search(r"^%s\s*:" % re.escape(k), fm, re.M):
                    问题.append("%s：缺必填字段「%s」" % (标记, k))
    print("检查条目 %d 条" % 条目数)
    if not 问题:
        print("全部通过：必填字段齐全、来源链接已填、正式/待核验分区正确。")
    else:
        print("发现 %d 个问题：" % len(问题))
        for p in 问题:
            print("  - " + p)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
