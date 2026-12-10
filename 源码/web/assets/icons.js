/*
 * 自绘内联 SVG 图标集（24 网格 / 1.5px 线宽 / 圆头圆角）。
 * 为什么用数据而不是字符串：字符串要 innerHTML 才能变成节点，
 * 这里是常量表，用 createElementNS 逐段搭出来，全程没有 innerHTML。
 */

const 形状 = {
  send: { paths: ['M12 19V5', 'M6 11l6-6 6 6'] },
  stop: { paths: ['M8.5 8.5h7v7h-7z'] },
  copy: {
    paths: [
      'M9 9.5h8.5a1.5 1.5 0 0 1 1.5 1.5v8a1.5 1.5 0 0 1-1.5 1.5H9A1.5 1.5 0 0 1 7.5 19v-8A1.5 1.5 0 0 1 9 9.5z',
      'M5 15V6.5A1.5 1.5 0 0 1 6.5 5H15',
    ],
  },
  link: {
    paths: [
      'M10.5 13.5a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1',
      'M13.5 10.5a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1',
    ],
  },
  search: {
    paths: ['M16 16l4.5 4.5'],
    circles: [{ cx: 11, cy: 11, r: 6.5 }],
  },
  place: {
    paths: ['M12 21s6.5-5.6 6.5-10.5a6.5 6.5 0 0 0-13 0C5.5 15.4 12 21 12 21z'],
    circles: [{ cx: 12, cy: 10.5, r: 2.5 }],
  },
  warning: { paths: ['M12 4.5 21 19.5H3z', 'M12 10v4', 'M12 17h.01'] },
  info: { circles: [{ cx: 12, cy: 12, r: 8.5 }], paths: ['M12 11v5', 'M12 8h.01'] },
  check: { paths: ['M5 12.5l4.5 4.5L19 7.5'] },
  refresh: { paths: ['M19 12a7 7 0 1 1-2.05-4.95', 'M19 5v4.5h-4.5'] },
  menu: { paths: ['M4 7h16', 'M4 12h16', 'M4 17h16'] },
  close: { paths: ['M6 6l12 12', 'M18 6 6 18'] },
  book: {
    paths: ['M6 4.5h12.5v15H6z', 'M6 19.5h12.5', 'M9.5 8.5h5'],
  },
  gauge: { paths: ['M4 17a8 8 0 1 1 16 0', 'M12 17l4-5'] },
};

export const 图标名 = Object.keys(形状);

/**
 * 取一个图标节点。
 * @param {string} 名称 形状表里的键
 * @param {{ 尺寸?: number, 标签?: string }} 选项 标签给了就不设 aria-hidden
 */
export function icon(名称, 选项 = {}) {
  const 尺寸 = 选项.尺寸 || 20;
  const 定义 = 形状[名称] || 形状.info;
  const 根 = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  根.setAttribute('viewBox', '0 0 24 24');
  根.setAttribute('width', String(尺寸));
  根.setAttribute('height', String(尺寸));
  根.setAttribute('fill', 'none');
  根.setAttribute('stroke', 'currentColor');
  根.setAttribute('stroke-width', '1.5');
  根.setAttribute('stroke-linecap', 'round');
  根.setAttribute('stroke-linejoin', 'round');
  根.setAttribute('class', 'kb-icon');
  根.setAttribute('focusable', 'false');
  if (选项.标签) {
    根.setAttribute('role', 'img');
    根.setAttribute('aria-label', 选项.标签);
  } else {
    根.setAttribute('aria-hidden', 'true');
  }
  for (const d of 定义.paths || []) {
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p.setAttribute('d', d);
    根.appendChild(p);
  }
  for (const c of 定义.circles || []) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    node.setAttribute('cx', String(c.cx));
    node.setAttribute('cy', String(c.cy));
    node.setAttribute('r', String(c.r));
    根.appendChild(node);
  }
  return 根;
}
