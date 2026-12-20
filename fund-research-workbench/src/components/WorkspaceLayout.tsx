import { ProLayout } from '@ant-design/pro-components';
import { DashboardOutlined, FundProjectionScreenOutlined, LogoutOutlined, UserOutlined } from '@ant-design/icons';
import { Button, Select, Space, Tag, Typography } from 'antd';
import { useQueryClient } from '@tanstack/react-query';
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import { demoAccounts, type DemoRole } from '../auth/demoSession';
import { researchModules, researcherModules } from '../config/navigation';
import ComparisonBar from './ComparisonBar';

export default function WorkspaceLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user, switchRole, logout } = useAuth();

  function handleRoleChange(role: DemoRole) {
    if (role === user?.role) return;
    if (switchRole(role)) {
      // clear() cancels queries and discards the previous identity's cache.
      queryClient.clear();
      if (role === 'researcher') navigate('/', { replace: true });
    }
  }

  function handleLogout() {
    logout();
    queryClient.clear();
    navigate('/login', { replace: true });
  }

  return (
    <ProLayout
      title="智投顾 · 基金研究"
      logo={<FundProjectionScreenOutlined style={{ color: '#245caa', fontSize: 28 }} />}
      layout="mix"
      className="research-workspace"
      siderWidth={208}
      defaultCollapsed={false}
      collapsed={false}
      collapsedButtonRender={false}
      contentWidth="Fluid"
      fixSiderbar
      fixedHeader
      location={{ pathname: location.pathname }}
      route={{ routes: [
        { path: '/', name: '投研工作台', icon: <DashboardOutlined /> },
        ...(user?.role === 'researcher' ? researcherModules : researchModules).map(({ path, title }) => ({ path, name: title })),
      ] }}
      menuItemRender={(item, defaultDom) => <Link to={item.path ?? '/'}>{defaultDom}</Link>}
      actionsRender={() => [
        <Space key="session" size="middle" wrap>
          <Tag color="blue">演示环境</Tag>
          <Typography.Text className="workspace-user">{user?.displayName}</Typography.Text>
          <Space size="small">
            <Typography.Text><UserOutlined /> 当前角色</Typography.Text>
            <Select<DemoRole>
              aria-label="切换演示角色"
              value={user?.role}
              options={demoAccounts.map(({ role, displayName }) => ({ value: role, label: displayName }))}
              onChange={handleRoleChange}
              style={{ width: 120 }}
              popupMatchSelectWidth={false}
            />
          </Space>
          <Button type="text" icon={<LogoutOutlined />} onClick={handleLogout}>退出登录</Button>
        </Space>,
      ]}
    ><Outlet key={user?.username} /><ComparisonBar /></ProLayout>
  );
}
