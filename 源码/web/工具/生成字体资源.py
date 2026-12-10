# -*- coding: utf-8 -*-
"""
生成字体资源 · 全城去处大赏 本地问答前端
=====================================================================
产出（全部落在 源码/web/assets/fonts/，该目录已在 .gitignore 中，不入库）：

    *.woff2              三款字体的 woff2 分片（中文两款按 unicode-range 切分）
    fonts.css            全部 @font-face + unicode-range + 四组字体栈变量
    fonts-manifest.json  每个分片的编号 / 层 / unicode 区间 / 字节数 / sha256
    README.md            说明文档（脚本生成，数字一律不手填）
    selfcheck-report.md  自检报告（脚本生成）

用法（PowerShell 5.1，不支持 &&）：

    python 源码/web/工具/生成字体资源.py                # 生成 + 自检
    python 源码/web/工具/生成字体资源.py --check        # 只跑自检
    python 源码/web/工具/生成字体资源.py --verify-source  # 只核对源字体未被改动

源字体不在本项目里（爱给网下载件，只留本地、不入库），所以本脚本不写死本机绝对路径，
改用环境变量 KB_FONT_SRC_DIR 指路，指向放着下面三个 .ttf 的目录：

    PowerShell:  $env:KB_FONT_SRC_DIR = "你的字体目录"

    AnthropicSerifWebText.ttf
    三极行楷简体-粗_爱给网_aigei_com.ttf
    荆霄鹏楷书(精修)_爱给网_aigei_com.ttf

硬约束：
  * 三个源字体只读打开，绝不写入 / 移动 / 改名；每次运行前后都记录
    「字节数 + 修改时间 + sha256」并比对，不一致直接判失败。
  * 不修改 源码/web/styles/ 下任何文件，也不修改 源码/server.py 与 源码/前端设计规范.md。
  * 单个分片 <= 500000 字节；同一字体所有分片的 cmap 并集必须等于源字体 cmap。
  * 产物不含任何时间戳：重跑必须得到逐字节一致的文件。
"""

import hashlib
import io
import json
import os
import random
import sys
from datetime import datetime

from fontTools import subset
from fontTools.ttLib import TTFont

# ---------------------------------------------------------------- 常量

脚本目录 = os.path.dirname(os.path.abspath(__file__))
WEB目录 = os.path.dirname(脚本目录)
输出目录 = os.path.join(WEB目录, "assets", "fonts")
样式目录 = os.path.join(WEB目录, "styles")

分片上限 = 500_000          # 字节。取 500000 而不是 500*1024，两种 KB 口径下都不过线
随机种子 = 20261210         # 抽样用固定种子，保证自检报告可复现

# 源字体目录：环境变量 KB_FONT_SRC_DIR（见文件头说明）。不写死本机绝对路径。
字体源目录 = os.environ.get("KB_FONT_SRC_DIR", "").strip()


def _源(文件名):
    return os.path.join(字体源目录, 文件名) if 字体源目录 else 文件名


字体表 = [
    {
        "键": "latin",
        "族名": "Anthropic Serif Web Text",
        "文件前缀": "AnthropicSerifWebText",
        "源": _源("AnthropicSerifWebText.ttf"),
        "字重": "400",
        "整片": True,
        "用途": "英文层：拉丁 / 数字 / 常见符号，不含任何汉字与中文标点",
    },
    {
        "键": "xing",
        "族名": "SJxingkai-C",
        "文件前缀": "SJxingkai-C",
        "源": _源("三极行楷简体-粗_爱给网_aigei_com.ttf"),
        "字重": "100 900",
        "整片": False,
        "用途": "中文标题层：展示用书法体（应用标题、卡片标题）",
    },
    {
        "键": "kai",
        "族名": "荆霄鹏楷书(精修)",
        "文件前缀": "JingXiaopengKai",
        "源": _源("荆霄鹏楷书(精修)_爱给网_aigei_com.ttf"),
        "字重": "400",
        "整片": False,
        "用途": "中文正文层：展示用书法体（模型回答正文）",
    },
]

标题栈 = ["Anthropic Serif Web Text", "SJxingkai-C", "荆霄鹏楷书(精修)"]
正文栈 = ["Anthropic Serif Web Text", "荆霄鹏楷书(精修)"]

系统字体栈 = ('-apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", '
              '"Microsoft YaHei", system-ui, sans-serif')

# 自检用的常用清单
常用中文标点 = "，。、；：？！…—～·‘’“”（）【】《》〈〉「」『』〔〕〖〗［］｛｝／＼｜－＿＋＝＜＞％＃＠＆＊￥"
常用数字字母 = ("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
                "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ"
                "ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ")

标点块 = [
    ("CJK 符号与标点 U+3000-303F", 0x3000, 0x303F),
    ("全角与半角形式 U+FF00-FFEF", 0xFF00, 0xFFEF),
    ("通用标点 U+2000-206F", 0x2000, 0x206F),
    ("常用符号 U+00A0-00BF", 0x00A0, 0x00BF),
]

反引号 = chr(96)   # 拼 Markdown 代码跨度用，避免在源码里直接写反引号


# ---------------------------------------------------------------- 小工具

def 文件指纹(路径):
    状态 = os.stat(路径)
    摘要 = hashlib.sha256()
    with open(路径, "rb") as 句柄:
        for 块 in iter(lambda: 句柄.read(1 << 20), b""):
            摘要.update(块)
    return {
        "路径": 路径,
        "字节数": 状态.st_size,
        "修改时间": 状态.st_mtime,
        "修改时间文本": datetime.fromtimestamp(状态.st_mtime).isoformat(timespec="seconds"),
        "sha256": 摘要.hexdigest(),
    }


def 目录指纹(目录):
    结果 = {}
    for 根, _, 文件 in os.walk(目录):
        for 名 in sorted(文件):
            路径 = os.path.join(根, 名)
            结果[os.path.relpath(路径, 目录).replace("\\", "/")] = 文件指纹(路径)
    return 结果


def 写字节(路径, 数据):
    with open(路径, "wb") as 句柄:
        句柄.write(数据)


def 写文本(路径, 文本):
    with open(路径, "w", encoding="utf-8", newline="\n") as 句柄:
        句柄.write(文本)


def 代码(文本):
    """把文本包成 Markdown 行内代码。"""
    return 反引号 + 文本 + 反引号


def gb2312码位():
    """GB2312 一级（3755 常用字）与二级（3008 字）码位集合，不依赖任何外部数据文件。"""
    一级, 二级 = set(), set()
    for 区 in range(16, 88):
        for 位 in range(1, 95):
            try:
                字 = bytes([0xA0 + 区, 0xA0 + 位]).decode("gb2312")
            except UnicodeDecodeError:
                continue
            if len(字) != 1:
                continue
            (一级 if 区 <= 55 else 二级).add(ord(字))
    return 一级, 二级


def 区间串(码位):
    """把码位集合压成 CSS unicode-range 写法，并返回 (字符串, 段数, 起, 止)。"""
    码位 = sorted(码位)
    段 = []
    起 = 止 = 码位[0]
    for 值 in 码位[1:]:
        if 值 == 止 + 1:
            止 = 值
        else:
            段.append((起, 止))
            起 = 止 = 值
    段.append((起, 止))
    文本 = ", ".join(("U+%04X" % a) if a == b else ("U+%04X-%04X" % (a, b)) for a, b in 段)
    return 文本, len(段), 码位[0], 码位[-1]


def 解析区间串(文本):
    """把 unicode-range 字符串还原成码位集合（自检用它反向校验 fonts.css）。"""
    结果 = set()
    for 片 in 文本.split(","):
        片 = 片.strip()
        if not 片:
            continue
        主体 = 片[2:]
        if "-" in 主体:
            起, 止 = 主体.split("-")
            结果.update(range(int(起, 16), int(止, 16) + 1))
        else:
            结果.add(int(主体, 16))
    return 结果


def 码位文本(码位):
    return "U+%04X" % 码位


def 字符文本(码位):
    return chr(码位) if 码位 >= 0x20 else "（控制字符）"


# ---------------------------------------------------------------- 子集化

def 子集化(源路径, 码位):
    """把源字体按给定码位切出 woff2，返回 (字节, 实际覆盖码位集合)。"""
    字体 = TTFont(源路径, recalcBBoxes=True, recalcTimestamp=False)
    选项 = subset.Options()
    选项.hinting = False             # 丢掉 hinting 指令，体积小不少；本机渲染不依赖它
    选项.glyph_names = False         # post 表降到格式 3
    选项.notdef_outline = True
    选项.prune_unicode_ranges = True
    选项.prune_codepage_ranges = True
    选项.recalc_timestamp = False    # 不改 head.modified，否则重跑产物不一致
    选项.layout_closure = True
    选项.name_IDs = [0, 1, 2, 3, 4, 5, 6]
    选项.name_legacy = False
    选项.name_languages = [0x409]
    选项.drop_tables = list(subset.Options().drop_tables) + ["FFTM", "meta"]

    子集器 = subset.Subsetter(options=选项)
    子集器.populate(unicodes=码位)
    子集器.subset(字体)
    字体.flavor = "woff2"
    字体.recalcTimestamp = False
    缓冲 = io.BytesIO()
    字体.save(缓冲)
    字体.close()
    数据 = 缓冲.getvalue()

    读回 = TTFont(io.BytesIO(数据), recalcTimestamp=False)
    覆盖 = set(读回.getBestCmap())
    读回.close()
    return 数据, 覆盖


def 规划分片(源路径, 码位集合, 上限, 整片):
    """按层 + 体积上限切分。返回 [(层名, 请求码位列表, 字节, 实际覆盖集合)]。"""
    if 整片:
        全部 = sorted(码位集合)
        数据, 覆盖 = 子集化(源路径, 全部)
        return [("整字体单片", 全部, 数据, 覆盖)]

    一级, 二级 = gb2312码位()

    def 是汉字(值):
        return 0x4E00 <= 值 <= 0x9FFF

    层 = [
        ("非汉字（拉丁/数字/标点/全角）", sorted(c for c in 码位集合 if not 是汉字(c))),
        ("GB2312 一级常用汉字", sorted(c for c in 码位集合 if 是汉字(c) and c in 一级)),
        ("GB2312 二级汉字", sorted(c for c in 码位集合 if 是汉字(c) and c in 二级 and c not in 一级)),
        ("其他汉字", sorted(c for c in 码位集合 if 是汉字(c) and c not in 一级 and c not in 二级)),
    ]

    片列表 = []
    每字字节 = 260.0
    for 层名, 层码位 in 层:
        if not 层码位:
            continue
        位置 = 0
        总数 = len(层码位)
        while 位置 < 总数:
            试 = max(1, min(总数 - 位置, int(上限 * 0.90 / max(每字字节, 1.0))))
            数据, 覆盖 = 子集化(源路径, 层码位[位置:位置 + 试])
            轮 = 0
            while len(数据) > 上限 and 试 > 1 and 轮 < 20:
                试 = max(1, int(试 * 上限 / len(数据) * 0.94))
                数据, 覆盖 = 子集化(源路径, 层码位[位置:位置 + 试])
                轮 += 1
            if len(数据) > 上限:
                raise SystemExit("单个字符的子集就超过上限，无法切分：%s" % 源路径)

            轮 = 0
            while len(数据) < 上限 * 0.80 and 位置 + 试 < 总数 and 轮 < 8:
                增 = max(1, min(总数 - 位置 - 试, int(试 * (上限 * 0.95 / len(数据) - 1.0))))
                新数据, 新覆盖 = 子集化(源路径, 层码位[位置:位置 + 试 + 增])
                if len(新数据) > 上限:
                    break
                数据, 覆盖 = 新数据, 新覆盖
                试 += 增
                轮 += 1

            片列表.append((层名, 层码位[位置:位置 + 试], 数据, 覆盖))
            每字字节 = len(数据) / 试
            位置 += 试
    return 片列表


# ---------------------------------------------------------------- 生成

def 生成():
    os.makedirs(输出目录, exist_ok=True)

    清单 = {"分片上限字节": 分片上限, "随机种子": 随机种子, "字体": []}
    新文件名 = set()

    for 字体 in 字体表:
        源 = TTFont(字体["源"], recalcTimestamp=False)
        源码位 = set(源.getBestCmap())
        源.close()

        片列表 = 规划分片(字体["源"], 源码位, 分片上限, 字体["整片"])
        记录 = {
            "键": 字体["键"],
            "族名": 字体["族名"],
            "字重": 字体["字重"],
            "用途": 字体["用途"],
            "源路径": 字体["源"],
            "源码位数": len(源码位),
            "分片": [],
        }
        并集 = set()
        for 序号, (层名, 请求码位, 数据, 覆盖) in enumerate(片列表, start=1):
            文件名 = ("%s.woff2" % 字体["文件前缀"]) if 字体["整片"] else ("%s-%02d.woff2" % (字体["文件前缀"], 序号))
            写字节(os.path.join(输出目录, 文件名), 数据)
            新文件名.add(文件名)
            区间, 段数, 起, 止 = 区间串(覆盖)
            并集 |= 覆盖
            记录["分片"].append({
                "编号": 序号,
                "文件名": 文件名,
                "层": 层名,
                "字节数": len(数据),
                "码位数": len(覆盖),
                "段数": 段数,
                "起": 码位文本(起),
                "止": 码位文本(止),
                "区间": 区间,
                "sha256": hashlib.sha256(数据).hexdigest(),
            })
        记录["并集码位数"] = len(并集)
        记录["并集等于源cmap"] = (并集 == 源码位)
        清单["字体"].append(记录)

    # 清掉上一轮遗留、本轮不再产出的分片（只动本目录下的 .woff2）
    陈旧 = [名 for 名 in os.listdir(输出目录) if 名.endswith(".woff2") and 名 not in 新文件名]
    for 名 in 陈旧:
        os.remove(os.path.join(输出目录, 名))
    清单["清理的陈旧分片"] = sorted(陈旧)

    写文本(os.path.join(输出目录, "fonts.css"), 组装字体CSS(清单))
    写文本(os.path.join(输出目录, "fonts-manifest.json"),
           json.dumps(清单, ensure_ascii=False, indent=2) + "\n")
    return 清单


def 组装字体CSS(清单):
    行 = []
    行.append("/*")
    行.append(" * 字体资源 · 全城去处大赏 本地问答前端")
    行.append(" * 自动生成，请勿手改。生成器：源码/web/工具/生成字体资源.py")
    行.append(" * 零构建零外网依赖：下面引用的 woff2 与本文件都是静态资源，")
    行.append(" * 页面运行时直接 @font-face 引用，不需要任何构建步骤或网络字体服务。")
    行.append(" *")
    行.append(" * 字体栈变量（顺序即语义：拉丁字符永远由第一个字体接管，中文依次回退，")
    行.append(" * 字体本身没覆盖的字符再落到后面的字体，最后落系统字体，绝不出现豆腐块）：")
    行.append(" *")
    行.append(" *   --font-ui     系统字体栈。所有操作控件、侧栏统计、徽章、输入框与数字一律用它；")
    行.append(" *                 不含任何书法体，保证小字号可读；数字建议配 font-variant-numeric: tabular-nums。")
    行.append(" *   --font-latin  仅英文层。用于需要英文衬线质感的纯拉丁文本（字母 / 数字 / 常见符号）。")
    行.append(" *   --font-title  展示层标题：应用标题、卡片标题。拉丁走 Anthropic Serif，")
    行.append(" *                 中文走行楷 SJxingkai-C，行楷缺的字符落楷书。")
    行.append(" *   --font-body   展示层正文：模型回答正文。拉丁走 Anthropic Serif，中文走楷书。")
    行.append(" *")
    行.append(" * 每个 @font-face 的 unicode-range 都精确到实际码位（不做粗粒度区间）：")
    行.append(" * 浏览器据此只下载用到的分片；粗粒度区间会让浏览器选中一个没有该字形的分片，")
    行.append(" * 反而把字符甩到下一个字体族上。")
    行.append(" */")
    行.append("")

    for 记录 in 清单["字体"]:
        for 片 in 记录["分片"]:
            行.append("/* %s · 第 %d 片 · %s · %d 码位 · %d 字节 */" % (
                记录["族名"], 片["编号"], 片["层"], 片["码位数"], 片["字节数"]))
            行.append("@font-face {")
            行.append('  font-family: "%s";' % 记录["族名"])
            行.append("  font-style: normal;")
            行.append("  font-weight: %s;" % 记录["字重"])
            行.append("  font-display: swap;")
            行.append('  src: url("./%s") format("woff2");' % 片["文件名"])
            行.append("  unicode-range: %s;" % 片["区间"])
            行.append("}")
            行.append("")

    行.append(":root {")
    行.append("  --font-ui: %s;" % 系统字体栈)
    行.append('  --font-latin: "Anthropic Serif Web Text", system-ui, sans-serif;')
    行.append('  --font-title: "Anthropic Serif Web Text", "SJxingkai-C", "荆霄鹏楷书(精修)", system-ui, sans-serif;')
    行.append('  --font-body: "Anthropic Serif Web Text", "荆霄鹏楷书(精修)", system-ui, sans-serif;')
    行.append("}")
    行.append("")
    return "\n".join(行)


# ---------------------------------------------------------------- 自检

def 读清单():
    路径 = os.path.join(输出目录, "fonts-manifest.json")
    if not os.path.exists(路径):
        raise SystemExit("找不到 %s，请先不带 --check 跑一次生成。" % 路径)
    with open(路径, "r", encoding="utf-8") as 句柄:
        return json.load(句柄)


def 读源码位():
    结果 = {}
    for 字体 in 字体表:
        源 = TTFont(字体["源"], recalcTimestamp=False)
        结果[字体["族名"]] = set(源.getBestCmap())
        源.close()
    return 结果


def 回sfnt校验(数据):
    """把 woff2 解压回 sfnt，确认魔数正确且能再次打开、cmap 未丢。"""
    字体 = TTFont(io.BytesIO(数据), recalcTimestamp=False)
    字体.flavor = None
    缓冲 = io.BytesIO()
    字体.save(缓冲)
    字体.close()
    原始 = 缓冲.getvalue()
    魔数 = 原始[:4]
    再次 = TTFont(io.BytesIO(原始), recalcTimestamp=False)
    码位数 = len(再次.getBestCmap())
    再次.close()
    return 魔数, 码位数


def 自检(清单, 源指纹前, 源指纹后, 样式指纹前, 样式指纹后):
    失败 = []
    报告 = []
    报告.append("# 字体资源自检报告")
    报告.append("")
    报告.append("由 %s 生成，数字全部来自实测，不手填。" % 代码("源码/web/工具/生成字体资源.py"))
    报告.append("抽样种子固定为 %s，重跑本报告逐字节一致。" % 代码(str(随机种子)))
    报告.append("")

    源码位 = 读源码位()
    覆盖 = {}          # 族名 -> 并集
    分片覆盖 = {}      # 族名 -> [(文件名, 集合)]

    # —— 1. 逐分片校验
    报告.append("## 1. 分片文件校验")
    报告.append("")
    报告.append("| 字体 | 片 | 文件 | 字节数 | <=500KB | 可打开 | cmap 非空 | 回 sfnt | 与清单一致 |")
    报告.append("|---|---|---|---|---|---|---|---|---|")
    for 记录 in 清单["字体"]:
        族名 = 记录["族名"]
        覆盖.setdefault(族名, set())
        分片覆盖.setdefault(族名, [])
        for 片 in 记录["分片"]:
            路径 = os.path.join(输出目录, 片["文件名"])
            存在 = os.path.exists(路径)
            字节数 = os.path.getsize(路径) if 存在 else -1
            可打开 = False
            cmap非空 = False
            回sfnt = False
            实际覆盖 = set()
            魔数文本 = "—"
            摘要 = ""
            if 存在:
                with open(路径, "rb") as 句柄:
                    数据 = 句柄.read()
                摘要 = hashlib.sha256(数据).hexdigest()
                try:
                    字体 = TTFont(io.BytesIO(数据), recalcTimestamp=False)
                    实际覆盖 = set(字体.getBestCmap())
                    字体.close()
                    可打开 = True
                    cmap非空 = len(实际覆盖) > 0
                    魔数, 回码位数 = 回sfnt校验(数据)
                    回sfnt = 魔数 in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf") and 回码位数 == len(实际覆盖)
                    魔数文本 = "是（%d 码位）" % 回码位数
                except Exception as 异常:  # noqa: BLE001
                    失败.append("分片 %s 无法打开：%s" % (片["文件名"], 异常))
            体积合格 = 0 < 字节数 <= 分片上限
            与清单一致 = (存在 and 字节数 == 片["字节数"]
                          and 实际覆盖 == 解析区间串(片["区间"])
                          and 摘要 == 片["sha256"])
            覆盖[族名] |= 实际覆盖
            分片覆盖[族名].append((片["文件名"], 实际覆盖))
            if not 体积合格:
                失败.append("分片 %s 体积越界：%d 字节" % (片["文件名"], 字节数))
            if not (可打开 and cmap非空 and 回sfnt):
                失败.append("分片 %s 结构校验未通过" % 片["文件名"])
            if not 与清单一致:
                失败.append("分片 %s 与清单记录不一致" % 片["文件名"])
            报告.append("| %s | %d | %s | %d | %s | %s | %s | %s | %s |" % (
                族名, 片["编号"], 代码(片["文件名"]), 字节数,
                "是" if 体积合格 else "**否**",
                "是" if 可打开 else "**否**",
                "是" if cmap非空 else "**否**",
                魔数文本 if 回sfnt else "**否**",
                "是" if 与清单一致 else "**否**",
            ))
    报告.append("")

    # —— 2. 并集 == 源 cmap
    报告.append("## 2. 分片并集是否等于源字体 cmap")
    报告.append("")
    报告.append("| 字体 | 源 cmap | 分片并集 | 缺 | 多 | 结论 |")
    报告.append("|---|---|---|---|---|---|")
    for 记录 in 清单["字体"]:
        族名 = 记录["族名"]
        源 = 源码位[族名]
        并 = 覆盖.get(族名, set())
        缺 = sorted(源 - 并)
        多 = sorted(并 - 源)
        合格 = (not 缺 and not 多)
        if not 合格:
            失败.append("%s 分片并集与源 cmap 不一致（缺 %d / 多 %d）" % (族名, len(缺), len(多)))
        报告.append("| %s | %d | %d | %d | %d | %s |" % (
            族名, len(源), len(并), len(缺), len(多), "一致" if 合格 else "**不一致**"))
    报告.append("")

    # —— 3. fonts.css 与清单一致
    css路径 = os.path.join(输出目录, "fonts.css")
    css文本 = open(css路径, "r", encoding="utf-8").read() if os.path.exists(css路径) else ""
    报告.append("## 3. fonts.css 校验")
    报告.append("")
    css问题 = []
    声明数 = css文本.count("@font-face {")   # 只数真正的声明，注释里提到的字样不算
    期望声明数 = sum(len(记录["分片"]) for 记录 in 清单["字体"])
    if 声明数 != 期望声明数:
        css问题.append("@font-face 数量 %d 与分片数 %d 不符" % (声明数, 期望声明数))
    if css文本.count("unicode-range:") != 期望声明数:
        css问题.append("有 @font-face 缺 unicode-range")
    for 记录 in 清单["字体"]:
        for 片 in 记录["分片"]:
            if ('url("./%s") format("woff2")' % 片["文件名"]) not in css文本:
                css问题.append("fonts.css 未引用 %s" % 片["文件名"])
            if ("unicode-range: %s;" % 片["区间"]) not in css文本:
                css问题.append("fonts.css 中 %s 的 unicode-range 与清单不一致" % 片["文件名"])
    for 变量 in ("--font-ui:", "--font-latin:", "--font-title:", "--font-body:"):
        if 变量 not in css文本:
            css问题.append("fonts.css 缺字体栈变量 %s" % 变量)
    for 问题 in css问题:
        失败.append(问题)
    报告.append("- @font-face 声明数：%d（分片数 %d）" % (声明数, 期望声明数))
    报告.append("- 每条 @font-face 都带 unicode-range：%s" % (
        "是" if css文本.count("unicode-range:") == 期望声明数 else "**否**"))
    报告.append("- 四组字体栈变量齐全：%s" % ("是" if not css问题 else "**否**"))
    for 问题 in css问题:
        报告.append("- 问题：%s" % 问题)
    报告.append("")

    # —— 4. 抽样：200 常用汉字
    一级, 二级 = gb2312码位()
    一级有序 = sorted(一级)
    抽样 = sorted(random.Random(随机种子).sample(一级有序, 200))
    全字体并集 = set()
    for 集合 in 覆盖.values():
        全字体并集 |= 集合

    def 栈接管(码位, 栈):
        for 名 in 栈:
            if 码位 in 覆盖.get(名, set()):
                return 名
        return "系统字体"

    报告.append("## 4. 随机抽 200 个常用汉字")
    报告.append("")
    命中 = [c for c in 抽样 if c in 全字体并集]
    未命中 = [c for c in 抽样 if c not in 全字体并集]
    标题分布 = {}
    正文分布 = {}
    for c in 抽样:
        标题分布[栈接管(c, 标题栈)] = 标题分布.get(栈接管(c, 标题栈), 0) + 1
        正文分布[栈接管(c, 正文栈)] = 正文分布.get(栈接管(c, 正文栈), 0) + 1
    if 未命中:
        失败.append("抽样汉字有 %d 个未被任何分片覆盖" % len(未命中))
    报告.append("- 抽样来源：GB2312 一级常用汉字（%d 字），固定种子 %s，抽 %d 个" % (
        len(一级有序), 代码(str(随机种子)), len(抽样)))
    报告.append("- 至少被一个分片覆盖：%d / %d" % (len(命中), len(抽样)))
    报告.append("- %s 下接管字体分布：%s" % (
        代码("--font-title"), "；".join("%s %d" % (k, v) for k, v in sorted(标题分布.items()))))
    报告.append("- %s 下接管字体分布：%s" % (
        代码("--font-body"), "；".join("%s %d" % (k, v) for k, v in sorted(正文分布.items()))))
    if 未命中:
        报告.append("- **未覆盖**：%s" % "".join(字符文本(c) for c in 未命中))
    报告.append("- 抽样字（%d 个）：%s" % (len(抽样), "".join(字符文本(c) for c in 抽样)))
    报告.append("")

    报告.append("## 5. GB2312 一级 / 二级全量命中")
    报告.append("")
    报告.append("| 集合 | 总数 | 至少一个分片覆盖 | 三款字体都没有（落系统字体） |")
    报告.append("|---|---|---|---|")
    for 名称, 集合 in (("GB2312 一级", 一级), ("GB2312 二级", 二级)):
        有 = [c for c in 集合 if c in 全字体并集]
        无 = sorted(c for c in 集合 if c not in 全字体并集)
        报告.append("| %s | %d | %d | %d |" % (名称, len(集合), len(有), len(无)))
    报告.append("")
    for 名称, 集合 in (("GB2312 一级", 一级), ("GB2312 二级", 二级)):
        无 = sorted(c for c in 集合 if c not in 全字体并集)
        if 无:
            报告.append("%s 未被任何分片覆盖的字（%d 个）：%s" % (名称, len(无), "".join(字符文本(c) for c in 无)))
            报告.append("")

    # —— 6. 常用中文标点逐字
    报告.append("## 6. 常用中文标点逐字核对")
    报告.append("")
    报告.append("| 字符 | 码位 | 英文层 | 行楷 | 楷书 | %s 接管 | %s 接管 |" % (代码("--font-title"), 代码("--font-body")))
    报告.append("|---|---|---|---|---|---|---|")
    标点缺口 = []
    for 字 in 常用中文标点:
        c = ord(字)
        英文 = c in 覆盖.get("Anthropic Serif Web Text", set())
        行楷 = c in 覆盖.get("SJxingkai-C", set())
        楷书 = c in 覆盖.get("荆霄鹏楷书(精修)", set())
        标点缺口.append((字, c, 英文, 行楷, 楷书))
        报告.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            字, 码位文本(c), "有" if 英文 else "—", "有" if 行楷 else "—",
            "有" if 楷书 else "—", 栈接管(c, 标题栈), 栈接管(c, 正文栈)))
    报告.append("")
    标点全缺 = [项 for 项 in 标点缺口 if not (项[2] or 项[3] or 项[4])]
    if 标点全缺:
        失败.append("常用中文标点有 %d 个三款字体都没有" % len(标点全缺))
    报告.append("- 常用中文标点共 %d 个；三款字体都没有的：%d 个" % (len(常用中文标点), len(标点全缺)))
    报告.append("")

    # —— 7. 常用数字 / 字母
    报告.append("## 7. 常用数字 / 字母核对")
    报告.append("")
    数字缺口 = [字 for 字 in 常用数字字母 if ord(字) not in 全字体并集]
    半角缺口 = [字 for 字 in 常用数字字母
                if ord(字) < 0x80 and ord(字) not in 覆盖.get("Anthropic Serif Web Text", set())]
    报告.append("- 清单共 %d 个字符（半角 %d + 全角 %d）" % (
        len(常用数字字母),
        sum(1 for 字 in 常用数字字母 if ord(字) < 0x80),
        sum(1 for 字 in 常用数字字母 if ord(字) >= 0x80)))
    报告.append("- 至少被一个分片覆盖：%d / %d" % (len(常用数字字母) - len(数字缺口), len(常用数字字母)))
    报告.append("- 半角数字/字母全部由英文层接管：%s" % ("是" if not 半角缺口 else "**否**"))
    if 数字缺口:
        失败.append("常用数字/字母有 %d 个未被任何分片覆盖" % len(数字缺口))
        报告.append("- **未覆盖**：%s" % "".join(数字缺口))
    报告.append("")

    # —— 8. 行楷缺失标点确切清单
    报告.append("## 8. 行楷（SJxingkai-C）缺失标点与回退结果")
    报告.append("")
    行楷集 = 覆盖.get("SJxingkai-C", set())
    楷书集 = 覆盖.get("荆霄鹏楷书(精修)", set())
    英文集 = 覆盖.get("Anthropic Serif Web Text", set())
    报告.append("| 区块 | 码位总数 | 行楷缺 | 缺→英文层接管 | 缺→楷书接管 | 缺→系统字体 |")
    报告.append("|---|---|---|---|---|---|")
    缺到楷书 = []
    缺到英文 = []
    缺到系统 = []
    for 名称, 起, 止 in 标点块:
        全 = list(range(起, 止 + 1))
        缺 = [c for c in 全 if c not in 行楷集]
        到英文 = [c for c in 缺 if c in 英文集]
        到楷书 = [c for c in 缺 if c not in 英文集 and c in 楷书集]
        到系统 = [c for c in 缺 if c not in 英文集 and c not in 楷书集]
        缺到英文 += [(名称, c) for c in 到英文]
        缺到楷书 += [(名称, c) for c in 到楷书]
        缺到系统 += [(名称, c) for c in 到系统]
        报告.append("| %s | %d | %d | %d | %d | %d |" % (
            名称, len(全), len(缺), len(到英文), len(到楷书), len(到系统)))
    报告.append("")

    def 列清单(项目, 说明):
        报告.append("### %s（%d 个）" % (说明, len(项目)))
        报告.append("")
        if not 项目:
            报告.append("无。")
            报告.append("")
            return
        报告.append("| 区块 | 码位 | 字符 |")
        报告.append("|---|---|---|")
        for 名称, c in 项目:
            报告.append("| %s | %s | %s |" % (名称, 码位文本(c), 字符文本(c)))
        报告.append("")

    列清单(缺到英文, "行楷缺、但 %s 里先被英文层接管（不会落到行楷）" % 代码("--font-title"))
    列清单(缺到楷书, "行楷缺、英文层也没有 → 回退到楷书（%s 的第三位）" % 代码("--font-title"))
    列清单(缺到系统, "三款字体都缺 → 落到系统字体（不是豆腐块，但字形由系统决定）")
    if 缺到系统:
        报告.append("> 上面这批字符在 %s 与 %s 两条栈里都会落到系统字体，" % (代码("--font-title"), 代码("--font-body")))
        报告.append("> 多为生僻的全角 / 竖排标点，正常中文写作不会用到。")
        报告.append("")

    # —— 9. 源字体与受保护目录
    报告.append("## 9. 只读约束核对")
    报告.append("")
    报告.append("| 源字体 | 字节数 | 修改时间 | sha256（前 16 位） | 前后一致 |")
    报告.append("|---|---|---|---|---|")
    for 键 in [f["键"] for f in 字体表]:
        前 = 源指纹前[键]
        后 = 源指纹后[键]
        一致 = (前["字节数"] == 后["字节数"] and 前["修改时间"] == 后["修改时间"] and 前["sha256"] == 后["sha256"])
        if not 一致:
            失败.append("源字体被改动：%s" % 前["路径"])
        报告.append("| %s | %d | %s | %s | %s |" % (
            代码(os.path.basename(前["路径"])), 前["字节数"], 前["修改时间文本"], 代码(前["sha256"][:16]),
            "是" if 一致 else "**否**"))
    报告.append("")
    样式一致 = (样式指纹前 == 样式指纹后)
    if not 样式一致:
        失败.append("源码/web/styles/ 目录在本次运行中被改动")
    报告.append("- %s 下 %d 个文件，运行前后指纹一致：%s" % (
        代码("源码/web/styles/"), len(样式指纹前), "是" if 样式一致 else "**否**"))
    报告.append("")

    # —— 10. 体积
    总字节 = 0
    for 记录 in 清单["字体"]:
        for 片 in 记录["分片"]:
            总字节 += 片["字节数"]
    报告.append("## 10. 体积")
    报告.append("")
    报告.append("- woff2 分片合计：%d 字节（%.2f MB）" % (总字节, 总字节 / 1024 / 1024))
    报告.append("- 单片最大：%d 字节；上限：%d 字节" % (
        max(片["字节数"] for 记录 in 清单["字体"] for 片 in 记录["分片"]), 分片上限))
    报告.append("")

    报告.insert(1, "**结论：%s**" % ("全部通过" if not 失败 else "有 %d 项未通过" % len(失败)))
    if 失败:
        报告.insert(2, "")
        for 项 in 失败:
            报告.insert(3, "- 未通过：%s" % 项)
    return 失败, "\n".join(报告) + "\n"


# ---------------------------------------------------------------- README

def 组装README(清单):
    行 = []
    行.append("# 字体资源 · 全城去处大赏 本地问答前端")
    行.append("")
    行.append("本目录由 %s 生成，**请不要手改**任何文件；改需求请改脚本后重跑。" % 代码("源码/web/工具/生成字体资源.py"))
    行.append("所有数字由脚本实测写入，不手填。")
    行.append("")
    行.append("## 零构建零外网依赖")
    行.append("")
    行.append("%s 与同目录的 %s 都是静态资源，页面用 %s 引入即可，" % (
        代码("fonts.css"), 代码(".woff2"), 代码("<link rel=\"stylesheet\">")))
    行.append("运行时不需要任何构建步骤，也不访问任何网络字体服务。")
    行.append("")
    行.append("本目录不入 Git 仓库（项目根 %s 已排除 %s）：字体来自爱给网下载件，" % (
        代码(".gitignore"), 代码("源码/web/assets/fonts/")))
    行.append("仓库将来会公开，不应随仓库分发。缺字体文件时浏览器按字体栈自动落到系统字体，页面不会坏。")
    行.append("")
    行.append("## 四组字体栈变量")
    行.append("")
    行.append("| 变量 | 值 | 预期使用场景 |")
    行.append("|---|---|---|")
    行.append("| %s | %s | **所有操作控件、侧栏统计、徽章、输入框与数字**。不含任何书法体，保证小字号可读；数字建议配 %s |" % (
        代码("--font-ui"), 代码(系统字体栈), 代码("font-variant-numeric: tabular-nums")))
    行.append("| %s | %s | 纯拉丁文本（字母 / 数字 / 常见符号）需要衬线质感时 |" % (
        代码("--font-latin"), 代码('"Anthropic Serif Web Text", system-ui, sans-serif')))
    行.append("| %s | %s | **展示层标题**：应用标题、卡片标题 |" % (
        代码("--font-title"),
        代码('"Anthropic Serif Web Text", "SJxingkai-C", "荆霄鹏楷书(精修)", system-ui, sans-serif')))
    行.append("| %s | %s | **展示层正文**：模型回答正文 |" % (
        代码("--font-body"), 代码('"Anthropic Serif Web Text", "荆霄鹏楷书(精修)", system-ui, sans-serif')))
    行.append("")
    行.append("顺序即语义：拉丁字符永远由第一个字体接管，中文依次回退到后面那款，")
    行.append("字体本身没覆盖的字符（如行楷缺失的中文标点）再落到楷书、最后落系统字体，**绝不出现豆腐块**。")
    行.append("")
    行.append("## 分片清单")
    行.append("")
    行.append("每个分片的**完整精确 unicode-range** 写在 %s 的对应 %s 里，" % (代码("fonts.css"), 代码("@font-face")))
    行.append("同时以机器可读形式存在 %s；下表给的是起止范围与规模。" % 代码("fonts-manifest.json"))
    行.append("")
    for 记录 in 清单["字体"]:
        行.append("### %s" % 记录["族名"])
        行.append("")
        行.append("- 用途：%s" % 记录["用途"])
        行.append("- 源文件：%s" % 代码(记录["源路径"]))
        行.append("- 源 cmap：%d 码位；分片并集：%d 码位；并集等于源 cmap：%s" % (
            记录["源码位数"], 记录["并集码位数"], "是" if 记录["并集等于源cmap"] else "**否**"))
        行.append("- 声明字重：%s%s" % (
            代码("font-weight: " + 记录["字重"]),
            "（声明成区间，是为了让标题加粗时浏览器不要给书法体合成伪粗体）" if " " in 记录["字重"] else ""))
        行.append("")
        行.append("| 编号 | 文件 | 层 | 码位数 | 区间段数 | 起 | 止 | 字节数 |")
        行.append("|---|---|---|---|---|---|---|---|")
        for 片 in 记录["分片"]:
            行.append("| %d | %s | %s | %d | %d | %s | %s | %d |" % (
                片["编号"], 代码(片["文件名"]), 片["层"], 片["码位数"], 片["段数"],
                片["起"], 片["止"], 片["字节数"]))
        行.append("")
    行.append("分层的用意：非汉字（标点 / 拉丁 / 全角）与 GB2312 一级常用汉字排在前面，")
    行.append("日常中文页面通常只需要前 1-2 片；生僻字在后面的片里，按需下载。")
    行.append("")
    行.append("## 行楷缺失标点与回退结果")
    行.append("")
    行.append("完整逐码位清单见 %s 第 8 节。要点：" % 代码("selfcheck-report.md"))
    行.append("")
    行.append("- 行楷缺的标点里，有一部分（如破折号、间隔号）在 %s 中会先被英文层 Anthropic Serif 接管，" % 代码("--font-title"))
    行.append("  用户看到的是英文衬线体的字形，不会掉到楷书。")
    行.append("- 英文层也没有的（如 〖 〗 ＂ ＇），%s 会回退到楷书。" % 代码("--font-title"))
    行.append("- 三款字体都没有的生僻全角 / 竖排标点，会落到系统字体，仍然不是豆腐块。")
    行.append("- %s 栈里没有行楷，中文一律由楷书接管，行楷缺什么对它没影响。" % 代码("--font-body"))
    行.append("")
    行.append("## 总占用空间")
    行.append("")
    总字节 = sum(片["字节数"] for 记录 in 清单["字体"] for 片 in 记录["分片"])
    行.append("- woff2 分片合计：%d 字节（%.2f MB），共 %d 片" % (
        总字节, 总字节 / 1024 / 1024, sum(len(记录["分片"]) for 记录 in 清单["字体"])))
    行.append("- 单片上限：%d 字节；实测最大片：%d 字节" % (
        分片上限, max(片["字节数"] for 记录 in 清单["字体"] for 片 in 记录["分片"])))
    行.append("")
    行.append("## 重跑")
    行.append("")
    行.append("    python 源码/web/工具/生成字体资源.py            # 生成 + 自检")
    行.append("    python 源码/web/工具/生成字体资源.py --check    # 只跑自检")
    行.append("")
    行.append("脚本不写任何时间戳，重跑产物逐字节一致；每次运行前后都会核对三个源字体的")
    行.append("字节数、修改时间与 sha256，以及 %s 的目录指纹。" % 代码("源码/web/styles/"))
    行.append("")
    return "\n".join(行)


# ---------------------------------------------------------------- 入口

def main():
    if not 字体源目录:
        print("没有设置环境变量 KB_FONT_SRC_DIR，找不到三款源字体。\n"
              "源字体是爱给网下载件，只留本地、不入库，所以脚本不写死本机路径。\n"
              "PowerShell 里先执行：$env:KB_FONT_SRC_DIR = \"你的字体目录\"，再重跑。")
        raise SystemExit(2)
    缺 = [f["源"] for f in 字体表 if not os.path.isfile(f["源"])]
    if 缺:
        print("KB_FONT_SRC_DIR（%s）里缺这些源字体：\n  %s" % (字体源目录, "\n  ".join(缺)))
        raise SystemExit(2)
    参数 = sys.argv[1:]
    源指纹前 = {f["键"]: 文件指纹(f["源"]) for f in 字体表}
    样式指纹前 = 目录指纹(样式目录)

    if "--verify-source" in 参数:
        for 键, 指纹 in 源指纹前.items():
            print("%s  %d 字节  %s  %s" % (键, 指纹["字节数"], 指纹["修改时间文本"], 指纹["sha256"][:16]))
        return 0

    if "--check" in 参数:
        清单 = 读清单()
    else:
        清单 = 生成()

    源指纹后 = {f["键"]: 文件指纹(f["源"]) for f in 字体表}
    样式指纹后 = 目录指纹(样式目录)

    失败, 报告文本 = 自检(清单, 源指纹前, 源指纹后, 样式指纹前, 样式指纹后)
    写文本(os.path.join(输出目录, "selfcheck-report.md"), 报告文本)
    写文本(os.path.join(输出目录, "README.md"), 组装README(清单))

    print("=== 分片 ===")
    for 记录 in 清单["字体"]:
        print("%s（%s）源 %d 码位 -> %d 片" % (
            记录["族名"], 记录["键"], 记录["源码位数"], len(记录["分片"])))
        for 片 in 记录["分片"]:
            print("  #%d %-32s %-26s %5d 码位 %7d 字节  %s..%s" % (
                片["编号"], 片["文件名"], 片["层"], 片["码位数"], 片["字节数"], 片["起"], 片["止"]))
    总字节 = sum(片["字节数"] for 记录 in 清单["字体"] for 片 in 记录["分片"])
    print("=== 合计 %d 字节（%.2f MB）" % (总字节, 总字节 / 1024 / 1024))
    if 失败:
        print("=== 自检未通过 %d 项 ===" % len(失败))
        for 项 in 失败:
            print("  - " + 项)
        return 1
    print("=== 自检全部通过 ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
