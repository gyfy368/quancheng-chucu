#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""
全城去处大赏 · 本地检索脚本
------------------------------------------------------------
用法（把下面这行里的引号内容换成你的问题，直接回车）：
    python 工具\search.py "周末带爸妈去绍兴逛逛，预算100以内"

特点：
  * 只用 Python 标准库就能跑，不需要下载任何模型
  * 中文分词：装了 jieba 就用 jieba，没装就用自带的「词典 + 字符二元」分词
  * 排序：BM25（关键词相关度）+ 结构化加分（预算 / 人群 / 场景 / 区域 / 类型）
  * 每条结果都会说明「为什么匹配你这次的提问」
  * 热度：读条目里的「热度」字段，区分「未获取」和有客观数字两类；
    每条结果都会显示热度原文、提取出的数字、量纲类别和来源链接
  * 规模/数量类数字（面积、藏书、株数、米、个等）按口径不算热度，不进「有热度数字」这一层
  * 热度硬条件：--热度 有 / --热度 未获取（默认不过滤）
  * 排序分层：有可核热度数据的条目整体排在前面，同层内仍按匹配度；
    热度数字不参与排序（小红书互动数与官方接待量量纲不同，不能直接比大小）
  * 可选：--向量 切换到本地向量模型检索（需另装依赖，见 README）
"""
import argparse
import json
import math
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# ---------- 路径 ----------
# 定位规则见同目录的 locate.py：环境变量 KB_ROOT → 知识库定位.json → 相对自身路径兜底。
# 不依赖当前工作目录；「项目根」= 知识库根的上一级，条目「文件」字段相对它算，
# 所以开发形态和成品形态给出的「文件」都是「知识库/绍兴/...」，接口口径不变。
工具目录 = os.path.dirname(os.path.abspath(__file__))
if 工具目录 not in sys.path:
    sys.path.insert(0, 工具目录)
import locate  # noqa: E402

_位置 = locate.定位(工具目录)
知识库根 = _位置["知识库根"]
项目根 = _位置["项目根"]
定位来源 = _位置["来源"]

# ---------- 可选依赖：jieba ----------
try:
    import jieba  # type: ignore
    有jieba = True
except Exception:
    有jieba = False

# ---------- 词典：分词兜底 + 条件识别共用 ----------
词典 = sorted([
    "咖啡馆", "书店", "博物馆", "艺术馆", "图书馆", "古镇", "老街", "历史街区", "公园", "园林",
    "咖啡", "茶咖", "书房", "旧书", "乌篷船", "夜游", "游船", "画舫", "护城河", "免费", "预约",
    "亲子", "爸妈", "父母", "长辈", "老人", "孩子", "小孩", "情侣", "朋友", "一个人", "独自",
    "周末", "雨天", "下雨", "晚上", "夜晚", "拍照", "出片", "安静", "看书", "读书", "吃饭",
    "越城区", "柯桥区", "上虞区", "诸暨市", "嵊州市", "新昌县", "越城", "柯桥", "上虞", "诸暨", "嵊州", "新昌",
    "古城", "市区", "绍兴", "兰亭", "鲁迅", "徐渭", "青藤", "八字桥", "仓桥直街", "安昌", "东湖",
    "鉴湖", "越剧", "黄酒", "年糕", "酸菜鱼", "打面", "面馆", "展览", "看展", "文化", "历史",
    "慢生活", "文艺", "散步", "发呆", "歇脚", "预算", "人均", "门票", "街区", "故居", "景区",
], key=len, reverse=True)

类型词 = {
    "咖啡馆": ["咖啡", "咖啡馆", "茶咖", "拿铁", "手冲"],
    "书店": ["书店", "书房", "看书", "读书", "旧书", "买书"],
    "博物馆与展馆": ["博物馆", "艺术馆", "展馆", "看展", "展览", "纪念馆", "图书馆"],
    "古镇与街区": ["古镇", "老街", "街区", "古街"],
    "公园与自然": ["公园", "园林", "自然", "景区", "爬山", "湖"],
    "体验": ["夜游", "游船", "乌篷船", "画舫", "体验", "船"],
    "餐饮": ["吃饭", "吃面", "餐饮", "馆子", "美食", "菜馆", "小吃"],
}

人群词 = {
    "父母长辈": ["爸妈", "父母", "长辈", "老人", "爸妈一起", "带爸妈", "家里人"],
    "亲子": ["孩子", "小孩", "亲子", "带娃", "小朋友"],
    "情侣": ["情侣", "对象", "女朋友", "男朋友", "约会"],
    "朋友": ["朋友", "同学", "同事", "聚会"],
    "一个人": ["一个人", "独自", "自己", "独处"],
}

场景词 = {
    "周末": ["周末", "周六", "周日", "休息日"],
    "雨天": ["雨天", "下雨", "梅雨", "阴雨"],
    "夜晚": ["晚上", "夜晚", "夜", "夜景", "夜游"],
    "拍照": ["拍照", "出片", "摄影", "打卡"],
    "安静看书": ["安静", "看书", "读书", "写东西", "办公", "自习"],
    "文化历史": ["文化", "历史", "人文", "古", "书法"],
    "慢生活": ["慢", "发呆", "放松", "闲", "慢生活", "逛"],
    "吃饭": ["吃", "吃饭", "美食", "餐"],
}

区域词 = {
    "越城区": ["越城", "越城区", "古城", "市区", "老城区"],
    "柯桥区": ["柯桥"],
    "上虞区": ["上虞"],
    "诸暨市": ["诸暨"],
    "嵊州市": ["嵊州"],
    "新昌县": ["新昌"],
}

预算正则 = [
    r"(?:预算|人均|花|消费|价格)?\s*(\d{1,4})\s*(?:元|块|块钱|rmb)?\s*(?:以内|以下|内|左右|上下|封顶|不超过)",
    r"(?:预算|人均)\s*(?:大概|大约|约)?\s*(\d{1,4})\s*(?:元|块|块钱)?",
    r"(\d{1,4})\s*(?:元|块|块钱)\s*(?:以内|以下|内|左右|上下)",
]

# ---------- 热度：意图词、正则、量纲归类 ----------
# 提问里出现这些词，才把「热度」文本纳入本次检索正文（见 文档文本 的说明）
热度意图词 = [
    "热度", "热门", "人气", "火爆", "很火", "最火", "爆火", "走红", "网红", "知名度",
    "点赞", "收藏", "评论", "互动", "种草", "笔记",
    "接待", "客流", "人次", "观众", "访客", "到馆", "来访", "人流", "参观", "游览",
    "排行榜", "榜首", "排名", "多少人", "流量", "排长队", "排队",
]

链接正则 = re.compile(r"https?://[^\s）)，,、；;\"'<>]+")
小红书互动正则 = re.compile(r"(点赞|收藏|评论)\s*(\d+)")
# 阿拉伯数字 + 单位（单位必须是「量」，年份、月份、编号都不算热度数字）
阿拉伯热度正则 = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:万|亿)?\s*(?:余|多|超|约|近|达|以上|左右)?\s*(?:万|亿)?\s*"
    r"(人次|场次|册次|平方米|批次|人|名|场|期|家|间|册|件|米|组|万元|元|杯|盆|个(?!月))"
)
# 中文数量词 + 单位（例：超万人次、百余批次）
中文热度正则 = re.compile(
    r"((?:超|约|近|达|逾|超过)?(?:百余|千余|数十|数百|上万|几万|十余|几十|"
    r"[一二三四五六七八九十百千万亿两]+)(?:余|多)?(?:万|亿)?)"
    r"(人次|场次|册次|平方米|批次|人|名|场|期|家|间|册|件|米|组|万元|元|杯|盆)"
)
到访语境词 = ["接待", "观众", "访客", "到馆", "服务", "来访", "客流", "人流",
              "参观", "游览", "观看", "参与", "读者",
              # 第七轮补（2026-12-10）：官方披露的「参加 / 到场 / 观展 / 参与人数」同样是到访量口径
              "参加", "到场", "观展", "参与人数"]
# 「个」只有紧挨着这些词时才算活动场次（例：展览 14 个、举办 5 个活动）；否则仍是规模/数量
活动语境词 = ["展览", "举办", "活动", "场次"]
# 只在数字前这么多字符里找活动语境词，避免把后面的词算到前面的数字头上
活动语境窗口 = 8

量纲标签 = {
    "互动": "小红书互动数",
    "到访": "官方接待/到访量",
    "活动": "活动场次",
    "规模": "规模/数量",
}
只有规模标签 = "只有规模/数量（按口径不算热度）"

# ---------- 工具函数 ----------
def 清洗(text):
    text = text.lower()
    text = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", " ", text)
    return text

def 切词(text):
    """中文分词：有 jieba 用 jieba，否则用 词典 + 字符二元"""
    t = 清洗(text)
    if not t:
        return []
    out = []
    if 有jieba:
        out.extend([w for w in jieba.lcut(t) if w.strip()])
    # 词典命中（两种模式都加，保证领域词不被切碎）
    for w in 词典:
        c = t.count(w)
        if c:
            out.extend([w] * c)
    # 字符二元
    s = t.replace(" ", "")
    out.extend([s[i:i + 2] for i in range(len(s) - 1)])
    return out

def 读frontmatter(path):
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read()
    if not raw.startswith("---"):
        return {}, raw
    parts = raw.split("\n")
    end = None
    for i in range(1, len(parts)):
        if parts[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, raw
    fm_lines = parts[1:end]
    body = "\n".join(parts[end + 1:])
    fm = {}
    key = None
    for line in fm_lines:
        if not line.strip():
            continue
        m = re.match(r"^([^\s:：]+)\s*:\s*(.*)$", line)
        if m:
            key = m.group(1).strip()
            val = m.group(2).strip()
            fm[key] = 解析值(val)
        elif line.strip().startswith("- ") and key:
            v = line.strip()[2:].strip()
            cur = fm.get(key)
            if isinstance(cur, list):
                cur.append(解析值(v))
            else:
                fm[key] = [解析值(v)]
    return fm, body

def 解析值(v):
    v = v.strip()
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [x.strip().strip('"\'') for x in inner.split(",")]
    if v.startswith('"') and v.endswith('"'):
        return v[1:-1]
    return v

def 转列表(v):
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x) for x in v]
    s = str(v).strip()
    return [s] if s else []

def 预算数值(fm):
    v = fm.get("预算数值", "")
    if v is None:
        return None
    s = str(v).strip()
    if s == "" or s.lower() in ("none", "null", "未知"):
        return None
    try:
        return float(s)
    except ValueError:
        m = re.search(r"(\d+(?:\.\d+)?)", s)
        return float(m.group(1)) if m else None

def _量纲族(单位, 原文, 前文=""):
    """把单位归到四个量纲族之一。

    「人 / 名」只有带接待、观众、参加这类语境才算到访量；
    「个」只有紧挨着展览、举办、活动、场次这类语境才算活动场次；
    其余（平方米、米、册、件、组、个……）一律是规模/数量，按口径不算热度。
    """
    if 单位 == "人次":
        return "到访"
    if 单位 in ("人", "名"):
        return "到访" if any(w in 原文 for w in 到访语境词) else "规模"
    if 单位 in ("场", "场次", "期", "批次"):
        return "活动"
    if 单位 == "个":
        return "活动" if any(w in 前文 for w in 活动语境词) else "规模"
    return "规模"

def 解析热度(原文):
    """把「热度」字段拆成：有没有客观数据、量纲类别、能看懂的数字、来源链接。

    只做提取和归类，不做任何跨量纲的换算或排序。
    """
    原文 = (原文 or "").strip()
    链接 = 链接正则.findall(原文)
    去链接 = 链接正则.sub(" ", 原文)
    结果 = {"原文": 原文, "有数据": False, "类别": "", "数字": [], "规模数字": [],
            "链接": 链接, "检索文本": 去链接}
    if not 原文:
        结果["类别"] = "无字段"
        return 结果
    if 原文 == "未获取":
        结果["类别"] = "未获取"
        return 结果
    记录 = []  # (片段, 量纲族)
    for 标签, 值 in 小红书互动正则.findall(去链接):
        记录.append(("%s %s" % (标签, 值), "互动"))
    已占 = []
    for m in 阿拉伯热度正则.finditer(去链接):
        前文 = 去链接[max(0, m.start() - 活动语境窗口):m.start()]
        记录.append((m.group(0).strip(), _量纲族(m.group(2), 去链接, 前文)))
        已占.append(m.span())
    for m in 中文热度正则.finditer(去链接):
        if any(m.start() < e and s < m.end() for s, e in 已占):
            continue
        片段 = m.group(0).strip()
        if 片段 not in [x[0] for x in 记录]:
            前文 = 去链接[max(0, m.start() - 活动语境窗口):m.start()]
            记录.append((片段, _量纲族(m.group(2), 去链接, 前文)))
    数字 = [x[0] for x in 记录]
    结果["数字"] = 数字
    结果["规模数字"] = [x[0] for x in 记录 if x[1] == "规模"]
    真热度族 = {x[1] for x in 记录 if x[1] != "规模"}
    # 「有数据」= 原文里至少有一个真热度数字（互动 / 到访 / 活动）。
    # 只有称号或年份（例如「入选浙江省最美公共文化空间」）不算热度数字；
    # 规模/数量类数字（面积、藏书、株数、米、个……）按口径同样不算热度，不进「有」这一层。
    结果["有数据"] = bool(真热度族)
    if not 数字:
        结果["类别"] = "无数字（原文只有称号或年份）"
    elif not 真热度族:
        结果["类别"] = 只有规模标签
    elif len(真热度族) == 1:
        结果["类别"] = 量纲标签[list(真热度族)[0]]
    else:
        结果["类别"] = "混合口径（原文含多类数字）"
    return 结果

def 热度理由(e, 热词提问):
    """提问带热度意图词时，给有热度数据的条目补一句人话解释"""
    h = e.get("热度解析") or {}
    if not h.get("有数据"):
        return None
    命中 = [w for w in 热词提问 if w in h.get("检索文本", "")]
    if 命中 and h.get("数字"):
        return "热度对得上：你问到「%s」，这条的热度记录里写着「%s」（量纲：%s）" % (
            命中[0], "、".join(h["数字"][:3]), h["类别"])
    return "热度数据：这条有可核的热度记录（量纲：%s）" % h["类别"]

# ---------- 加载知识库 ----------
def 载入(城市, 含待核验=False):
    root = os.path.join(知识库根, 城市)
    entries = []
    if not os.path.isdir(root):
        raise SystemExit("找不到知识库目录：" + root)
    for dirpath, dirnames, filenames in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        for fn in filenames:
            if not fn.endswith(".md"):
                continue
            if fn in ("README.md", "索引.md", "MOC.md"):
                continue
            path = os.path.join(dirpath, fn)
            fm, body = 读frontmatter(path)
            if not fm or "名称" not in fm:
                continue
            状态 = str(fm.get("状态", "正式"))
            if 状态 != "正式" and not 含待核验:
                continue
            entries.append({
                "名称": str(fm.get("名称", fn[:-3])),
                "类型": str(fm.get("类型", "")),
                "区域": str(fm.get("区域", "")),
                "地址": str(fm.get("地址", "")),
                "人均预算": str(fm.get("人均预算", "")),
                "预算数值": 预算数值(fm),
                "建议停留时长": str(fm.get("建议停留时长", "")),
                "适合场景": 转列表(fm.get("适合场景")),
                "推荐理由": str(fm.get("推荐理由", "")),
                "来源链接": str(fm.get("来源链接", "")),
                "来源平台": str(fm.get("来源平台", "")),
                "内容日期": str(fm.get("内容日期", "")),
                "热度": str(fm.get("热度", "")),
                "热度解析": 解析热度(str(fm.get("热度", ""))),
                "tags": 转列表(fm.get("tags")),
                "状态": 状态,
                "正文": body,
                "文件": os.path.relpath(path, 项目根).replace("\\", "/"),
            })
    return entries

# ---------- BM25 ----------
def bm25打分(docs_tokens, query_tokens, k1=1.5, b=0.75):
    N = len(docs_tokens)
    if N == 0:
        return []
    df = {}
    for toks in docs_tokens:
        for w in set(toks):
            df[w] = df.get(w, 0) + 1
    avgdl = sum(len(t) for t in docs_tokens) / N
    q = set(query_tokens)
    scores = []
    for toks in docs_tokens:
        tf = {}
        for w in toks:
            if w in q:
                tf[w] = tf.get(w, 0) + 1
        dl = len(toks)
        s = 0.0
        for w, f in tf.items():
            idf = math.log(1 + (N - df[w] + 0.5) / (df[w] + 0.5))
            s += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * dl / avgdl))
        scores.append(s)
    return scores

def 文档文本(e, 含热度=False):
    """字段加权：名称/类型/区域/场景 多算几遍

    含热度=True 时，把热度原文（去掉链接）和自动归类的量纲标签一起纳入检索正文。
    默认 False：普通提问的检索正文与加「热度」支持之前逐字一致，
    避免改动平均文档长度和词项 idf，把既有排序带偏。
    """
    parts = [
        e["名称"] * 3, e["类型"] * 2, e["区域"] * 2,
        " ".join(e["适合场景"]) * 2, " ".join(e["tags"]),
        e["推荐理由"], e["地址"], e["人均预算"], e["正文"],
    ]
    if 含热度:
        h = e.get("热度解析") or {}
        parts.append(h.get("检索文本", ""))
        parts.append(h.get("类别", ""))
    return " ".join(parts)

# ---------- 提问解析 ----------
def 解析提问(q):
    cond = {"预算": None, "人群": [], "场景": [], "区域": [], "类型": [], "要时间": False}
    cond["要时间"] = any(w in q for w in ["周末", "一天", "半天", "有空", "慢慢", "悠闲", "休息日"])
    for rx in 预算正则:
        m = re.search(rx, q)
        if m:
            cond["预算"] = float(m.group(1))
            break
    for k, words in 人群词.items():
        if any(w in q for w in words):
            cond["人群"].append(k)
    for k, words in 场景词.items():
        if any(w in q for w in words):
            cond["场景"].append(k)
    for k, words in 区域词.items():
        if any(w in q for w in words):
            cond["区域"].append(k)
    for t, words in 类型词.items():
        if any(w in q for w in words):
            cond["类型"].append(t)
    return cond

def 停留小时(e):
    """从「建议停留时长」里估出最长小时数；分钟自动换算"""
    s = e["建议停留时长"]
    nums = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)", s)]
    if not nums:
        return None
    h = max(nums)
    if "分钟" in s:
        h = h / 60.0
    return h

# ---------- 打分 + 理由 ----------
def 评估(e, cond, 文本分):
    reasons = []
    bonus = 0.0
    blob = " ".join([e["名称"], e["类型"], e["区域"], e["地址"], e["推荐理由"],
                     " ".join(e["适合场景"]), " ".join(e["tags"]), e["正文"]])

    # 类型
    for t in cond["类型"]:
        if e["类型"] == t:
            bonus += 3.0
            reasons.append("类型对得上：你问的是「%s」，这条正是%s" % (t, e["类型"]))
            break
    # 区域
    for r in cond["区域"]:
        if r[:2] in e["区域"]:
            bonus += 2.5
            reasons.append("区域对得上：你提到「%s」，这条在%s" % (r, e["区域"]))
            break
    # 人群
    for p in cond["人群"]:
        if p in e["适合场景"] or any(p[:2] in t for t in e["tags"]):
            bonus += 2.0
            reasons.append("人群对得上：你说「%s」，这条的适合场景里就写着「%s」" % (p, p))
            break
    # 场景
    for s in cond["场景"]:
        if s in e["适合场景"] or s in e["tags"]:
            bonus += 1.5
            reasons.append("场景对得上：你提到「%s」，这条的适合场景里就写着「%s」" % (s, s))
        elif s in blob:
            bonus += 0.5
            reasons.append("场景相关：你提到「%s」，这条的介绍里提到了它" % s)
    # 周末/有空：优先能待得住的地方
    if cond["要时间"]:
        h = 停留小时(e)
        if h is not None and h >= 2:
            bonus += 1.0
            reasons.append("时间够用：你说周末有空，这条建议停留 %s，够慢慢逛" % e["建议停留时长"])

    # 预算
    if cond["预算"] is not None:
        B = cond["预算"]
        v = e["预算数值"]
        if v is None:
            reasons.append("预算没法判断：你的预算是 %g 元以内，但这条的来源里没写价格（原文口径：%s）" % (B, e["人均预算"]))
        elif v <= B:
            bonus += 2.0
            reasons.append("预算够：你的预算是 %g 元以内，这条按 %g 元算（原文口径：%s）" % (B, v, e["人均预算"]))
        else:
            bonus -= 3.0
            reasons.append("预算超了：你的预算是 %g 元以内，这条按 %g 元算（原文口径：%s）" % (B, v, e["人均预算"]))
    if 文本分 > 0:
        reasons.append("关键词相关：提问里的词在这条的名称/理由/正文里出现过")
    if e["状态"] != "正式":
        reasons.append("注意：这是「待核验」条目，来源较旧或信息不全，去之前务必自己再确认一次")
    return bonus, reasons

# ---------- 向量检索（可选） ----------
def 向量分(entries, q, 含热度=False):
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore
    except Exception:
        print("没有装向量检索需要的依赖。装法（详见 README）：")
        print("  python -m pip install sentence-transformers")
        print("然后重新运行，并加上 --向量 参数。")
        raise SystemExit(2)
    model = SentenceTransformer("BAAI/bge-small-zh-v1.5")
    docs = [文档文本(e, 含热度) for e in entries]
    dv = model.encode(docs, normalize_embeddings=True, show_progress_bar=False)
    qv = model.encode([q], normalize_embeddings=True, show_progress_bar=False)[0]
    return [float(sum(a * b for a, b in zip(dv[i], qv))) for i in range(len(entries))]

# ---------- 主流程 ----------
def main():
    ap = argparse.ArgumentParser(description="全城去处大赏 · 本地检索")
    ap.add_argument("问题", nargs="?", help="用一句中文说人话提问")
    ap.add_argument("--城市", default="绍兴")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--含待核验", action="store_true", help="把「待核验」分区也纳入结果")
    ap.add_argument("--热度", choices=["有", "未获取"], default=None,
                    help="热度硬条件：默认不过滤；「有」只保留能提取出真热度数字（互动/到访/活动）的条目；"
                         "「未获取」只保留没有真热度数字的条目（含字面写「未获取」的，"
                         "以及原文只有规模/数量类数字的）。可与预算/人群/场景/区域/类型叠加")
    ap.add_argument("--向量", action="store_true", help="改用本地向量模型检索（需另装依赖）")
    ap.add_argument("--json", action="store_true", help="输出 JSON，方便别的程序调用")
    ap.add_argument("--保存", help="把这次结果另存成 UTF-8 文本文件")
    args = ap.parse_args()

    q = args.问题
    if not q:
        print("请在命令后面用引号写上你的问题，例如：")
        print('  工具\\search.py "周末带爸妈去绍兴逛逛，预算100以内"')
        raise SystemExit(1)

    entries = 载入(args.城市, args.含待核验)
    if not entries:
        print("库里没有可用条目。")
        raise SystemExit(1)

    cond = 解析提问(q)
    cond["热度"] = args.热度
    # 提问带热度意图词时，才把「热度」文本纳入本次检索正文（理由见 文档文本）
    热词提问 = [w for w in 热度意图词 if w in q]
    含热度 = bool(热词提问)
    docs_tokens = [切词(文档文本(e, 含热度)) for e in entries]
    q_tokens = 切词(q)
    raw = bm25打分(docs_tokens, q_tokens)
    mx = max(raw) if raw else 0.0
    文本分 = [s / mx if mx > 0 else 0.0 for s in raw]

    if args.向量:
        vec = 向量分(entries, q, 含热度)
        mv = max(vec) if vec else 0.0
        文本分 = [v / mv if mv > 0 else 0.0 for v in vec]

    结果 = []
    for i, e in enumerate(entries):
        bonus, reasons = 评估(e, cond, 文本分[i])
        if 含热度:
            r = 热度理由(e, 热词提问)
            if r:
                reasons.append(r)
        总分 = 文本分[i] * 4.0 + bonus
        结果.append((总分, 文本分[i], bonus, e, reasons))
    结果.sort(key=lambda x: x[0], reverse=True)

    # 热度硬条件：只筛，不改打分，所以能和预算/人群/场景/区域/类型叠加
    if args.热度 == "有":
        结果 = [x for x in 结果 if x[3]["热度解析"]["有数据"]]
    elif args.热度 == "未获取":
        结果 = [x for x in 结果 if not x[3]["热度解析"]["有数据"]]
    # 分层：有可核热度数据的整体排在前面；稳定排序，同层内保持上面的匹配度顺序
    结果.sort(key=lambda x: 0 if x[3]["热度解析"]["有数据"] else 1)

    有热度条数 = sum(1 for e in entries if e["热度解析"]["有数据"])

    lines = []
    def out(s=""):
        lines.append(s)

    out("=" * 68)
    out("提问：" + q)
    out("城市：%s　｜　库内条目：%d 条　｜　分词：%s" % (
        args.城市, len(entries), "jieba" if 有jieba else "自带词典+字符二元"))
    out("-" * 68)
    out("我这样理解你的问题：")
    out("  预算：%s" % ("%g 元以内" % cond["预算"] if cond["预算"] is not None else "没说"))
    out("  人群：%s" % ("、".join(cond["人群"]) if cond["人群"] else "没说"))
    out("  场景：%s" % ("、".join(cond["场景"]) if cond["场景"] else "没说"))
    out("  区域：%s" % ("、".join(cond["区域"]) if cond["区域"] else "没说"))
    out("  类型：%s" % ("、".join(cond["类型"]) if cond["类型"] else "没说"))
    out("  热度：%s　｜　库内 %d 条有热度数字，%d 条没有" % (
        {"有": "只看有热度数字的条目",
         "未获取": "只看没有热度数字的条目"}.get(args.热度, "没说（不过滤）"),
        有热度条数, len(entries) - 有热度条数))
    out("-" * 68)
    out("推荐结果（按匹配度从高到低）：")
    if args.热度 == "未获取":
        out("排序说明：本次只看没有热度数字的条目，层内按匹配度排序。")
    elif args.热度 == "有":
        out("排序说明：本次只看有热度数字的条目，层内按匹配度排序；热度数字本身不参与排序"
            "（小红书互动数与官方接待量量纲不同，不能直接比大小）")
    else:
        out("排序说明：有热度数字的条目整体排在前面，同层内仍按匹配度；热度数字本身不参与排序"
            "（小红书互动数与官方接待量量纲不同，不能直接比大小）")
    for rank, (总分, t分, bonus, e, reasons) in enumerate(结果[:args.top], 1):
        out("")
        out("%d. %s　【%s】　%s" % (rank, e["名称"], e["类型"], e["区域"]))
        out("   人均：%s" % e["人均预算"])
        out("   建议停留：%s　｜　地址：%s" % (e["建议停留时长"], e["地址"]))
        h = e["热度解析"]
        if h["类别"] == "无字段":
            out("   热度：这条没有「热度」字段（待核验条目）")
        elif h["类别"] == "未获取":
            out("   热度：未获取（库里没查到可核的热度数据）")
        elif h["类别"] == 只有规模标签:
            out("   热度：%s" % h["原文"])
            out("   热度数字：原文只有规模/数量类数字（%s），按口径不算热度"
                % "、".join(h["规模数字"]))
        else:
            out("   热度：%s" % h["原文"])
            out("   热度数字：%s　｜　量纲：%s" % (
                "、".join(h["数字"]) if h["数字"] else "（原文没有可提取的数字）", h["类别"]))
            if h["链接"]:
                out("   热度来源：%s" % "　".join(h["链接"]))
        out("   为什么匹配：")
        for r in reasons:
            out("     · " + r)
        if not reasons:
            out("     · 关键词相关度最高")
        out("   来源：%s" % e["来源平台"])
        out("   链接：%s" % e["来源链接"])
        out("   文件：%s　｜　内容日期：%s" % (e["文件"], e["内容日期"]))

    if args.json:
        payload = []
        for 总分, t分, bonus, e, reasons in 结果[:args.top]:
            h = e["热度解析"]
            payload.append({"名称": e["名称"], "类型": e["类型"], "区域": e["区域"],
                            "人均预算": e["人均预算"], "建议停留时长": e["建议停留时长"],
                            "匹配理由": reasons, "来源链接": e["来源链接"],
                            "来源平台": e["来源平台"], "文件": e["文件"],
                            "热度": h["原文"], "热度有数据": h["有数据"],
                            "热度数字": h["数字"], "热度量纲": h["类别"],
                            "热度来源": h["链接"],
                            "总分": round(总分, 3)})
        text = json.dumps({"提问": q, "条件": cond, "结果": payload}, ensure_ascii=False, indent=2)
    else:
        text = "\n".join(lines)

    print(text)
    if args.保存:
        with open(args.保存, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        print("\n（结果已另存到：%s）" % args.保存)

if __name__ == "__main__":
    main()
