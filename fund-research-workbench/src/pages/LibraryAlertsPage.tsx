import { PageContainer, ProTable } from '@ant-design/pro-components';
import { Alert, Button, Descriptions, Drawer } from 'antd';
import { Link, useSearchParams } from 'react-router-dom';
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import DirectoryConnection, { useDirectoryConnection } from '../components/DirectoryConnection';
import ModulePage from './ModulePage';
import { getDashboard } from '../services/dashboard';
import { businessTime, groupLatestAlerts } from '../utils/dashboard';
import { errorText } from '../services/funds';
import { useAuth } from '../auth/AuthProvider';
export default function LibraryAlertsPage() {
  const [search] = useSearchParams();
  if (search.get('alerts') !== 'pending') return <ModulePage title="产品备选库" description="查看在库基金、尽调摘要与入出库申请；完整在库列表待接口接入。" />;
  return <AlertFunds />;
}
function AlertFunds() {
  const [search] = useSearchParams(); const { user } = useAuth();
  const connection = useDirectoryConnection('dashboard'); const actor = connection.data?.actor; const ready = !!actor && !connection.isError;
  const query = useQuery({ queryKey: ['dashboard', user?.username, actor?.user_id], enabled: ready, retry: false, queryFn: ({ signal }) => getDashboard(actor!, signal) });
  const groups = groupLatestAlerts(ready && !query.isError ? query.data?.latest_alerts || [] : []).filter((group) => !search.get('fund_id') || group.fund_id === search.get('fund_id'));
  const [selected, setSelected] = useState<(typeof groups)[number]>();
  return <PageContainer className="research-directory-page" title="在库基金预警" subTitle="产品备选库 / 待处理预警" extra={<Link to="/"><Button>返回工作台</Button></Link>}>
    <DirectoryConnection connection={connection} /><Alert showIcon type="info" message="当前展示首页最新预警涉及的基金，已按基金合并" description="首页接口只提供部分最新预警，不能代替全部在库预警清单。完整清单及解除预警、出库申请操作待相关接口接入。" />
    {query.isError && <Alert type="error" showIcon message={errorText(query.error)} />}
    <ProTable className="section-gap" rowKey="fund_id" search={false} options={false} toolBarRender={false} loading={query.isFetching && ready} dataSource={groups} columns={[
      { title: '基金名称', dataIndex: 'fund_name' }, { title: '风险原因', render: (_, row) => row.alerts.map((item) => item.reason).join('；') },
      { title: '本批风险项数', render: (_, row) => row.alerts.length }, { title: '操作', render: (_, row) => <Button type="link" onClick={() => setSelected(row)}>查看预警详情</Button> },
    ]} locale={{ emptyText: ready ? '本批最新预警中无匹配基金；不表示完整清单没有预警' : '请连接数据服务' }} />
    <Drawer title={selected?.fund_name} open={!!selected && ready && !query.isError} onClose={() => setSelected(undefined)} width={620}>
      {selected?.alerts.map((item) => <Descriptions className="section-gap" key={item.alert_id} bordered column={1} items={[
        { key: 'id', label: '预警标识', children: item.alert_id }, { key: 'reason', label: '风险原因', children: item.reason }, { key: 'time', label: '触发时间', children: businessTime(item.triggered_at) },
      ]} />)}{selected && <Link to={`/funds/${encodeURIComponent(selected.fund_id)}`}><Button className="section-gap">查看基金画像</Button></Link>}
    </Drawer>
  </PageContainer>;
}
