import { http } from './http';
import { dataIdentity, unwrap, type DataUser, type FundRow } from './funds';
import type { DataMeta } from './directories';
export interface ProfileFund extends FundRow {
  is_watched?: boolean | null; subscription_status?: string | null; redemption_status?: string | null;
  average_size_4q_cny?: string | null; complexity_reason?: string | null;
  tags?: string[]; company?: { company_id: string; name: string } | null;
}
export interface FundProfile { fund: ProfileFund; meta?: DataMeta; metric_period?: string }
export async function profileIdentity(actor: DataUser, signal?: AbortSignal) {
  const current = await dataIdentity(signal);
  if (current.user_id !== actor.user_id || current.role !== actor.role) throw new Error('数据服务身份已变化，请重新连接');
}
export async function getFundProfile(id: string, actor: DataUser, signal?: AbortSignal): Promise<FundProfile> {
  await profileIdentity(actor, signal);
  const data = unwrap<any>((await http.get(`/funds/${encodeURIComponent(id)}`, { signal, withCredentials: true })).data);
  if (!data.fund || data.fund.fund_id !== id || !data.fund.fund_code || !data.fund.fund_name) throw new Error('基金画像的标识或基本信息不完整');
  // Current backend keeps supplementary fields outside fund; confirmed contract nests them.
  const fund = { ...data.fund };
  for (const key of ['established_date', 'subscription_status', 'redemption_status', 'company', 'managers', 'management_fee_rate', 'custody_fee_rate', 'latest_size_date', 'average_size_4q_cny', 'complexity_reason', 'tags']) {
    if (fund[key] === undefined && data[key] !== undefined) fund[key] = data[key];
  }
  return { fund, meta: data.meta, metric_period: data.metric_period };
}
export async function addWatch(id: string, actor: DataUser) {
  await profileIdentity(actor);
  return unwrap((await http.put(`/watchlist/${encodeURIComponent(id)}`, { note: '' }, { withCredentials: true })).data);
}
export async function applyEntry(id: string, reason: string, due_diligence: string, actor: DataUser) {
  await profileIdentity(actor);
  return unwrap((await http.post('/library-applications', { fund_id: id, request_type: 'entry', reason: reason.trim(), due_diligence: due_diligence.trim() }, { withCredentials: true })).data);
}
export async function exportProfileCore(profile: FundProfile) {
  const { default: ExcelJS } = await import('exceljs');
  const workbook = new ExcelJS.Workbook();
  const sheet = workbook.addWorksheet('核心概览原始字段');
  sheet.columns = [{ header: '字段', width: 30 }, { header: '服务端返回值', width: 85 }];
  Object.entries(profile.fund).forEach(([key, value]) => sheet.addRow([key, value == null ? '—' : typeof value === 'object' ? JSON.stringify(value) : String(value)]));
  const meta = workbook.addWorksheet('数据说明');
  meta.addRows([['范围', '仅当前基金核心概览；四个切面的图表、指标及AI报告尚未包含'], ['数据元信息', JSON.stringify(profile.meta || {})], ['导出时间', new Date().toISOString()], ['空值', '—代表未返回或缺失，不等于0；金额元、收益比例以字段原值保留']]);
  meta.getColumn(1).width = 25; meta.getColumn(2).width = 100;
  const bytes = await workbook.xlsx.writeBuffer();
  const url = URL.createObjectURL(new Blob([bytes as BlobPart], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }));
  const anchor = document.createElement('a'); anchor.href = url; anchor.download = `基金核心概览_${profile.fund.fund_code.replace(/[^\w-]/g, '_')}.xlsx`; anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}
