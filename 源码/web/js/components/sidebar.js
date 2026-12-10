/*
 * 左侧知识库状态轨：库状态 / 检索设置 / 本次检索 / 本次命中的分布。
 * 第 1 批：删掉「库内整体分布」——/api/health 不返回那四项统计，规范却要求显示，
 * 规范已同步改成"接口给什么显示什么"，这里就不必再摆四个「未知」和一段解释。
 */

import { el, 替换 } from '../dom.js';
import { icon } from '../../assets/icons.js';
import { 文本, 数字, 占比, 数组, 分布, 平台分布, 路径结尾 } from '../utils/format.js';
import { 检索口径, 计数文本 } from '../selectors.js';
import { 状态 } from '../machine.js';
import { 复制到剪贴板 } from '../utils/clipboard.js';
import { 播报 } from '../utils/a11y.js';

const 比较键 = ['健康', '健康错误', '健康加载中', '本次检索', '本次提问', '本次轮次', '当前状态', '设置'];

function 区块(标题, 图标名, ...内容) {
  return el('section', { class: 'kb-side__block', 'data-kb': 'sidebar-block', 'data-kb-block': 标题 },
    el('h2', { class: 'kb-side__title' }, icon(图标名, { 尺寸: 16 }), el('span', { text: 标题 })),
    ...内容);
}

function 行(键, 值, 附加) {
  return el('div', { class: 'kb-side__row' },
    el('span', { class: 'kb-side__key', text: 键 }),
    el('span', { class: 'kb-side__val kb-mono' }, 值, 附加 ? el('span', { class: 'kb-side__note', text: 附加 }) : null));
}

/**
 * 计数行：把数字本身挂到 data-kb-count 上。
 * 为什么：验收要拿侧栏和正文标题的条目数逐个对，光读渲染出来的文字会被"未知"、千分位这些排版细节干扰；
 * 数字留在属性里，量测才是同一个量。
 */
function 计数行(键, 数值) {
  return el('div', { class: 'kb-side__row', 'data-kb': 'side-count', 'data-kb-key': 键, 'data-kb-count': 数值 === null ? '' : String(数值) },
    el('span', { class: 'kb-side__key', text: 键 }),
    el('span', { class: 'kb-side__val kb-mono', text: 计数文本(数值) }));
}

/** 条宽按最大值归一：最大条占满轨道，否则"占本次命中总数"最大只能到三成，看不出比例 */
function 分布条(标题, 列表, 总数) {
  if (!列表.length) return null;
  const 最大 = Math.max(...列表.map((项) => 项.数量));
  return el('div', { class: 'kb-side__dist' },
    el('p', { class: 'kb-side__dist-title', text: 标题 }),
    el('ul', { class: 'kb-side__bars' },
      列表.slice(0, 6).map((项) => el('li', {
        class: 'kb-side__bar',
        title: 项.描述 ? 项.描述.join('；') : '',
      },
        el('span', { class: 'kb-side__bar-name', text: 项.名称 }),
        el('span', { class: 'kb-side__bar-track' },
          el('span', {
            class: `kb-side__bar-fill${项.数量 === 最大 ? ' is-max' : ''}`,
            style: { width: `${Math.round((项.数量 / 最大) * 100)}%` },
          })),
        el('span', { class: 'kb-side__bar-num kb-mono', text: `${项.数量} · ${占比(项.数量, 总数)}` })))));
}

export function createSidebar(props = {}) {
  const 动作 = props.actions || {};
  const 根 = el('div', { class: 'kb-side', 'data-kb': 'sidebar-content' });
  let 当前 = {};

  function 库状态块(数据) {
    if (数据.健康加载中) return 区块('知识库状态', 'book', el('p', { class: 'kb-side__muted', text: '正在读取库状态…' }));
    const h = 数据.健康;
    if (数据.健康错误 || !h || h.status !== 'ok') {
      return 区块('知识库状态', 'book',
        el('p', { class: 'kb-side__muted', text: `库状态未知：${数据.健康错误 || (h && h.错误) || '接口没有返回'}` }));
    }
    const 目录 = 文本(h.知识库目录, '');
    const 复制按钮 = el('button', {
      type: 'button',
      class: 'kb-side__copy',
      title: 目录 ? `知识库目录：${目录}` : '知识库目录未知',
      'aria-label': '复制知识库目录路径',
      onclick: async () => {
        const 成功 = await 复制到剪贴板(目录);
        播报(成功 ? '已复制知识库目录路径' : '复制失败，请手动选中路径');
      },
    }, icon('copy', { 尺寸: 14 }), el('span', { text: '复制' }));

    return 区块('知识库状态', 'book',
      行('条目总数', 数字(h.条目总数)),
      行('待核验', 数字(h.待核验条目数)),
      行('热度覆盖', `${数字(h.有热度数字的条目数)} 条`, 占比(h.有热度数字的条目数, h.条目总数)),
      行('模型', 文本(h.模型)),
      行('模型凭据', 文本(h.模型凭据), h.模型凭据 === '可用' ? '' : 文本(h.模型凭据提示, '')),
      行('更新时间', 文本(h.时间)),
      目录
        ? el('div', { class: 'kb-side__path' },
          el('span', { class: 'kb-side__path-text kb-mono', title: 目录, text: 路径结尾(目录) }),
          复制按钮)
        : null);
  }

  function 设置块(数据) {
    const 开 = Boolean(数据.设置 && 数据.设置.含待核验);
    return 区块('检索设置', 'gauge',
      el('button', {
        type: 'button',
        class: 'kb-toggle kb-side__toggle',
        'aria-pressed': 开 ? 'true' : 'false',
        onclick: () => 动作.更新设置 && 动作.更新设置({ 含待核验: !开 }),
      }, el('span', { class: 'kb-toggle__dot' }), el('span', { text: '把待核验条目也算进来' })),
      el('details', { class: 'kb-side__fold' },
        el('summary', { class: 'kb-side__fold-summary', text: '设置说明' }),
        el('p', { class: 'kb-side__muted', text: '待核验条目缺"现在是否还在营业"或地址，不当正式推荐。' }),
        el('p', { class: 'kb-side__muted', text: '默认走 M4（约 30–60 秒），它答不上会自动退到 M3（约 5–15 秒）；手动选 M3 就只试 M3。' })));
  }

  /**
   * 还没有检索结果时那行说明写什么：只看状态。
   * 以前这里靠「运行中 && !结果」猜，停止、出错、检索中三种情况会共用同一句话。
   */
  function 未出结果时的说明(状态值, 提问) {
    if (状态值 === 状态.检索中) return '正在检索…';
    if (状态值 === 状态.已停止) return '已停止，这次没有检索完。';
    if (状态值 === 状态.错误) return '这次没问成，没有检索结果。';
    return 提问 ? '这次没有检索出结果。' : '还没有提问。';
  }

  function 本次检索块(数据) {
    const r = 数据.本次检索;
    const 口径 = 检索口径(r);
    const 提问 = 文本(口径.问题 || 数据.本次提问, '');

    // 新提问提交后上一轮的结果必须清掉，否则同屏会出现"正文 0 条、侧栏 8 条"两轮数字
    if (!r) {
      return 区块('本次检索', 'search',
        提问
          ? el('p', { class: 'kb-side__question', text: 提问 })
          : null,
        el('p', { class: 'kb-side__muted', text: 未出结果时的说明(数据.当前状态, 提问) }));
    }

    // 三个计数全部来自 检索口径：与正文标题区的条目数是同一个函数、同一份结果
    return 区块('本次检索', 'search',
      el('p', { class: 'kb-side__question', text: 提问 }),
      计数行('命中', 口径.命中),
      计数行('候选', 口径.候选),
      计数行('库内', 口径.库内),
      口径.过滤说明.length
        ? el('ul', { class: 'kb-side__filters' }, 口径.过滤说明.map((项) => el('li', { text: 项 })))
        : el('p', { class: 'kb-side__muted', text: '这次没有按硬条件筛掉任何条目。' }));
  }

  function 分布块(数据) {
    const 条目 = 检索口径(数据.本次检索).条目;
    if (!条目.length) return null;
    const 单一来源 = 条目.filter((e) => 数组(e.补充来源).length === 0).length;
    return 区块('本次命中的分布', 'place',
      分布条('类型', 分布(条目, '类型'), 条目.length),
      分布条('区域', 分布(条目, '区域'), 条目.length),
      分布条('来源平台', 平台分布(条目), 条目.length),
      行('单一来源占比', 占比(单一来源, 条目.length), `${单一来源}/${条目.length}`));
  }

  function 渲染(数据) {
    替换(根, 库状态块(数据), 设置块(数据), 本次检索块(数据), 分布块(数据));
  }

  渲染(props);

  return {
    el: 根,
    update(数据) {
      const 新 = 数据 || {};
      if (比较键.every((键) => 新[键] === 当前[键])) return;
      当前 = { ...新 };
      渲染(新);
    },
    destroy() {
      替换(根);
      当前 = {};
    },
  };
}
