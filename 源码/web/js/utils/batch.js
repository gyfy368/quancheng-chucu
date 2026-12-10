/*
 * 分批渲染计划：条目多的时候不要一次性把整篇塞进 DOM。
 * 为什么：8 条条目已经约 2500px，一次建 20 条以上会让浏览器一次重排整篇，
 * 用户正在读的那一屏会被顶得跳一下。计划本身是纯函数，node 里能直接测。
 */

/** 阈值以下整批一次渲染完——绝大多数提问走这条路，行为与分批前完全一致 */
export const 默认分批 = Object.freeze({ 阈值: 20, 首批: 8, 每批: 6 });

/**
 * 把 0..总数 切成若干批。
 * @param {number} 总数
 * @param {{阈值:number, 首批:number, 每批:number}} 配置
 * @returns {Array<{起:number, 止:number}>} 每批是左闭右开的下标区间
 */
export function 分批计划(总数, 配置 = 默认分批) {
  const n = Math.max(0, Math.floor(Number(总数) || 0));
  if (!n) return [];
  if (n <= 配置.阈值) return [{ 起: 0, 止: n }];

  const 批 = [{ 起: 0, 止: Math.min(配置.首批, n) }];
  let 位置 = 批[0].止;
  while (位置 < n) {
    const 止 = Math.min(位置 + 配置.每批, n);
    批.push({ 起: 位置, 止 });
    位置 = 止;
  }
  return 批;
}

/** 这次要不要分批：给界面和验收用同一个判断，不各写一遍 */
export function 需要分批(总数, 配置 = 默认分批) {
  return (Number(总数) || 0) > 配置.阈值;
}
