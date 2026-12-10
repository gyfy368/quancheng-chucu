/*
 * 消息列表：按 id 维护消息实例，只增删差异，不整页重绘。
 * 为什么：一次问答会连续更新同一条助手消息（检索中→作答中→完成），
 * 整页重绘会让滚动位置跳、让读屏软件丢焦点。
 * 第 4 批：滚动位置由「跟随中」一个开关说了算——用户自己往上翻过就不再自动跟，
 * 追加新问题、条目分批补进来都不许把用户从正在看的那一屏弹走。
 */

import { el, 替换 } from '../dom.js';
import { 数组 } from '../utils/format.js';

export function createMessageList(props = {}) {
  const 工厂 = props.工厂 || {};
  const 根 = el('div', { class: 'kb-thread__inner', 'data-kb': 'message-list' });
  const 实例 = new Map();
  let 空状态 = null;
  let 空状态已挂 = false;
  let 上次顺序 = '';
  let 当前 = null;
  let 跟随中 = true;
  let 已监听 = false;

  const 滚动容器 = () => 根.closest('.kb-thread');

  function 贴近底部() {
    const 容器 = 滚动容器();
    if (!容器) return true;
    return 容器.scrollHeight - 容器.scrollTop - 容器.clientHeight < 160;
  }

  /** 程序滚动一律即时完成：平滑滚动在连续追加时会互相追，位置就测不准了 */
  function 滚到底() {
    const 容器 = 滚动容器();
    if (容器) 容器.scrollTo({ top: 容器.scrollHeight, behavior: 'instant' });
  }

  function 钉住(位置) {
    const 容器 = 滚动容器();
    if (容器) 容器.scrollTo({ top: 位置, behavior: 'instant' });
  }

  function 监听滚动() {
    const 容器 = 滚动容器();
    if (!容器 || 已监听) return;
    已监听 = true;
    // 用户自己滚过才更新跟随状态；我们自己的滚动不会把它翻成 false（滚到底后仍然贴近底部）
    容器.addEventListener('scroll', () => { 跟随中 = 贴近底部(); }, { passive: true });
  }

  /** 条目分批补进来之后调用：用户还在底部就继续跟，已经翻上去了就不动 */
  function 追加后跟随() {
    if (跟随中) 滚到底();
  }

  function 渲染(数据 = {}) {
    const 消息 = 数组(数据.消息);
    监听滚动();
    const 容器 = 滚动容器();
    const 原位置 = 容器 ? 容器.scrollTop : 0;
    const 快照跟随 = 贴近底部();
    跟随中 = 快照跟随;

    // 只有空状态时给内层一个标记：layout.css 靠它把主张放到视口中线
    根.classList.toggle('is-empty', !消息.length);

    if (!消息.length) {
      实例.forEach((实) => 实.destroy());
      实例.clear();
      上次顺序 = '';
      if (!空状态) 空状态 = 工厂.emptyState({ onPick: props.onPick });
      空状态.update({ 健康: 数据.健康, 健康错误: 数据.健康错误, 健康加载中: 数据.健康加载中 });
      if (!空状态已挂) {
        替换(根, 空状态.el);
        空状态已挂 = true;
      }
      return;
    }

    if (空状态已挂) {
      替换(根);
      空状态已挂 = false;
    }

    const 存在 = new Set(消息.map((m) => m.id));
    for (const [id, 实] of [...实例]) {
      if (!存在.has(id)) {
        实.destroy();
        实.el.remove();
        实例.delete(id);
      }
    }
    for (const 消息项 of 消息) {
      let 实 = 实例.get(消息项.id);
      if (!实) {
        实 = 工厂.message({ 工厂, onRetry: props.onRetry, onAppend: 追加后跟随 });
        实例.set(消息项.id, 实);
      }
      实.update(消息项);
    }
    // 标出「侧栏说的那次检索」对应哪条消息：验收靠它把两边的数字对起来
    for (const [id, 实] of 实例) {
      实.el.setAttribute('data-kb-current', id === 数据.本次轮次 ? 'true' : 'false');
    }

    const 顺序 = 消息.map((m) => m.id).join('|');
    if (顺序 !== 上次顺序) {
      // appendChild 对已挂载节点是移动不是重建，顺序变了才动 DOM
      消息.forEach((m) => 根.appendChild(实例.get(m.id).el));
      上次顺序 = 顺序;
    }

    if (容器) {
      if (快照跟随) 滚到底();
      else 钉住(原位置);
    }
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
      实例.forEach((实) => 实.destroy());
      实例.clear();
      if (空状态) 空状态.destroy();
      替换(根);
      当前 = null;
    },
  };
}
