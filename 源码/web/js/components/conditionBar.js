/*
 * 条件仪表条：这次提问被解析出的硬条件。
 * 为什么它是签名元素：产品的论点是"答案有据可循"，
 * 用户一眼能看出模型是怎么理解自己的问题的，出问题时也能立刻发现理解偏了。
 * 第 1 批：只画用户真提到的条件——没提到的格子以前全是「—」，占一整块地方却没有信息量。
 */

import { el, 替换 } from '../dom.js';
import { icon } from '../../assets/icons.js';
import { 列表文本 } from '../utils/format.js';

const 读数项 = [
  { 标签: '预算', 取值: (c) => (c.预算 === null || c.预算 === undefined ? '' : `≤ ${c.预算} 元`) },
  { 标签: '人群', 取值: (c) => 列表文本(c.人群) },
  { 标签: '场景', 取值: (c) => 列表文本(c.场景) },
  { 标签: '区域', 取值: (c) => 列表文本(c.区域) },
  { 标签: '类型', 取值: (c) => 列表文本(c.类型) },
  { 标签: '热度', 取值: (c) => (c.热度 === '有' ? '只看有热度数字' : '') },
];

export function createConditionBar(props = {}) {
  const 根 = el('section', {
    class: 'kb-gauge',
    id: 'kb-condition-bar',
    'data-kb': 'condition-bar',
    'aria-label': '这次提问被解析出的条件',
  });
  let 当前 = null;

  function 渲染(数据 = {}) {
    const 条件 = 数据.条件 || null;
    const 读数 = 条件
      ? 读数项.map((项) => ({ 标签: 项.标签, 值: 项.取值(条件) })).filter((项) => 项.值)
      : [];
    const 有条件 = 读数.length > 0;

    根.classList.toggle('is-empty', !有条件);
    根.dataset.source = 数据.来源 || '无';

    // 提问后不再回显问题全文：用户气泡里已经有一份，重复一遍只是噪音
    const 状态 = 数据.来源 === '预览'
      ? '正在输入 · 实时解析'
      : (数据.来源 === '提问' ? '这次提问' : '还没有提问');

    替换(根,
      有条件
        ? el('div', { class: 'kb-gauge__head' },
          icon('gauge', { 尺寸: 16 }),
          el('span', { class: 'kb-gauge__caption', text: 状态 }))
        : null,
      有条件
        ? el('ul', { class: 'kb-gauge__cells' },
          读数.map((项) => el('li', {
            class: 'kb-gauge__cell is-on',
            'data-kb': 'condition-cell',
            'data-kb-key': 项.标签,
            'data-kb-on': 'true',
          },
            el('span', { class: 'kb-gauge__label', text: 项.标签 }),
            el('span', { class: 'kb-gauge__value kb-mono', text: 项.值 }))))
        : el('p', { class: 'kb-gauge__none', 'data-kb': 'condition-none' },
          icon('gauge', { 尺寸: 14 }),
          el('span', { text: `${状态} · 未识别到硬条件 · 全库匹配` })));
  }

  渲染(props);

  return {
    el: 根,
    update(数据) {
      if (数据 === 当前) return;
      当前 = 数据;
      渲染(数据 || {});
    },
    destroy() {
      替换(根);
      当前 = null;
    },
  };
}
