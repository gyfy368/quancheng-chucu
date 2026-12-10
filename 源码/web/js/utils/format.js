/*
 * 展示用格式化。
 * 为什么单独放：字段口径（未知就是未知、不许推断）必须只有一处实现，
 * 组件里到处写 || '未知' 迟早会有人写成 || '免费'。
 * 第 1 批把"热度去链接""平台归一""类目取色"也收进这里：它们都是口径，不是排版。
 */

/** 取不到就显示「未知」，绝不推断成免费、不贵这类说法 */
export function 文本(值, 兜底 = '未知') {
  const s = 值 === null || 值 === undefined ? '' : String(值).trim();
  return s || 兜底;
}

export function 数字(值, 兜底 = '未知') {
  const n = Number(值);
  return Number.isFinite(n) ? n.toLocaleString('zh-CN') : 兜底;
}

export function 占比(分子, 分母) {
  const a = Number(分子);
  const b = Number(分母);
  if (!Number.isFinite(a) || !Number.isFinite(b) || b <= 0) return '未知';
  return `${Math.round((a / b) * 100)}%`;
}

export function 域名(链接) {
  try {
    return new URL(链接).hostname.replace(/^www\./, '');
  } catch (e) {
    return '';
  }
}

export function 用时(秒) {
  const n = Number(秒);
  if (!Number.isFinite(n)) return '';
  return n < 10 ? `${n.toFixed(1)} 秒` : `${Math.round(n)} 秒`;
}

export function 截断(值, 上限) {
  const s = 文本(值, '');
  return s.length <= 上限 ? s : `${s.slice(0, 上限)}…`;
}

/** 接口可能整个键都不存在（无结果早退），取值一律过这一道 */
export function 数组(值) {
  return Array.isArray(值) ? 值 : [];
}

export function 列表文本(值, 分隔 = '、') {
  return 数组(值).filter(Boolean).join(分隔);
}

/** 按出现次数排好序的分布，用于侧栏「本次命中的分布」 */
export function 分布(条目, 键) {
  const 计数 = new Map();
  for (const e of 数组(条目)) {
    const 值 = 文本(e && e[键], '');
    if (!值) continue;
    计数.set(值, (计数.get(值) || 0) + 1);
  }
  return [...计数.entries()].sort((a, b) => b[1] - a[1]).map(([名称, 数量]) => ({ 名称, 数量 }));
}

/* —— 标签行：只显示前 N 个，其余用「等 N 项」概括，全量留给 title —— */

export function 标签摘要(值, 上限 = 3) {
  const 全部 = 数组(值).map((项) => String(项).trim()).filter(Boolean);
  return {
    显示: 全部.slice(0, 上限),
    剩余: Math.max(0, 全部.length - 上限),
    全部,
  };
}

/* —— 热度：正文只留数字，URL 剥出来做成图标链接（链接一条都不能丢） —— */

const 链接正则 = /https?:\/\/[^\s）)】\]"'<>]+/g;

/**
 * 把一段原文里的 URL 摘出来，返回 { 文本, 链接 }。
 * 摘完顺手清掉只剩空壳的「（来源：）」，否则卡片上会留一个孤零零的括号。
 */
export function 拆链接(原文) {
  const s = String(原文 || '');
  const 链接 = s.match(链接正则) || [];
  const 净 = s
    .replace(链接正则, '')
    .replace(/[（(]\s*(来源|出处|链接|原文)\s*[:：]?\s*[）)]/g, '')
    .replace(/\s*[（(]\s*(来源|出处|链接|原文)\s*[:：]?\s*$/g, '')
    .replace(/\s+/g, ' ')
    .replace(/[、，,；;]\s*$/, '')
    .trim();
  return { 文本: 净, 链接: [...new Set(链接)] };
}

/**
 * 热度怎么显示：有可核数字时用接口给的「热度数字」数组（口径最干净），
 * 否则用剥掉 URL 的原文；量纲照原样保留，不合并、不换算。
 */
export function 热度展示(条目 = {}) {
  const 原文 = 文本(条目.热度, '');
  const 拆 = 拆链接(原文);
  const 数字 = 数组(条目.热度数字).map((项) => String(项).trim()).filter(Boolean);
  const 有数据 = Boolean(条目.热度有数据);
  const 展示 = 有数据 && 数字.length ? 数字.join(' · ') : (拆.文本 || 原文);
  const 链接 = [...new Set([...拆.链接, ...数组(条目.热度来源).filter(Boolean)])];
  return {
    文本: 展示 || '未获取',
    链接,
    量纲: 有数据 ? 文本(条目.热度量纲, '') : '',
    有数据,
    原文,
  };
}

/* —— 匹配理由：长句降级成一枚小标签，完整理由留在 title —— */

export function 匹配标签(理由) {
  const s = String(理由 || '').trim();
  if (!s) return '';
  const 引 = s.match(/「([^」]{1,12})」/);
  if (引) return `${引[1]} ✓`;
  const 冒号前 = s.split(/[：:]/)[0].trim();
  const 标签 = 冒号前 || s;
  return 标签.length <= 14 ? 标签 : `${标签.slice(0, 14)}…`;
}

/* —— 来源平台：整句描述按平台名归一，完整描述留给 title —— */

/*
 * 关键词扫描而不是前缀匹配：库里的来源平台字段经常是"官方（…）；票价来自绍兴市发改委"这种
 * 描述串，前缀只认得第一段，后面那些"某某来自某某"会被当成平台名整句塞进分布条。
 */
const 平台关键词 = [
  { 名: '小红书', 词: /小红书/ },
  { 名: '抖音', 词: /抖音/ },
  { 名: '微博', 词: /微博/ },
  { 名: '公众号', 词: /公众号/ },
  { 名: '百科', 词: /百科/ },
  { 名: '官方', 词: /(官方|政府|发改委|官网)/ },
  { 名: '本地媒体', 词: /(本地媒体|本地生活媒体|新闻网|日报|晚报|数字报|潮新闻|澎湃|腾讯新闻|今日头条)/ },
];

function 段平台名(段) {
  const s = String(段 || '').trim();
  if (!s) return '';
  for (const 项 of 平台关键词) if (项.词.test(s)) return 项.名;
  // 认不出来的：短的当平台名（"其它"），长的多半是描述句，交给 title，不进分布
  const 基础 = s.replace(/[（(【\[][^）)】\]]*[）)】\]]/g, '').replace(/[“"「].*?[”"」]/g, '').trim();
  if (!基础 || 基础.length > 6) return '';
  if (/(来自|见|据|另|以及|补充)/.test(基础)) return '';
  return 基础;
}

/** 一个条目可能同时挂在多个平台上（"官方（…）；小红书（…）"），所以返回数组 */
export function 平台名(描述) {
  const 段 = String(描述 || '').split(/[；;]/).map((s) => s.trim()).filter(Boolean);
  return [...new Set(段.map(段平台名).filter(Boolean))];
}

/** 侧栏「来源平台」分布：按归一后的平台名计数，同一条目在同一平台只算一次 */
export function 平台分布(条目) {
  const 计数 = new Map();
  for (const e of 数组(条目)) {
    const 描述 = 文本(e && e.来源平台, '');
    if (!描述) continue;
    for (const 名 of 平台名(描述)) {
      const 记 = 计数.get(名) || { 名称: 名, 数量: 0, 描述: [] };
      记.数量 += 1;
      if (!记.描述.includes(描述)) 记.描述.push(描述);
      计数.set(名, 记);
    }
  }
  return [...计数.values()].sort((a, b) => b.数量 - a.数量);
}

/* —— 类目色：类型 → 令牌名，映射只此一处，组件不许自己猜 —— */

const 类目表 = {
  餐饮: '--cat-food',
  咖啡馆: '--cat-coffee',
  博物馆与展馆: '--cat-museum',
  书店: '--cat-book',
  古镇与街区: '--cat-oldtown',
  公园与自然: '--cat-nature',
  体验: '--cat-experience',
};

export function 类目令牌(类型) {
  return 类目表[String(类型 || '').trim()] || '';
}

/* —— 路径：只显示结尾，全路径留给复制 —— */

export function 路径结尾(路径, 段数 = 1) {
  const s = String(路径 || '').trim();
  if (!s) return '';
  const 分隔 = s.includes('\\') ? '\\' : '/';
  const 段 = s.split(/[\\/]+/).filter(Boolean);
  if (段.length <= 段数) return s;
  return `…${分隔}${段.slice(-段数).join(分隔)}`;
}
