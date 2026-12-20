import { useState } from 'react';
import { Alert, Button, Form, Input, Modal, Space, Typography, message } from 'antd';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../auth/AuthProvider';
import { connectData, dataIdentity, errorText } from '../services/funds';
import { directoryCapabilities } from '../services/directories';
import type { DirectoryKind } from '../utils/directoryFilters';

export function useDirectoryConnection(kind: DirectoryKind | 'dashboard') {
  const { user } = useAuth();
  return useQuery({ queryKey: ['directory-connection', kind, user?.username], retry: false,
    queryFn: async ({ signal }) => {
      const actor = await dataIdentity(signal);
      if (actor.role !== user?.role) throw new Error('后端测试账号与当前演示角色不一致，请连接对应角色账号');
      return { actor, capabilities: kind === 'dashboard' ? { available: true, parameters: new Set<string>(), sorts: [], fundDrilldown: false } : await directoryCapabilities(kind, signal) };
    } });
}
export default function DirectoryConnection({ connection }: { connection: ReturnType<typeof useDirectoryConnection> }) {
  const { user } = useAuth();
  const cache = useQueryClient();
  const [form] = Form.useForm<{ username: string; password: string }>();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, holder] = message.useMessage();
  const connected = !!connection.data && !connection.isError;
  return <>{holder}<div className="research-data-toolbar">
    <Typography.Text type="secondary">{connected ? `数据服务已连接 · ${connection.data?.actor.display_name}` : '数据服务未连接'}</Typography.Text>
    <Space><Button size="small" onClick={() => setOpen(true)}>连接数据服务</Button>
    <Button size="small" loading={connection.isFetching} onClick={() => void connection.refetch()}>重新检查接口</Button></Space>
  </div>
    {connection.isError && <Alert className="research-connection-alert" showIcon type="warning" message={errorText(connection.error)} />}
    <Modal title="连接数据服务" open={open} footer={null} destroyOnHidden onCancel={() => { if (!busy) { setOpen(false); form.resetFields(); } }}>
      <Typography.Paragraph>使用队友提供的后端测试账号；密码不会保存在本地。</Typography.Paragraph>
      <Form form={form} layout="vertical" onFinish={async ({ username, password }) => {
        setBusy(true);
        try {
          const actor = await connectData(username, password);
          // A successful login replaces the shared cookie, even if its role is wrong.
          await Promise.all(['directory-connection', 'fund-connection', 'directory-list', 'fund-list', 'dashboard', 'applications'].map((key) => cache.invalidateQueries({ queryKey: [key] })));
          if (actor.role !== user?.role) throw new Error('账号角色不匹配，请使用当前角色的测试账号');
          form.resetFields(); setOpen(false);
        } catch (error) { void notice.error(errorText(error)); } finally { setBusy(false); }
      }}>
        <Form.Item name="username" label="测试账号" rules={[{ required: true, whitespace: true, message: '请输入测试账号' }]}><Input autoComplete="off" /></Form.Item>
        <Form.Item name="password" label="测试密码" rules={[{ required: true, message: '请输入测试密码' }]}><Input.Password autoComplete="new-password" /></Form.Item>
        <Button htmlType="submit" type="primary" loading={busy}>连接</Button>
      </Form>
    </Modal>
  </>;
}
