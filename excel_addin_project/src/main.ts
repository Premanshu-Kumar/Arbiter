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
export async function getExcelData(): Promise<any[][]> {
  return Excel.run(async (context) => {
    const sheet = context.workbook.worksheets.getActiveWorksheet();
    const range = sheet.getUsedRange();
    range.load('values');
    await context.sync();
    return range.values;
  });
}

// Results go to a new sheet, so that the user's data is never overwritten
export async function writeResultsToExcel(results: any[][], withChart: boolean = false): Promise<void> {
  if (results.length === 0) {
    return;
  }
  return Excel.run(async (context) => {
    const sheet = context.workbook.worksheets.add();
    const range = sheet.getRange('A1').getResizedRange(results.length - 1, results[0].length - 1);
    range.values = results;
    if (withChart) {
      const chart = sheet.charts.add('ColumnClustered' as any, range);
      chart.title.text = 'Analysis Results';
    }
    await context.sync();
  });
}

export async function createSummarySheet(): Promise<void> {
  return Excel.run(async (context) => {
    const sheet = context.workbook.worksheets.add('Analysis Summary');
    sheet.activate();
    await context.sync();
  });
}
