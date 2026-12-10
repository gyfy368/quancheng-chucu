/*
 * 主入口：装配组件注册表 → 建外壳 → 把 store 的切片分发给各组件。
 * 为什么订阅只在这里做一次：组件只负责渲染，状态变化由这一层统一派发，避免多处订阅互相踩。
 * 第 4 批：忙不忙、现在是什么状态都从 machine.js 推出来，这里不再传任何布尔标志。
 */

import { store } from './state.js';
import * as actions from './actions.js';
import { 当前状态, 是否运行中 } from './machine.js';
import { createAppShell } from './components/appShell.js';
import { createSidebar } from './components/sidebar.js';
import { createMessageList } from './components/messageList.js';
import { createMessage } from './components/message.js';
import { createComposer } from './components/composer.js';
import { createSourceCard } from './components/sourceCard.js';
import { createConditionBar } from './components/conditionBar.js';
import { createStatusBanner } from './components/statusBanner.js';
import { createEmptyState } from './components/emptyState.js';
import { createLibraryNotice } from './components/libraryNotice.js';

// 组件之间不许互相 import，所以工厂只在主入口登记一次，往下传
const 工厂 = {
  message: createMessage,
  emptyState: createEmptyState,
  sourceCard: createSourceCard,
  statusBanner: createStatusBanner,
};

function 聚焦输入() {
  const 输入框 = document.querySelector('.kb-composer__input');
  if (输入框) 输入框.focus();
}

const 提交 = (问题) => {
  actions.提交(问题);
  // 点完示例问题后原按钮会被移除，焦点不接住就会掉到 body 上
  聚焦输入();
};

const 列表 = createMessageList({ 工厂, onPick: 提交, onRetry: (id) => actions.重试(id) });
const 侧栏 = createSidebar({ actions });
const 仪表 = createConditionBar({});
const 输入 = createComposer({
  actions: { 提交, 停止: actions.停止, 输入变化: actions.输入变化 },
});
const 库提示 = createLibraryNotice({
  actions: { 刷新: actions.确认库更新, 忽略: actions.忽略库更新 },
});
const 外壳 = createAppShell({ 侧栏, 列表, 仪表, 输入, 库提示, actions });

document.body.appendChild(外壳.el);

// 界面已经挂上，引导文案该退场了；它留着就说明脚本中途失败过
const 引导 = document.getElementById('kb-boot');
if (引导) 引导.remove();

function 派发(状态) {
  const 本轮状态 = 当前状态(状态.消息, 状态.本次轮次);
  const 运行中 = 是否运行中(状态.消息, 状态.本次轮次);

  外壳.update(状态);
  侧栏.update({
    健康: 状态.健康,
    健康错误: 状态.健康错误,
    健康加载中: 状态.健康加载中,
    本次检索: 状态.本次检索,
    本次提问: 状态.本次提问,
    本次轮次: 状态.本次轮次,
    当前状态: 本轮状态,
    设置: 状态.设置,
  });
  列表.update({
    消息: 状态.消息,
    本次轮次: 状态.本次轮次,
    健康: 状态.健康,
    健康错误: 状态.健康错误,
    健康加载中: 状态.健康加载中,
  });
  仪表.update(状态.仪表);
  输入.update({ 运行中 });
}

store.subscribe(派发);
派发(store.get());

document.addEventListener('keydown', (事件) => {
  if (事件.key !== 'Escape') return;
  const { 侧栏: 侧栏状态, 消息, 本次轮次 } = store.get();
  if (侧栏状态.断点 === '窄' && 侧栏状态.展开) return; // 抽屉开着时 Esc 归抽屉
  if (是否运行中(消息, 本次轮次)) actions.停止();
});

actions.启动();
