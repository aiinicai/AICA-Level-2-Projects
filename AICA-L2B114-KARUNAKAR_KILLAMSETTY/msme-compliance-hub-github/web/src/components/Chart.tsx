import { useEffect, useState } from 'react';
import ReactEChartsCore from 'echarts-for-react/lib/core';
import * as echarts from 'echarts/core';
import { BarChart, LineChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import type { EChartsOption } from 'echarts';

echarts.use([BarChart, LineChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);

export function useIsDark(): boolean {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains('dark'));
  useEffect(() => {
    const o = new MutationObserver(() => setDark(document.documentElement.classList.contains('dark')));
    o.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
    return () => o.disconnect();
  }, []);
  return dark;
}

export function Chart({ option, height = 240, onClick }: { option: EChartsOption; height?: number; onClick?: (p: { name: string; seriesName?: string; dataIndex: number }) => void }) {
  const dark = useIsDark();
  const text = dark ? '#cbd5e1' : '#334155';
  const grid = dark ? '#1e293b' : '#e2e8f0';
  const themed: EChartsOption = {
    textStyle: { fontFamily: 'IBM Plex Sans, system-ui, sans-serif', color: text },
    legend: { textStyle: { color: text }, top: 0, itemWidth: 12, itemHeight: 8 },
    grid: { left: 8, right: 12, top: 28, bottom: 4, containLabel: true },
    tooltip: { trigger: 'axis', backgroundColor: dark ? '#0f172a' : '#fff', borderColor: grid, textStyle: { color: text } },
    ...option,
  };
  const t = themed as Record<string, unknown>;
  for (const ax of ['xAxis', 'yAxis']) {
    const a = t[ax] as Record<string, unknown> | undefined;
    if (a && !Array.isArray(a)) {
      t[ax] = { ...a, axisLabel: { color: text, ...((a.axisLabel as object | undefined) ?? {}) }, splitLine: { lineStyle: { color: grid } }, axisLine: { lineStyle: { color: grid } } };
    }
  }
  return (
    <ReactEChartsCore
      echarts={echarts}
      option={themed}
      notMerge
      style={{ height, width: '100%' }}
      onEvents={onClick ? { click: onClick } : undefined}
    />
  );
}
