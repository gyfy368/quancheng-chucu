/*
 * 检索口径：侧栏「本次检索」与正文条目区共用的唯一一份计数实现。
 * 为什么单独一个文件：第 2 批要求这两个地方的数字必须来自同一份状态、同一次检索结果。
 * 只要两边各写一遍 `结果.条目.length`，迟早有一边改成 `候选总数`、另一边还在数数组，
 * 同屏两个数字就开始对不上。计数只有这一处，侧栏和正文都从这里取。
 */

import { 数组, 文本 } from './utils/format.js';

function 取数(值) {
  const n = Number(值);
  return Number.isFinite(n) ? n : null;
}

/**
 * 把一次检索结果（/api/search 或 /api/ask 的响应）归一成统一口径。
 * 命中一律数条目数组本身，不信任何"条数"字段——接口没有这个字段，也不许前端自己拼一个。
 * @param {object|null} 结果
 * @returns {{问题: string, 条目: Array, 命中: number, 候选: number|null, 库内: number|null, 条件: object|null, 过滤说明: Array}}
 */
export function 检索口径(结果) {
  const 条目 = 数组(结果 && 结果.条目);
  return {
    问题: 文本(结果 && 结果.问题, ''),
    条目,
    命中: 条目.length,
    候选: 取数(结果 && 结果.候选总数),
    库内: 取数(结果 && 结果.库内条目数),
    条件: (结果 && 结果.条件) || null,
    过滤说明: 数组(结果 && 结果.过滤说明),
  };
}

/** 计数怎么写成字：取不到就是「未知」，不写 0，也不推断 */
export function 计数文本(值) {
  return 值 === null ? '未知' : `${值} 条`;
}
