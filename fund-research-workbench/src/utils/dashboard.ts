export interface AlertItem { alert_id: string; fund_id: string; fund_name: string; reason: string; triggered_at: string }
export function showCount(value: unknown): string {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0 ? value.toLocaleString('zh-CN') : '—';
}
export function groupLatestAlerts(items: AlertItem[]) {
  const groups = new Map<string, { fund_id: string; fund_name: string; alerts: AlertItem[] }>();
  const ids = new Set<string>();
  for (const item of items) {
    if (!item?.alert_id || !item.fund_id || !item.fund_name || ids.has(item.alert_id)) continue;
    ids.add(item.alert_id);
    if (!groups.has(item.fund_id)) groups.set(item.fund_id, { fund_id: item.fund_id, fund_name: item.fund_name, alerts: [] });
    groups.get(item.fund_id)!.alerts.push(item);
  }
  const result = [...groups.values()];
  result.forEach((group) => group.alerts.sort((a, b) => (Date.parse(b.triggered_at) || 0) - (Date.parse(a.triggered_at) || 0)));
  return result.sort((a, b) => (Date.parse(b.alerts[0]?.triggered_at) || 0) - (Date.parse(a.alerts[0]?.triggered_at) || 0));
}
export function businessTime(value?: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return '—';
  return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false });
}
