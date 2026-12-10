/*
 * 无障碍小工具。
 * 为什么：规范 §3 的 aria-live 播报、键盘可达、减少动效都要求"只有一处实现"，
 * 每个组件各写一遍必然有漏的。
 */

let 播报区 = null;

/** 由 appShell 建好 live region 后交过来；没交之前播报直接丢弃，不报错 */
export function 设置播报区(node) {
  播报区 = node;
}

export function 播报(文字) {
  if (!播报区) return;
  // 先清空再写：同一句话连说两次，读屏软件否则不会念第二遍
  播报区.textContent = '';
  window.setTimeout(() => {
    if (播报区) 播报区.textContent = 文字;
  }, 30);
}

export function 减少动效() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export function 滚动到(node, 块 = 'center') {
  if (!node) return;
  node.scrollIntoView({ behavior: 减少动效() ? 'auto' : 'smooth', block: 块 });
}

const 可聚焦选择器 = [
  'a[href]', 'button:not([disabled])', 'input:not([disabled])',
  'select:not([disabled])', 'textarea:not([disabled])', '[tabindex]:not([tabindex="-1"])',
].join(',');

export function 可聚焦(容器) {
  return [...容器.querySelectorAll(可聚焦选择器)].filter((n) => n.offsetParent !== null);
}

/**
 * 抽屉打开时把 Tab 圈在抽屉里，Esc 交给调用方。
 * 为什么需要：窄屏抽屉盖住整页，不圈焦点的话键盘用户会在看不见的地方打转。
 */
export function 焦点陷阱(容器, { onEscape } = {}) {
  function 处理(事件) {
    if (事件.key === 'Escape') {
      if (onEscape) onEscape(事件);
      return;
    }
    if (事件.key !== 'Tab') return;
    const 节点 = 可聚焦(容器);
    if (!节点.length) return;
    const 首 = 节点[0];
    const 尾 = 节点[节点.length - 1];
    if (事件.shiftKey && document.activeElement === 首) {
      事件.preventDefault();
      尾.focus();
    } else if (!事件.shiftKey && document.activeElement === 尾) {
      事件.preventDefault();
      首.focus();
    }
  }
  document.addEventListener('keydown', 处理);
  return () => document.removeEventListener('keydown', 处理);
}
