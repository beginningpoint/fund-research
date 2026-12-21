import Decimal from 'decimal.js';
import type { DashboardData } from '../services/dashboard';
export function distributionSeries(rows: DashboardData['asset_distribution'], total?: number | null) {
  if (!rows.length) return { items: [], reason: total === 0 ? '备选库暂无在库基金' : '暂未返回资产类型分布' };
  if (new Set(rows.map((r) => r.asset_type)).size !== rows.length || rows.some((r) => !r.asset_type || !Number.isSafeInteger(r.fund_count) || Number(r.fund_count) < 0 || r.fund_count == null)) return { items: [], reason: '分类或基金数量不完整，暂不绘制比例图' };
  const sum = rows.reduce((n, row) => n + Number(row.fund_count), 0);
  if (!Number.isSafeInteger(sum) || (total != null && total !== sum)) return { items: [], reason: '分布数量与在库总数不一致，请核对数据口径' };
  if (sum === 0) return { items: [], reason: '当前分类没有可展示的在库基金' };
  return { items: rows.map((row) => ({ asset_type: row.asset_type, count: row.fund_count! })), reason: '' };
}
export function percentValue(value: string | null | undefined): number | null {
  if (value == null || value === '') return null;
  try { const n = new Decimal(value); const result = n.mul(100).toNumber(); return n.isFinite() && Number.isFinite(result) ? result : null; } catch { return null; }
}
export function benchmarkSeries(rows: DashboardData['benchmarks']) {
  return rows.map((row) => ({ id: row.benchmark_id, name: row.name, date: row.date, value: percentValue(row.daily_return) }))
    .filter((row) => row.id && row.name && row.date && row.value != null);
}
