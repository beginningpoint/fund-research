import { useMemo } from 'react';
import { Alert, Card, Col, List, Row, Typography } from 'antd';
import type { EChartsCoreOption } from 'echarts/core';
import type { DashboardData } from '../../services/dashboard';
import { distributionSeries, benchmarkSeries, percentValue } from '../../utils/dashboardCharts';
import { fundTypeNames } from '../../services/fundExport';
import { formatFundNumber } from '../../services/funds';
import { showCount } from '../../utils/dashboard';
import ResearchChart, { type ChartStateProps } from './ResearchChart';

export function AssetDistributionChart({ rows, total, date, ...state }: ChartStateProps & { rows: DashboardData['asset_distribution']; total?: number | null; date?: string | null }) {
  const prepared = useMemo(() => distributionSeries(rows, total), [rows, total]);
  const option = useMemo<EChartsCoreOption | undefined>(() => prepared.items.length ? {
    aria: { enabled: true }, color: ['#245caa', '#5e8ed0', '#32a89d', '#dca54c', '#9681c9', '#a8b5c7'],
    tooltip: { trigger: 'item', renderMode: 'richText', formatter: '{b}: {c}只（{d}%）' },
    legend: { bottom: 0, type: 'scroll' }, series: [{ type: 'pie', radius: ['44%', '68%'], center: ['50%', '44%'], minAngle: 0, stillShowZeroSum: false,
      label: { show: false }, emphasis: { label: { show: true, formatter: '{b}\n{c}只' } },
      data: prepared.items.map((row) => ({ id: row.asset_type, name: fundTypeNames[row.asset_type] || row.asset_type, value: row.count })),
    }],
  } : undefined, [prepared]);
  return <><ResearchChart {...state} option={option} label="备选库在库基金类型只数分布环图" emptyText={prepared.reason} />
    {state.connected && !state.error && !state.loading && <List size="small" dataSource={rows} renderItem={(item) => <List.Item><Typography.Text>{fundTypeNames[item.asset_type] || item.asset_type}</Typography.Text><Typography.Text type="secondary">{showCount(item.fund_count)}只 · 服务端占比 {formatFundNumber(item.weight)}</Typography.Text></List.Item>} />}
    <Typography.Paragraph type="secondary" className="profile-layout-note">数据日期：{date || '—'}。按在库基金只数分布绘图，不是持仓资产配置或金额权重；环图比例来自完整分类只数，未取得完整数量时不绘图。</Typography.Paragraph>
  </>;
}

export function MarketBenchmarkOverview({ rows, ...state }: ChartStateProps & { rows: DashboardData['benchmarks'] }) {
  const series = useMemo(() => benchmarkSeries(rows), [rows]);
  const dates = [...new Set(series.map((row) => row.date))];
  const commonDate = dates.length <= 1;
  const option = useMemo<EChartsCoreOption | undefined>(() => series.length && commonDate ? {
    aria: { enabled: true }, grid: { left: 12, right: 55, top: 20, bottom: 24, containLabel: true },
    tooltip: { trigger: 'axis', renderMode: 'richText', valueFormatter: (value: unknown) => `${String(value)}%` },
    xAxis: { type: 'value', axisLabel: { formatter: '{value}%' }, splitLine: { lineStyle: { color: '#edf1f6' } } },
    yAxis: { type: 'category', inverse: true, data: series.map((row) => row.name) },
    series: [{ type: 'bar', barMaxWidth: 28, data: series.map((row) => ({ value: row.value, itemStyle: { color: row.value! > 0 ? '#ce5252' : row.value! < 0 ? '#249b80' : '#8898ad' } })), label: { show: true, position: 'right', formatter: '{c}%' } }],
  } : undefined, [series, commonDate]);
  return <>
    {state.connected && !state.error && !state.loading && <Row gutter={[12, 12]}>{rows.map((item) => <Col xs={24} sm={12} lg={8} key={item.benchmark_id}><Card size="small" title={item.name} extra={<Typography.Text type="secondary">{item.benchmark_id}</Typography.Text>}>
      <Typography.Text type="secondary">收盘点位</Typography.Text><div className="benchmark-close">{formatFundNumber(item.close, 'nav')}</div>
      <Typography.Text style={{ color: percentValue(item.daily_return) == null ? undefined : percentValue(item.daily_return)! > 0 ? '#ce5252' : percentValue(item.daily_return)! < 0 ? '#249b80' : undefined }}>日涨跌幅 {formatFundNumber(item.daily_return)}</Typography.Text>
      <Typography.Paragraph type="secondary">交易日：{item.date || '—'}</Typography.Paragraph>
    </Card></Col>)}</Row>}
    {!commonDate && <Alert className="section-gap" showIcon type="warning" message="基准交易日期不一致，保留各自快照，不绘制同日涨跌对比。" />}
    <ResearchChart {...state} option={option} label="同日市场基准涨跌幅对比图" height={Math.max(220, Math.min(500, series.length * 48 + 60))} emptyText={!commonDate ? '日期不一致，暂不进行同日比较' : rows.length ? '缺少可核对日期或日涨跌幅' : '暂无市场基准数据'} />
    <Typography.Paragraph type="secondary" className="profile-layout-note">按指数各自ID和日期展示；仅比较同日涨跌幅，不把不同指数点位直接比较，不生成历史曲线或实时行情。</Typography.Paragraph>
  </>;
}
