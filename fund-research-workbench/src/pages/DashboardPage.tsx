import { PageContainer } from '@ant-design/pro-components';
import { Alert, Button, Card, Col, Empty, Row, Space, Tag, Typography } from 'antd';
import { ArrowRightOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import { researchModules } from '../config/navigation';

const statistics = ['覆盖基金数', '备选库在库数', '待处理预警数', '待审批申请数'];

export default function DashboardPage() {
  return (
    <PageContainer title="投研工作台" subTitle="Fund Research Workbench">
      <Card className="welcome-card">
        <Tag color="blue">机构内部投研</Tag>
        <Typography.Title level={2}>从基金研究，到备选库治理</Typography.Title>
        <Typography.Paragraph type="secondary">
          多维筛基 → 基金画像 / AI 诊断 → 横向对比 → 关注池 / 待研组合 → 入库审批 → 风险预警与出库
        </Typography.Paragraph>
        <Space wrap>
          <Link to="/funds"><Button type="primary" icon={<ArrowRightOutlined />}>进入基金研究</Button></Link>
          <Link to="/fund-library"><Button>查看产品备选库</Button></Link>
        </Space>
      </Card>
      <Alert
        className="section-gap"
        type="info"
        showIcon
        message="项目框架已建立，业务数据尚未接入"
        description="以下指标显示为待接入。页面入口为开发骨架，筛选、图表、审批、权限与 AI 诊断需按接口契约继续实现。"
      />
      <Row gutter={[16, 16]} className="section-gap">
        {statistics.map((label) => (
          <Col xs={24} sm={12} xl={6} key={label}>
            <Card><Typography.Text type="secondary">{label}</Typography.Text><div className="metric-value">—</div><Tag>待接入真实数据</Tag></Card>
          </Col>
        ))}
      </Row>
      <Row gutter={[16, 16]} className="section-gap">
        <Col xs={24} lg={14}><Card title="备选库资产类型分布"><Empty description="等待备选库数据" /></Card></Col>
        <Col xs={24} lg={10}><Card title="最新风险预警"><Empty description="等待预警接口接入" /></Card></Col>
      </Row>
      <Typography.Title level={4} className="section-gap">研究与治理模块</Typography.Title>
      <Row gutter={[16, 16]}>
        {researchModules.map((module) => (
          <Col xs={24} md={12} xl={8} key={module.path}>
            <Card title={module.title} extra={<Link to={module.path}>进入 →</Link>} className="module-card">
              <Typography.Text type="secondary">{module.description}</Typography.Text>
            </Card>
          </Col>
        ))}
      </Row>
    </PageContainer>
  );
}
