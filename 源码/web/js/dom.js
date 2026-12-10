/*
 * 极小的 DOM 构造层。
 * 为什么要它：规范 §1 禁第三方库；统一走 createElement + textContent，
 * 接口返回的模型答案、条目名、路径就只可能是文本，不可能变成可执行标记。
 */

const SVG_NS = 'http://www.w3.org/2000/svg';

function 应用属性(node, props) {
  for (const [键, 值] of Object.entries(props || {})) {
    if (值 === null || 值 === undefined || 值 === false) continue;
    if (键 === 'class') node.setAttribute('class', 值);
    else if (键 === 'text') node.textContent = 值;
    else if (键 === 'dataset') Object.assign(node.dataset, 值);
    else if (键 === 'style' && typeof 值 === 'object') Object.assign(node.style, 值);
    else if (键.startsWith('on') && typeof 值 === 'function') node.addEventListener(键.slice(2), 值);
    else if (值 === true) node.setAttribute(键, '');
    else node.setAttribute(键, String(值));
  }
}

function 追加(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.appendChild(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

/** 建一个 HTML 元素：el('div', { class: 'x', onclick }, '文字', 子节点) */
export function el(tag, props, ...children) {
  const node = document.createElement(tag);
  应用属性(node, props);
  追加(node, children);
  return node;
}

/** 建一个 SVG 元素，属性走 setAttribute，命名空间必须对否则不渲染 */
export function svgEl(tag, props, ...children) {
  const node = document.createElementNS(SVG_NS, tag);
  应用属性(node, props);
  追加(node, children);
  return node;
}

export function 清空(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

/** 用新内容整体替换节点内容；组件重绘统一走它，避免残留旧节点 */
export function 替换(node, ...children) {
  清空(node);
  追加(node, children);
  return node;
}

export function 挂载(父, ...children) {
  追加(父, children);
  return 父;
}
