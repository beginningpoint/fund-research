import { collectFundExport, formatFundNumber, type DataUser, type FundParams, type FundRow } from './funds';

export const fundTypeNames: Record<string, string> = { equity: '股票型', mixed: '混合型', bond: '债券型', index_etf: '指数/ETF', money_market: '货币型', other: '其他' };
export async function exportFundWorkbook(params: FundParams, actor: DataUser, signal: AbortSignal, progress: (n: number, total: number) => void) {
  const { rows, first } = await collectFundExport(params, actor, signal, progress);
  if (signal.aborted) return;
  const { default: ExcelJS } = await import('exceljs');
  const workbook = new ExcelJS.Workbook();
  const sheet = workbook.addWorksheet('基金筛选结果', { views: [{ state: 'frozen', xSplit: 2, ySplit: 1 }] });
  const columns: [string, (f: FundRow) => unknown][] = [
    ['基金代码', (f) => f.fund_code], ['基金名称', (f) => f.fund_name], ['类型', (f) => fundTypeNames[f.fund_type || ''] || '—'],
    ['风险等级', (f) => f.risk_level ?? '—'], ['单位净值', (f) => formatFundNumber(f.unit_nav, 'nav')],
    ['日涨跌幅', (f) => formatFundNumber(f.daily_return)], ['净值日期', (f) => f.nav_date ?? '—'],
    ['最新规模（亿元）', (f) => formatFundNumber(f.latest_size_cny, 'size')], ['规模日期', (f) => f.latest_size_date ?? '—'],
    ...(['1m','3m','6m','1y','3y'] as const).map((p): [string, (f: FundRow) => unknown] => [{ '1m':'近1月收益','3m':'近3月收益','6m':'近6月收益','1y':'近1年收益','3y':'近3年收益' }[p], (f) => formatFundNumber(f[`return_${p}`])]),
    ['最大回撤幅度', (f) => formatFundNumber(f.max_drawdown)], ['评级', (f) => f.rating ?? '—'],
    ['是否在库', (f) => f.in_library == null ? '—' : f.in_library ? '是' : '否'], ['复杂产品', (f) => f.is_complex == null ? '未知' : f.is_complex ? '是' : '否'],
    ['基金公司', (f) => f.company?.name ?? '—'], ['基金经理', (f) => f.managers?.map((m) => m.name).join('、') || '—'],
    ['成立日期', (f) => f.established_date ?? '—'], ['管理费率', (f) => formatFundNumber(f.management_fee_rate)], ['托管费率', (f) => formatFundNumber(f.custody_fee_rate)],
    ['基金ID', (f) => f.fund_id],
  ];
  sheet.columns = columns.map(([header]) => ({ header, width: header === '基金名称' ? 28 : 20 }));
  for (const f of rows) sheet.addRow(columns.map(([, render]) => render(f)));
  sheet.autoFilter = { from: { row: 1, column: 1 }, to: { row: Math.max(1, rows.length + 1), column: columns.length } };
  sheet.getRow(1).font = { bold: true, color: { argb: 'FFFFFFFF' } };
  sheet.getRow(1).fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF245CAA' } };
  const info = workbook.addWorksheet('查询口径');
  info.columns = [{ header: '项目', width: 28 }, { header: '值', width: 100 }];
  info.addRows([
    ['范围', '全部匹配结果；非仅当前页；数值按页面口径作为文本保存以避免精度损失'], ['记录数', rows.length],
    ['导出时间', new Date().toISOString()], ['数据日期', first.meta?.data_date ?? '后端未返回'],
    ['数据快照', first.meta?.snapshot_id ?? '后端未返回；缺少快照版本时无法保证导出期间同量更新可被识别'],
    ['统计周期', first.metric_period ?? params.metric_period ?? '后端快照口径；未返回周期标识'],
    ['统计窗口', JSON.stringify(first.metric_windows ?? [])], ['查询参数', JSON.stringify(params)],
    ['单位', '规模：亿元；收益/费率/回撤：百分数；净值：4位小数；—表示缺失，不等同于0'],
  ]);
  const bytes = await workbook.xlsx.writeBuffer();
  if (signal.aborted) return;
  const url = URL.createObjectURL(new Blob([bytes as BlobPart], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }));
  const a = document.createElement('a'); a.href = url; a.download = `基金筛选结果_${new Date().toISOString().slice(0, 10)}.xlsx`;
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}
