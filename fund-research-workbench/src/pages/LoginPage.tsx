import { useState } from 'react';
import { Alert, Button, Card, Form, Input, Space, Tag, Typography } from 'antd';
import { ArrowRightOutlined, FundProjectionScreenOutlined, LockOutlined, UserOutlined } from '@ant-design/icons';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import { DEMO_PASSWORD, demoAccounts, getLoginDestination } from '../auth/demoSession';

interface LoginValues { username: string; password: string }
const researchSteps = ['多维筛基', '全景画像', '入库审批', '预警治理'];

export default function LoginPage() {
  const [form] = Form.useForm<LoginValues>();
  const [error, setError] = useState('');
  const { user, login } = useAuth();
  const location = useLocation();
  const destination = getLoginDestination((location.state as { from?: unknown } | null)?.from);

  if (user) return <Navigate to={user.role === 'researcher' ? '/' : destination} replace />;

  function handleLogin(values: LoginValues) {
    if (!login(values.username, values.password)) {
      setError('账号或密码错误，请检查输入，或使用下方预设演示账号。');
    }
  }

  function fillAccount(username: string) {
    form.setFieldsValue({ username, password: DEMO_PASSWORD });
    form.setFields([{ name: 'username', errors: [] }, { name: 'password', errors: [] }]);
    setError('');
  }

  return (
    <main className="login-page">
      <div className="login-shell">
        <section className="login-intro" aria-labelledby="platform-title">
          <div className="login-brand"><FundProjectionScreenOutlined /><span>智投顾</span><span className="login-brand-divider">/</span><span>基金研究工作台</span></div>
          <div className="login-story">
            <p className="login-eyebrow">FUND RESEARCH WORKBENCH</p>
            <h1 id="platform-title">让每一次研究，<br />都有据可循。</h1>
            <p className="login-description">连接基金筛选、深度研究与备选库治理，<br />为机构投研提供清晰、连贯的工作空间。</p>
            <ol className="login-flow">
              {researchSteps.map((step, index) => <li key={step}><span>{String(index + 1).padStart(2, '0')}</span>{step}</li>)}
            </ol>
          </div>
          <div className="login-intro-footer">机构内部投研 · 日频基金数据 · 全流程研究留痕</div>
        </section>
        <section className="login-form-panel" aria-labelledby="login-title">
          <Card bordered={false} className="login-card">
            <Tag color="blue">演示环境</Tag>
            <Typography.Title level={2} id="login-title">登录研究工作台</Typography.Title>
            <Typography.Paragraph type="secondary">欢迎回来，请使用预设账号进入工作台。</Typography.Paragraph>
            <Form<LoginValues>
              form={form} layout="vertical" size="large" requiredMark={false}
              onFinish={handleLogin} onValuesChange={() => setError('')}
            >
              <Form.Item label="账号" name="username" rules={[{ required: true, whitespace: true, message: '请输入账号' }]}>
                <Input prefix={<UserOutlined />} placeholder="请输入演示账号" autoComplete="username" maxLength={64} />
              </Form.Item>
              <Form.Item label="密码" name="password" rules={[{ required: true, message: '请输入密码' }]}>
                <Input.Password prefix={<LockOutlined />} placeholder="请输入密码" autoComplete="current-password" maxLength={128} />
              </Form.Item>
              {error && <Alert className="login-error" type="error" showIcon message={error} role="alert" />}
              <Button type="primary" htmlType="submit" block size="large" icon={<ArrowRightOutlined />}>登录工作台</Button>
            </Form>
            <div className="demo-accounts">
              <Typography.Text strong>预设演示账号</Typography.Text>
              {demoAccounts.map((account) => (
                <div className="demo-account-row" key={account.username}>
                  <Space direction="vertical" size={0}><Typography.Text>{account.displayName}</Typography.Text><Typography.Text type="secondary" className="demo-username">{account.username}</Typography.Text></Space>
                  <Button size="small" onClick={() => fillAccount(account.username)} aria-label={`填入${account.displayName}账号`}>填入账号</Button>
                </div>
              ))}
              <Typography.Paragraph type="secondary" className="demo-password">统一演示密码：<Typography.Text code>{DEMO_PASSWORD}</Typography.Text></Typography.Paragraph>
            </div>
            <p className="login-note">仅供课程演示，当前登录不会连接真实账户系统。请勿输入个人真实密码。</p>
          </Card>
        </section>
      </div>
    </main>
  );
}
