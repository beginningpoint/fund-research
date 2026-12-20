import { PageContainer } from '@ant-design/pro-components';
import { Alert, Button, Card, Empty, Space } from 'antd';
import { Link } from 'react-router-dom';
import { useComparison } from '../comparison/ComparisonProvider';
import { canCompare } from '../comparison/selection';

export default function ComparisonPage() {
  const { items, remove } = useComparison();
  return <PageContainer title="基金对比" subTitle="选择2–4只基金进行横向研究" extra={<Link to="/funds"><Button>继续选择基金</Button></Link>}>
    {!canCompare(items) && <Alert type="info" showIcon message="请先选择2–4只基金" description="可从全部公募基金列表勾选，跨分页和页面保留选择。" />}
    <Space direction="vertical" style={{ width: '100%' }} className="section-gap">{items.map((fund) => <Card key={fund.fund_id} size="small" title={<Link to={`/funds/${encodeURIComponent(fund.fund_id)}`}>{fund.fund_name}（{fund.fund_code}）</Link>} extra={<Button onClick={() => remove(fund.fund_id)}>移除</Button>} />)}</Space>
    <Card title="对比指标与图表" className="section-gap"><Empty description="对比对象已接入；归一化曲线、指标、雷达和持仓对比将在对比模块接入数据后展示。" /></Card>
  </PageContainer>;
}
