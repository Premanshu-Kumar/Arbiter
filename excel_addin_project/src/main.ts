// main.ts - Main Office.js application

import * as React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';

Office.onReady((info) => {
  if (info.host === Office.HostType.Excel) {
    const container = document.getElementById('container');
    if (container) {
      const root = createRoot(container);
      root.render(React.createElement(App));
    }
  }
});

// Excel API functions
function isDateFormat(format: any): boolean {
  // Ignore "quoted text", [colours] and escaped characters
  const codes = String(format).replace(/"[^"]*"|\[[^\]]*\]|\\./g, '');
  return codes !== 'General' && /[dy]/i.test(codes);
}

// Excel stores dates as the number of days since 1899-12-30
function serialToIso(serial: number): string {
  const iso = new Date(Math.round((serial - 25569) * 86400) * 1000).toISOString();
  return serial % 1 === 0 ? iso.slice(0, 10) : iso.slice(0, 19);
}

// The used range of the active sheet; the first row holds the column names
export async function getExcelData(): Promise<any[][]> {
  return Excel.run(async (context) => {
    const sheet = context.workbook.worksheets.getActiveWorksheet();
    const range = sheet.getUsedRange(true);
    range.load(['values', 'numberFormat']);
    await context.sync();
    return range.values.map((row, i) =>
      row.map((cell, j) =>
        i > 0 && typeof cell === 'number' && isDateFormat(range.numberFormat[i][j])
          ? serialToIso(cell)
          : cell
      )
    );
  });
}

const CHART_TYPES: { [name: string]: string } = {
  bar_chart: 'ColumnClustered',
  line_chart: 'Line',
  pie_chart: 'Pie',
  scatter_plot: 'XYScatter',
};

// Results go to a new sheet, so that the user's data is never overwritten
export async function writeResultsToExcel(results: any[][], chartName?: string): Promise<void> {
  if (results.length === 0) {
    return;
  }
  return Excel.run(async (context) => {
    const sheet = context.workbook.worksheets.add();
    const columns = results[0].length;
    const range = sheet.getRange('A1').getResizedRange(results.length - 1, columns - 1);
    // Keep text such as "=A1" as text instead of a formula
    range.values = results.map((row) =>
      row.map((cell) => (typeof cell === 'string' && /^[=+@-]/.test(cell) ? "'" + cell : cell))
    );
    range.getRow(0).format.font.bold = true;
    range.format.autofitColumns();

    const chartType = chartName ? CHART_TYPES[chartName] : undefined;
    if (chartType && columns > 1 && results.length > 2 && results.length <= 51) {
      const chart = sheet.charts.add(chartType as any, range);
      chart.title.text = 'Analysis Results';
      const hasNegative = results.some((row) => row.some((cell) => typeof cell === 'number' && cell < 0));
      if (chartName === 'bar_chart' && !hasNegative) {
        chart.axes.valueAxis.minimum = 0;   // a cut-off axis exaggerates differences
      }
      chart.setPosition(sheet.getCell(1, columns + 1) as any);
    }
    sheet.activate();
    await context.sync();
  });
}
