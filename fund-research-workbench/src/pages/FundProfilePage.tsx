import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Descriptions, Drawer, Form, Input, Modal, Space, Tabs, Tag, Tooltip, Typography, message } from 'antd';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import DirectoryConnection, { useDirectoryConnection } from '../components/DirectoryConnection';
import { useAuth } from '../auth/AuthProvider';
import { useComparison } from '../comparison/ComparisonProvider';
import { addWatch, applyEntry, exportProfileCore, getFundProfile } from '../services/fundProfile';
import { errorText, formatFundNumber } from '../services/funds';
import { fundTypeNames } from '../services/fundExport';
import { AttributionReservations, HoldingsReservations, OverviewReservations, PerformanceReservations } from '../components/ProfileResearchPlaceholders';

const profileSections = [
  {
    key: 'overview',
    label: '产品概览',
    panels: [
      { title: '净值与业绩基准', description: '等待日频净值、业绩基准与超额收益数据' },
      { title: '五维综合评价', description: '等待收益、抗跌、稳定性、规模与经验评分' },
      { title: '同类排名百分位', description: '等待同类排名、统计区间与分类口径' },
    ],
  },
  {
    key: 'performance',
    label: '业绩与风险',
    panels: [
      { title: '年度 / 月度收益', description: '等待收益矩阵与统计区间数据' },
      { title: '水下回撤', description: '等待回撤序列、最大回撤及恢复区间数据' },
      { title: '风险指标', description: '等待波动率、下行风险、夏普、索提诺、卡玛及信息比率' },
    ],
  },
  {
    key: 'holdings',
    label: '持仓剖析',
    panels: [
      { title: '大类资产配置', description: '等待股票、债券、现金配置与报告期数据' },
      { title: '行业分布', description: '等待行业占比与分类口径' },
      { title: '十大重仓股', description: '等待持仓明细、占净值比与集中度数据' },
    ],
  },
  {
    key: 'attribution',
    label: '归因与公告',
    panels: [
      { title: '选股与择时', description: '等待选股、择时指标与相对基准回归结果' },
      { title: '风格暴露', description: '等待风格因子及暴露数据' },
      { title: '基金公告', description: '等待真实基金公告列表与正文' },
    ],
  },
];

export default function FundProfilePage() {
  const { fundId = '' } = useParams<{ fundId: string }>();
  const { user } = useAuth();
  const connection = useDirectoryConnection('dashboard');
  const actor = connection.data?.actor;
  const ready = !!actor && !connection.isError;
  const cache = useQueryClient();
  const comparison = useComparison();
  const [notice, holder] = message.useMessage();
  const [details, setDetails] = useState(false);
  const [entry, setEntry] = useState(false);
  const [busy, setBusy] = useState('');
  const [form] = Form.useForm<{ reason: string; due_diligence: string }>();
  const scroll = useRef<HTMLDivElement>(null);
  const query = useQuery({ queryKey: ['fund-profile', user?.username, actor?.user_id, fundId], enabled: ready && !!fundId, retry: false,
    queryFn: ({ signal }) => getFundProfile(fundId, actor!, signal) });
  const profile = ready && !query.isError ? query.data : undefined;
  const fund = profile?.fund;
  const selected = comparison.items.some((item) => item.fund_id === fundId);
  const reason = !fund ? '请先连接数据并取得基金资料' : user?.role !== 'researcher' ? '仅研究人员可提交入库申请' : fund.in_library === true ? '基金已在库' : fund.in_library !== false ? '在库状态未知' : fund.is_complex === true ? '复杂产品禁止入库' : fund.is_complex !== false ? '复杂产品分类未知，无法申请' : '';
  useEffect(() => { setDetails(false); setEntry(false); form.resetFields(); scroll.current?.scrollTo(0, 0); }, [fundId, form]);
  const run = async (action: string, fn: () => Promise<unknown>) => {
    setBusy(action);
    try { await fn(); } catch (error) { void notice.error(errorText(error)); } finally { setBusy(''); }
  };
  const text = (value: unknown) => value == null || value === '' ? '—' : String(value);
  return <section className={`profile-workspace${comparison.items.length ? ' profile-with-comparison' : ''}`} aria-label="基金全景画像">
    {holder}
    <header className="profile-core" aria-label="固定基金核心概览">
      <div className="profile-core-title"><div className="profile-name-line"><Typography.Title level={4} title={fund?.fund_name}>{fund?.fund_name || (query.isFetching ? '正在加载基金资料…' : '基金全景画像')}</Typography.Title><Typography.Text type="secondary">{fund?.fund_code || fundId}</Typography.Text><Tag>{fundTypeNames[fund?.fund_type || ''] || fund?.fund_type || '类型待补充'}</Tag><Tag>{fund?.risk_level || '风险等级暂缺'}</Tag>{fund?.in_library && <Tag color="green">已在库</Tag>}</div><Link to="/funds"><Button size="small">返回基金列表</Button></Link></div>
      <div className="profile-core-metrics">
        <div><span>单位净值 / 日涨跌幅</span><strong>{formatFundNumber(fund?.unit_nav, 'nav')} / {formatFundNumber(fund?.daily_return)}</strong><small>净值日 {text(fund?.nav_date)}</small></div>
        <div><span>最新规模（亿元）</span><strong>{formatFundNumber(fund?.latest_size_cny, 'size')}</strong><small>规模日 {text(fund?.latest_size_date)}</small></div>
        <div><span>基金公司 / 经理</span><strong title={`${fund?.company?.name || '—'} / ${fund?.managers?.map((m) => m.name).join('、') || '—'}`}>{fund?.company?.name || '—'} / {fund?.managers?.map((m) => m.name).join('、') || '—'}</strong><small>成立日 {text(fund?.established_date)}</small></div>
        <div><span>管理费 / 托管费</span><strong>{formatFundNumber(fund?.management_fee_rate)} / {formatFundNumber(fund?.custody_fee_rate)}</strong><small>数据日 {text(profile?.meta?.data_date)}</small></div>
      </div>
      <div className="profile-core-actions"><Space size={8} wrap>
        <Button size="small" disabled={!fund || !actor || user?.role !== 'researcher' || fund.is_watched !== false || !!busy} loading={busy === 'watch'} onClick={() => void run('watch', async () => {
          await addWatch(fundId, actor!); void notice.success('已加入个人关注池');
          await Promise.all(['fund-profile', 'fund-list', 'watchlist'].map((key) => cache.invalidateQueries({ queryKey: [key] })));
        })}>{fund?.is_watched ? '已关注' : '加入关注池'}</Button>
        <Button size="small" disabled={!fund || (!selected && comparison.items.length >= 4)} onClick={() => { if (!fund) return; try { if (selected) comparison.remove(fundId); else comparison.add(fund); } catch (error) { void notice.warning(errorText(error)); } }}>{selected ? '移出对比' : '加入对比'}</Button>
        <Tooltip title="AI诊断接口尚未确认"><Button size="small" disabled>AI 诊断</Button></Tooltip>
        <Tooltip title={reason}><Button size="small" type="primary" disabled={!!reason || !!busy} onClick={() => setEntry(true)}>申请入库</Button></Tooltip>
        <Tooltip title="导出当前核心概览，不含尚未接入的四个切面"><Button size="small" disabled={!profile || !!busy} loading={busy === 'export'} onClick={() => profile && void run('export', () => exportProfileCore(profile))}>导出</Button></Tooltip>
      </Space><Button type="link" size="small" onClick={() => setDetails(true)}>详细资料 / 数据连接</Button></div>
    </header>
    <div className="profile-scroll-body" ref={scroll} tabIndex={0} aria-label="画像四个切面滚动区域">
      {!ready && <Alert type="info" showIcon message="请点击顶部“详细资料 / 数据连接”连接后端测试账号。" />}
      {query.isError && <Alert type="error" showIcon message={errorText(query.error)} action={<Button size="small" onClick={() => void query.refetch()}>重试</Button>} />}
      <Tabs key={fundId} defaultActiveKey="overview" items={profileSections.map(({ key, label }) => ({ key, label, children: key === 'overview' ? <OverviewReservations /> : key === 'performance' ? <PerformanceReservations /> : key === 'holdings' ? <HoldingsReservations /> : <AttributionReservations /> }))} />
    </div>
    <Drawer title="基金详细资料与数据连接" open={details} onClose={() => setDetails(false)} width={640} destroyOnHidden>
      <DirectoryConnection connection={connection} />
      <Descriptions bordered column={1} size="small" items={[
        { key: 'id', label: '基金标识', children: fundId }, { key: 'name', label: '基金名称', children: fund?.fund_name || '—' },
        { key: 'subscription', label: '申购 / 赎回状态', children: `${text(fund?.subscription_status)} / ${text(fund?.redemption_status)}` },
        { key: 'average', label: '近四期平均规模（亿元）', children: formatFundNumber(fund?.average_size_4q_cny, 'size') },
        { key: 'company', label: '基金公司', children: fund?.company ? <Link to={`/funds?${new URLSearchParams({ company_id: fund.company.company_id })}`}>{fund.company.name}</Link> : '—' },
        { key: 'managers', label: '基金经理', children: fund?.managers?.length ? <Space wrap>{fund.managers.map((m) => <Link key={m.manager_id} to={`/funds?${new URLSearchParams({ manager_id: m.manager_id })}`}>{m.name}</Link>)}</Space> : '—' },
        { key: 'complexity', label: '复杂产品及原因', children: fund?.is_complex == null ? '分类未知' : fund.is_complex ? `是：${fund.complexity_reason || '原因暂缺'}` : '否' },
        { key: 'tags', label: '标签', children: fund?.tags?.join('、') || '—' },
        { key: 'meta', label: '数据口径与缺失说明', children: <pre className="directory-metadata">{JSON.stringify(profile?.meta || {}, null, 2)}</pre> },
      ]} />
    </Drawer>
    <Modal title="申请基金入库" open={entry} footer={null} maskClosable={!busy} onCancel={() => { if (!busy) setEntry(false); }} destroyOnHidden>
      <Alert type="info" showIcon message={`${fund?.fund_name || '—'} · 提交后待管理员审批，审批通过才入库`} />
      <Form className="section-gap" form={form} layout="vertical" onFinish={(values) => { if (reason || !actor) return; void run('entry', async () => {
        await applyEntry(fundId, values.reason, values.due_diligence, actor); setEntry(false); form.resetFields(); void notice.success('入库申请已提交，请到申请记录查看审批进度');
        await Promise.all(['applications', 'dashboard', 'fund-profile'].map((key) => cache.invalidateQueries({ queryKey: [key] })));
      }); }}>
        <Form.Item name="reason" label="入库理由与评估结论" rules={[{ required: true, whitespace: true, message: '请填写理由与评估结论' }, { max: 2000 }]}><Input.TextArea maxLength={2000} showCount rows={3} disabled={!!busy} /></Form.Item>
        <Form.Item name="due_diligence" label="入库尽调摘要" rules={[{ required: true, whitespace: true, message: '请填写经核实的尽调摘要' }, { max: 10000 }]}><Input.TextArea maxLength={10000} showCount rows={4} disabled={!!busy} /></Form.Item>
        <Button type="primary" htmlType="submit" loading={busy === 'entry'} disabled={!!reason}>提交申请</Button>
      </Form>
    </Modal>
  </section>;
}
