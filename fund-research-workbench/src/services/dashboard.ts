import { http } from './http';
import { dataIdentity, unwrap, type DataUser } from './funds';
import type { DataMeta } from './directories';
import type { AlertItem } from '../utils/dashboard';
export interface DashboardData {
  meta?: DataMeta; covered_fund_count: number | null; library_fund_count: number | null;
  active_alert_count: number | null; active_alert_fund_count?: number | null;
  pending_application_count: number | null; latest_alerts: AlertItem[];
  asset_distribution: { asset_type: string; fund_count: number | null; weight: string | null }[];
  benchmarks: { benchmark_id: string; name: string; date: string | null; close: string | null; daily_return: string | null }[];
}
export interface ApplicationItem {
  application_id: string; fund_id: string; applicant_id: string; request_type: 'entry' | 'exit';
  status: 'pending' | 'approved' | 'rejected'; reason: string; due_diligence: string | null;
  created_at: string; decided_at: string | null; decision_comment: string | null;
}
async function checkActor(actor: DataUser, signal?: AbortSignal) {
  const current = await dataIdentity(signal);
  if (current.user_id !== actor.user_id || current.role !== actor.role) throw new Error('数据服务身份已变化，请重新连接');
}
export async function getDashboard(actor: DataUser, signal?: AbortSignal) {
  await checkActor(actor, signal);
  const data = unwrap<DashboardData>((await http.get('/dashboard', { signal, withCredentials: true })).data);
  if (!Array.isArray(data.latest_alerts) || !Array.isArray(data.asset_distribution) || !Array.isArray(data.benchmarks)) throw new Error('首页响应缺少列表字段，请核对接口');
  return data;
}
export async function getApplications(actor: DataUser, params: { page: number; page_size: number; status?: string }, signal?: AbortSignal) {
  await checkActor(actor, signal);
  const data = unwrap<{ items: ApplicationItem[]; total: number; page: number; page_size: number }>((await http.get('/library-applications', { params, signal, withCredentials: true })).data);
  if (!Array.isArray(data.items) || !Number.isSafeInteger(data.total) || data.total < 0 || data.page !== params.page || data.page_size !== params.page_size
    || data.items.some((x) => !x.application_id || !x.fund_id || (actor.role === 'researcher' && x.applicant_id !== actor.user_id) || (params.status && x.status !== params.status))) throw new Error('申请列表的权限范围、状态或分页不一致');
  return data;
}
