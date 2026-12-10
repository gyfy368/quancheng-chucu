# -*- coding: utf-8 -*-
r"""知识库定位：显式定位文件优先 + 相对自身路径兜底，绝不依赖当前工作目录。

为什么要有这个模块：
  重排成四区之后，「工具\ 的上级就是项目根、项目根下有个 知识库\」这条老规矩不成立了。
  而且成品要能整包拷到任意盘符、任意路径还能找到自己那份知识库，
  所以定位必须显式声明 + 相对自身兜底，不能靠 cwd，也不能靠本机绝对路径。

两套形态（同一份规则，只是定位文件放的位置不同）：
  开发形态  源码\server.py            定位文件：源码\知识库定位.json   {"知识库根": "../知识库"}
            知识库\工具\search.py     定位文件：没有也能定位（兜底命中「工具\ 的上级」）
  成品形态  全城去处\全城去处.exe    定位文件：全城去处\知识库定位.json {"知识库根": "知识库"}

解析顺序（谁先命中用谁，命中后还要过「像不像知识库」这一关）：
  1. 环境变量 KB_ROOT —— 调试、临时指路用
  2. 起点目录下的 知识库定位.json 里的「知识库根」；值相对定位文件自身所在目录解析
  3. 相对自身路径兜底：起点、起点/知识库、起点/..、起点/../知识库、起点/../..、起点/../../知识库

「像不像知识库」怎么判（两个条件都要满足）：
  a) 目录下至少有一个城市目录（见 _是城市目录）
  b) 目录下有 索引.md，或者有 工具/search.py
  这样 源码\、仓库根、成品根都不会被误认成知识库区。

「城市目录」怎么判：非隐藏、名字不在 非城市目录 里，且
  目录里有 README.md（成都、杭州这种空骨架），或者目录里还有子目录（绍兴这种按类型分好的）。
  知识库区里除了城市目录，只放了 工具\ 和三个 agent 入口文件，所以把 工具\ 显式排除。
"""
import json
import os

定位文件名 = "知识库定位.json"
环境变量名 = "KB_ROOT"
非城市目录 = {"工具"}


def _是城市目录(目录, 名):
    if 名.startswith(".") or 名 in 非城市目录:
        return False
    if not os.path.isdir(os.path.join(目录, 名)):
        return False
    if os.path.isfile(os.path.join(目录, 名, "README.md")):
        return True
    try:
        for 子 in os.listdir(os.path.join(目录, 名)):
            if os.path.isdir(os.path.join(目录, 名, 子)):
                return True
    except OSError:
        return False
    return False


def 城市列表(知识库根):
    r"""知识库区下的城市目录，按名字排序。

    知识库区里现在还放着 工具\ 和三个 agent 入口文件，
    所以不能再像以前那样「把所有子目录当城市」。
    """
    if not 知识库根 or not os.path.isdir(知识库根):
        return []
    return [名 for 名 in sorted(os.listdir(知识库根)) if _是城市目录(知识库根, 名)]


def 是知识库(目录):
    """目录里至少有一个城市目录，并且有 索引.md 或 工具/search.py，才算知识库区。"""
    if not 目录 or not os.path.isdir(目录):
        return False
    if not 城市列表(目录):
        return False
    if os.path.isfile(os.path.join(目录, "索引.md")):
        return True
    return os.path.isfile(os.path.join(目录, "工具", "search.py"))


def _读定位文件(起点目录):
    路径 = os.path.join(起点目录, 定位文件名)
    if not os.path.isfile(路径):
        return None, ""
    try:
        with open(路径, "r", encoding="utf-8") as f:
            数据 = json.load(f)
    except Exception as e:
        return None, "%s 读不出来（%s: %s）" % (路径, type(e).__name__, e)
    值 = 数据.get("知识库根")
    if not 值 or not isinstance(值, str):
        return None, "%s 里没有「知识库根」字段" % 路径
    return os.path.normpath(os.path.join(起点目录, 值)), ""


def 定位(起点目录):
    """返回 {"知识库根": ..., "项目根": ..., "来源": ...}；找不到时抛 FileNotFoundError。

    「项目根」= 知识库根的上一级。条目「文件」字段一律相对项目根，
    所以开发形态和成品形态给出的「文件」都是「知识库/绍兴/...」，接口口径不变。
    """
    起点目录 = os.path.abspath(起点目录)
    失败原因 = []

    环境值 = os.environ.get(环境变量名, "").strip()
    if 环境值:
        候选 = os.path.abspath(环境值)
        if 是知识库(候选):
            return _结果(候选, "环境变量 %s" % 环境变量名)
        失败原因.append("环境变量 %s 指向的目录不是知识库：%s" % (环境变量名, 候选))

    候选, 错误 = _读定位文件(起点目录)
    if 错误:
        失败原因.append(错误)
    if 候选:
        if 是知识库(候选):
            return _结果(候选, "定位文件 %s" % os.path.join(起点目录, 定位文件名))
        失败原因.append("定位文件指向的目录不是知识库：%s" % 候选)

    for 相对 in (".", "知识库", "..", os.path.join("..", "知识库"),
                 os.path.join("..", ".."), os.path.join("..", "..", "知识库")):
        候选 = os.path.normpath(os.path.join(起点目录, 相对))
        if 是知识库(候选):
            return _结果(候选, "相对自身路径兜底（起点 %s）" % 起点目录)

    raise FileNotFoundError(
        "定位不到知识库。起点目录：%s；%s\n"
        "在起点目录下放一个 %s，内容例如 {\"知识库根\": \"../知识库\"}，"
        "或者用环境变量 %s 指路。"
        % (起点目录, "；".join(失败原因) or "兜底候选里也没有知识库", 定位文件名, 环境变量名))


def _结果(知识库根, 来源):
    return {
        "知识库根": 知识库根,
        "项目根": os.path.dirname(知识库根),
        "来源": 来源,
    }
