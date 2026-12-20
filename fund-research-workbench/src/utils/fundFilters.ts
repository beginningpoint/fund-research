import Decimal from 'decimal.js';
export type FundParams = Record<string, string | number | boolean>;
export type FilterValues = Record<string, string | boolean | null | undefined>;
export function buildFundFilters(values: FilterValues, allowed: Set<string>): FundParams {
  const params: FundParams = {};
  for (const [key, raw] of Object.entries(values)) {
    if (!allowed.has(key) || raw == null || raw === '') continue;
    if (typeof raw === 'boolean') { params[key] = raw; continue; }
    const value = raw.trim();
    if (key === 'in_library') {
      if (!['yes', 'no'].includes(value)) throw new Error('在库筛选值无效');
      params[key] = value === 'yes'; continue;
    }
    if (!value) continue;
    if (key.includes('_size_cny')) {
      const n = new Decimal(value);
      if (!n.isFinite()) throw new Error('请输入有效数字');
      if (n.isNegative()) throw new Error('规模不能小于零');
      params[key] = n.mul('100000000').toFixed(2);
    } else if (/^(min|max)_(return_|management_fee_rate|custody_fee_rate|drawdown)/.test(key)) {
      const n = new Decimal(value);
      if (!n.isFinite()) throw new Error('请输入有效数字');
      if (!key.includes('return_') && n.isNegative()) throw new Error('费率和回撤幅度不能为负数');
      if (key === 'max_drawdown' && n.gt(100)) throw new Error('最大回撤幅度不能超过100%');
      params[key] = n.div(100).toFixed(6);
    } else if (key.endsWith('_age_years')) {
      const n = new Decimal(value);
      if (n.isNegative() || !n.isInteger()) throw new Error('成立年限必须为非负整数');
      params[key] = n.toFixed(0);
    } else params[key] = value;
  }
  for (const key of Object.keys(params).filter((k) => k.startsWith('min_'))) {
    const upper = 'max_' + key.slice(4);
    if (params[upper] !== undefined && new Decimal(String(params[key])).gt(String(params[upper]))) throw new Error('筛选范围的最小值不能大于最大值');
  }
  return params;
}

export function formatFundNumber(value: unknown, kind: 'nav' | 'percent' | 'size' = 'percent'): string {
  if (value == null || value === '') return '—';
  try {
    const n = new Decimal(String(value));
    if (!n.isFinite()) return '—';
    return kind === 'nav' ? n.toFixed(4) : kind === 'size' ? n.div('100000000').toFixed(2) : n.mul(100).toFixed(2) + '%';
  } catch { return '—'; }
}
