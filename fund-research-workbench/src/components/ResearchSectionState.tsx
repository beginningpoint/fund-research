import { useState, type ReactNode } from 'react';
import { Alert, Button, Card, Collapse, Descriptions, Empty, Select, Skeleton, Space, Typography } from 'antd';
import type { ResearchDataStatus } from '../utils/researchDataState';

const copy: Record<Exclude<ResearchDataStatus, 'ready'>, { title: string; description: string }> = {
  pending: { title: '数据尚未接入', description: '当前仅展示界面位置，尚未发起本切面的数据查询；不能据此判断是否有持仓或公告。' },
  loading: { title: '正在加载数据', description: '加载完成前不显示零值、旧基金数据或空结果结论。' },
  error: { title: '数据加载失败', description: '请求失败不代表没有数据。真实接口接入后可重试，并保留服务端错误信息及追踪号。' },
  insufficient: { title: '数据不足，暂无法展示完整指标', description: '基金历史区间或有效样本不足。仅展示后续服务端确认可用的数据，不把不足一年或三年的收益冒充完整周期。' },
  missing_benchmark: { title: '基准数据缺失', description: '基准对比、超额收益及依赖基准的指标暂不可用。真实数据接入后，基金自身可用的曲线和指标仍可独立展示。' },
  empty_holdings: { title: '当前报告期暂无可展示持仓', description: '仅在接口成功且明确返回无持仓时使用此状态；未披露或报告缺失应另行说明，不能直接视为持仓为零。' },
  empty_announcements: { title: '当前查询范围暂无公告', description: '仅在接口成功且结果确实为空时展示。可在后续接口接入后调整日期或类型筛选；不会生成示例公告。' },
  unsupported: { title: '当前产品不适用此视图', description: '例如非场内产品无适用OHLC行情时，不展示ETF/指数K线，不用净值构造虚假行情。' },
  not_disclosed: { title: '当前报告期尚未披露或报告数据缺失', description: '未取得报告不能认定为没有持仓，也不将净值日期当作持仓报告期；需后续核对披露日期及服务端缺失原因。' },
};
const labels: Record<Exclude<ResearchDataStatus, 'ready'>, string> = {
  pending: '待接入', loading: '加载中', error: '加载失败', insufficient: '数据不足', missing_benchmark: '缺基准', empty_holdings: '无持仓', empty_announcements: '无公告', not_disclosed: '未披露 / 缺报告', unsupported: '不适用',
};
export function ResearchDataState({ status, onRetry }: { status: Exclude<ResearchDataStatus, 'ready'>; onRetry?: () => void }) {
  const info = copy[status];
  return <Card className="research-state-card" role="status" aria-live="polite">
    {status === 'loading' ? <><Typography.Paragraph>{info.title}</Typography.Paragraph><Skeleton active paragraph={{ rows: 4 }} /></>
      : <><Alert showIcon type={status === 'error' ? 'error' : status === 'insufficient' || status === 'missing_benchmark' ? 'warning' : 'info'} message={info.title} description={info.description} />
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={status === 'error' ? '请稍后重试' : '相关图表和数值暂不展示'} />
        {(status === 'insufficient' || status === 'missing_benchmark') && <Descriptions size="small" column={{ xs: 1, sm: 2 }} items={[
          { key: 'period', label: '实际可用区间', children: '待服务端返回' }, { key: 'count', label: '有效样本 / 最低要求', children: '待服务端返回' },
          { key: 'reason', label: '缺失原因', children: '待服务端返回' }, { key: 'date', label: '基准日', children: '待服务端返回' },
        ]} />}{status === 'error' && onRetry && <Button onClick={onRetry}>重试</Button>}</>}
  </Card>;
}
export default function ResearchSectionState({ title, states, children }: { title: string; states: Exclude<ResearchDataStatus, 'ready'>[]; children: ReactNode }) {
  const [status, setStatus] = useState<Exclude<ResearchDataStatus, 'ready'>>('pending');
  return <>
    <Collapse size="small" className="research-state-preview" items={[{ key: 'preview', label: `${title} · 空状态预览（前端演示）`, children: <Space wrap>
      <Select aria-label={`${title}状态预览`} style={{ width: 170 }} value={status} options={states.map((value) => ({ value, label: labels[value] }))} onChange={setStatus} />
      <Button size="small" onClick={() => setStatus('pending')}>恢复布局预览</Button><Typography.Text type="secondary">仅切换前端提示，不代表该基金的真实状态，不请求后端。</Typography.Text>
    </Space> }]} />
    {status === 'pending' ? <><Alert className="research-state-pending" showIcon type="info" message={copy.pending.title} description={copy.pending.description} />{children}</> : <ResearchDataState status={status} />}
  </>;
}
