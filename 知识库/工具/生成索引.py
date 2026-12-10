# -*- coding: utf-8 -*-
r"""
生成 索引.md（按类型 + 按区域列出全部条目）
------------------------------------------------------------
改完条目后重新跑一次即可，索引页不用手改：
    python 工具\生成索引.py        （在 知识库\ 目录下跑）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from search import 载入, 知识库根, 项目根  # noqa: E402
from locate import 城市列表 as _城市目录  # noqa: E402

类型顺序 = ["咖啡馆", "书店", "博物馆与展馆", "古镇与街区", "公园与自然", "体验", "餐饮"]


def 区域键(e):
    return e["区域"].split("·")[0].strip() or "未填区域"


def 链接(e):
    rel = e["文件"].replace("知识库/", "", 1)
    rel = os.path.splitext(rel)[0].replace("\\", "/")
    return "[[%s|%s]]" % (rel, e["名称"])


def main():
    城市列表 = _城市目录(知识库根)
    L = []
    L.append("# 索引 · 全城去处大赏")
    L.append("")
    L.append("> 本页由 `工具/生成索引.py` 自动生成，**不要手改**。")
    L.append("> 改了条目之后重新跑一次：`python 工具\\生成索引.py`（在 知识库\\ 目录下）")
    L.append("")
    总正式 = 总待核验 = 0
    for 城市 in 城市列表:
        条目 = 载入(城市, 含待核验=True)
        if not 条目:
            L.append("## %s" % 城市)
            L.append("")
            L.append("尚未开始，先把绍兴跑通。")
            L.append("")
            continue
        正式 = [e for e in 条目 if e["状态"] == "正式"]
        待核验 = [e for e in 条目 if e["状态"] != "正式"]
        总正式 += len(正式)
        总待核验 += len(待核验)
        L.append("## %s" % 城市)
        L.append("")
        L.append("正式条目 **%d** 条，待核验 **%d** 条。" % (len(正式), len(待核验)))
        L.append("")
        L.append("### 按类型")
        L.append("")
        for t in 类型顺序:
            组 = [e for e in 正式 if e["类型"] == t]
            if not 组:
                continue
            L.append("#### %s（%d）" % (t, len(组)))
            L.append("")
            for e in 组:
                L.append("- %s — %s" % (链接(e), e["推荐理由"]))
            L.append("")
        其它 = [e for e in 正式 if e["类型"] not in 类型顺序]
        if 其它:
            L.append("#### 其它类型（%d）" % len(其它))
            L.append("")
            for e in 其它:
                L.append("- %s — %s" % (链接(e), e["推荐理由"]))
            L.append("")
        L.append("### 按区域")
        L.append("")
        区域组 = {}
        for e in 正式:
            区域组.setdefault(区域键(e), []).append(e)
        for k in sorted(区域组):
            组 = 区域组[k]
            L.append("#### %s（%d）" % (k, len(组)))
            L.append("")
            for e in 组:
                L.append("- %s（%s） — %s" % (链接(e), e["类型"], e["推荐理由"]))
            L.append("")
        if 待核验:
            L.append("### 待核验（%d）" % len(待核验))
            L.append("")
            L.append("以下条目**不要当正式推荐用**：来源较旧或关键信息缺失，去之前务必自己再确认。")
            L.append("")
            for e in 待核验:
                L.append("- %s — %s" % (链接(e), e["推荐理由"]))
            L.append("")
    L.append("---")
    L.append("")
    L.append("全库合计：正式条目 **%d** 条，待核验 **%d** 条。" % (总正式, 总待核验))
    L.append("")

    out = os.path.join(知识库根, "索引.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("已生成：%s" % out)
    print("正式条目 %d 条，待核验 %d 条" % (总正式, 总待核验))


if __name__ == "__main__":
    main()
