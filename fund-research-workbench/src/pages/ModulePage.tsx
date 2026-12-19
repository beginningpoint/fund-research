import { PageContainer } from '@ant-design/pro-components';
import { Button, Card, Empty, Typography } from 'antd';
import { Link } from 'react-router-dom';

interface ModulePageProps {
  title: string;
  description: string;
}

export default function ModulePage({ title, description }: ModulePageProps) {
  return (
    <PageContainer title={title} subTitle={description}>
      <Card>
        <Empty description="该模块的页面入口已创建，业务功能待开发">
          <Typography.Paragraph type="secondary">{description}</Typography.Paragraph>
          <Link to="/"><Button>返回工作台</Button></Link>
        </Empty>
      </Card>
    </PageContainer>
  );
}
