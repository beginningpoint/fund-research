export const researchModules = [
  { path: '/funds', title: '全部公募基金', description: '多维筛选、基金宽表、导出与对比选择。' },
  { path: '/companies', title: '基金公司', description: '研究基金公司的规模、产品及旗下基金。' },
  { path: '/managers', title: '基金经理', description: '检索基金经理并下钻其管理的基金。' },
  { path: '/comparison', title: '基金对比', description: '对比 2–4 只基金的收益、风险和持仓。' },
  { path: '/watchlist', title: '关注池与待研组合', description: '管理个人关注、研究备注与待研组合。' },
  { path: '/fund-library', title: '产品备选库', description: '管理在库基金、尽调摘要与入出库审批。' },
  { path: '/alerts', title: '风险预警', description: '查看预警原因、管理规则并发起出库申请。' },
  { path: '/audit-logs', title: '审计日志', description: '查看审批、规则修改与预警处置等操作记录。' },
  { path: '/data-sync', title: '数据同步', description: '查看数据日期、同步进度与任务日志。' },
] as const;

// Researcher navigation follows page 1 of 实训界面设计.pdf.
export const researcherModules = [
  { path: '/funds', title: '全部公募基金', description: '筛选公募基金、查看画像及选择对比对象。' },
  { path: '/companies', title: '查看基金公司', description: '检索公司并查看旗下基金。' },
  { path: '/managers', title: '查看基金经理', description: '检索经理并查看管理基金。' },
  { path: '/watchlist', title: '个人关注池', description: '查看关注基金、填写备注和取消关注。' },
  { path: '/research-portfolios', title: '待研组合', description: '查看和管理保存的待研组合，导出研究成果。' },
  { path: '/fund-library', title: '产品备选库', description: '查看在库基金、尽调摘要与预警，申请入库或出库。' },
  { path: '/applications', title: '申请记录', description: '查看自己的入库、出库申请及审批进度和结果。' },
] as const;
