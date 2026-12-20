import type { FundParams, FundRow } from '../services/funds';
import type { ComparisonFund } from '../comparison/selection';
export interface ResearchPortfolio {
  portfolio_id: string; name: string; description: string; created_at: string;
  scope: 'selected' | 'filtered'; members: (ComparisonFund & Partial<FundRow>)[];
  query: FundParams; data_date: string | null; snapshot_id: string | null;
}
type Storage = Pick<globalThis.Storage, 'getItem' | 'setItem' | 'removeItem'>;
const key = (owner: string) => `fund-research.portfolios.v1:${encodeURIComponent(owner)}`;
export function readPortfolios(storage: Storage, owner: string): ResearchPortfolio[] {
  const raw = storage.getItem(key(owner));
  if (!raw) return [];
  let parsed: any;
  try { parsed = JSON.parse(raw); } catch { throw new Error('本机组合记录损坏，请先备份浏览器数据，不会覆盖原记录'); }
  if (parsed.version !== 1 || parsed.owner !== owner || !Array.isArray(parsed.items)
    || parsed.items.some((p: any) => !p?.portfolio_id || typeof p.name !== 'string' || !Array.isArray(p.members)
      || p.members.some((f: any) => !f?.fund_id || !f.fund_name || !f.fund_code))) throw new Error('本机组合记录格式不正确，未覆盖原记录');
  return parsed.items;
}
export function savePortfolio(storage: Storage, owner: string, draft: Omit<ResearchPortfolio, 'portfolio_id' | 'created_at'>): ResearchPortfolio {
  const name = draft.name.trim();
  if (!owner) throw new Error('请先登录');
  if (!name || name.length > 50) throw new Error('组合名称需为1–50个字符');
  if (draft.description.length > 500) throw new Error('组合说明最多500个字符');
  if (!draft.members.length) throw new Error('组合至少需要1只基金');
  if (draft.members.some((f) => !f.fund_id?.trim() || !f.fund_code?.trim() || !f.fund_name?.trim())) throw new Error('成员标识或名称不完整');
  const items = readPortfolios(storage, owner);
  if (items.some((p) => p.name.trim() === name)) throw new Error('已有同名组合，请更换名称');
  const members = Array.from(new Map(draft.members.map((fund) => [fund.fund_id, fund])).values());
  const item: ResearchPortfolio = { ...draft, name, description: draft.description.trim(), members,
    portfolio_id: crypto.randomUUID(), created_at: new Date().toISOString() };
  storage.setItem(key(owner), JSON.stringify({ version: 1, owner, items: [item, ...items] }));
  return item;
}
