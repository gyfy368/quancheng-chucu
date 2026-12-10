/*
 * 条目卡：一条推荐一张卡。
 * 为什么字段一律照接口原样显示：价格、热度、来源都不许推断；
 * 文件路径必须用接口的「文件」字段——库里 4 个条目的文件名和条目名对不上。
 * 第 1 批只改呈现：裸 URL 剥成图标链接、九行等权字段收敛成"两行主事实 + 一行标签"，
 * 事实一条没删，被收起来的都在 title 里。
 */

import { el, 替换 } from '../dom.js';
import { icon } from '../../assets/icons.js';
import {
  文本, 域名, 数组, 截断,
  热度展示, 匹配标签, 平台名, 类目令牌, 标签摘要,
} from '../utils/format.js';
import { 播报 } from '../utils/a11y.js';
import { 复制到剪贴板 } from '../utils/clipboard.js';

function 来源徽章(项, 完整描述) {
  return el('a', {
    class: 'kb-card__source',
    'data-kb': 'source-badge',
    href: 项.链接,
    target: '_blank',
    rel: 'noopener noreferrer',
    title: 完整描述 ? `${完整描述}：${项.链接}` : `${项.标签}：${项.链接}`,
  }, icon('link', { 尺寸: 14 }),
  el('span', { class: 'kb-card__source-text', text: `${项.标签} · ${域名(项.链接) || 项.链接}` }));
}

/** 主来源在前，其余按"补充来源 / 热度来源"排；同一个链接只算一次，但一个都不会少 */
function 收集来源(条目, 平台主名) {
  const 列表 = [];
  const 加 = (标签, 链接) => {
    if (!链接) return;
    if (列表.some((项) => 项.链接 === 链接)) return;
    列表.push({ 标签, 链接 });
  };
  加(平台主名, 条目.来源链接);
  数组(条目.补充来源).forEach((链接, 下标) => 加(`补充来源 ${下标 + 1}`, 链接));
  数组(条目.热度来源).forEach((链接, 下标) => 加(`热度来源 ${下标 + 1}`, 链接));
  return 列表;
}

function 事实行(键, 值) {
  return el('div', { class: 'kb-card__fact' },
    el('dt', { text: 键 }),
    el('dd', { text: 值 }));
}

export function createSourceCard(props = {}) {
  const 根 = el('article', { class: 'kb-card', tabindex: '-1', 'data-kb': 'source-card' });
  let 当前 = null;

  function 着色(条目) {
    const 令牌 = 类目令牌(条目.类型);
    // 一屏只给出现最多的两类上色：颜色一多，卡片就从"读字段"变成"看色卡"
    const 允许 = !props.着色 || props.着色.has(条目.类型);
    if (令牌 && 允许) {
      根.style.setProperty('--kb-cat', `var(${令牌})`);
      根.style.setProperty('--kb-cat-tint', `var(${令牌}-tint)`);
    } else {
      根.style.removeProperty('--kb-cat');
      根.style.removeProperty('--kb-cat-tint');
    }
  }

  function 热度块(热度) {
    return el('div', {
      class: `kb-card__heat${热度.有数据 ? ' is-on' : ''}`,
      title: 热度.原文 ? `热度原文：${热度.原文}` : '库里没有记热度',
    },
    el('span', { class: 'kb-card__heat-key', text: '热度' }),
    el('span', { class: 'kb-card__heat-val kb-mono', text: 热度.文本 }),
    热度.量纲 ? el('span', { class: 'kb-card__heat-unit', text: `量纲：${热度.量纲}` }) : null,
    热度.链接.map((链接) => el('a', {
      class: 'kb-card__heatlink',
      href: 链接,
      target: '_blank',
      rel: 'noopener noreferrer',
      title: `热度来源：${链接}`,
      'aria-label': '打开热度来源原文',
    }, icon('link', { 尺寸: 14 }))));
  }

  function 渲染(条目 = {}) {
    根.dataset.name = 条目.名称 || '';
    着色(条目);

    const 名称 = 文本(条目.名称, '（无名条目）');
    const 待核验 = 条目.状态 && 条目.状态 !== '正式';
    const 热度 = 热度展示(条目);
    const 平台描述 = 文本(条目.来源平台, '');
    const 平台主名 = 平台名(平台描述)[0] || 文本(条目.来源平台, '来源');
    const 匹配 = 数组(条目.匹配理由);
    const 场景 = 标签摘要(条目.适合场景, 3);
    const 来源 = 收集来源(条目, 平台主名);
    const 内容日期 = 文本(条目.内容日期, '');
    const 路径 = 文本(条目.文件, '');

    const 复制文字 = el('span', { class: 'kb-card__copy-text', text: '复制路径' });
    const 复制按钮 = el('button', {
      type: 'button',
      class: 'kb-card__copy',
      'data-kb': 'copy-path',
      title: 路径 ? `库内文件：${路径}` : '库内文件路径未知',
      'aria-label': `复制库内文件路径：${名称}`,
      onclick: async () => {
        const 成功 = await 复制到剪贴板(路径);
        复制按钮.classList.toggle('is-done', 成功);
        复制文字.textContent = 成功 ? '已复制' : '复制失败';
        播报(成功 ? '已复制库内文件路径' : '复制失败，请手动选中路径');
        window.setTimeout(() => {
          复制按钮.classList.remove('is-done');
          复制文字.textContent = '复制路径';
        }, 1600);
      },
    }, icon('copy', { 尺寸: 14 }), 复制文字);

    替换(根,
      el('p', { class: 'kb-card__kicker kb-mono', title: 平台描述 ? `来源平台：${平台描述}` : '' },
        el('span', { text: 平台主名 }),
        内容日期 ? el('span', { class: 'kb-card__kicker-dot', text: '·' }) : null,
        内容日期 ? el('span', { text: 内容日期 }) : null),

      el('header', { class: 'kb-card__head' },
        el('h3', { class: 'kb-card__name', text: 名称 }),
        el('p', { class: 'kb-card__meta' },
          el('span', { text: 文本(条目.区域) }),
          el('span', { class: 'kb-card__dot', text: '·' }),
          el('span', { class: 'kb-card__type', text: 文本(条目.类型) }),
          待核验 ? el('span', { class: 'kb-card__pending', text: '待核验' }) : null)),

      条目.推荐理由 ? el('p', { class: 'kb-card__reason', text: 截断(条目.推荐理由, 160) }) : null,

      匹配.length
        ? el('ul', { class: 'kb-card__matches', 'aria-label': '为什么给你' },
          匹配.map((理由) => el('li', { class: 'kb-card__match', title: 理由, text: 匹配标签(理由) })))
        : null,

      el('dl', { class: 'kb-card__facts' },
        事实行('预算', 文本(条目.人均预算)),
        事实行('停留', 文本(条目.建议停留时长))),

      el('div', { class: 'kb-card__tags' },
        热度块(热度),
        场景.全部.length
          ? 场景.显示.map((词) => el('span', { class: 'kb-card__tag', text: 词 }))
          : el('span', { class: 'kb-card__tag kb-card__tag--muted', text: '适合场景未知' }),
        场景.剩余
          ? el('span', {
            class: 'kb-card__tag kb-card__tag--muted',
            title: `适合场景：${场景.全部.join('、')}`,
            text: `等 ${场景.剩余} 项`,
          })
          : null),

      el('footer', { class: 'kb-card__foot' },
        来源.length
          ? el('div', { class: 'kb-card__sources' },
            来源徽章(来源[0], 平台描述),
            来源.length > 1
              ? el('details', { class: 'kb-card__more' },
                el('summary', { class: 'kb-card__more-summary', text: `另外 ${来源.length - 1} 个来源` }),
                el('div', { class: 'kb-card__more-list' },
                  来源.slice(1).map((项) => 来源徽章(项, ''))))
              : null)
          : el('span', { class: 'kb-card__nosource', text: '库内未记来源链接' }),
        复制按钮));
  }

  渲染(props.条目);

  return {
    el: 根,
    update(数据) {
      const 条目 = 数据 && 数据.条目 ? 数据.条目 : 数据;
      if (条目 === 当前) return;
      当前 = 条目;
      渲染(条目 || {});
    },
    destroy() {
      替换(根);
      当前 = null;
    },
  };
}
