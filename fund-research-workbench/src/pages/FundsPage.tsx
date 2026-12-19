import { PageContainer } from '@ant-design/pro-components';
import { Alert, Button, Card, Empty, Form, Input } from 'antd';
import { useNavigate } from 'react-router-dom';

export default function FundsPage() {
  const navigate = useNavigate();

  return (
    <PageContainer title="全部公募基金" subTitle="多维筛选、基金宽表、导出与对比选择。">
      <Card title="查看基金画像">
        <Alert
          type="info"
          showIcon
          message="基金列表与检索尚未接入"
          description="可输入基金标识预览详情页结构。此入口仅打开页面，不查询或校验基金是否存在；标识格式待接口契约确认。"
        />
        <Form<{ fundId: string }>
          layout="vertical"
          className="section-gap"
          onFinish={({ fundId }) => navigate(`/funds/${encodeURIComponent(fundId.trim())}`)}
        >
          <Form.Item
            name="fundId"
            label="基金标识"
            rules={[{ required: true, whitespace: true, message: '请输入基金标识' }]}
          >
            <Input placeholder="输入要查看的基金标识" allowClear />
          </Form.Item>
          <Button type="primary" htmlType="submit">查看画像骨架</Button>
        </Form>
      </Card>
      <Card title="基金列表" className="section-gap">
        <Empty description="等待基金列表数据，筛选与宽表功能待开发" />
      </Card>
    </PageContainer>
  );
}
