/*
 * 状态条：降级提示、请求失败、空结果、已停止、引用核对提醒都走它。
 * 为什么要「技术细节」折叠区：模型失败的原始报错是上游 JSON（带 request_id），
 * 直接当主文案很难看；主文案只放人话，原始错误收进可展开的区域。
 * 第 1 批：次要提示（次要 数组）折进同一个 details，主条始终只有一条。
 */

import { el, 替换 } from '../dom.js';
import { icon } from '../../assets/icons.js';
import { 数组 } from '../utils/format.js';

const 级别图标 = { info: 'info', success: 'check', warning: 'warning', danger: 'warning' };

export function createStatusBanner(props = {}) {
  const 根 = el('div', { class: 'kb-banner', 'data-kb': 'banner' });
  let 当前 = null;

  function 次要项(项) {
    return el('div', { class: `kb-banner__more-item kb-banner__more-item--${项.级别 || 'info'}` },
      项.标题 ? el('p', { class: 'kb-banner__title', text: 项.标题 }) : null,
      项.正文 ? el('p', { class: 'kb-banner__text', text: 项.正文 }) : null,
      数组(项.列表).length
        ? el('ul', { class: 'kb-banner__list' }, 数组(项.列表).map((文字) => el('li', { text: 文字 })))
        : null,
      项.细节 ? el('pre', { class: 'kb-banner__pre kb-mono', text: String(项.细节) }) : null);
  }

  function 渲染(数据 = {}) {
    const 级别 = 数据.级别 || 'info';
    根.className = `kb-banner kb-banner--${级别}`;
    根.setAttribute('data-level', 级别);

    const 动作区 = el('div', { class: 'kb-banner__actions' },
      数组(数据.动作).map((动作) => el('button', {
        type: 'button',
        class: 'kb-banner__action',
        'data-kb': 动作.标识 || 'banner-action',
        onclick: () => 动作.执行 && 动作.执行(),
      }, 动作.图标 ? icon(动作.图标, { 尺寸: 16 }) : null, el('span', { text: 动作.标签 }))));

    const 细节 = 数据.细节
      ? el('details', { class: 'kb-banner__detail' },
        el('summary', { text: '技术细节' }),
        el('pre', { class: 'kb-banner__pre kb-mono', text: String(数据.细节) }))
      : null;

    const 次要 = 数组(数据.次要);
    const 次要区 = 次要.length
      ? el('details', { class: 'kb-banner__more' },
        el('summary', { class: 'kb-banner__more-summary', text: `另外 ${次要.length} 条提示` }),
        el('div', { class: 'kb-banner__more-list' }, 次要.map(次要项)))
      : null;

    替换(根,
      el('span', { class: 'kb-banner__icon' }, icon(级别图标[级别] || 'info', { 尺寸: 18 })),
      el('div', { class: 'kb-banner__body' },
        数据.标题 ? el('p', { class: 'kb-banner__title', text: 数据.标题 }) : null,
        数据.正文 ? el('p', { class: 'kb-banner__text', text: 数据.正文 }) : null,
        数组(数据.列表).length
          ? el('ul', { class: 'kb-banner__list' }, 数组(数据.列表).map((项) => el('li', { text: 项 })))
          : null,
        细节,
        次要区),
      动作区.childElementCount ? 动作区 : null);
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
