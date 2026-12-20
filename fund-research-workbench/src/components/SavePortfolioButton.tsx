import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Form, Input, Modal, Space, Typography, message } from 'antd';
import { useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../auth/AuthProvider';
import { collectFundExport, errorText, type DataUser, type FundParams } from '../services/funds';
import type { ComparisonFund } from '../comparison/selection';
import { savePortfolio } from '../utils/researchPortfolios';

type Props = { selected: ComparisonFund[]; disabled?: boolean } | { filtered: { params: FundParams; actor: DataUser; total: number }; disabled?: boolean };
export default function SavePortfolioButton(props: Props) {
  const { user } = useAuth();
  const [form] = Form.useForm<{ name: string; description: string }>();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState('');
  const [notice, holder] = message.useMessage();
  const [dialogs, dialogHolder] = Modal.useModal();
  const [source, setSource] = useState<Props>();
  const controller = useRef<AbortController>();
  const alive = useRef(true);
  const navigate = useNavigate();
  const cache = useQueryClient();
  useEffect(() => { alive.current = true; return () => { alive.current = false; controller.current?.abort(); }; }, []);
  const selected = 'selected' in props;
  const count = selected ? props.selected.length : props.filtered.total;
  return <>{holder}{dialogHolder}<Button disabled={props.disabled || !count} onClick={() => { setSource(structuredClone(props)); form.resetFields(); setOpen(true); }}>{selected ? '保存待研组合' : '保存筛选结果为待研组合'}</Button>
    <Modal title="保存待研组合" open={open} footer={null} destroyOnHidden maskClosable={!busy} closable={!busy} onCancel={() => { setOpen(false); form.resetFields(); }}>
      <Alert showIcon type="info" message="保存到本机浏览器" description="按当前演示账号分别保存，可同时保存多个组合；不会同步服务器。清除浏览器数据或换设备后无法恢复。" />
      <Typography.Paragraph className="section-gap">保存范围：{source && 'selected' in source ? `已勾选的 ${source.selected.length} 只基金` : source && 'filtered' in source ? `已提交筛选条件下全部 ${source.filtered.total} 只基金（包含其他分页）` : '—'}。组合不受同时对比2–4只的限制。</Typography.Paragraph>
      <Form form={form} layout="vertical" onFinish={async (values) => {
        if (!source || !user || busy) return;
        const abort = new AbortController(); controller.current = abort; setBusy(true); setProgress('正在准备组合…');
        try {
          let members; let query: FundParams = {}; let dataDate: string | null = null; let snapshot: string | null = null;
          if ('selected' in source) members = source.selected;
          else {
            query = source.filtered.params;
            const result = await collectFundExport(query, source.filtered.actor, abort.signal, (n, total) => { if (alive.current) setProgress(`已读取 ${n}/${total} 只基金`); });
            if (result.rows.length !== source.filtered.total) throw new Error('筛选结果数量已变化，请重新查询后保存');
            members = result.rows; dataDate = result.first.meta?.data_date || null; snapshot = result.first.meta?.snapshot_id || null;
          }
          if (abort.signal.aborted || !alive.current) return;
          const item = savePortfolio(window.localStorage, user.username, { ...values, description: values.description || '', scope: 'selected' in source ? 'selected' : 'filtered', members, query, data_date: dataDate, snapshot_id: snapshot });
          void cache.invalidateQueries({ queryKey: ['local-portfolios', user.username] });
          setOpen(false); form.resetFields();
          dialogs.success({ title: '待研组合已保存到本机', content: `“${item.name}”包含${item.members.length}只基金。`, okText: '查看待研组合', closable: true, onOk: () => navigate('/research-portfolios') });
        } catch (error) { if (!abort.signal.aborted && alive.current) void notice.error(errorText(error)); }
        finally { if (alive.current) { setBusy(false); setProgress(''); } controller.current = undefined; }
      }}>
        <Form.Item name="name" label="组合名称" rules={[{ required: true, whitespace: true, message: '请输入组合名称' }, { max: 50, message: '最多50个字符' }]}><Input disabled={busy} maxLength={50} showCount placeholder="例如：稳健固收研究" /></Form.Item>
        <Form.Item name="description" label="组合说明" rules={[{ max: 500, message: '最多500个字符' }]}><Input.TextArea disabled={busy} rows={3} maxLength={500} showCount placeholder="填写研究目标或选基思路（选填）" /></Form.Item>
        {busy && <Typography.Paragraph aria-live="polite">{progress}</Typography.Paragraph>}
        <Space><Button type="primary" htmlType="submit" loading={busy}>保存到本机</Button><Button onClick={() => { if (busy) controller.current?.abort(); else { setOpen(false); form.resetFields(); } }}>{busy ? '取消保存' : '取消'}</Button></Space>
      </Form>
    </Modal>
  </>;
}
