import { useEffect, useMemo, useRef, useState } from 'react';
import { PageContainer } from '@ant-design/pro-components';
import { Alert, Button, Card, Col, Collapse, Form, Input, InputNumber, Modal, Pagination, Row, Select, Space, Tooltip, Typography, message } from 'antd';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { AgGridReact } from 'ag-grid-react';
import { AllCommunityModule, ModuleRegistry, themeQuartz, type ColDef } from 'ag-grid-community';
import { useAuth } from '../auth/AuthProvider';
import { buildFundFilters, connectData, dataIdentity, errorText, formatFundNumber, fundCapabilities, listFunds, type FilterValues, type FundRow } from '../services/funds';
import { exportFundWorkbook, fundTypeNames } from '../services/fundExport';
import ComparisonCheckbox from '../components/ComparisonCheckbox';
import SavePortfolioButton from '../components/SavePortfolioButton';

ModuleRegistry.registerModules([AllCommunityModule]);
const gridTheme = themeQuartz.withParams({ accentColor: '#245caa', fontFamily: 'inherit', fontSize: 13, spacing: 7 });
const periods = { '1m': '近1月', '3m': '近3月', '6m': '近6月', '1y': '近1年', '3y': '近3年' };
export default function FundsPage() {
  const { user } = useAuth();
  const [form] = Form.useForm<FilterValues>();
  const [loginForm] = Form.useForm<{ username: string; password: string }>();
  const [search] = useSearchParams();
  const cache = useQueryClient();
  const [notice, holder] = message.useMessage();
  const [filters, setFilters] = useState<FilterValues>(() => Object.fromEntries(['company_id', 'manager_id'].filter((key) => search.get(key)).map((key) => [key, search.get(key)])));
  const [appliedSearch, setAppliedSearch] = useState(search.toString());
  const pendingDrilldown = appliedSearch !== search.toString();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [sort, setSort] = useState('fund_code');
  const [order, setOrder] = useState<'asc' | 'desc'>('asc');
  const [loginOpen, setLoginOpen] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [progress, setProgress] = useState('');
  const exportAbort = useRef<AbortController>();
  const connection = useQuery({ queryKey: ['fund-connection', user?.username], retry: false, queryFn: async ({ signal }) => {
    const actor = await dataIdentity(signal);
    if (actor.role !== user?.role) throw new Error('数据服务角色与当前演示角色不一致，请连接对应角色的测试账号。');
    return { actor, capabilities: await fundCapabilities(signal) };
  } });
  const connected = !!connection.data && !connection.isError;
  const allowed = connection.data?.capabilities.parameters;
  const unsupportedDrilldown = !!allowed && ['company_id', 'manager_id'].some((key) => search.has(key) && !allowed.has(key));
  const sorts = connection.data?.capabilities.sorts || [];
  const effectiveSort = sorts.includes(sort) ? sort : sorts[0] || 'fund_code';
  const params = useMemo(() => buildFundFilters(filters, allowed || new Set()), [filters, allowed]);
  const queryParams = { ...params, sort_by: effectiveSort, sort_order: order, page, page_size: pageSize };
  const list = useQuery({ queryKey: ['fund-list', user?.username, connection.data?.actor.user_id, queryParams], enabled: connected && !unsupportedDrilldown && !pendingDrilldown, retry: false,
    queryFn: ({ signal }) => listFunds(queryParams, connection.data!.actor, signal) });
  const data = connected && !unsupportedDrilldown && !pendingDrilldown && !list.isError ? list.data : undefined;
  useEffect(() => {
    const initial: FilterValues = {};
    for (const key of ['company_id', 'manager_id']) if (search.get(key)) initial[key] = search.get(key);
    form.resetFields(); form.setFieldsValue(initial); setFilters(initial); setPage(1); setAppliedSearch(search.toString());
  }, [search, form]);
  useEffect(() => () => exportAbort.current?.abort(), []);
  useEffect(() => { if (data && page > 1 && (page - 1) * pageSize >= data.total) setPage(Math.max(1, Math.ceil(data.total / pageSize))); }, [data, page, pageSize]);
  const columns = useMemo<ColDef<FundRow>[]>(() => {
    const number = (field: keyof FundRow, headerName: string, kind: 'percent' | 'nav' | 'size' = 'percent'): ColDef<FundRow> => ({ field, headerName, valueFormatter: ({ value }) => formatFundNumber(value, kind), cellStyle: { textAlign: 'right' } });
    const defs: ColDef<FundRow>[] = [
      ...(['fund_code', 'fund_name'] as const).map((field): ColDef<FundRow> => ({ field, headerName: field === 'fund_code' ? '基金代码' : '基金名称', pinned: 'left', width: field === 'fund_code' ? 115 : 220,
        cellRenderer: ({ data: row }: { data?: FundRow }) => row ? <Link to={`/funds/${encodeURIComponent(row.fund_id)}`}>{row[field]}</Link> : '—' })),
      { field: 'fund_type', headerName: '基金类型', valueFormatter: ({ value }) => fundTypeNames[value] || value || '—' },
      { field: 'risk_level', headerName: '风险等级' }, number('unit_nav', '单位净值', 'nav'), number('daily_return', '日涨跌幅'),
      { field: 'nav_date', headerName: '净值日期' }, number('latest_size_cny', '最新规模（亿元）', 'size'), { field: 'latest_size_date', headerName: '规模日期' },
      ...Object.entries(periods).map(([p, name]) => number(`return_${p}` as keyof FundRow, `${name}收益`)),
      number('max_drawdown', '最大回撤幅度'), { field: 'rating', headerName: '评级' },
      { field: 'in_library', headerName: '是否在库', valueFormatter: ({ value }) => value == null ? '—' : value ? '是' : '否' },
      { field: 'is_complex', headerName: '复杂产品', valueFormatter: ({ value }) => value == null ? '未知' : value ? '是' : '否' },
      { headerName: '基金公司', valueGetter: ({ data: row }) => row?.company?.name || '—' },
      { headerName: '基金经理', valueGetter: ({ data: row }) => row?.managers?.map((m) => m.name).join('、') || '—' },
      { field: 'established_date', headerName: '成立日期' }, number('management_fee_rate', '管理费率'), number('custody_fee_rate', '托管费率'),
      { colId: 'comparison', headerName: '对比', width: 68, pinned: 'right', resizable: false,
        cellRenderer: ({ data: row }: { data?: FundRow }) => row ? <ComparisonCheckbox fund={row} /> : null },
      { colId: 'detail', headerName: '详情', width: 80, pinned: 'right', resizable: false,
        cellRenderer: ({ data: row }: { data?: FundRow }) => row ? <Link to={`/funds/${encodeURIComponent(row.fund_id)}`}>查看</Link> : null },
      { colId: 'watch', headerName: '关注', width: 68, pinned: 'right', resizable: false,
        cellRenderer: () => <Tooltip title="关注功能待接入"><Button type="text" size="small" disabled aria-label="加入关注池">♡</Button></Tooltip> },
    ];
    return defs.map((col) => ({ ...col, sortable: !!col.field && sorts.includes(col.field), comparator: () => 0, sort: col.field === effectiveSort ? order : null, sortingOrder: ['asc', 'desc'] }));
  }, [sorts.join(','), effectiveSort, order]);
  const numeric = (name: string, label: string) => <Col xs={24} sm={12} xl={6} key={name}><Form.Item name={name} label={label} tooltip={!allowed?.has(name) ? '当前接口未声明此参数，暂不可用' : undefined}><InputNumber<string> stringMode disabled={!allowed?.has(name)} style={{ width: '100%' }} placeholder="不限" /></Form.Item></Col>;
  const textFilter = (name: string, label: string, type = 'text') => <Col xs={24} sm={12} xl={6} key={name}><Form.Item name={name} label={label}><Input type={type} disabled={!allowed?.has(name)} allowClear /></Form.Item></Col>;
  const apply = (values: FilterValues) => { try { buildFundFilters(values, allowed || new Set()); setFilters(values); setPage(1); } catch (error) { void notice.error(errorText(error)); } };
  const login = async ({ username, password }: { username: string; password: string }) => {
    setConnecting(true);
    try {
      const actor = await connectData(username, password);
      if (actor.role !== user?.role) throw new Error('测试账号角色与当前演示角色不一致，请使用对应角色账号重新连接。');
      setLoginOpen(false); loginForm.resetFields();
      await cache.invalidateQueries({ queryKey: ['fund-connection'] }); await cache.invalidateQueries({ queryKey: ['fund-list'] });
    } catch (error) { void notice.error(errorText(error)); } finally { setConnecting(false); }
  };
  const startExport = async () => {
    if (!connection.data || !connected || unsupportedDrilldown) return;
    const controller = new AbortController(); exportAbort.current = controller; setExporting(true); setProgress('正在读取全部筛选结果…');
    try { await exportFundWorkbook({ ...params, sort_by: effectiveSort, sort_order: order }, connection.data.actor, controller.signal, (n, total) => setProgress(`已读取 ${n} / ${total} 条`)); if (!controller.signal.aborted) void notice.success('Excel 已生成'); }
    catch (error) { if (!controller.signal.aborted) void notice.error(errorText(error)); }
    finally { setExporting(false); exportAbort.current = undefined; }
  };
  return <PageContainer className="research-directory-page" title="全部公募基金" subTitle="基金研究 / 全部公募基金">
    {holder}
    {filters.manager_id && <Alert className="section-gap" showIcon type="info" message="当前查看指定经理管理的基金" description={<Space wrap><Typography.Text>经理标识：{String(filters.manager_id)}</Typography.Text><Link to="/managers">返回基金经理检索</Link></Space>} />}
    {unsupportedDrilldown && <Alert showIcon type="warning" message="当前基金接口不支持此公司或经理的关联筛选，请后端补齐后重试。" />}
    <div className="research-data-toolbar"><Typography.Text type="secondary">{connected ? '数据服务已连接' : '数据服务未连接'} · 数据日期：{data?.meta?.data_date || '—'}</Typography.Text><Space><Button size="small" onClick={() => setLoginOpen(true)}>连接数据服务</Button><Button size="small" disabled={!connected || exporting} loading={list.isFetching} onClick={() => void list.refetch()}>刷新</Button></Space></div>
    {connection.isError && <Alert className="research-connection-alert" showIcon type="warning" message={errorText(connection.error)} />}
    <Card title="筛选搜索" className="research-filter-card"><Form form={form} layout="vertical" onFinish={apply} disabled={!connected || exporting}>
      <Row gutter={16}>
        {textFilter('keyword', '基金代码 / 名称')}
        <Col xs={24} sm={12} xl={6}><Form.Item name="fund_type" label="基金类型"><Select allowClear placeholder="全部" disabled={!allowed?.has('fund_type')} options={Object.entries(fundTypeNames).map(([value, label]) => ({ value, label }))} /></Form.Item></Col>
        <Col xs={24} sm={12} xl={6}><Form.Item name="in_library" label="是否在库"><Select allowClear placeholder="全部" disabled={!allowed?.has('in_library')} options={[{ value: 'yes', label: '已在库' }, { value: 'no', label: '未在库' }]} /></Form.Item></Col>
        {textFilter('rating', '评级')}
      </Row>
      <Collapse items={[{ key: 'more', label: '更多筛选（灰色项待后端支持）', children: <Row gutter={16}>
        {numeric('min_size_cny', '最低规模（亿元）')}{numeric('max_size_cny', '最高规模（亿元）')}{numeric('min_return_1y', '近1年最低收益（%）')}{numeric('max_drawdown', '最大回撤上限（%）')}
        {numeric('min_age_years', '最短成立年限（年）')}{numeric('max_age_years', '最长成立年限（年）')}{numeric('min_management_fee_rate', '管理费率下限（%）')}{numeric('max_management_fee_rate', '管理费率上限（%）')}{numeric('min_custody_fee_rate', '托管费率下限（%）')}{numeric('max_custody_fee_rate', '托管费率上限（%）')}
        {Object.entries(periods).flatMap(([p, name]) => [p === '1y' ? null : numeric(`min_return_${p}`, `${name}最低收益（%）`), numeric(`max_return_${p}`, `${name}最高收益（%）`)])}
        {textFilter('risk_level', '风险等级')}{textFilter('company_id', '基金公司 ID')}{textFilter('manager_id', '基金经理 ID')}{textFilter('as_of_date', '查询基准日', 'date')}
        <Col xs={24} sm={12} xl={6}><Form.Item name="metric_period" label="风险指标统计周期"><Select allowClear disabled={!allowed?.has('metric_period')} options={[{ value: '1y', label: '近1年' }, { value: '3y', label: '近3年' }]} /></Form.Item></Col>
      </Row> }]} />
      <Space className="section-gap"><Button type="primary" htmlType="submit">查询</Button><Button onClick={() => { form.resetFields(); setFilters({}); setPage(1); }}>重置</Button></Space>
    </Form></Card>
    <Card title={`基金列表${data ? `（${data.total}只）` : ''}`} className="research-results-card section-gap" extra={<Space wrap>{connection.data && <SavePortfolioButton disabled={!data?.total || exporting || list.isFetching || unsupportedDrilldown || pendingDrilldown} filtered={{ actor: connection.data.actor, total: data?.total || 0, params: { ...params, sort_by: effectiveSort, sort_order: order } }} />}<Button disabled={!data?.total || exporting || list.isFetching} onClick={() => void startExport()}>导出筛选结果</Button></Space>}>
      <Space wrap className="fund-list-tools"><Typography.Text>排序字段</Typography.Text><Select aria-label="排序字段" disabled={!connected || exporting} value={effectiveSort} style={{ width: 180 }} onChange={(v) => { setSort(v); setPage(1); }} options={sorts.map((value) => ({ value, label: columns.find((col) => col.field === value)?.headerName || value }))} /><Select aria-label="排序方向" disabled={!connected || exporting} value={order} style={{ width: 90 }} onChange={(v) => { setOrder(v); setPage(1); }} options={[{ value: 'asc', label: '升序' }, { value: 'desc', label: '降序' }]} /><Typography.Text type="secondary">代码、名称固定在左侧；横向滚动查看其余指标。</Typography.Text></Space>
      {list.isError && <Alert type="error" showIcon message={errorText(list.error)} />}
      <div className="fund-grid"><AgGridReact<FundRow> theme={gridTheme} columnDefs={columns} rowData={data?.items || []} getRowId={({ data: row }) => row.fund_id} loading={connected && list.isFetching}
        defaultColDef={{ width: 145, resizable: true, valueFormatter: ({ value }) => value == null || value === '' ? '—' : String(value) }} suppressMultiSort overlayNoRowsTemplate={connected ? '暂无匹配基金' : '请连接数据服务后查询'}
        onSortChanged={({ api }) => { const selected = api.getColumnState().find((col) => col.sort); if (selected && (selected.colId !== effectiveSort || selected.sort !== order)) { setSort(selected.colId); setOrder(selected.sort as 'asc' | 'desc'); setPage(1); } }} /></div>
      <Pagination className="section-gap" current={page} pageSize={pageSize} total={data?.total || 0} showSizeChanger pageSizeOptions={[20, 50, 100]} disabled={!connected || exporting} showTotal={(total) => `共 ${total} 只`} onChange={(p, size) => { setPage(size !== pageSize ? 1 : p); setPageSize(size); }} />
      <Typography.Paragraph type="secondary" className="section-gap">“—”表示未返回或缺失，零收益显示为 0.00%。净值日与规模日独立展示。风险统计周期：{data?.metric_period || '后端未返回'}；快照：{data?.meta?.snapshot_id || '后端未返回'}。{data?.meta?.missing_fields?.length ? `缺失字段：${data.meta.missing_fields.join('、')}` : ''}</Typography.Paragraph>
    </Card>
    <Modal title="连接基金数据服务" open={loginOpen} onCancel={() => { if (!connecting) { setLoginOpen(false); loginForm.resetFields(); } }} footer={null} destroyOnHidden><Alert type="info" showIcon message="使用队友提供的后端测试账号，角色需与右上角当前角色一致。" /><Form form={loginForm} layout="vertical" onFinish={login} className="section-gap"><Form.Item name="username" label="测试账号" rules={[{ required: true, whitespace: true, message: '请输入测试账号' }]}><Input autoComplete="off" /></Form.Item><Form.Item name="password" label="测试密码" rules={[{ required: true, message: '请输入测试密码' }]}><Input.Password autoComplete="new-password" /></Form.Item><Button type="primary" htmlType="submit" loading={connecting}>连接</Button></Form></Modal>
    <Modal title="导出筛选结果" open={exporting} closable={false} maskClosable={false} footer={<Button onClick={() => exportAbort.current?.abort()}>取消导出</Button>}><Typography.Paragraph>{progress}</Typography.Paragraph></Modal>
  </PageContainer>;
}
