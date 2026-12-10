/*
 * 库更新轻提示：轮询发现库比会话启动时变了，就给一条提示和一个刷新入口。
 * 为什么是浮层而不是插进对话流：插进去会把用户正在读的那一屏整体顶下去，
 * 这条提示再轻也不该动别人的滚动位置。它不抢焦点、不弹窗、不清空任何已有内容。
 */

import { el, 替换 } from '../dom.js';
import { icon } from '../../assets/icons.js';
import { 数字 } from '../utils/format.js';

export function createLibraryNotice(props = {}) {
  const 动作 = props.actions || {};
  const 根 = el('div', {
    class: 'kb-libnotice',
    'data-kb': 'library-notice',
    role: 'status',
    hidden: true,
  });
  let 当前 = null;

  function 说明(旧, 新) {
    if (旧.条目总数 !== 新.条目总数) {
      return `正式条目 ${数字(旧.条目总数)} → ${数字(新.条目总数)} 条`;
    }
    return `待核验条目 ${数字(旧.待核验条目数)} → ${数字(新.待核验条目数)} 条`;
  }

  /** @param {{旧: object, 新: object}|null} 更新 没有更新就是 null，界面上什么都不渲染 */
  function 渲染(更新) {
    根.hidden = !更新;
    if (!更新) {
      替换(根);
      return;
    }
    替换(根,
      el('span', { class: 'kb-libnotice__icon' }, icon('refresh', { 尺寸: 16 })),
      el('div', { class: 'kb-libnotice__body' },
        el('p', { class: 'kb-libnotice__title', text: '库有新内容' }),
        el('p', {
          class: 'kb-libnotice__text',
          text: `${说明(更新.旧, 更新.新)}（${更新.新.时间 || '刚刚'} 查到）`,
        })),
      el('div', { class: 'kb-libnotice__actions' },
        el('button', {
          type: 'button',
          class: 'kb-libnotice__btn',
          'data-kb': 'library-refresh',
          onclick: () => 动作.刷新 && 动作.刷新(),
        }, '刷新'),
        el('button', {
          type: 'button',
          class: 'kb-libnotice__btn kb-libnotice__btn--quiet',
          'data-kb': 'library-dismiss',
          onclick: () => 动作.忽略 && 动作.忽略(),
        }, '忽略')));
  }

  渲染(props.库更新 || null);

  return {
    el: 根,
    update(更新) {
      if (更新 === 当前) return;
      当前 = 更新;
      渲染(更新 || null);
    },
    destroy() {
      替换(根);
      根.remove();
      当前 = null;
    },
  };
}
