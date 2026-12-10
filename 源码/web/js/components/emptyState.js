/*
 * 空状态：一句主张 + 四个可点的示例问题。
 * 为什么不能让它是空白：规范 §3 要求空状态"邀请行动"，用户第一次打开就该知道能问什么。
 * 第 1 批：整体落到视口中线，示例问题改 2×2；库状态摘要删掉——顶栏圆点和侧栏已经各有一份。
 */

import { el, 替换 } from '../dom.js';
import { icon } from '../../assets/icons.js';
import { 示例问题 } from '../config.js';

export function createEmptyState(props = {}) {
  const 根 = el('section', { class: 'kb-empty', 'data-kb': 'empty-state' });
  let 当前 = null;

  function 渲染() {
    替换(根,
      el('div', { class: 'kb-empty__mark' }, icon('search', { 尺寸: 24 })),
      el('h2', { class: 'kb-empty__title', text: '问一句绍兴的去处，答案只从库里来' }),
      el('p', { class: 'kb-empty__lede', text: '每条推荐都能点开来源链接；价格、营业时间库里没写的，答案会照实说没写。' }),
      el('div', { class: 'kb-empty__examples', role: 'group', 'aria-label': '示例问题' },
        示例问题.map((问题) => el('button', {
          type: 'button',
          class: 'kb-empty__example',
          'data-kb': 'example',
          'data-question': 问题,
          onclick: () => props.onPick && props.onPick(问题),
        }, el('span', { text: 问题 }), icon('search', { 尺寸: 14 })))));
  }

  渲染();

  return {
    el: 根,
    update(数据) {
      // 数据切片（库状态）已不再渲染；留着引用比较只是为了不白跑重绘
      if (数据 === 当前) return;
      当前 = 数据;
    },
    destroy() {
      替换(根);
      当前 = null;
    },
  };
}
