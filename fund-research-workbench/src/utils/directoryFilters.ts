import Decimal from 'decimal.js';
import type { FilterValues, FundParams } from './fundFilters';

export type DirectoryKind = 'companies' | 'managers';
export interface DirectoryFilter { key: string; label: string; kind: 'text' | 'size' | 'integer' | 'years' | 'percent' | 'period' }
const ranges = (key: string, label: string, kind: DirectoryFilter['kind']): DirectoryFilter[] => [
  { key: `min_${key}`, label: `${label}下限`, kind }, { key: `max_${key}`, label: `${label}上限`, kind },
];
export const directoryFilters: Record<DirectoryKind, DirectoryFilter[]> = {
  companies: [
    { key: 'keyword', label: '公司名称', kind: 'text' },
    ...ranges('size_cny', '管理规模（亿元）', 'size'), ...ranges('age_years', '成立年限（年）', 'integer'),
    ...ranges('manager_count', '基金经理数', 'integer'), ...ranges('fund_count', '旗下基金数', 'integer'),
    ...ranges('equity_average_return', '权益平均收益（%）', 'percent'), ...ranges('fixed_income_average_return', '固收平均收益（%）', 'percent'),
    { key: 'performance_period', label: '平均表现周期', kind: 'period' },
  ],
  managers: [
    { key: 'keyword', label: '经理姓名', kind: 'text' }, { key: 'education', label: '学历', kind: 'text' },
    ...ranges('career_years', '从业年限（年）', 'years'), ...ranges('managed_size_cny', '在管规模（亿元）', 'size'),
    ...ranges('managed_fund_count', '管理基金数', 'integer'), ...ranges('tenure_annualized_return', '任职年化回报（%）', 'percent'),
    { key: 'representative_fund_keyword', label: '代表作代码 / 名称', kind: 'text' },
  ],
};
export function buildDirectoryFilters(kind: DirectoryKind, values: FilterValues, allowed: Set<string>): FundParams {
  const result: FundParams = {};
  for (const spec of directoryFilters[kind]) {
    const raw = values[spec.key];
    if (!allowed.has(spec.key) || raw == null || raw === '') continue;
    if (typeof raw !== 'string') throw new Error(`${spec.label}格式不正确`);
    const value = raw.trim();
    if (!value) continue;
    if (spec.kind === 'text') result[spec.key] = value;
    else if (spec.kind === 'period') {
      if (!['1y', '3y'].includes(value)) throw new Error('统计周期无效');
      result[spec.key] = value;
    } else {
      let n: Decimal;
      try { n = new Decimal(value); } catch { throw new Error(`${spec.label}请输入有效数字`); }
      if (!n.isFinite()) throw new Error(`${spec.label}请输入有限数值`);
      if (spec.kind !== 'percent' && n.isNegative()) throw new Error(`${spec.label}不能为负数`);
      if (spec.kind === 'integer' && (!n.isInteger() || n.gt(Number.MAX_SAFE_INTEGER))) throw new Error(`${spec.label}须为安全范围内的非负整数`);
      result[spec.key] = spec.kind === 'size' ? n.mul('100000000').toFixed(2)
        : spec.kind === 'percent' ? n.div(100).toFixed(6) : spec.kind === 'integer' ? n.toFixed(0) : n.toFixed(6);
    }
  }
  for (const key of Object.keys(result).filter((k) => k.startsWith('min_'))) {
    const upper = `max_${key.slice(4)}`;
    if (result[upper] != null && new Decimal(String(result[key])).gt(String(result[upper]))) throw new Error('筛选下限不能大于上限');
  }
  return result;
}
export function relatedFundsUrl(kind: DirectoryKind, id: string): string {
  if (!id.trim()) throw new Error('缺少稳定标识，无法查看关联基金');
  return `/funds?${new URLSearchParams({ [kind === 'companies' ? 'company_id' : 'manager_id']: id })}`;
}
