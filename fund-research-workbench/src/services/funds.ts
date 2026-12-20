import axios from 'axios';
export { buildFundFilters, formatFundNumber } from '../utils/fundFilters';
import { http } from './http';

export interface DataUser { user_id: string; display_name: string; role: 'researcher' | 'admin' }
export interface FundRow {
  fund_id: string; fund_code: string; fund_name: string; fund_type: string | null;
  risk_level?: string | null; nav_date?: string | null; latest_size_date?: string | null;
  unit_nav?: string | null; daily_return?: string | null; latest_size_cny?: string | null;
  return_1m?: string | null; return_3m?: string | null; return_6m?: string | null;
  return_1y?: string | null; return_3y?: string | null; max_drawdown?: string | null;
  management_fee_rate?: string | null; custody_fee_rate?: string | null;
  established_date?: string | null; rating?: string | null;
  in_library: boolean; is_complex: boolean | null;
  company?: { company_id: string; name: string } | null;
  managers?: { manager_id: string; name: string }[];
}
export interface FundPage {
  items: FundRow[]; page: number; page_size: number; total: number;
  meta?: { data_date?: string | null; as_of_date?: string | null; snapshot_id?: string | null; data_status?: string; missing_fields?: string[] };
  metric_period?: string;
  metric_windows?: { period_key: string; period_start: string | null; period_end: string | null }[];
}
export type FundParams = Record<string, string | number | boolean>;
export type FilterValues = Record<string, string | boolean | null | undefined>;
interface Envelope<T> { code: string; message: string; data: T; trace_id?: string }
export interface FundCapabilities { parameters: Set<string>; sorts: string[] }

export function unwrap<T>(body: Envelope<T>): T {
  if (!body || body.code !== 'OK' || body.data == null) throw new Error(body?.message || '数据服务返回格式不正确');
  return body.data;
}
export function errorText(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const response = error.response?.data;
    return response?.message ? `${response.message}${response.trace_id ? `（追踪号：${response.trace_id}）` : ''}`
      : error.response?.status === 401 ? '数据服务会话已失效，请重新连接。'
      : '暂时无法连接数据服务，请确认后端已启动。';
  }
  return error instanceof Error ? error.message : '请求失败，请重试';
}
export async function dataIdentity(signal?: AbortSignal): Promise<DataUser> {
  return unwrap((await http.get<Envelope<DataUser>>('/auth/me', { signal, withCredentials: true })).data);
}
export async function connectData(username: string, password: string): Promise<DataUser> {
  return unwrap((await http.post<Envelope<DataUser>>('/auth/login', { username: username.trim(), password }, { withCredentials: true })).data);
}
export async function fundCapabilities(signal?: AbortSignal): Promise<FundCapabilities> {
  // The public OpenAPI document belongs to the same server as VITE_API_BASE_URL.
  const base = new URL(http.defaults.baseURL || '/api/v1', window.location.origin);
  const { data } = await http.get(new URL('/openapi.json', base).href, { signal, withCredentials: true });
  const operation = data?.paths?.['/funds']?.get || data?.paths?.['/api/v1/funds']?.get;
  const definitions = operation?.parameters;
  if (!Array.isArray(definitions)) throw new Error('数据服务未公开基金查询参数，请与后端确认接口文档。');
  const resolve = (p: any): any => p?.$ref ? p.$ref.replace(/^#\//, '').split('/').reduce((x: any, k: string) => x?.[k], data) : p;
  const parameters = definitions.map(resolve);
  const sorts = resolve(parameters.find((p: any) => p?.name === 'sort_by')?.schema)?.enum;
  if (!Array.isArray(sorts) || !sorts.length) throw new Error('数据服务未声明可排序字段，请与后端确认。');
  return { parameters: new Set(parameters.map((p: any) => p?.name).filter(Boolean)), sorts };
}

export async function listFunds(params: FundParams, actor: DataUser, signal?: AbortSignal): Promise<FundPage> {
  const current = await dataIdentity(signal);
  if (current.user_id !== actor.user_id || current.role !== actor.role) throw new Error('数据服务身份已变化，请重新连接后查询');
  const page = unwrap((await http.get<Envelope<FundPage>>('/funds', { params, signal, withCredentials: true })).data);
  if (!Array.isArray(page.items) || !Number.isSafeInteger(page.total) || page.total < 0 || page.items.some((f) => !f.fund_id || !f.fund_code || !f.fund_name)) throw new Error('基金列表响应字段不完整，请核对接口');
  return page;
}

export async function collectFundExport(params: FundParams, actor: DataUser, signal: AbortSignal, progress: (n: number, total: number) => void) {
  const rows: FundRow[] = []; const ids = new Set<string>();
  let total = 0; let metadata = ''; let first: FundPage | undefined;
  for (let pageNumber = 1; ; pageNumber++) {
    const page = await listFunds({ ...params, page: pageNumber, page_size: 100 }, actor, signal);
    const stamp = JSON.stringify([page.meta?.snapshot_id, page.meta?.data_date, page.meta?.as_of_date, page.metric_period]);
    if (!first) { first = page; total = page.total; metadata = stamp; }
    if (page.total !== total || stamp !== metadata) throw new Error('导出期间数据已更新，请重新查询后导出');
    if (page.page !== pageNumber) throw new Error('数据服务未正确返回导出页码');
    for (const fund of page.items) {
      if (ids.has(fund.fund_id)) throw new Error('导出发现重复记录，请重新查询');
      ids.add(fund.fund_id); rows.push(fund);
    }
    if (rows.length > total) throw new Error('导出数量与总数不一致');
    progress(rows.length, total);
    if (rows.length === total) return { rows, first };
    if (!page.items.length || pageNumber >= 10000) throw new Error('数据服务未返回完整筛选结果，已停止导出');
  }
}
