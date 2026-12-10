/*
 * 复制到剪贴板。
 * 为什么单独一个文件：条目卡和侧栏都要用；剪贴板 API 在非安全上下文里会抛错，
 * 兜底写法只该有一份。
 */

import { el } from '../dom.js';

export async function 复制到剪贴板(内容) {
  try {
    await navigator.clipboard.writeText(内容);
    return true;
  } catch (e) {
    const 临时 = el('textarea', { style: { position: 'fixed', opacity: '0', pointerEvents: 'none' } });
    临时.value = 内容;
    document.body.appendChild(临时);
    临时.select();
    let 成功 = false;
    try {
      成功 = document.execCommand('copy');
    } catch (err) {
      成功 = false;
    }
    临时.remove();
    return 成功;
  }
}
