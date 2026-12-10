/*
 * 应用外壳：工具条 + 三段式骨架，把子组件摆到位，并负责状态轨的展开 / 折叠 / 抽屉。
 * 为什么它不自己创建子组件：组件注册表在 main.js，组件之间不许互相 import DOM 实现。
 * 第 1 批：顶栏只留标题 + 状态圆点 + 两个控件，层级一眼能读出来。
 */

import { el } from '../dom.js';
import { icon } from '../../assets/icons.js';
import { 模型选项, 断点 } from '../config.js';
import { 数字 } from '../utils/format.js';
import { 设置播报区, 焦点陷阱 } from '../utils/a11y.js';

export function createAppShell(props = {}) {
  const { 侧栏, 列表, 仪表, 输入, 库提示 } = props;
  const 动作 = props.actions || {};
  let 当前展开 = true;
  let 当前只检索 = false;
  let 当前断点 = null;
  let 陷阱 = null;

  const 侧栏按钮 = el('button', {
    type: 'button',
    id: 'kb-sidebar-toggle',
    'data-kb': 'sidebar-toggle',
    class: 'kb-iconbtn kb-toolbar__toggle',
    'aria-label': '展开或收起知识库状态轨',
    'aria-expanded': 'false',
    onclick: () => 动作.设置侧栏 && 动作.设置侧栏({ 展开: !当前展开 }),
  }, icon('menu', { 尺寸: 20 }));

  // 库状态收成一个 6px 圆点：完整文案在 title 里，侧栏「知识库状态」也有同一份
  const 状态点 = el('span', {
    class: 'kb-statusdot',
    id: 'kb-health-chip',
    'data-kb': 'health-chip',
    role: 'img',
  });

  const 模型选择 = el('select', {
    class: 'kb-select',
    id: 'kb-model',
    name: 'model',
    'data-kb': 'model-select',
    'aria-label': '模型',
    title: 模型选项.map((项) => `${项.标签}：${项.提示}`).join('；'),
    onchange: (事件) => 动作.更新设置 && 动作.更新设置({ 模型: 事件.target.value }),
  }, 模型选项.map((项) => el('option', { value: 项.值, text: 项.标签 })));

  const 只查库 = el('button', {
    type: 'button',
    id: 'kb-search-only',
    'data-kb': 'toggle-search-only',
    class: 'kb-toggle',
    'aria-pressed': 'false',
    onclick: () => 动作.更新设置 && 动作.更新设置({ 只检索: !当前只检索 }),
  }, el('span', { class: 'kb-toggle__dot' }), el('span', { text: '只查库' }));

  const 工具条 = el('header', { class: 'kb-toolbar' },
    侧栏按钮,
    el('div', { class: 'kb-toolbar__title' },
      el('span', { class: 'kb-toolbar__name', text: '全城去处大赏' }),
      el('span', { class: 'kb-toolbar__sub', text: '绍兴 · 本地知识库问答' })),
    状态点,
    el('div', { class: 'kb-toolbar__spacer' }),
    el('div', { class: 'kb-toolbar__controls' },
      el('div', { class: 'kb-selectbox' }, 模型选择),
      只查库));

  const 遮罩 = el('div', {
    class: 'kb-scrim',
    onclick: () => 动作.设置侧栏 && 动作.设置侧栏({ 展开: false }),
  });

  const 侧栏容器 = el('aside', {
    class: 'kb-sidebar',
    id: 'kb-sidebar',
    'data-kb': 'sidebar',
    'aria-label': '知识库状态轨',
  }, 侧栏.el);
  const 线程 = el('div', {
    class: 'kb-thread',
    id: 'kb-thread',
    'data-kb': 'thread',
    tabindex: '0',
    role: 'region',
    'aria-label': '对话记录',
  }, 列表.el);
  const 坞 = el('div', { class: 'kb-dock', 'data-kb': 'dock' },
    el('div', { class: 'kb-dock__inner' }, 仪表.el, 输入.el));
  const 主体 = el('div', { class: 'kb-body' }, 侧栏容器,
    el('main', { class: 'kb-main' }, 线程, 坞, 库提示 ? 库提示.el : null), 遮罩);
  const 播报区 = el('div', { class: 'kb-sr-only', 'aria-live': 'polite', 'aria-atomic': 'true' });
  const 根 = el('div', { class: 'kb-app' }, 工具条, 主体, 播报区);

  设置播报区(播报区);

  const 宽 = window.matchMedia(`(min-width: ${断点.宽}px)`);
  const 窄 = window.matchMedia(`(max-width: ${断点.窄 - 1}px)`);

  function 同步断点() {
    const 模式 = 宽.matches ? '宽' : (窄.matches ? '窄' : '中');
    if (模式 === 当前断点) return;
    当前断点 = 模式;
    // 换档时回到该档的默认形态：宽屏常驻，中屏收起，窄屏抽屉关闭
    if (动作.设置侧栏) 动作.设置侧栏({ 断点: 模式, 展开: 模式 === '宽' });
  }

  宽.addEventListener('change', 同步断点);
  窄.addEventListener('change', 同步断点);
  同步断点();

  function 渲染状态点(状态) {
    const { 健康, 健康错误, 健康加载中 } = 状态;
    let 文案 = '正在连接服务…';
    let 级别 = 'muted';
    let 详情 = '';
    if (!健康加载中) {
      if (健康错误 || !健康 || 健康.status !== 'ok') {
        文案 = '库状态未知';
        级别 = 'danger';
        详情 = 健康错误 || (健康 && 健康.错误) || '接口没有返回';
      } else {
        const 凭据可用 = 健康.模型凭据 === '可用';
        文案 = `库内 ${数字(健康.条目总数)} 条 · ${凭据可用 ? '模型可用' : '模型凭据不可用'}`;
        级别 = 凭据可用 ? 'celadon' : 'warning';
        详情 = `另有 ${数字(健康.待核验条目数)} 条待核验；${数字(健康.有热度数字的条目数)} 条有可核热度数字`;
      }
    }
    状态点.className = `kb-statusdot kb-statusdot--${级别}`;
    状态点.title = 详情 ? `${文案}；${详情}` : 文案;
    状态点.setAttribute('aria-label', 文案);
  }

  /**
   * 地址栏带 ?模型=xxx 做降级测试时，xxx 往往不在选项里。
   * 直接给 select.value 赋一个不存在的值，浏览器会把整个下拉清成空白——
   * 这时临时补一枚「当前模型（不可用）」并选中它，控件才看得出自己在什么状态。
   */
  function 同步模型(值) {
    const 目标 = 值 || '';
    const 存在 = 模型选项.some((项) => 项.值 === 目标);
    let 临时 = 模型选择.querySelector('option[data-kb-temp]');
    if (!存在) {
      if (!临时) {
        临时 = el('option', { 'data-kb-temp': 'true' });
        模型选择.appendChild(临时);
      }
      临时.value = 目标;
      临时.textContent = '当前模型（不可用）';
      临时.title = 目标;
    } else if (临时) {
      临时.remove();
    }
    if (模型选择.value !== 目标) 模型选择.value = 目标;
  }

  function 渲染(状态 = {}) {
    const 侧栏状态 = 状态.侧栏 || { 断点: '宽', 展开: true };
    const 设置 = 状态.设置 || {};
    当前展开 = Boolean(侧栏状态.展开);
    当前只检索 = Boolean(设置.只检索);

    侧栏容器.classList.toggle('is-open', 当前展开);
    侧栏容器.inert = !当前展开;
    侧栏按钮.setAttribute('aria-expanded', 当前展开 ? 'true' : 'false');
    侧栏按钮.hidden = 侧栏状态.断点 === '宽';

    const 抽屉开着 = 侧栏状态.断点 === '窄' && 当前展开;
    遮罩.classList.toggle('is-open', 抽屉开着);
    if (抽屉开着 && !陷阱) {
      陷阱 = 焦点陷阱(侧栏容器, {
        onEscape: () => 动作.设置侧栏 && 动作.设置侧栏({ 展开: false }),
      });
    } else if (!抽屉开着 && 陷阱) {
      陷阱();
      陷阱 = null;
    }

    同步模型(设置.模型);
    只查库.setAttribute('aria-pressed', 当前只检索 ? 'true' : 'false');
    渲染状态点(状态);
    if (库提示) 库提示.update(状态.库更新 || null);
  }

  渲染(props.状态);

  return {
    el: 根,
    update(数据) {
      渲染(数据 || {});
    },
    destroy() {
      宽.removeEventListener('change', 同步断点);
      窄.removeEventListener('change', 同步断点);
      if (陷阱) 陷阱();
      陷阱 = null;
      根.remove();
    },
  };
}
