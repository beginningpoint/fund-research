import { PageContainer } from '@ant-design/pro-components';
import { Alert, Button, Card, Col, Descriptions, Empty, Row, Space, Tabs, Tag } from 'antd';
import { Link, useParams } from 'react-router-dom';

const profileSections = [
  {
    key: 'overview',
    label: '产品概览',
    panels: [
      { title: '净值与业绩基准', description: '等待日频净值、业绩基准与超额收益数据' },
      { title: '五维综合评价', description: '等待收益、抗跌、稳定性、规模与经验评分' },
      { title: '同类排名百分位', description: '等待同类排名、统计区间与分类口径' },
    ],
  },
  {
    key: 'performance',
    label: '业绩与风险',
    panels: [
      { title: '年度 / 月度收益', description: '等待收益矩阵与统计区间数据' },
      { title: '水下回撤', description: '等待回撤序列、最大回撤及恢复区间数据' },
      { title: '风险指标', description: '等待波动率、下行风险、夏普、索提诺、卡玛及信息比率' },
    ],
  },
  {
    key: 'holdings',
    label: '持仓剖析',
    panels: [
      { title: '大类资产配置', description: '等待股票、债券、现金配置与报告期数据' },
      { title: '行业分布', description: '等待行业占比与分类口径' },
      { title: '十大重仓股', description: '等待持仓明细、占净值比与集中度数据' },
    ],
  },
  {
    key: 'attribution',
    label: '归因与公告',
    panels: [
      { title: '选股与择时', description: '等待选股、择时指标与相对基准回归结果' },
      { title: '风格暴露', description: '等待风格因子及暴露数据' },
      { title: '基金公告', description: '等待真实基金公告列表与正文' },
    ],
  },
];

export default function FundProfilePage() {
  const { fundId } = useParams<{ fundId: string }>();

  return (
    <PageContainer
      title="基金全景画像"
      subTitle="单只基金研究"
      breadcrumb={{ items: [
        { title: <Link to="/">投研工作台</Link> },
        { title: <Link to="/funds">全部公募基金</Link> },
        { title: '基金全景画像' },
      ] }}
      extra={<Link to="/funds"><Button>返回基金列表</Button></Link>}
    >
      <Alert
        type="info"
        showIcon
        message="画像页面骨架已建立，基金数据尚未接入"
        description="当前仅展示路由中的基金标识，不代表该基金存在。指标、图表及公告等待接口接入，业务操作暂不可用。"
      />
      <Card title="核心概览" className="section-gap" extra={<Tag>数据日期：待接入</Tag>}>
        <Descriptions column={{ xs: 1, sm: 2, lg: 3 }} items={[
          { key: 'id', label: '基金标识', children: <span className="fund-identifier">{fundId}</span> },
          { key: 'name', label: '基金名称', children: '—' },
          { key: 'type', label: '基金类型 / 风险等级', children: '—' },
          { key: 'company', label: '基金公司', children: '—' },
          { key: 'manager', label: '基金经理', children: '—' },
          { key: 'date', label: '成立日期 / 申赎状态', children: '—' },
          { key: 'nav', label: '最新单位净值 / 日涨跌幅', children: '—' },
          { key: 'size', label: '最新规模 / 近四期平均规模', children: '—' },
          { key: 'fees', label: '管理费率 / 托管费率', children: '—' },
        ]} />
        <Space wrap className="section-gap" aria-label="基金研究操作（待接入）">
          <Button disabled>加入关注池</Button>
          <Button disabled>加入对比</Button>
          <Button disabled>AI 诊断</Button>
          <Button type="primary" disabled>申请入库</Button>
          <Button disabled>导出</Button>
        </Space>
      </Card>
      <Card className="section-gap">
        <Tabs
          key={fundId}
          defaultActiveKey="overview"
          items={profileSections.map(({ key, label, panels }) => ({
            key,
            label,
            children: (
              <Row gutter={[16, 16]}>
                {panels.map(({ title, description }, index) => (
                  <Col xs={24} lg={index === 2 ? 24 : 12} key={title}>
                    <Card title={title} className="profile-panel">
                      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={description} />
                    </Card>
                  </Col>
                ))}
                {key === 'overview' && (
                  <Col span={24}>
                    <Alert type="info" showIcon message="ETF / 指数专业 K 线视图将在产品类型与行情数据接入后提供" />
                  </Col>
                )}
              </Row>
            ),
          }))}
        />
      </Card>
    </PageContainer>
  );
}
