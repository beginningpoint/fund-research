import { PageContainer } from '@ant-design/pro-components';
import { Alert, Button, Card, Col, Empty, List, Row, Space, Typography } from 'antd';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '../auth/AuthProvider';
import DirectoryConnection, { useDirectoryConnection } from '../components/DirectoryConnection';
import { researchModules, researcherModules } from '../config/navigation';
import { getApplications, getDashboard } from '../services/dashboard';
import { errorText } from '../services/funds';
import { businessTime, groupLatestAlerts, showCount } from '../utils/dashboard';
import { AssetDistributionChart, MarketBenchmarkOverview } from '../components/charts/DashboardCharts';

export default function DashboardPage() {
  const { user } = useAuth();
  const connection = useDirectoryConnection('dashboard');
  const actor = connection.data?.actor;
  const ready = !!actor && !connection.isError;
  const dashboard = useQuery({ queryKey: ['dashboard', user?.username, actor?.user_id], enabled: ready, retry: false, queryFn: ({ signal }) => getDashboard(actor!, signal) });
  const pending = useQuery({ queryKey: ['applications', user?.username, actor?.user_id, 'home-pending'], enabled: ready, retry: false,
    queryFn: ({ signal }) => getApplications(actor!, { page: 1, page_size: 5, status: 'pending' }, signal) });
  const data = ready && !dashboard.isError ? dashboard.data : undefined;
  const applications = ready && !pending.isError ? pending.data : undefined;
  const groups = groupLatestAlerts(data?.latest_alerts || []);
  const count = (field: 'covered_fund_count' | 'library_fund_count' | 'active_alert_fund_count') => data?.meta?.missing_fields?.includes(field) ? null : data?.[field];
  const appUrl = '/applications?status=pending';
  const stats = [
    { label: '覆盖基金数', value: count('covered_fund_count'), unit: '只', href: '/funds', hint: '查看全部公募基金' },
    { label: '备选库在库数', value: count('library_fund_count'), unit: '只', href: '/fund-library', hint: '查看在库基金清单' },
    { label: '待处理预警基金数', value: count('active_alert_fund_count'), unit: '只', href: '/fund-library?alerts=pending', hint: '按基金去重；接口未提供时不推算' },
    { label: user?.role === 'researcher' ? '我的待审批申请' : '待审批申请数', value: applications?.total, unit: '条', href: appUrl, hint: user?.role === 'researcher' ? '仅本人提交的入库与出库申请' : '机构范围内等待审批的申请' },
  ];
  return <PageContainer className="research-directory-page" title="投研工作台" subTitle="首页 / 研究与治理概览" extra={<Button loading={dashboard.isFetching || pending.isFetching} disabled={!ready} onClick={() => { void dashboard.refetch(); void pending.refetch(); }}>刷新首页</Button>}>
    <DirectoryConnection connection={connection} />
    <Typography.Paragraph type="secondary">数据日期：{data?.meta?.data_date || '—'} · 覆盖状态：{data?.meta?.data_status || '待连接'} · 未知数值显示为 —，真实零值显示为 0。</Typography.Paragraph>
    {dashboard.isError && <Alert showIcon type="error" message={errorText(dashboard.error)} />}
    {pending.isError && <Alert className="section-gap" showIcon type="warning" message={`申请数据读取失败：${errorText(pending.error)}`} />}
    <Row gutter={[16, 16]} className="section-gap">{stats.map((stat) => <Col xs={24} sm={12} xl={6} key={stat.label}><Card loading={dashboard.isLoading && ready} className="dashboard-stat">
      <Typography.Text type="secondary">{stat.label}</Typography.Text><div className="metric-value">{showCount(stat.value)} <small>{stat.unit}</small></div>
      <Typography.Paragraph type="secondary" className="dashboard-stat-hint">{stat.hint}</Typography.Paragraph><Link to={stat.href}>查看详情 →</Link>
    </Card></Col>)}</Row>
    {data && data.active_alert_fund_count == null && <Alert className="section-gap" type="info" showIcon message={`预警基金总数待后端补充按 fund_id 去重的统计。现有预警记录条数：${showCount(data.active_alert_count)}，不等同于基金只数。`} />}
    <Row gutter={[16, 16]} className="section-gap">
      <Col xs={24} lg={12}><Card title="备选库资产类型分布" className="dashboard-panel" extra={<Link to="/fund-library">查看备选库</Link>}>
        <AssetDistributionChart connected={ready} loading={dashboard.isFetching} error={dashboard.isError ? errorText(dashboard.error) : undefined} onRetry={() => void dashboard.refetch()} rows={data?.asset_distribution || []} total={count('library_fund_count')} date={data?.meta?.data_date} />
      </Card></Col>
      <Col xs={24} lg={12}><Card title="最新风险预警" className="dashboard-panel" extra={<Link to="/fund-library?alerts=pending">查看预警基金 →</Link>}>
        <List locale={{ emptyText: <Empty description={ready ? '暂无最新预警数据' : '连接数据服务后查看'} /> }} dataSource={groups} renderItem={(group) => <List.Item actions={[<Link key="view" to={`/fund-library?${new URLSearchParams({ alerts: 'pending', fund_id: group.fund_id })}`}>查看预警</Link>]}>
          <List.Item.Meta title={group.fund_name} description={<><span>{group.alerts.map((alert) => alert.reason).join('；')}</span><br /><span>本批记录含{group.alerts.length}项风险 · {businessTime(group.alerts[0]?.triggered_at)}</span></>} />
        </List.Item>} />
        <Typography.Text type="secondary">按基金合并首页最新记录；不是全部待处理预警清单。</Typography.Text>
      </Card></Col>
    </Row>
    <Card title={user?.role === 'researcher' ? '我的待审批申请' : '待审批申请'} className="section-gap" extra={<Link to={appUrl}>查看全部 →</Link>}>
      <List loading={pending.isFetching && ready} locale={{ emptyText: <Empty description={pending.isError ? '申请读取失败' : applications?.total === 0 ? '暂无待审批申请' : '连接数据服务后查看'} /> }} dataSource={applications?.items || []} renderItem={(item) => <List.Item actions={[<Link key="view" to={`/applications?${new URLSearchParams({ status: 'pending', application_id: item.application_id })}`}>查看申请</Link>]}><List.Item.Meta title={`${item.request_type === 'entry' ? '入库申请' : '出库申请'} · ${item.fund_id}`} description={`${item.reason} · ${businessTime(item.created_at)}`} /></List.Item>} />
    </Card>
    <Card title="市场基准概览" className="section-gap"><MarketBenchmarkOverview connected={ready} loading={dashboard.isFetching} error={dashboard.isError ? errorText(dashboard.error) : undefined} onRetry={() => void dashboard.refetch()} rows={data?.benchmarks || []} /></Card>
    <Typography.Title level={4} className="section-gap">快捷入口</Typography.Title><Row gutter={[16, 16]}>{(user?.role === 'researcher' ? researcherModules : researchModules).map((module) => <Col xs={24} md={12} xl={8} key={module.path}><Card title={module.title} extra={<Link to={module.path}>进入 →</Link>} className="module-card"><Typography.Text type="secondary">{module.description}</Typography.Text></Card></Col>)}</Row>
  </PageContainer>;
}
