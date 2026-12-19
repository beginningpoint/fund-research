import { Button, Result } from 'antd';
import { Link, Route, Routes } from 'react-router-dom';
import RequireAuth from './auth/RequireAuth';
import WorkspaceLayout from './components/WorkspaceLayout';
import { researchModules } from './config/navigation';
import DashboardPage from './pages/DashboardPage';
import FundProfilePage from './pages/FundProfilePage';
import FundsPage from './pages/FundsPage';
import LoginPage from './pages/LoginPage';
import ModulePage from './pages/ModulePage';

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<WorkspaceLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="/funds/:fundId" element={<FundProfilePage />} />
          {researchModules.map((module) => (
            <Route key={module.path} path={module.path} element={
              module.path === '/funds' ? <FundsPage /> : <ModulePage {...module} />
            } />
          ))}
          <Route path="*" element={
            <Result status="404" title="页面不存在" extra={<Link to="/"><Button type="primary">返回工作台</Button></Link>} />
          } />
        </Route>
      </Route>
    </Routes>
  );
}
