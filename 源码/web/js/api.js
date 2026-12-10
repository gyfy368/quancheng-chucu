/*
 * 网络层：只有这里能 fetch。
 * 为什么：规范 §1 要求组件不直接联网；把超时、取消、错误归一化收在这里，
 * 上层只需要区分"用户停了 / 超时了 / 连不上 / 服务报错"四种情况。
 */

import { 接口, 超时 } from './config.js';

function 造错误(代号, 消息, 附加) {
  return Object.assign(new Error(消息), { 代号 }, 附加 || {});
}

/** 把用户取消和超时合成一个信号：两者要能被上层区分开 */
function 组合信号(外部信号, 毫秒) {
  const 控制器 = new AbortController();
  const 定时器 = setTimeout(() => 控制器.abort(new DOMException('超时', 'TimeoutError')), 毫秒);
  const 转发 = () => 控制器.abort(外部信号.reason);
  if (外部信号) {
    if (外部信号.aborted) 转发();
    else 外部信号.addEventListener('abort', 转发, { once: true });
  }
  return {
    信号: 控制器.signal,
    释放() {
      clearTimeout(定时器);
      if (外部信号) 外部信号.removeEventListener('abort', 转发);
    },
  };
}

async function 请求(地址, 选项, 超时毫秒, 外部信号) {
  const { 信号, 释放 } = 组合信号(外部信号, 超时毫秒);
  let 响应;
  try {
    响应 = await fetch(地址, { ...选项, signal: 信号, headers: { Accept: 'application/json', ...(选项.headers || {}) } });
  } catch (e) {
    if (外部信号 && 外部信号.aborted) throw 造错误('abort', '已停止');
    if (信号.reason && 信号.reason.name === 'TimeoutError') {
      // 把等了多久一起带上：错误文案里的秒数必须来自真实配置，不许在组件里另写一个数字
      throw 造错误('timeout', '本机服务响应超时', { 毫秒: 超时毫秒 });
    }
    throw 造错误('network', '连不上本机服务，确认 服务\\server.py 还在跑');
  } finally {
    释放();
  }

  let 数据 = null;
  try {
    数据 = await 响应.json();
  } catch (e) {
    数据 = null;
  }
  if (!响应.ok) throw 造错误('http', (数据 && 数据.错误) || `服务返回 HTTP ${响应.status}`);
  if (数据 === null) throw 造错误('parse', '服务返回的不是 JSON');
  return 数据;
}

export function 取健康({ 信号 } = {}) {
  return 请求(接口.健康, { method: 'GET' }, 超时.健康, 信号);
}

export function 检索({ 问题, top, 含待核验, 信号 }) {
  const 参数 = new URLSearchParams({ q: 问题, top: String(top) });
  if (含待核验) 参数.set('含待核验', '1');
  return 请求(`${接口.检索}?${参数.toString()}`, { method: 'GET' }, 超时.检索, 信号);
}

export function 问答({ 问题, top, 只检索, 城市, 含待核验, 模型, 信号 }) {
  const 体 = { 问题, top, 只检索: Boolean(只检索), 含待核验: Boolean(含待核验) };
  if (城市) 体.城市 = 城市;
  if (模型) 体.模型 = 模型;
  return 请求(接口.问答, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(体),
  }, 超时.问答, 信号);
}
