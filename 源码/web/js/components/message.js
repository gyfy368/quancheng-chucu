/*
 * 单条消息：用户消息右对齐浅色气泡；助手消息无气泡，像一份文档。
 * 为什么要把「检索结果」和「回答」分开存：先 search 出候选立刻显示，再 ask 出答案合并，
 * 两条数据来源不同，任何一条缺失都不能让这条消息白掉。
 * 第 4 批：这条消息长什么样只由 消息.状态 决定——徽章、骨架、提示条、条目区标题都查同一张表，
 * 不再各自去读 阶段 / 模式 / 错误 这些标志；条目多时按 utils/batch.js 的计划分批挂载。
 */

import { el, 替换 } from '../dom.js';
import { icon } from '../../assets/icons.js';
import { 渲染答案, 引用级别 } from '../markdown.js';
import { 文本, 数组, 用时, 类目令牌 } from '../utils/format.js';
import { 检索口径 } from '../selectors.js';
import { 状态 } from '../machine.js';
import { 提示条列表 } from '../banners.js';
import { 分批计划 } from '../utils/batch.js';
import { 渲染 as 渲染配置 } from '../config.js';
import { 滚动到 } from '../utils/a11y.js';

function 汇总(消息) {
  const 回答 = 消息.回答 || null;
  const 数据 = 回答 || 消息.检索 || {};
  return {
    答案: 回答 ? 回答.答案 || '' : '',
    引用: 数组(回答 && 回答.引用),
    引用警告: 数组(回答 && 回答.引用警告),
    提示: 回答 ? 回答.提示 || '' : '',
    错误: 回答 ? 回答.错误 || '' : '',
    建议: 数组(回答 && 回答.建议),
    模型: 回答 ? 回答.模型 || '' : '',
    耗时: 回答 ? 回答.耗时秒 : null,
    // 条目与条目数一律走 检索口径：和侧栏「本次检索」是同一个函数、同一份结果
    口径: 检索口径(数据),
    外地提示: 数据.外地提示 || '',
    回退说明: 数据.回退说明 || '',
    放宽说明: 数据.放宽说明 || '',
  };
}

/*
 * 状态 → 表现。整张表只有这一处：徽章级别、徽章文字、要不要骨架、骨架旁边写什么。
 * 以前这些是散在 模式徽章 / 生成中 / 提示条 三段判断里的，换个状态要改三个地方。
 */
const 状态表现 = {
  [状态.检索中]: { 级别: 'muted', 文本: () => '检索中', 骨架: () => '正在从知识库检索…' },
  [状态.作答中]: {
    级别: 'muted',
    文本: () => '模型作答中',
    骨架: (命中) => `已检索到 ${命中} 条，正在让模型作答…`,
  },
  [状态.已作答]: { 级别: 'accent', 文本: (数据) => `模型作答 · ${文本(数据.模型, '默认模型')}` },
  [状态.只查库]: { 级别: 'celadon', 文本: () => '只查库' },
  [状态.降级]: { 级别: 'warning', 文本: () => '模型没答上 · 只查库' },
  [状态.空结果]: { 级别: 'warning', 文本: () => '库里没有匹配的条目' },
  [状态.错误]: { 级别: 'danger', 文本: () => '出错' },
  [状态.已停止]: { 级别: 'muted', 文本: () => '已停止' },
};

/** 条目区小标题：也说清这一轮处在哪一步 */
function 条目标题(状态值) {
  if (状态值 === 状态.已作答) return '本次引用的条目';
  if (状态值 === 状态.检索中 || 状态值 === 状态.作答中) return '候选条目';
  return '检索到的条目';
}

/** 一屏最多两种类目色：出现次数最多的两类上色，其余用中性条 */
function 主色类目(条目) {
  const 计数 = new Map();
  for (const e of 数组(条目)) {
    const 名 = 文本(e && e.类型, '');
    if (!名 || !类目令牌(名)) continue;
    计数.set(名, (计数.get(名) || 0) + 1);
  }
  return new Set([...计数.entries()].sort((a, b) => b[1] - a[1]).slice(0, 2).map(([名]) => 名));
}

export function createMessage(props = {}) {
  const 工厂 = props.工厂 || {};
  const 根 = el('article', { class: 'kb-message' });
  let 当前 = null;
  let 计时器 = null;
  let 批定时器 = null;
  let 子实例 = [];
  let 冲刷未渲染 = null;

  function 清理() {
    if (计时器) window.clearInterval(计时器);
    计时器 = null;
    if (批定时器) window.cancelAnimationFrame(批定时器);
    批定时器 = null;
    冲刷未渲染 = null;
    子实例.forEach((实例) => 实例.destroy && 实例.destroy());
    子实例 = [];
  }

  /** 引用 chip 回跳：目标条目如果还在待渲染的批次里，先把剩下的补完再跳 */
  function 跳到卡片(名称) {
    if (冲刷未渲染) 冲刷未渲染();
    const 卡片 = 根.querySelector(`.kb-card[data-name="${CSS.escape(名称)}"]`);
    if (!卡片) return;
    滚动到(卡片, 'center');
    卡片.classList.add('is-flash');
    window.setTimeout(() => 卡片.classList.remove('is-flash'), 1600);
  }

  function 生成中(消息, 数据) {
    const 表现 = 状态表现[消息.状态];
    const 文案 = 表现 && 表现.骨架 ? 表现.骨架(数据.口径.命中) : '';
    const 秒 = el('span', { class: 'kb-message__elapsed kb-mono' });
    const 开始 = 消息.开始 || Date.now();
    const 刷新 = () => {
      秒.textContent = ` · 已等待 ${Math.round((Date.now() - 开始) / 1000)} 秒`;
    };
    刷新();
    计时器 = window.setInterval(刷新, 500);
    return el('div', { class: 'kb-message__pending', 'data-kb': 'pending' },
      el('span', { class: 'kb-skeleton' }),
      el('span', { class: 'kb-skeleton kb-skeleton--short' }),
      el('p', { class: 'kb-message__pending-text' }, el('span', { text: 文案 }), 秒));
  }

  function 提示条(消息, 数据) {
    if (!工厂.statusBanner) return null;
    const { 主, 次要 } = 提示条列表(消息, 数据, { onRetry: props.onRetry });
    if (!主) return null;
    const 实例 = 工厂.statusBanner({ ...主, 次要 });
    子实例.push(实例);
    return 实例.el;
  }

  function 引用核对(数据) {
    const 异常 = 数据.引用.filter((c) => c.状态 !== '本次检索命中');
    if (!异常.length) {
      return el('p', { class: 'kb-cites kb-cites--ok', 'data-kb': 'cite-check' },
        icon('check', { 尺寸: 14 }),
        el('span', { text: `引用核对：答案里提到的 ${数据.引用.length} 个条目都能对回库内条目。` }));
    }
    return el('div', { class: 'kb-cites', 'data-kb': 'cite-check' },
      el('p', { class: 'kb-cites__title', text: '引用核对' }),
      el('ul', { class: 'kb-cites__list' },
        数据.引用.map((c) => el('li', { class: `kb-cites__item kb-cites__item--${引用级别(c.状态) || 'plain'}` },
          el('span', { class: 'kb-cites__name', text: c.名称 }),
          el('span', { class: 'kb-cites__state', text: c.状态 || '未核对' })))));
  }

  /**
   * 条目区：条目为 0 时不画标题区（否则会渲染一个空的「候选条目（0 条）」，
   * 顶上一句"0 条"和上一轮留在侧栏的 8 条摆在一起，就是那个对不上的数字）。
   * 条目超过阈值时按计划分批挂载：首批同步进来，其余每帧补一批，
   * 避免一次性重排整篇把用户正在读的那一屏顶走。
   */
  function 条目区(消息, 数据) {
    if (!工厂.sourceCard || !数据.口径.命中) return null;
    const 条目 = 数据.口径.条目;
    const 着色 = 主色类目(条目);
    const 流 = el('div', { class: 'kb-cards__flow', 'data-kb': 'cards-flow' });
    const 计划 = 分批计划(条目.length, 渲染配置.分批);

    const 挂一批 = (批) => {
      for (const 项 of 条目.slice(批.起, 批.止)) {
        const 实例 = 工厂.sourceCard({ 条目: 项, 着色 });
        子实例.push(实例);
        流.appendChild(实例.el);
      }
    };

    const 待渲染 = 计划.slice(1);
    if (计划.length) 挂一批(计划[0]);
    冲刷未渲染 = () => {
      while (待渲染.length) 挂一批(待渲染.shift());
      冲刷未渲染 = null;
      if (批定时器) window.cancelAnimationFrame(批定时器);
      批定时器 = null;
    };
    const 排程 = () => {
      if (!待渲染.length) {
        // 真的分了批才通知列表：补完之后用户若还在底部就继续跟，翻上去了就不动
        if (计划.length > 1 && props.onAppend) props.onAppend();
        return;
      }
      批定时器 = window.requestAnimationFrame(() => {
        批定时器 = null;
        挂一批(待渲染.shift());
        排程();
      });
    };
    排程();

    return el('section', { class: 'kb-cards', 'data-kb': 'cards' },
      el('h3', {
        class: 'kb-cards__title',
        'data-kb': 'cards-title',
        'data-kb-count': String(数据.口径.命中),
      },
        el('span', { text: 条目标题(消息.状态) }),
        el('span', { class: 'kb-cards__count kb-mono', text: `${数据.口径.命中} 条` })),
      // 第 2 批：单列阅读流，不再是卡片网格——一条一块，从上往下读
      流);
  }

  function 助手视图(消息) {
    const 数据 = 汇总(消息);
    const 表现 = 状态表现[消息.状态] || null;
    const 片段 = [
      el('header', { class: 'kb-message__head' },
        el('span', { class: 'kb-message__role', text: '本地助手' }),
        表现 ? el('span', {
          class: `kb-badge kb-badge--${表现.级别}`,
          'data-kb': 'mode-badge',
          text: 表现.文本(数据),
        }) : null,
        数据.耗时 !== null && 数据.耗时 !== undefined
          ? el('span', { class: 'kb-message__time kb-mono', text: `用时 ${用时(数据.耗时)}` })
          : null),
    ];
    if (消息.状态 === 状态.检索中 || 消息.状态 === 状态.作答中) 片段.push(生成中(消息, 数据));
    const 提示 = 提示条(消息, 数据);
    if (提示) 片段.push(提示);
    if (数据.答案) {
      const 容器 = el('div', { class: 'kb-answer', 'data-kb': 'answer' });
      渲染答案(容器, 数据.答案, {
        引用: 数据.引用,
        条目名: new Set(数据.口径.条目.map((e) => e.名称)),
        onCite: 跳到卡片,
      });
      片段.push(容器);
    }
    if (数据.引用.length) 片段.push(引用核对(数据));
    const 卡片区 = 条目区(消息, 数据);
    if (卡片区) 片段.push(卡片区);
    return 片段;
  }

  function 渲染(消息) {
    清理();
    根.className = `kb-message kb-message--${消息.角色 === '用户' ? 'user' : 'assistant'}`;
    根.setAttribute('data-kb', 'message');
    根.setAttribute('data-kb-role', 消息.角色 === '用户' ? 'user' : 'assistant');
    根.setAttribute('data-kb-state', 消息.状态 || '');
    if (消息.角色 === '用户') {
      替换(根, el('div', { class: 'kb-message__bubble', text: 消息.文本 }));
      return;
    }
    替换(根, el('div', { class: 'kb-message__doc' }, 助手视图(消息)));
  }

  渲染(props.消息 || { 角色: '助手', 状态: 状态.检索中 });

  return {
    el: 根,
    update(数据) {
      if (数据 === 当前) return;
      当前 = 数据;
      渲染(数据 || { 角色: '助手', 状态: 状态.检索中 });
    },
    destroy() {
      清理();
      替换(根);
      当前 = null;
    },
  };
}
