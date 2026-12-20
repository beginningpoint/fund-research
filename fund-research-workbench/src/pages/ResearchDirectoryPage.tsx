import { useEffect, useMemo, useState } from 'react';
import { PageContainer, ProTable, type ProColumns } from '@ant-design/pro-components';
import { Alert, Button, Card, Col, Collapse, Descriptions, Drawer, Form, Input, InputNumber, Row, Select, Space, Typography, message } from 'antd';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import DirectoryConnection, { useDirectoryConnection } from '../components/DirectoryConnection';
import { listDirectory, type DirectoryRow } from '../services/directories';
import { errorText, formatFundNumber, type FilterValues } from '../services/funds';
import { buildDirectoryFilters, directoryFilters, relatedFundsUrl, type DirectoryKind } from '../utils/directoryFilters';

const show = (v: unknown) => v == null || v === '' ? '—' : String(v);
const periodName = (v: unknown) => v === '1y' ? '近1年' : v === '3y' ? '近3年' : show(v);
const weightName = (v: unknown) => v === 'equal_weight' ? '等权' : v === 'size_weight' ? '规模加权' : show(v);
const statusName = (v: unknown) => ({ available: '可用', partial: '部分缺失', unavailable: '不可用', insufficient: '样本不足' }[String(v)] || show(v));

export default function ResearchDirectoryPage({ kind }: { kind: DirectoryKind }) {
  const company = kind === 'companies';
  const title = company ? '基金公司' : '基金经理';
  const { user } = useAuth();
  const [form] = Form.useForm<FilterValues>();
  const [notice, holder] = message.useMessage();
  const [filters, setFilters] = useState<FilterValues>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [sort, setSort] = useState('name');
  const [order, setOrder] = useState<'asc' | 'desc'>('asc');
  const [selected, setSelected] = useState<DirectoryRow>();
  const connection = useDirectoryConnection(kind);
  const capabilities = !connection.isError ? connection.data?.capabilities : undefined;
  const connected = !!connection.data && !connection.isError;
  const ready = connected && !!capabilities?.available;
  const allowed = capabilities?.parameters;
  const sorts = capabilities?.sorts || [];
  const effectiveSort = sorts.includes(sort) ? sort : sorts[0];
  const params = useMemo(() => buildDirectoryFilters(kind, filters, allowed || new Set()), [kind, filters, allowed]);
  const queryParams = { ...params, page, page_size: pageSize, ...(effectiveSort && allowed?.has('sort_by') && allowed?.has('sort_order') ? { sort_by: effectiveSort, sort_order: order } : {}) };
  const paginationSupported = !!allowed?.has('page') && !!allowed?.has('page_size');
  const list = useQuery({ queryKey: ['directory-list', kind, user?.username, connection.data?.actor.user_id, queryParams], enabled: ready && paginationSupported, retry: false,
    queryFn: ({ signal }) => listDirectory(kind, queryParams, connection.data!.actor, signal) });
  const data = ready && !list.isError ? list.data : undefined;
  useEffect(() => { form.resetFields(); setFilters({}); setPage(1); setPageSize(20); setSort('name'); setOrder('asc'); setSelected(undefined); }, [kind, form]);
  useEffect(() => { setSelected(undefined); }, [filters, page, pageSize, sort, order, connection.data?.actor.user_id, list.dataUpdatedAt, list.isError, connection.isError]);
  useEffect(() => { if (data && page > 1 && (page - 1) * pageSize >= data.total) setPage(Math.max(1, Math.ceil(data.total / pageSize))); }, [data, page, pageSize]);

  const columns = useMemo<ProColumns<DirectoryRow>[]>(() => {
    const value = (key: keyof DirectoryRow, label: string, width = 140): ProColumns<DirectoryRow> => ({ title: label, dataIndex: key, width, render: (_, row) => show(row[key]) });
    const number = (key: keyof DirectoryRow, label: string, format: 'percent' | 'nav' | 'size' = 'percent'): ProColumns<DirectoryRow> => ({ title: label, dataIndex: key, width: 165, align: 'right', render: (_, row) => formatFundNumber(row[key], format) });
    const fields: ProColumns<DirectoryRow>[] = company ? [
      value('established_date', '成立日期'), number('total_size_cny', '管理规模（亿元）', 'size'), value('size_date', '规模日期'), value('manager_count', '基金经理数'), value('fund_count', '旗下基金数'),
      number('equity_average_return', '权益平均收益'), number('fixed_income_average_return', '固收平均收益'), value('equity_fund_count', '权益有效样本数'), value('fixed_income_fund_count', '固收有效样本数'),
      { title: '表现周期', dataIndex: 'performance_period', width: 130, render: (_, row) => periodName(row.performance_period) }, value('period_start', '区间起始日'), value('period_end', '区间结束日'),
    ] : [
      value('career_start_date', '从业起始日'), value('career_years', '从业年限（年）'), number('managed_size_cny', '在管规模（亿元）', 'size'), value('size_date', '规模日期'), value('managed_fund_count', '管理基金数'), value('education', '学历'),
      number('tenure_annualized_return', '任职年化回报'), value('tenure_start_date', '任职起始日'), value('tenure_end_date', '任职结束日'),
      { title: '代表作', dataIndex: 'representative_funds', width: 240, render: (_, row) => <RepresentativeFunds row={row} /> },
    ];
    return [
      { title: company ? '公司名称' : '经理姓名', dataIndex: 'name', width: 200, fixed: 'left', render: (_, row) => company
        ? <Button type="link" className="directory-name" onClick={() => setSelected(row)}>{row.name}</Button>
        : capabilities?.fundDrilldown
          ? <Link aria-label={`查看${row.name}管理的基金`} to={relatedFundsUrl('managers', row.manager_id!)}>{row.name}</Link>
          : <Typography.Text title="当前基金接口尚不支持按经理查询">{row.name}</Typography.Text> },
      ...fields,
      { title: '数据日期', key: 'data_date', width: 140, render: (_, row) => show(row.meta?.data_date) },
      { title: '数据状态', key: 'data_status', width: 140, render: (_, row) => statusName(row.meta?.data_status) },
      { title: '操作', key: 'actions', width: company ? 145 : 235, fixed: 'right', render: (_, row) => <Space wrap>
        {!company && <Button type="link" className="directory-name" onClick={() => setSelected(row)}>查看履历</Button>}
        {capabilities?.fundDrilldown
        ? <Link to={relatedFundsUrl(kind, (company ? row.company_id : row.manager_id)!)}>{company ? '查看旗下基金' : '查看管理基金'}</Link>
        : <Typography.Text type="secondary">基金下钻待接口支持</Typography.Text>}</Space> },
    ];
  }, [kind, company, capabilities?.fundDrilldown]);
  const filterItems = directoryFilters[kind].map((spec) => <Col key={spec.key} xs={24} sm={12} xl={6}>
    <Form.Item name={spec.key} label={spec.label} tooltip={!allowed?.has(spec.key) ? '当前后端未声明此条件，待接口确认或实现' : undefined}>
      {spec.kind === 'text' ? <Input allowClear disabled={!ready || !allowed?.has(spec.key)} placeholder="不限" />
        : spec.kind === 'period' ? <Select allowClear disabled={!ready || !allowed?.has(spec.key)} placeholder="后端默认周期" options={[{ value: '1y', label: '近1年' }, { value: '3y', label: '近3年' }]} />
        : <InputNumber<string> stringMode style={{ width: '100%' }} placeholder="不限" disabled={!ready || !allowed?.has(spec.key)} />}
    </Form.Item>
  </Col>);
  const selectedId = selected && (company ? selected.company_id : selected.manager_id);
  return <PageContainer className="research-directory-page" title={title} subTitle={`基金研究 / ${title}`}>
    {holder}<DirectoryConnection connection={connection} />
    <Typography.Paragraph type="secondary" className="research-page-hint">{company ? '按公司规模、年限、产品覆盖与分类表现筛选，点击名称查看详情。' : '按经理履历、规模与任职表现筛选，点击姓名查看管理基金。'}</Typography.Paragraph>
    {connected && !capabilities?.available && <Alert className="section-gap" type="warning" showIcon message={`${title}检索接口尚未提供`} description={company ? '当前服务的 OpenAPI 未声明 GET /companies。页面已准备，等待王晗提供接口后联调。' : '经理接口未列入当前确认契约；GET /managers 及字段映射为待确认适配约定。当前不会发送未声明的请求。'} />}
    {ready && !paginationSupported && <Alert className="section-gap" type="warning" showIcon message="接口尚未声明 page / page_size 分页参数，请后端补齐后联调。" />}
    <Card title="筛选搜索" className="research-filter-card"><Form form={form} layout="vertical" onFinish={(values: FilterValues) => { try { buildDirectoryFilters(kind, values, allowed || new Set()); setFilters(values); setPage(1); } catch (error) { void notice.error(errorText(error)); } }}>
      <Row gutter={16}>{filterItems.slice(0, 4)}</Row>
      <Collapse items={[{ key: 'more', label: '更多筛选（灰色项待接口支持）', children: <Row gutter={16}>{filterItems.slice(4)}</Row> }]} />
      <Space className="section-gap"><Button type="primary" htmlType="submit" disabled={!ready || !paginationSupported}>查询</Button><Button disabled={!ready} onClick={() => { form.resetFields(); setFilters({}); setPage(1); }}>重置</Button></Space>
    </Form></Card>
    <Card title={`${title}列表${data ? `（${data.total}条）` : ''}`} className="research-results-card section-gap" extra={<Button disabled={!ready || !paginationSupported} loading={list.isFetching} onClick={() => void list.refetch()}>刷新结果</Button>}>
      <Space wrap className="fund-list-tools"><Typography.Text>排序</Typography.Text><Select aria-label="排序字段" placeholder="后端默认排序" style={{ width: 195 }} disabled={!ready || !sorts.length || !allowed?.has('sort_order')} value={effectiveSort} onChange={(v) => { setSort(v); setPage(1); }} options={sorts.map((v) => ({ value: v, label: columns.find((c) => c.dataIndex === v)?.title as string || v }))} /><Select aria-label="排序方向" style={{ width: 90 }} disabled={!ready || !sorts.length || !allowed?.has('sort_order')} value={order} onChange={(v) => { setOrder(v); setPage(1); }} options={[{ value: 'asc', label: '升序' }, { value: 'desc', label: '降序' }]} /></Space>
      {list.isError && <Alert type="error" showIcon message={errorText(list.error)} />}
      <ProTable<DirectoryRow> rowKey={company ? 'company_id' : 'manager_id'} columns={columns} dataSource={data?.items || []} loading={list.isFetching && ready} search={false} options={false} toolBarRender={false}
        scroll={{ x: company ? 2450 : 2300 }} locale={{ emptyText: !connected ? '请连接数据服务后查询' : !capabilities?.available ? '接口待提供，暂无可展示数据' : list.isError ? '查询失败，请刷新重试' : '暂无匹配结果' }}
        pagination={{ current: page, pageSize, total: data?.total || 0, showSizeChanger: true, pageSizeOptions: [20, 50, 100], disabled: !ready || !paginationSupported, showTotal: (n) => `共 ${n} 条`, onChange: (p, size) => { setPage(size !== pageSize ? 1 : p); setPageSize(size); } }} />
      <Typography.Paragraph type="secondary" className="section-gap">规模单位：亿元；收益与回报：百分比。规模日期、统计区间与数据日期分别展示；从业年限和成立年限不使用浏览器当前日期推算。{company ? '点击公司名称查看详细信息。' : '点击经理姓名查看其管理的基金，点击“查看履历”查看详细信息。'}</Typography.Paragraph>
    </Card>
    <Drawer title={selected?.name || title} open={!!selected} width={680} onClose={() => setSelected(undefined)} destroyOnHidden>
      {selected && <>
        <Descriptions bordered column={1} size="small" items={[
          { key: 'id', label: company ? '公司 ID' : '经理 ID', children: selectedId },
          ...(company ? [
            { key: 'full', label: '公司全称', children: show(selected.full_name) }, { key: 'established', label: '成立日期', children: show(selected.established_date) },
            { key: 'size', label: '管理规模（亿元）', children: formatFundNumber(selected.total_size_cny, 'size') },
            { key: 'counts', label: '经理数 / 旗下基金数', children: `${show(selected.manager_count)} / ${show(selected.fund_count)}` },
            { key: 'returns', label: '权益 / 固收平均收益', children: `${formatFundNumber(selected.equity_average_return)} / ${formatFundNumber(selected.fixed_income_average_return)}` },
            { key: 'sample', label: '权益 / 固收有效样本数', children: `${show(selected.equity_fund_count)} / ${show(selected.fixed_income_fund_count)}` },
            { key: 'period', label: '表现周期', children: periodName(selected.performance_period) }, { key: 'interval', label: '实际统计区间', children: `${show(selected.period_start)} 至 ${show(selected.period_end)}` },
            { key: 'weight', label: '聚合方法', children: weightName(selected.aggregation_method) }, { key: 'classification', label: '权益 / 固收分类规则', children: show(selected.classification_policy) },
            { key: 'dedup', label: '份额去重规则', children: show(selected.share_class_policy) }, { key: 'weight-date', label: '权重日期', children: show(selected.weight_date) },
          ] : [
            { key: 'career', label: '从业起始日 / 年限', children: `${show(selected.career_start_date)} / ${show(selected.career_years)} 年` }, { key: 'education', label: '学历', children: show(selected.education) },
            { key: 'size', label: '在管规模（亿元）', children: formatFundNumber(selected.managed_size_cny, 'size') }, { key: 'count', label: '管理基金数', children: show(selected.managed_fund_count) },
            { key: 'tenure', label: '任职起止日', children: `${show(selected.tenure_start_date)} 至 ${show(selected.tenure_end_date)}` }, { key: 'return', label: '任职年化回报', children: formatFundNumber(selected.tenure_annualized_return) },
            { key: 'representative', label: '代表产品', children: <RepresentativeFunds row={selected} /> },
          ]),
          { key: 'size-date', label: '规模统计日', children: show(selected.size_date) }, { key: 'date', label: '数据日期', children: show(selected.meta?.data_date) }, { key: 'as-of', label: '查询基准日', children: show(selected.meta?.as_of_date) },
          { key: 'status', label: '覆盖状态', children: statusName(selected.meta?.data_status) }, { key: 'missing', label: '缺失字段', children: selected.meta?.missing_fields == null ? '后端未提供缺失字段说明' : selected.meta.missing_fields.join('、') || '无' },
          { key: 'snapshot', label: '快照', children: show(selected.meta?.snapshot_id) }, { key: 'version', label: '计算版本', children: show(selected.meta?.calculation_version) },
        ]} />
        <Collapse className="section-gap" items={[{ key: 'windows', label: '统计窗口与样本元数据（服务端原值）', children: selected.metric_windows?.length ? <pre className="directory-metadata">{JSON.stringify(selected.metric_windows, null, 2)}</pre> : '后端未提供统计窗口；不推定区间和最低样本。' }]} />
        <Space className="section-gap">{capabilities?.fundDrilldown && selectedId ? <Link to={relatedFundsUrl(kind, selectedId)}><Button type="primary">{company ? '查看旗下基金' : '查看管理基金'}</Button></Link> : <Typography.Text type="secondary">基金下钻待接口支持</Typography.Text>}</Space>
      </>}
    </Drawer>
  </PageContainer>;
}
function RepresentativeFunds({ row }: { row: DirectoryRow }) {
  if (!row.representative_funds?.length) return <>—</>;
  return <Space direction="vertical" size={4}>{row.representative_funds.map((fund, index) => typeof fund.fund_id === 'string' && fund.fund_id.trim()
    ? <Link key={fund.fund_id} to={`/funds/${encodeURIComponent(fund.fund_id)}`}>{fund.fund_name || fund.fund_code || fund.fund_id}</Link>
    : <Typography.Text key={`missing-${index}`} type="secondary">{fund.fund_name || '代表作'}（标识缺失）</Typography.Text>)}</Space>;
}
