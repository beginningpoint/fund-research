import { useEffect, useState } from 'react';
import { PageContainer, ProTable } from '@ant-design/pro-components';
import { Alert, Button, Descriptions, Drawer, Select } from 'antd';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '../auth/AuthProvider';
import DirectoryConnection, { useDirectoryConnection } from '../components/DirectoryConnection';
import { getApplications, type ApplicationItem } from '../services/dashboard';
import { businessTime } from '../utils/dashboard';
import { errorText } from '../services/funds';
export default function ApplicationsPage() {
  const { user } = useAuth(); const [search, setSearch] = useSearchParams();
  const [page, setPage] = useState(1); const [size, setSize] = useState(20); const [selected, setSelected] = useState<ApplicationItem>();
  const connection = useDirectoryConnection('dashboard'); const actor = connection.data?.actor; const ready = !!actor && !connection.isError;
  const status = ['pending', 'approved', 'rejected'].includes(search.get('status') || '') ? search.get('status')! : undefined;
  const query = useQuery({ queryKey: ['applications', user?.username, actor?.user_id, page, size, status], enabled: ready, retry: false, queryFn: ({ signal }) => getApplications(actor!, { page, page_size: size, status }, signal) });
  const data = ready && !query.isError ? query.data : undefined;
  useEffect(() => { setPage(1); setSelected(undefined); }, [status]);
  useEffect(() => { const id = search.get('application_id'); if (id && data) setSelected(data.items.find((item) => item.application_id === id)); }, [search, data]);
  return <PageContainer className="research-directory-page" title={user?.role === 'researcher' ? '我的申请记录' : '申请记录'} subTitle="入库与出库申请 / 审批进度"><DirectoryConnection connection={connection} />
    <Alert type="info" showIcon message={user?.role === 'researcher' ? '由服务端按当前账号返回本人申请' : '管理员查看机构范围申请；本页为只读记录，审批操作待审批模块接入'} />
    <Select className="section-gap" aria-label="审批状态" style={{ width: 180 }} placeholder="全部状态" allowClear value={status} options={[{ value: 'pending', label: '待审批' }, { value: 'approved', label: '已通过' }, { value: 'rejected', label: '已驳回' }]} onChange={(value) => { setPage(1); setSearch(value ? { status: value } : {}); }} />
    {query.isError && <Alert type="error" showIcon message={errorText(query.error)} />}
    <ProTable<ApplicationItem> className="section-gap" rowKey="application_id" dataSource={data?.items || []} search={false} options={false} toolBarRender={false} loading={query.isFetching && ready} scroll={{ x: 950 }} columns={[
      { title: '基金标识', dataIndex: 'fund_id', render: (_, row) => <Link to={`/funds/${encodeURIComponent(row.fund_id)}`}>{row.fund_id}</Link> },
      { title: '申请类型', render: (_, row) => row.request_type === 'entry' ? '入库' : '出库' }, { title: '理由', dataIndex: 'reason', ellipsis: true },
      { title: '状态', render: (_, row) => ({ pending: '待审批', approved: '已通过', rejected: '已驳回' }[row.status] || row.status) },
      { title: '提交时间', render: (_, row) => businessTime(row.created_at) }, { title: '审批时间', render: (_, row) => businessTime(row.decided_at) },
      { title: '操作', render: (_, row) => <Button type="link" onClick={() => setSelected(row)}>查看详情</Button> },
    ]} pagination={{ current: page, pageSize: size, total: data?.total || 0, showSizeChanger: true, pageSizeOptions: [20, 50, 100], onChange: (p, s) => { setPage(size === s ? p : 1); setSize(s); } }} />
    <Drawer title="申请详情" open={!!selected && ready && !query.isError} onClose={() => { setSelected(undefined); const next = new URLSearchParams(search); next.delete('application_id'); setSearch(next, { replace: true }); }} width={600}>
      {selected && <Descriptions column={1} bordered items={Object.entries({ '申请ID': selected.application_id, '基金ID': selected.fund_id, '申请理由': selected.reason, '尽调摘要': selected.due_diligence, '审批意见': selected.decision_comment, '提交时间': businessTime(selected.created_at), '审批时间': businessTime(selected.decided_at) }).map(([label, value]) => ({ key: label, label, children: value || '—' }))} />}
    </Drawer>
  </PageContainer>;
}
