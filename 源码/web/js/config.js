/*
 * 运行期常量。
 * 为什么单独一个文件：接口地址、默认设置、示例问题属于"会变但不该散落"的东西，
 * 换端口、换城市、加示例问题都不必翻组件。
 */

export const 接口 = {
  健康: '/api/health',
  检索: '/api/search',
  问答: '/api/ask',
};

export const 默认设置 = {
  top: 8,
  // 空串 = 不传「模型」字段：服务端收到显式模型名就只试这一个，会失去自动回退
  模型: '',
  只检索: false,
  含待核验: false,
};

export const 模型选项 = [
  { 值: '', 标签: 'M4 · 更细', 提示: '约 30–60 秒' },
  { 值: 'minimax/MiniMax-M3', 标签: 'M3 · 快', 提示: '约 5–15 秒' },
];

export const 示例问题 = [
  '下雨天去哪',
  '诸暨新昌周末去哪',
  '预算100以内的午餐',
  '有热度的咖啡馆',
];

/** 与 layout.css 的 media query 必须用同一组数字，改一处要改两处 */
export const 断点 = { 宽: 1024, 窄: 768 };

/** 输入时预览条件用的防抖；top 取 1 只是为了拿条件，不必搬整包条目 */
export const 预览 = { 防抖毫秒: 400, top: 1 };

/** 客户端超时：服务端模型调用自己有 180 秒上限，这里留出余量 */
export const 超时 = { 健康: 15000, 检索: 30000, 问答: 300000 };

/**
 * 渲染策略：条目超过阈值就分批挂载。
 * 阈值以下整批一次渲染完——默认 top=8 走的就是这条路，行为与分批前完全一致。
 */
export const 渲染 = {
  分批: { 阈值: 20, 首批: 8, 每批: 6 },
};

/**
 * 库更新感知：隔多久静默再问一次 /api/health。
 * 为什么是静默：轮询失败、库没变都不许动界面，用户正在看的那一屏不能被打断。
 */
export const 库更新 = { 轮询毫秒: 120000 };

/**
 * 地址栏调试参数：?模型=xxx&top=5&只检索=1&含待核验=1
 * 为什么留这个口子：降级路径要能在真实界面里复现（把模型名改错），
 * 而不是只在控制台里 fetch 一下证明不了界面表现。
 */
export function 读取地址参数(查询串 = window.location.search) {
  const 参数 = new URLSearchParams(查询串);
  const 设置 = {};
  const 模型 = 参数.get('模型') || 参数.get('model');
  if (模型 !== null) 设置.模型 = 模型;
  const top = Number(参数.get('top'));
  if (Number.isFinite(top) && top >= 1) 设置.top = Math.min(20, Math.round(top));
  if (参数.get('只检索') === '1') 设置.只检索 = true;
  if (参数.get('含待核验') === '1') 设置.含待核验 = true;
  return 设置;
}
