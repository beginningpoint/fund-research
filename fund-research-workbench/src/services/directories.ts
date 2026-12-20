import { http } from './http';
import { dataIdentity, unwrap, type DataUser, type FundParams } from './funds';
import type { DirectoryKind } from '../utils/directoryFilters';
import { readDirectoryCapabilities, validateDirectoryPage } from '../utils/directoryContract';

export interface DataMeta {
  data_date?: string | null; as_of_date?: string | null; snapshot_id?: string | null;
  calculation_version?: string | null; data_status?: string | null; missing_fields?: string[];
}
export interface DirectoryRow {
  company_id?: string; manager_id?: string; name: string; full_name?: string | null;
  established_date?: string | null; total_size_cny?: string | null; size_date?: string | null;
  manager_count?: number | null; fund_count?: number | null;
  equity_fund_count?: number | null; fixed_income_fund_count?: number | null;
  equity_average_return?: string | null; fixed_income_average_return?: string | null;
  performance_period?: string | null; period_start?: string | null; period_end?: string | null;
  aggregation_method?: string | null; share_class_policy?: string | null;
  classification_policy?: string | null; weight_date?: string | null;
  career_start_date?: string | null; career_years?: string | null; managed_size_cny?: string | null;
  managed_fund_count?: number | null; education?: string | null; tenure_start_date?: string | null;
  tenure_end_date?: string | null; tenure_annualized_return?: string | null;
  representative_funds?: { fund_id: string; fund_code?: string; fund_name: string }[];
  meta?: DataMeta; metric_windows?: Record<string, unknown>[];
}
export interface DirectoryPage { items: DirectoryRow[]; page: number; page_size: number; total: number; meta?: DataMeta }
export interface DirectoryCapabilities { available: boolean; parameters: Set<string>; sorts: string[]; fundDrilldown: boolean }
export async function directoryCapabilities(kind: DirectoryKind, signal?: AbortSignal): Promise<DirectoryCapabilities> {
  const base = new URL(http.defaults.baseURL || '/api/v1', window.location.origin);
  const { data } = await http.get(new URL('/openapi.json', base).href, { signal, withCredentials: true });
  return readDirectoryCapabilities(data, kind);
}
export async function listDirectory(kind: DirectoryKind, params: FundParams, actor: DataUser, signal?: AbortSignal): Promise<DirectoryPage> {
  const current = await dataIdentity(signal);
  if (current.user_id !== actor.user_id || current.role !== actor.role) throw new Error('数据服务身份已变化，请重新连接后查询');
  const response = await http.get(`/${kind}`, { params, signal, withCredentials: true });
  const page = unwrap<DirectoryPage>(response.data);
  return validateDirectoryPage(page, kind, Number(params.page), Number(params.page_size));
}
