/*
 * 动作层：唯一能改 store 的地方。
 * 为什么单独一层：规范 §1 要求 state.js 是唯一数据源、组件只渲染；
 * 把"先 search 再 ask、降级、重试、停止"这套时序收在这里，组件只管把用户动作交过来。
 * 第 4 批：状态怎么走一律问 machine.js 的转移表，这里不再自己判断"现在算什么状态"；
 * 重试与提交都从同一张表出发，所以重试后不可能残留上一轮的结果、计数或错误。
 */

import { store, 新消息id } from './state.js';
import * as 接口 from './api.js';
import { 预览, 读取地址参数, 库更新 } from './config.js';
import { 数组 } from './utils/format.js';
import { 播报 } from './utils/a11y.js';
import { 状态, 事件, 转移, 已知模式, 当前状态, 允许提交 } from './machine.js';
import { 请求错误表达 } from './errors.js';
import { 库快照, 库有更新 } from './library.js';

let 当前控制器 = null;
let 预览定时器 = null;
let 预览控制器 = null;
let 轮询定时器 = null;

function 改消息(id, 补丁) {
  store.update((快照) => ({
    ...快照,
    消息: 快照.消息.map((m) => (m.id === id ? { ...m, ...补丁 } : m)),
  }));
}

function 取消息(id) {
  return store.get().消息.find((m) => m.id === id);
}

/** 状态转移的唯一入口：表里没有这条边就原地不动，不许硬闯 */
function 改状态(id, 事件名, 载荷) {
  const 消息 = 取消息(id);
  if (!消息) return null;
  const 目标 = 转移(消息.状态, 事件名, 载荷);
  if (!目标) return null;
  改消息(id, { 状态: 目标 });
  return 目标;
}

/** 失败：先把原始报错收进消息（只进技术细节），再走转移表 */
function 记失败(id, 代号, 原始, 毫秒) {
  改消息(id, { 错误代号: 代号 || 'http', 错误: String(原始 || ''), 错误毫秒: 毫秒 || 0 });
  return 改状态(id, 事件.失败);
}

function 完成播报(状态值, 回答) {
  if (状态值 === 状态.已作答) return '回答完成';
  if (状态值 === 状态.只查库) return '检索结果已列出';
  if (状态值 === 状态.降级) return '模型没答上，已改为只显示检索结果';
  if (状态值 === 状态.空结果) return '库里没有匹配的条目';
  return '';
}

export function 更新设置(补丁) {
  store.update((快照) => ({ ...快照, 设置: { ...快照.设置, ...补丁 } }));
}

export function 设置侧栏(补丁) {
  store.update((快照) => ({ ...快照, 侧栏: { ...快照.侧栏, ...补丁 } }));
}

/* —— 库状态与库更新 —— */

export async function 刷新健康() {
  store.set({ 健康加载中: true, 健康错误: '' });
  try {
    const 健康 = await 接口.取健康();
    const 补丁 = { 健康, 健康加载中: false, 健康错误: '' };
    if (!store.get().库基线) 补丁.库基线 = 库快照(健康);
    store.set(补丁);
  } catch (e) {
    store.set({ 健康: null, 健康错误: e.message, 健康加载中: false });
  }
}

/**
 * 静默轮询：只写 库更新，绝不动 健康 / 健康错误 / 健康加载中。
 * 为什么：轮询一旦改写健康，侧栏会整块重绘，用户正在展开的折叠区会被合上——
 * "库有新内容"这种小事不该打断正在进行的对话。
 */
export async function 检查库更新() {
  try {
    const 健康 = await 接口.取健康();
    const 基线 = store.get().库基线;
    if (!基线) {
      store.set({ 库基线: 库快照(健康) });
      return;
    }
    if (库有更新(基线, 健康)) {
      store.set({ 库更新: { 旧: 基线, 新: 库快照(健康) } });
    }
  } catch (e) {
    // 轮询失败不打扰用户：侧栏仍然显示上一次读到的库状态
  }
}

/** 提示条上的「刷新」：重新读库状态、把新读数记成基线、收起提示 */
export async function 确认库更新() {
  try {
    const 健康 = await 接口.取健康();
    store.set({
      健康,
      健康错误: '',
      健康加载中: false,
      库基线: 库快照(健康),
      库更新: null,
    });
    播报('库状态已更新');
  } catch (e) {
    播报('库状态刷新失败，稍后再试');
  }
}

/** 提示条上的「忽略」：记下新读数当基线，但不去动界面上的库状态 */
export function 忽略库更新() {
  const 更新 = store.get().库更新;
  if (!更新) return;
  store.set({ 库基线: 更新.新, 库更新: null });
}

function 可见时检查() {
  if (document.visibilityState === 'visible') 检查库更新();
}

export function 启动库更新轮询() {
  停止库更新轮询();
  轮询定时器 = window.setInterval(检查库更新, 库更新.轮询毫秒);
  document.addEventListener('visibilitychange', 可见时检查);
}

export function 停止库更新轮询() {
  if (轮询定时器) window.clearInterval(轮询定时器);
  轮询定时器 = null;
  document.removeEventListener('visibilitychange', 可见时检查);
}

export function 启动() {
  更新设置(读取地址参数());
  刷新健康();
  启动库更新轮询();
}

/* —— 一轮问答 —— */

async function 跑流程(id) {
  const 消息 = 取消息(id);
  if (!消息) return;
  const 提问 = 消息.提问;
  const { top, 含待核验, 只检索, 模型 } = store.get().设置;
  const 控制器 = new AbortController();
  当前控制器 = 控制器;

  try {
    const 检索结果 = await 接口.检索({ 问题: 提问, top, 含待核验, 信号: 控制器.signal });
    改消息(id, { 检索: 检索结果 });
    // 同一个对象同时进消息和本次检索：正文与侧栏读的是同一份，不各自存副本
    store.set({
      本次检索: 检索结果,
      本次轮次: id,
      仪表: { 来源: '提问', 条件: 检索结果.条件 || null, 提问 },
    });

    const 命中 = 数组(检索结果.条目).length;
    const 下一状态 = 改状态(id, 事件.检索完成, { 命中, 只检索 });
    if (下一状态 === 状态.只查库) {
      // 只查库开关开着：检索结果已经就是最终答案，再调一次 /api/ask 只会白等一轮
      播报(`只查库：已列出 ${命中} 条`);
      return;
    }
    播报(下一状态 === 状态.作答中 ? `已检索到 ${命中} 条，正在让模型作答…` : '库里没有匹配的条目');

    const 回答 = await 接口.问答({ 问题: 提问, top, 只检索, 含待核验, 模型, 信号: 控制器.signal });
    改消息(id, { 回答 });
    // 答案回来后整份换掉：正文读 消息.回答、侧栏读 本次检索，仍是同一个对象
    store.set({ 本次检索: 回答 });

    if (已知模式.includes(回答.模式)) {
      const 终 = 改状态(id, 事件.问答完成, { 模式: 回答.模式, 有错误: Boolean(回答.错误) });
      const 话 = 完成播报(终, 回答);
      if (话) 播报(话);
    } else {
      // 认不出的模式不许猜成"答完了"，按读不懂处理
      记失败(id, 'parse', `接口返回的模式无法识别：${String(回答.模式)}`);
      播报('这次没问成：服务返回的内容读不懂');
    }
  } catch (e) {
    if (e.代号 === 'abort') {
      改状态(id, 事件.停止);
      播报('已停止');
    } else {
      const 终 = 记失败(id, e.代号, e.message, e.毫秒);
      if (终 === 状态.错误) {
        const 表达 = 请求错误表达(e.代号, e.message, { 毫秒: e.毫秒 });
        播报(`这次没问成：${表达.标题}`);
      }
    }
  } finally {
    当前控制器 = null;
  }
}

/** 新一轮开始前把这条消息上的旧结果、旧错误清干净——重试不残留靠的就是这一步 */
function 清空本轮(补丁) {
  return { 检索: null, 回答: null, 错误: '', 错误代号: '', 错误毫秒: 0, 开始: Date.now(), ...补丁 };
}

export async function 提交(原文) {
  const 文本 = (原文 || '').trim();
  const 快照 = store.get();
  if (!文本 || !允许提交(快照.消息, 快照.本次轮次)) return;

  const 目标 = 转移(当前状态(快照.消息, 快照.本次轮次), 事件.提交);
  if (!目标) return;

  const 用户 = { id: 新消息id(), 角色: '用户', 文本 };
  const 助手 = {
    id: 新消息id(),
    角色: '助手',
    提问: 文本,
    状态: 目标,
    ...清空本轮({}),
  };
  // 上一轮的检索结果必须清掉：否则新问题还在检索中时，侧栏仍挂着上一轮的 8 条，
  // 同屏两个数字分属两轮提问，用户看到的就是"正文 0 条、侧栏 8 条"
  store.set({
    消息: [...快照.消息, 用户, 助手],
    本次检索: null,
    本次提问: 文本,
    本次轮次: 助手.id,
    仪表: { 来源: '无', 条件: null, 提问: 文本 },
  });
  播报('正在从知识库检索…');
  await 跑流程(助手.id);
}

export async function 重试(id) {
  const 快照 = store.get();
  if (!允许提交(快照.消息, 快照.本次轮次)) return;
  const 消息 = 取消息(id);
  if (!消息 || !消息.提问) return;
  const 目标 = 转移(消息.状态, 事件.重试);
  if (!目标) return;

  // 重试同理：这条消息的旧结果、旧计数、旧错误全部作废
  改消息(id, 清空本轮({ 状态: 目标 }));
  store.set({
    本次检索: null,
    本次提问: 消息.提问,
    本次轮次: id,
    仪表: { 来源: '无', 条件: null, 提问: 消息.提问 },
  });
  播报('正在重新检索…');
  await 跑流程(id);
}

export function 停止() {
  if (当前控制器) 当前控制器.abort();
}

/**
 * 输入变化时预览条件。只为让仪表条活起来，不是检索结果；
 * 预览失败不打扰用户，仪表条保持上一次读数。
 */
export function 输入变化(原文) {
  window.clearTimeout(预览定时器);
  if (预览控制器) 预览控制器.abort();
  const 值 = (原文 || '').trim();

  if (!值) {
    const 本次 = store.get().本次检索;
    store.set({
      仪表: {
        来源: 本次 ? '提问' : '无',
        条件: 本次 ? (本次.条件 || null) : null,
        提问: 本次 ? (本次.问题 || '') : '',
      },
    });
    return;
  }

  预览定时器 = window.setTimeout(async () => {
    const 控制器 = new AbortController();
    预览控制器 = 控制器;
    try {
      const 结果 = await 接口.检索({
        问题: 值,
        top: 预览.top,
        含待核验: store.get().设置.含待核验,
        信号: 控制器.signal,
      });
      if (预览控制器 !== 控制器) return;
      store.set({ 仪表: { 来源: '预览', 条件: 结果.条件 || null, 提问: 值 } });
    } catch (e) {
      // 预览是锦上添花，失败就静默
    }
  }, 预览.防抖毫秒);
}
