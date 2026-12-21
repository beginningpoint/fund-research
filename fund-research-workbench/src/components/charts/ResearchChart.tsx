import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Empty, Skeleton } from 'antd';
import type { EChartsCoreOption, EChartsType } from 'echarts/core';

export interface ChartStateProps { connected: boolean; loading?: boolean; error?: string; onRetry?: () => void }
export default function ResearchChart({ option, label, height = 300, connected, loading, error, emptyText = '暂无可展示数据', onRetry }: ChartStateProps & {
  option?: EChartsCoreOption; label: string; height?: number; emptyText?: string;
}) {
  const container = useRef<HTMLDivElement>(null);
  const [renderError, setRenderError] = useState('');
  const visible = connected && !loading && !error && !!option;
  useEffect(() => {
    setRenderError('');
    if (!visible || !container.current) return;
    let cancelled = false; let instance: EChartsType | undefined; let observer: ResizeObserver | undefined;
    const node = container.current;
    void import('./echartsRuntime').then(({ echarts }) => {
      if (cancelled) return;
      const resize = () => {
        if (!node.clientWidth || !node.clientHeight) return;
        if (!instance) { instance = echarts.init(node); instance.setOption(option!, { notMerge: true }); }
        else instance.resize();
      };
      observer = new ResizeObserver(resize); observer.observe(node); resize();
    }).catch(() => { if (!cancelled) setRenderError('图表组件加载失败，请刷新页面重试'); });
    return () => { cancelled = true; observer?.disconnect(); instance?.dispose(); };
  }, [visible, option]);
  return <div className="research-chart-shell" style={{ minHeight: height }}>
    {!connected ? <Empty description="连接数据服务后查看" /> : loading ? <Skeleton active paragraph={{ rows: 5 }} /> : error || renderError ? <Alert type="error" showIcon message={error || renderError} action={onRetry && <Button size="small" onClick={onRetry}>重新加载</Button>} /> : !option ? <Empty description={emptyText} /> : null}
    <div ref={container} role="img" aria-label={label} style={{ height, width: '100%', display: visible && !renderError ? 'block' : 'none' }} />
  </div>;
}
