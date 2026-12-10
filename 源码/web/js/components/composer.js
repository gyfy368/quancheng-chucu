/*
 * 输入框：药丸形、自动长高、Enter 发送 / Shift+Enter 换行 / Esc 停止。
 * 为什么停止按钮要独立存在而不是让发送按钮变灰：模型一次要 30–60 秒，
 * 用户必须随时能打断，而且打断入口要在 Tab 顺序里可达。
 */

import { el } from '../dom.js';
import { icon } from '../../assets/icons.js';

/*
 * 输入框自动长高的上限。
 * 为什么读令牌而不是写死数字：上限在 tokens.css 的 --size-input-max 里，
 * CSS 与 JS 各写一份迟早对不上；读不到就不限高，交给 CSS 的 max-height 兜底。
 */
function 读上限() {
  const 值 = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--size-input-max'));
  return Number.isFinite(值) && 值 > 0 ? 值 : null;
}
const 最大高度 = 读上限();

export function createComposer(props = {}) {
  const 动作 = props.actions || {};
  let 运行中 = false;

  const 输入框 = el('textarea', {
    class: 'kb-composer__input',
    id: 'kb-question',
    name: 'question',
    'data-kb': 'question-input',
    rows: 1,
    // 窄屏下输入框只有一行高，placeholder 超过一行会被裁掉并挤出滚动条；示例问题在空状态里已有
    placeholder: '用一句话问，比如：下雨天去哪',
    'aria-label': '提问',
    oninput: () => {
      调整高度();
      if (动作.输入变化) 动作.输入变化(输入框.value);
    },
    onkeydown: 处理按键,
  });

  const 发送 = el('button', {
    type: 'button',
    class: 'kb-composer__btn kb-composer__btn--send',
    id: 'kb-send',
    'data-kb': 'send',
    'aria-label': '发送',
    onclick: 提交,
  }, icon('send', { 尺寸: 18 }));

  const 停止 = el('button', {
    type: 'button',
    class: 'kb-composer__btn kb-composer__btn--stop',
    id: 'kb-stop',
    'data-kb': 'stop',
    'aria-label': '停止生成',
    onclick: () => 动作.停止 && 动作.停止(),
  }, icon('stop', { 尺寸: 18 }));

  const 提示 = el('p', { class: 'kb-composer__hint' },
    el('span', { text: 'Enter 发送 · Shift+Enter 换行 · Esc 停止' }));

  const 根 = el('form', {
    class: 'kb-composer',
    'data-kb': 'composer',
    onsubmit: (事件) => {
      事件.preventDefault();
      提交();
    },
  },
  el('div', { class: 'kb-composer__field' }, 输入框, 发送, 停止),
  提示);

  function 调整高度() {
    输入框.style.height = 'auto';
    输入框.style.height = 最大高度
      ? `${Math.min(输入框.scrollHeight, 最大高度)}px`
      : `${输入框.scrollHeight}px`;
  }

  function 处理按键(事件) {
    // 中文输入法选字时的 Enter 不能当发送
    if (事件.key === 'Enter' && !事件.shiftKey && !事件.isComposing) {
      事件.preventDefault();
      提交();
      return;
    }
    if (事件.key === 'Escape' && 运行中) {
      事件.preventDefault();
      if (动作.停止) 动作.停止();
    }
  }

  function 提交() {
    const 值 = 输入框.value.trim();
    if (!值 || 运行中) return;
    输入框.value = '';
    调整高度();
    if (动作.输入变化) 动作.输入变化('');
    if (动作.提交) 动作.提交(值);
  }

  function 渲染(数据 = {}) {
    运行中 = Boolean(数据.运行中);
    根.classList.toggle('is-busy', 运行中);
    发送.hidden = 运行中;
    停止.hidden = !运行中;
    发送.disabled = 运行中;
    输入框.setAttribute('aria-busy', 运行中 ? 'true' : 'false');
  }

  渲染(props);

  return {
    el: 根,
    update(数据) {
      const 目标 = Boolean(数据 && 数据.运行中);
      if (目标 === 运行中) return;
      渲染({ 运行中: 目标 });
    },
    destroy() {
      输入框.remove();
      根.remove();
    },
  };
}
