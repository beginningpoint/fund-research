import { Button, Space, Typography } from 'antd';
import SavePortfolioButton from './SavePortfolioButton';
import { useLocation, useNavigate } from 'react-router-dom';
import { useComparison } from '../comparison/ComparisonProvider';
import { canCompare } from '../comparison/selection';

export default function ComparisonBar() {
  const { items, remove, clear } = useComparison();
  const navigate = useNavigate();
  const location = useLocation();
  if (!items.length && location.pathname !== '/funds') return null;
  return <>{items.length > 0 && !/^\/funds\/[^/]+/.test(location.pathname) && <div className="comparison-spacer" />}<section className={`comparison-bar${items.length ? '' : ' comparison-bar-empty'}`} aria-label="基金对比选择栏">
    <div className="comparison-heading"><Typography.Text strong>对比列表</Typography.Text><Typography.Text type="secondary" aria-live="polite">已选 {items.length}/4 只 · {items.length < 2 ? '请选择至少2只基金' : items.length === 4 ? '已达上限' : '可开始对比'}</Typography.Text></div>
    <div className="comparison-funds">{items.map((fund) => <div className="comparison-fund" key={fund.fund_id}>
      <span title={fund.fund_name}>{fund.fund_name}（{fund.fund_code}）</span><Button size="small" type="text" aria-label={`移除${fund.fund_name}`} onClick={() => remove(fund.fund_id)}>×</Button>
    </div>)}{Array.from({ length: 4 - items.length }, (_, i) => <div className="comparison-slot" key={`slot-${i}`}>＋ 待选基金</div>)}</div>
    <Space className="comparison-actions" wrap><Button disabled={!items.length} onClick={clear}>清空</Button><SavePortfolioButton selected={items} /><Button type="primary" disabled={!canCompare(items)} onClick={() => navigate('/comparison')}>开始对比</Button></Space>
  </section></>;
}
