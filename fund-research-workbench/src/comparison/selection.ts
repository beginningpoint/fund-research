export interface ComparisonFund { fund_id: string; fund_code: string; fund_name: string }
export function addComparison(items: ComparisonFund[], fund: ComparisonFund): ComparisonFund[] {
  if (![fund.fund_id, fund.fund_code, fund.fund_name].every((v) => typeof v === 'string' && v.trim())) throw new Error('基金信息不完整，不能加入对比');
  if (items.some((item) => item.fund_id === fund.fund_id)) return items;
  if (items.length >= 4) throw new Error('最多选择4只基金，请先移除一只');
  return [...items, { fund_id: fund.fund_id, fund_code: fund.fund_code, fund_name: fund.fund_name }];
}
export const canCompare = (items: ComparisonFund[]) => items.length >= 2 && items.length <= 4 && new Set(items.map((f) => f.fund_id)).size === items.length;
