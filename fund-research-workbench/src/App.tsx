import { Button, Result } from 'antd';
import { Link, Route, Routes } from 'react-router-dom';
import RequireAuth from './auth/RequireAuth';
import WorkspaceLayout from './components/WorkspaceLayout';
import { researchModules, researcherModules } from './config/navigation';
import { useAuth } from './auth/AuthProvider';
import DashboardPage from './pages/DashboardPage';
import FundProfilePage from './pages/FundProfilePage';
import FundsPage from './pages/FundsPage';
import LoginPage from './pages/LoginPage';
import ModulePage from './pages/ModulePage';
import ResearchDirectoryPage from './pages/ResearchDirectoryPage';
import ComparisonProvider from './comparison/ComparisonProvider';
import ComparisonPage from './pages/ComparisonPage';
import ResearchPortfoliosPage from './pages/ResearchPortfoliosPage';
import ApplicationsPage from './pages/ApplicationsPage';
import LibraryAlertsPage from './pages/LibraryAlertsPage';

export default function App() {
  const { user } = useAuth();
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<ComparisonProvider><WorkspaceLayout /></ComparisonProvider>}>
          <Route index element={<DashboardPage />} />
          <Route path="/funds/:fundId" element={<FundProfilePage />} />
          {researcherModules.filter((module) => !researchModules.some((existing) => String(existing.path) === module.path)).map((module) => (
            <Route key={module.path} path={module.path} element={module.path === '/research-portfolios' ? <ResearchPortfoliosPage /> : module.path === '/applications' ? <ApplicationsPage /> : <ModulePage {...module} />} />
          ))}
          {researchModules.map((module) => (
            <Route key={module.path} path={module.path} element={
              module.path === '/funds' ? <FundsPage /> : module.path === '/fund-library' ? <LibraryAlertsPage /> : module.path === '/comparison' ? <ComparisonPage /> : module.path === '/companies' || module.path === '/managers'
                ? <ResearchDirectoryPage key={module.path} kind={module.path === '/companies' ? 'companies' : 'managers'} /> : <ModulePage {...(user?.role === 'researcher' ? researcherModules.find((entry) => entry.path === module.path) || module : module)} />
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
