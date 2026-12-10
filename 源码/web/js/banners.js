/*
 * 提示条内容：由状态机决定主条，其余数据驱动的提醒折进「另外 N 条提示」。
 * 为什么单独一个文件：主条必须只有一个来源——状态。
 * 以前是「谁优先级高谁当主条」，同一个界面（比如模型没答上）能由两处各推一次，
 * 现在状态说是降级就是降级，数据里那些提醒一律降为次要。
 */

import { 状态 } from './machine.js';
import { 请求错误表达, 模型错误表达 } from './errors.js';
import { 数组 } from './utils/format.js';

/** 重试入口只有一个：四条错误路径挂的都是它 */
function 重试动作(消息, onRetry) {
  return {
    标识: 'retry',
    标签: '重试',
    图标: 'refresh',
    执行: () => onRetry && onRetry(消息.id),
  };
}

function 状态主条(消息, 数据, 重试) {
  const 命中 = 数据.口径.命中;
  switch (消息.状态) {
    case 状态.错误: {
      const 表达 = 请求错误表达(消息.错误代号, 消息.错误, { 毫秒: 消息.错误毫秒 });
      return { ...表达, 动作: [重试] };
    }
    case 状态.已停止:
      return { 级别: 'info', 标题: '已停止', 正文: '这次回答没有生成完。', 动作: [重试] };
    case 状态.降级:
      return { ...模型错误表达(数据.错误, 命中), 动作: [重试] };
    case 状态.只查库:
      return {
        级别: 'info',
        标题: '本次只显示检索结果',
        正文: `只查库开关开着，这次没有调用模型，已列出库里命中的 ${命中} 条。`,
      };
    case 状态.空结果:
      return {
        级别: 'warning',
        标题: '库里没有匹配的条目',
        正文: 数据.提示 || '',
        列表: 数据.建议,
      };
    default:
      return null;
  }
}

/** 数据驱动的提醒：它们不是"发生了什么"，只是补充，永远不当主条（除非没有状态条） */
function 数据提醒(数据) {
  const 条 = [];
  if (数组(数据.引用警告).length) {
    条.push({ 优先级: 22, 级别: 'warning', 标题: '引用核对提醒', 列表: 数据.引用警告 });
  }
  if (数据.外地提示) 条.push({ 优先级: 20, 级别: 'warning', 正文: 数据.外地提示 });
  const 放宽 = [数据.回退说明, 数据.放宽说明].filter(Boolean);
  if (放宽.length) 条.push({ 优先级: 18, 级别: 'warning', 列表: 放宽 });
  return 条;
}

/**
 * @returns {{主: object|null, 次要: Array}} 主条与折进 details 的次要条
 */
export function 提示条列表(消息, 数据, { onRetry } = {}) {
  const 重试 = 重试动作(消息, onRetry);
  const 状态条 = 状态主条(消息, 数据, 重试);
  const 排序 = 数据提醒(数据).sort((a, b) => b.优先级 - a.优先级);
  const 主 = 状态条 || 排序[0] || null;
  const 其余 = 状态条 ? 排序 : 排序.slice(1);
  return { 主, 次要: 其余.map(({ 优先级, ...条 }) => 条) };
}
