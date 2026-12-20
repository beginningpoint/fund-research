import { Checkbox, message } from 'antd';
import { useComparison } from '../comparison/ComparisonProvider';
import type { ComparisonFund } from '../comparison/selection';

export default function ComparisonCheckbox({ fund }: { fund: ComparisonFund }) {
  const { items, add, remove } = useComparison();
  const [notice, holder] = message.useMessage();
  const checked = items.some((item) => item.fund_id === fund.fund_id);
  return <>{holder}<Checkbox aria-label={`选择${fund.fund_name}加入对比`} checked={checked} disabled={!checked && items.length >= 4}
    onChange={({ target }) => { try { if (target.checked) add(fund); else remove(fund.fund_id); } catch (error) { void notice.warning((error as Error).message); } }} /></>;
}
