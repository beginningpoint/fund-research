import { useState } from 'react';
import { PageContainer, ProTable, type ProColumns } from '@ant-design/pro-components';
import { Alert, Button, Card, Descriptions, Drawer, Space, Typography } from 'antd';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '../auth/AuthProvider';
import { errorText, formatFundNumber } from '../services/funds';
import { readPortfolios, type ResearchPortfolio } from '../utils/researchPortfolios';

export default function ResearchPortfoliosPage() {
  const { user } = useAuth();
  const [selected, setSelected] = useState<ResearchPortfolio>();
  const list = useQuery({ queryKey: ['local-portfolios', user?.username], queryFn: () => readPortfolios(window.localStorage, user!.username), retry: false });
  const columns: ProColumns<ResearchPortfolio>[] = [
    { title: '组合名称', dataIndex: 'name', render: (_, row) => <Button type="link" onClick={() => setSelected(row)}>{row.name}</Button> },
    { title: '组合说明', dataIndex: 'description', ellipsis: true },
    { title: '基金数量', render: (_, row) => row.members.length },
    { title: '保存范围', render: (_, row) => row.scope === 'filtered' ? '全部筛选结果' : '已勾选基金' },
    { title: '创建时间', dataIndex: 'created_at', render: (_, row) => new Date(row.created_at).toLocaleString('zh-CN') },
    { title: '操作', render: (_, row) => <Button type="link" onClick={() => setSelected(row)}>查看成员</Button> },
  ];
  return <PageContainer className="research-directory-page" title="待研组合" subTitle="个人投研成果 / 已保存的研究分组" extra={<Link to="/funds"><Button type="primary">从基金列表创建</Button></Link>}>
    <Alert showIcon type="info" message="本机保存模式" description="仅显示当前演示账号在此浏览器保存的组合；服务端接口待确认。保存组合不会申请入库或改变基金在库状态。" />
    {list.isError && <Alert className="section-gap" showIcon type="error" message={errorText(list.error)} />}
    <Card className="section-gap"><ProTable<ResearchPortfolio> rowKey="portfolio_id" columns={columns} dataSource={list.isError ? [] : list.data || []} search={false} options={false} toolBarRender={false} loading={list.isFetching} scroll={{ x: 850 }} pagination={{ pageSize: 10 }} locale={{ emptyText: '暂无已保存组合，请从基金列表保存' }} /></Card>
    <Drawer title={selected?.name} open={!!selected} onClose={() => setSelected(undefined)} width="min(1100px, 95vw)" destroyOnHidden>
      {selected && <><Descriptions column={1} items={[
        { key: 'description', label: '研究说明', children: selected.description || '—' },
        { key: 'count', label: '成员数量', children: selected.members.length },
        { key: 'date', label: '数据日期', children: selected.data_date || '保存时未取得' },
        { key: 'snapshot', label: '数据快照', children: selected.snapshot_id || '未提供，无法保证跨页同量更新被识别' },
      ]} /><Typography.Paragraph type="secondary">成员为保存时的快照，不会随原筛选条件自动变化；缺少的指标显示为 —。</Typography.Paragraph>
        <ProTable rowKey="fund_id" dataSource={selected.members} search={false} options={false} toolBarRender={false} scroll={{ x: 1000 }} columns={[
          { title: '基金代码', dataIndex: 'fund_code', fixed: 'left', width: 120 }, { title: '基金名称', dataIndex: 'fund_name', width: 220 },
          { title: '规模（亿元）', render: (_, row) => formatFundNumber(row.latest_size_cny, 'size') },
          { title: '近1年收益', render: (_, row) => formatFundNumber(row.return_1y) },
          { title: '最大回撤', render: (_, row) => formatFundNumber(row.max_drawdown) },
          { title: '净值日期', dataIndex: 'nav_date' },
          { title: '操作', fixed: 'right', width: 110, render: (_, row) => <Space><Link to={`/funds/${encodeURIComponent(row.fund_id)}`}>查看画像</Link></Space> },
        ]} />
      </>}
    </Drawer>
  </PageContainer>;
}
