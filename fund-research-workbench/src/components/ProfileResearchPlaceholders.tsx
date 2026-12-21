import ResearchSectionState from './ResearchSectionState';
import { Alert, Button, Card, Col, Descriptions, Empty, Modal, Row, Segmented, Space, Table, Tag, Typography } from 'antd';
import { useState, type ReactNode } from 'react';

function PlotSpace({ title, height = 230, legend }: { title: string; height?: number; legend?: ReactNode }) {
  return <div className="profile-chart-reservation" style={{ height }} role="img" aria-label={`${title}预留区域，尚无数据`}>
    {legend && <div className="profile-chart-legend">{legend}</div>}
    <div className="profile-chart-empty"><Typography.Text type="secondary">{title}展示区域</Typography.Text><span>位置已预留 · 暂无数据</span></div>
    <span className="profile-chart-date">日期 / 实际区间待返回</span>
  </div>;
}
const note = <Typography.Text type="secondary" className="profile-layout-note">布局预留，未接入指标数据</Typography.Text>;
function RadarSpace() {
  return <div className="profile-radar-reservation" role="img" aria-label="五维雷达图位置，网格仅为结构，不代表评分">
    <svg viewBox="0 0 360 265" aria-hidden="true">
      <g fill="none" stroke="#dbe4f0">
        <polygon points="180,44 276,114 239,227 121,227 84,114" />
        <polygon points="180,81 242,127 218,200 142,200 118,127" />
        <polygon points="180,116 209,137 198,172 162,172 151,137" />
        <path d="M180 145L180 44M180 145L276 114M180 145L239 227M180 145L121 227M180 145L84 114" />
      </g>
      <g fill="#65758b" fontSize="13" textAnchor="middle"><text x="180" y="24">收益</text><text x="313" y="114">抗跌</text><text x="258" y="251">稳定性</text><text x="101" y="251">规模</text><text x="48" y="114">经验</text></g>
      <rect x="128" y="126" width="104" height="36" rx="6" fill="#fff" /><text x="180" y="149" fill="#8a99ad" fontSize="13" textAnchor="middle">暂无评分</text>
    </svg>
    <Typography.Text type="secondary">仅预留五维网格，无评分曲线</Typography.Text>
  </div>;
}

export function OverviewReservations() {
  return <ResearchSectionState title="产品概览" states={['pending','loading','error','insufficient','missing_benchmark']}><Row gutter={[16, 16]} className="profile-research-reservations">
    <Col span={24}><Card title="净值、业绩基准与超额收益" extra={note}>
      <Space wrap className="profile-context-strip"><Tag>基金 / 基准共同日期区间</Tag><Typography.Text type="secondary">基准名称：—　基准 ID：—　净值复权口径：—</Typography.Text></Space>
      <PlotSpace title="基金与基准曲线" height={230} legend={<Space><span><i className="legend-dot fund" />基金净值</span><span><i className="legend-dot benchmark" />业绩基准</span></Space>} />
      <div className="profile-subchart-label">超额收益</div><PlotSpace title="超额收益曲线" height={120} />
      <Typography.Paragraph type="secondary" className="profile-layout-note">预留时间范围、复权/分红口径、基准对齐和数据缺口说明；当前不绘制模拟曲线。</Typography.Paragraph>
    </Card></Col>
    <Col xs={24} lg={12}><Card title="五维评价雷达" extra={note} className="profile-reserved-card"><RadarSpace /><Typography.Paragraph type="secondary" className="profile-layout-note">评分日期：—　评分版本：—　同类分类：—</Typography.Paragraph></Card></Col>
    <Col xs={24} lg={12}><Card title="同类排名" extra={note} className="profile-reserved-card">
      <Typography.Paragraph type="secondary">同类分类：—　有效样本数：—　数据日期：—</Typography.Paragraph>
      <Table size="small" pagination={false} rowKey="period" dataSource={['近1月', '近3月', '近6月', '近1年', '近3年'].map((period) => ({ period }))} columns={[
        { title: '收益周期', dataIndex: 'period' }, { title: '同类名次', render: () => '—' }, { title: '百分位', render: () => '—' }, { title: '样本数', render: () => '—' },
      ]} /><Typography.Paragraph type="secondary" className="profile-layout-note">预留排名方向、实际区间及样本不足说明；“—”表示暂无数据。</Typography.Paragraph>
    </Card></Col>
    <Col span={24}><KLineReservation /></Col>
  </Row></ResearchSectionState>;
}

function KLineReservation() {
  const [period, setPeriod] = useState('日K');
  return <ResearchSectionState title="K线" states={['pending','loading','error','insufficient','unsupported']}><Card title="ETF / 指数 K 线与技术指标" extra={note}>
    <Space wrap className="profile-context-strip"><Tag>适用于场内ETF / 指数行情</Tag><Typography.Text type="secondary">行情标的：—　代码：—　行情日期：—</Typography.Text></Space>
    <div className="profile-kline-toolbar"><Segmented aria-label="K线周期布局预览" value={period} onChange={(value) => setPeriod(String(value))} options={['日K', '周K', '月K']} /><Space wrap><Button size="small" disabled>复权口径</Button><Button size="small" disabled>均线</Button><Button size="small" disabled>技术指标</Button></Space></div>
    <PlotSpace title={`${period}蜡烛图与均线`} height={300} />
    <div className="profile-subchart-label">成交量 / 技术指标副图</div><PlotSpace title="成交量及技术指标" height={120} />
    <Typography.Paragraph type="secondary" className="profile-layout-note">仅预留K线组件位置；周期切换只切换占位标题，不请求行情。标的类型尚未接入，不把基金净值伪装成OHLC或成交量。</Typography.Paragraph>
  </Card></ResearchSectionState>;
}

export function HoldingsReservations() {
  return <ResearchSectionState title="持仓剖析" states={['pending','loading','error','insufficient','not_disclosed']}><Row gutter={[16, 16]} className="profile-research-reservations">
    <Col xs={24} lg={12}><Card title="大类资产配置" extra={note} className="profile-reserved-card">
      <Typography.Paragraph type="secondary">报告期：—　披露日：—　配置口径：—</Typography.Paragraph>
      <div className="profile-allocation-reservation"><div className="profile-empty-donut"><span>资产配置图<br /><small>暂无配置比例</small></span></div><Space wrap>{['股票', '债券', '现金', '其他'].map((label) => <Tag key={label}>{label}：—</Tag>)}</Space></div>
      <Typography.Paragraph type="secondary" className="profile-layout-note">预留饼图 / 环图区域，不填入默认资产比例。</Typography.Paragraph>
    </Card></Col>
    <Col xs={24} lg={12}><Card title="行业分布" extra={note} className="profile-reserved-card">
      <Typography.Paragraph type="secondary">行业分类：—　报告期：—　占比口径：—</Typography.Paragraph>
      <PlotSpace title="行业配置条形图" height={260} />
      <Typography.Paragraph type="secondary" className="profile-layout-note">行业名称和占比待接入；保留分类版本及合计口径说明。</Typography.Paragraph>
    </Card></Col>
    <Col span={24}><ResearchSectionState title="重仓持股" states={['pending','loading','error','empty_holdings','not_disclosed']}><Card title="十大重仓股" extra={note}>
      <Space wrap className="profile-context-strip"><Tag>持仓报告期：—</Tag><Typography.Text type="secondary">披露日期：—　前十大集中度：—　占净值比合计：—</Typography.Text></Space>
      <Table size="small" rowKey="security_code" dataSource={[]} pagination={false} scroll={{ x: 950 }} locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="重仓股明细位置已预留，暂无持仓数据" /> }} columns={[
        { title: '序号', key: 'rank', width: 70 }, { title: '证券代码', dataIndex: 'security_code', width: 120 }, { title: '证券名称', dataIndex: 'security_name', width: 160 },
        { title: '所属行业', key: 'industry' }, { title: '持有数量（单位待确认）', key: 'quantity', width: 180 }, { title: '持仓市值（元）', key: 'market_value', width: 160 },
        { title: '占基金净值比（%）', key: 'weight', width: 160 }, { title: '报告期', key: 'report_period', width: 130 },
      ]} /><Typography.Paragraph type="secondary" className="profile-layout-note">报告期不以净值日替代；无持仓、未披露、数据缺失等状态待接入后分别说明。</Typography.Paragraph>
    </Card></ResearchSectionState></Col>
  </Row></ResearchSectionState>;
}

export function AttributionReservations() {
  const [articleOpen, setArticleOpen] = useState(false);
  return <ResearchSectionState title="归因与公告" states={['pending','loading','error','insufficient','missing_benchmark']}><Row gutter={[16, 16]} className="profile-research-reservations">
    <Col xs={24} lg={12}><Card title="选股与择时归因" extra={note} className="profile-reserved-card">
      <Typography.Paragraph type="secondary">统计区间：—　市场基准：—　模型 / 版本：—</Typography.Paragraph>
      <Descriptions className="profile-attribution-values" size="small" bordered column={1} items={[
        { key: 'selection', label: '选股指标', children: '—' }, { key: 'timing', label: '择时指标', children: '—' }, { key: 'coverage', label: '有效样本 / 覆盖状态', children: '—' },
      ]} /><PlotSpace title="选股 / 择时归因图" height={190} />
      <Typography.Paragraph type="secondary" className="profile-layout-note">回归方法、显著性、年化与归因解释待服务端提供，不在前端计算。</Typography.Paragraph>
    </Card></Col>
    <Col xs={24} lg={12}><Card title="风格暴露" extra={note} className="profile-reserved-card">
      <Typography.Paragraph type="secondary">风格模型：—　版本：—　统计区间：—</Typography.Paragraph>
      <PlotSpace title="风格因子暴露图" height={310} />
      <Typography.Paragraph type="secondary" className="profile-layout-note">预留因子名称、暴露系数及解释位置，不预设风格结论。</Typography.Paragraph>
    </Card></Col>
    <Col span={24}><ResearchSectionState title="公告列表" states={['pending','loading','error','empty_announcements']}><Card title="基金公告" extra={<Button size="small" onClick={() => setArticleOpen(true)}>预览正文弹窗布局</Button>}>
      <Typography.Paragraph type="secondary">公告来源：—　更新日期：—　正文点击入口待真实公告接入</Typography.Paragraph>
      <Table size="small" rowKey="announcement_id" dataSource={[]} pagination={false} scroll={{ x: 650 }} locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="公告列表位置已预留，暂无公告数据" /> }} columns={[
        { title: '公告标题', dataIndex: 'title', width: 320 }, { title: '类型', dataIndex: 'type', width: 120 }, { title: '发布日期', dataIndex: 'published_date', width: 150 },
        { title: '操作', key: 'action', width: 130, render: () => <Button type="link" disabled>查看正文</Button> },
      ]} /><Typography.Paragraph type="secondary" className="profile-layout-note">正文弹窗已预留；未创建示例公告、虚构链接或正文。</Typography.Paragraph>
    </Card></ResearchSectionState></Col>
    <Modal title="公告正文 · 布局预览" open={articleOpen} onCancel={() => setArticleOpen(false)} width={820} footer={<Button onClick={() => setArticleOpen(false)}>关闭</Button>} destroyOnHidden>
      <Alert showIcon type="info" message="这里只预览弹窗结构，没有加载公告正文。" />
      <Descriptions className="section-gap" size="small" column={2} items={[
        { key: 'title', label: '标题', children: '—', span: 2 }, { key: 'date', label: '发布日期', children: '—' }, { key: 'source', label: '来源', children: '—' },
      ]} /><ResearchSectionState title="公告正文" states={['pending','loading','error']}><div className="profile-announcement-body"><Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="公告正文 / 文档阅读区域" /></div></ResearchSectionState>
      <Typography.Text type="secondary">预留正文加载失败、原文链接和来源说明；真实内容接入后支持正文滚动阅读。</Typography.Text>
    </Modal>
  </Row></ResearchSectionState>;
}

const riskRows = [
  ['annualized_return', '年化收益率', '%'], ['annualized_volatility', '年化波动率', '%'], ['max_drawdown', '最大回撤幅度', '%'],
  ['downside_risk', '下行风险', '%'], ['sharpe', '夏普比率', '无量纲'], ['sortino', '索提诺比率', '无量纲'], ['calmar', '卡玛比率', '无量纲'], ['information_ratio', '信息比率', '无量纲'],
].map(([key, name, unit]) => ({ key, name, unit }));

export function PerformanceReservations() {
  return <ResearchSectionState title="业绩与风险" states={['pending','loading','error','insufficient','missing_benchmark']}><Row gutter={[16, 16]} className="profile-research-reservations">
    <Col span={24}><Card title="年度 / 月度收益矩阵" extra={note}>
      <Typography.Paragraph type="secondary">实际统计区间：—　复权与分红口径：—　数据覆盖：—</Typography.Paragraph>
      <div className="profile-subchart-label">年度收益</div>
      <Table size="small" pagination={false} rowKey="key" dataSource={[{ key: 'reserved' }]} columns={[
        { title: '年份', render: () => '待返回' }, { title: '基金收益', render: () => '—' }, { title: '基准收益', render: () => '—' }, { title: '超额收益', render: () => '—' }, { title: '覆盖状态', render: () => '暂无数据' },
      ]} />
      <div className="profile-subchart-label">月度收益色块矩阵</div>
      <Table className="profile-monthly-matrix" size="small" pagination={false} rowKey="key" scroll={{ x: 960 }} dataSource={[{ key: 'reserved' }]} columns={[
        { title: '年份', width: 90, fixed: 'left', render: () => '待返回' },
        ...Array.from({ length: 12 }, (_, i) => ({ title: `${i + 1}月`, width: 65, render: () => <span className="profile-matrix-empty">—</span> })),
        { title: '全年', width: 75, render: () => '—' },
      ]} /><Typography.Paragraph type="secondary" className="profile-layout-note">预留按收益着色及悬停解释的位置。年份、收益与覆盖状态待返回，不填入固定年份或人工收益。</Typography.Paragraph>
    </Card></Col>
    <Col span={24}><Card title="水下回撤" extra={note}>
      <Space wrap className="profile-context-strip"><Tag>回撤阴影图区域</Tag><Typography.Text type="secondary">最大回撤：—　发生日期：—　恢复日期 / 状态：—</Typography.Text></Space>
      <PlotSpace title="水下回撤曲线与阴影" height={270} />
      <Typography.Paragraph type="secondary" className="profile-layout-note">预留回撤统计窗口、恢复状态和缺口说明，不绘制模拟回撤。</Typography.Paragraph>
    </Card></Col>
    <Col span={24}><Card title="风险指标明细" extra={note}>
      <Typography.Paragraph type="secondary">统计周期：—　实际区间：—　年化基数：—　无风险利率：—　最低样本数：—</Typography.Paragraph>
      <Table size="small" pagination={false} rowKey="key" dataSource={riskRows} scroll={{ x: 650 }} columns={[
        { title: '指标', dataIndex: 'name', width: 180 }, { title: '基金', render: () => '—' }, { title: '基准', render: () => '—' },
        { title: '单位', dataIndex: 'unit' }, { title: '覆盖 / 缺失说明', render: () => '待返回' },
      ]} /><Typography.Paragraph type="secondary" className="profile-layout-note">此处仅预留字段和解释位置；算法及年化参数由数据服务提供，缺失值不改为0。</Typography.Paragraph>
    </Card></Col>
  </Row></ResearchSectionState>;
}
