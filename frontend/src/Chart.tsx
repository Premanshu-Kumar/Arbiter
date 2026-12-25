import { useEffect, useRef, useState } from 'react';
import type { Answer } from './api';

const COLOURS = ['#0b4f5c', '#e09f1f', '#7a3b69', '#4a8f7b', '#c2563c', '#5f7894'];

interface Props {
  chart: NonNullable<Answer['chart']>;
  columns: string[];
  label: string;
}

export default function Chart({ chart, columns, label }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const element = box.current!;
    let plotly: any;
    let removed = false;

    // Axis titles arrive reworded ("Averagesalary"), so use the column's own name
    const ownName = (text = '') =>
      columns.find((name) => name.replace(/_/g, ' ').toLowerCase() === text.toLowerCase()) ?? text;
    const axis = (original: any = {}) => ({
      ...original, title: { text: ownName(original.title?.text) }, automargin: true, gridcolor: '#dfe7e7', zerolinecolor: '#a9b9ba', tickangle: 'auto',
    });
    // The question is already the heading, so the chart needs no title
    const { template, title, ...layout } = chart.layout;
    const themed = {
      ...layout,
      colorway: COLOURS,
      font: { family: 'Atkinson Hyperlegible, sans-serif', size: 14, color: '#10272d' },
      paper_bgcolor: 'transparent',
      plot_bgcolor: 'transparent',
      margin: { l: 16, r: 16, t: 16, b: 16 },
      xaxis: { ...axis(layout.xaxis), showgrid: false },
      yaxis: axis(layout.yaxis),
      bargap: 0.35,
    };
    // Plotly Express puts its own colour on each trace
    const data = chart.data.map((trace: any, i) => {
      const marker = { ...trace.marker };
      if (typeof marker.color === 'string') marker.color = COLOURS[i % COLOURS.length];
      const line = trace.line ? { ...trace.line, color: COLOURS[i % COLOURS.length] } : undefined;
      return { ...trace, marker, ...(line && { line }) };
    });

    import('plotly.js-cartesian-dist-min')
      .then((module) => {
        if (removed) return;
        plotly = module.default;
        return plotly.newPlot(element, data, themed, { displayModeBar: false, responsive: true });
      })
      .catch(() => setFailed(true));

    return () => {
      removed = true;
      plotly?.purge(element);
    };
  }, [chart, columns]);

  if (failed) return <p className="quiet">The chart could not be drawn. The table has the same data.</p>;
  return <div className="chart" ref={box} role="img" aria-label={`Chart: ${label}`} />;
}
