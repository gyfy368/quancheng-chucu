/*
 * 答案渲染：把模型返回的纯文本变成安全 DOM。
 * 为什么自己写：答案里全是接口返回的文本，任何 innerHTML 拼接都是注入面；
 * 这里只建元素、只写 textContent，链接只接受 http(s)。
 */

import { el, 替换 } from './dom.js';
import { 数组, 域名 } from './utils/format.js';

// 【】和 [] 都算引用：后端 校验引用 两种都认，前端必须一致，否则全角括号写的引用会退化成纯文本粘在句子上
const 行内正则 = /\*\*(.+?)\*\*|`([^`]+)`|[\[【]([^\]】]{1,60})[\]】]\((https?:\/\/[^\s)]+)\)|[\[【]([^\]】]{1,60})[\]】]|(https?:\/\/[^\s<>"]+)/g;

/** 引用状态 → 视觉级别。库里没有的必须最显眼，所以单独一档 */
export function 引用级别(状态) {
  const s = 状态 || '';
  if (s.startsWith('库里没有')) return 'bad';
  if (!s) return '';
  if (s === '本次检索命中') return 'ok';
  return 'warn';
}

function 引用节点(名称, 链接, 上下文, 深度) {
  const 记录 = 上下文.引用表.get(名称);
  const 状态 = 记录 ? 记录.状态 : '';
  const 级别 = 引用级别(状态);
  const 目标 = 记录 && 记录.对应条目 ? 记录.对应条目 : (上下文.条目名.has(名称) ? 名称 : '');

  if (链接) {
    // 模型自己带的链接：可点，但引用状态照样标出来，链接对不上时用户能看见
    return el('a', {
      class: `kb-cite kb-cite--${级别 || 'link'}`,
      'data-kb': 'cite',
      'data-cite-level': 级别 || 'link',
      href: 链接,
      target: '_blank',
      rel: 'noopener noreferrer',
      title: 状态 || '答案里带的链接',
    }, 名称);
  }
  if (目标 && 上下文.onCite) {
    return el('button', {
      type: 'button',
      class: `kb-cite kb-cite--${级别 || 'ok'}`,
      'data-kb': 'cite',
      'data-cite-level': 级别 || 'ok',
      'data-cite-name': 目标,
      title: 状态 || '点一下跳到这个条目',
      onclick: () => 上下文.onCite(目标),
    }, 名称);
  }
  return el('span', {
    class: `kb-cite kb-cite--${级别 || 'plain'}`,
    'data-kb': 'cite',
    'data-cite-level': 级别 || 'plain',
    title: 状态,
  }, 名称);
}

function 渲染行内(文本, 上下文, 深度 = 0) {
  const 节点 = [];
  let 位置 = 0;
  行内正则.lastIndex = 0;
  let 匹配;
  while ((匹配 = 行内正则.exec(文本)) !== null) {
    if (匹配.index > 位置) 节点.push(文本.slice(位置, 匹配.index));
    if (匹配[1] !== undefined) {
      // 粗体里可能还嵌着引用，所以递归；深度上限防住恶意构造的嵌套
      节点.push(el('strong', {}, ...(深度 < 3 ? 渲染行内(匹配[1], 上下文, 深度 + 1) : [匹配[1]])));
    } else if (匹配[2] !== undefined) {
      节点.push(el('code', { class: 'kb-answer__code', text: 匹配[2] }));
    } else if (匹配[3] !== undefined) {
      节点.push(引用节点(匹配[3], 匹配[4], 上下文, 深度));
    } else if (匹配[5] !== undefined) {
      节点.push(引用节点(匹配[5], '', 上下文, 深度));
    } else if (匹配[6] !== undefined) {
      节点.push(el('a', {
        class: 'kb-answer__link',
        href: 匹配[6],
        target: '_blank',
        rel: 'noopener noreferrer',
        text: 域名(匹配[6]) || 匹配[6],
      }));
    }
    位置 = 匹配.index + 匹配[0].length;
  }
  if (位置 < 文本.length) 节点.push(文本.slice(位置));
  return 节点;
}

function 渲染块(块文本, 上下文) {
  const 行 = 块文本.split('\n');
  const 去掉标记 = (行, 正则) => 行.map((l) => l.trim().replace(正则, ''));
  const 每一行 = (正则) => 行.every((l) => 正则.test(l.trim()));

  if (每一行(/^[-*+]\s+/)) {
    return el('ul', { class: 'kb-answer__list' },
      去掉标记(行, /^[-*+]\s+/).map((项) => el('li', {}, ...渲染行内(项, 上下文))));
  }
  if (每一行(/^\d+[.)]\s+/)) {
    return el('ol', { class: 'kb-answer__list kb-answer__list--ordered' },
      去掉标记(行, /^\d+[.)]\s+/).map((项) => el('li', {}, ...渲染行内(项, 上下文))));
  }
  const 标题 = 行.length === 1 ? 块文本.match(/^(#{1,4})\s+(.+)$/) : null;
  if (标题) {
    return el(标题[1].length <= 2 ? 'h3' : 'h4', { class: 'kb-answer__heading' },
      ...渲染行内(标题[2], 上下文));
  }
  const 段落 = el('p', { class: 'kb-answer__p' });
  行.forEach((行文本, 下标) => {
    if (下标 > 0) 段落.appendChild(el('br'));
    渲染行内(行文本, 上下文).forEach((节点) => 段落.appendChild(
      节点 instanceof Node ? 节点 : document.createTextNode(String(节点))));
  });
  return 段落;
}

/**
 * 把答案渲染进容器。
 * @param {HTMLElement} 容器
 * @param {string} 文本 模型答案原文
 * @param {{ 引用?: Array, 条目名?: Set<string>, onCite?: (名称: string) => void }} 选项
 */
export function 渲染答案(容器, 文本, 选项 = {}) {
  const 上下文 = {
    引用表: new Map(数组(选项.引用).map((c) => [c.名称, c])),
    条目名: 选项.条目名 || new Set(),
    onCite: 选项.onCite,
  };
  const 块 = String(文本 || '').replace(/\r\n/g, '\n').split(/\n{2,}/).map((b) => b.trim()).filter(Boolean);
  替换(容器, 块.map((块文本) => 渲染块(块文本, 上下文)));
  return 容器;
}
