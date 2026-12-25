// App.tsx - Main React component

import React, { useState } from 'react';
import { getExcelData, writeResultsToExcel } from './main';

const MAX_ROWS_SHOWN = 20;

const App: React.FC = () => {
  const [question, setQuestion] = useState('');
  const [results, setResults] = useState<any[][]>([]);
  const [insights, setInsights] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const analyzeData = async () => {
    setLoading(true);
    setError('');
    setResults([]);
    setInsights([]);

    try {
      const excelData = await getExcelData();

      let response: Response;
      try {
        // The backend also serves this page, so a relative address is enough
        response = await fetch('/analyze', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question, data: excelData }),
        });
      } catch (err) {
        throw new Error('the backend is not running. Start it with start_excel_addin.bat');
      }
      if (!response.ok) {
        throw new Error(`the backend returned error ${response.status}`);
      }

      const data = await response.json();
      if (data.success) {
        setResults(data.results);
        setInsights(data.insights || []);
        await writeResultsToExcel(data.results, data.chart_data ? data.chart_data[0] : undefined);
      } else {
        setError(data.error);
      }
    } catch (err) {
      setError('Analysis failed: ' + (err as Error).message);
    }

    setLoading(false);
  };

  const [header, ...rows] = results;

  return (
    <div className="taskpane">
      <h1>Multi-Agent Data Analyst</h1>

      <div className="input-section">
        <p>Asks about the sheet that is open. Its first row must hold the column names.</p>
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g. average Salary by Department"
          rows={3}
        />
        <button onClick={analyzeData} disabled={loading || !question.trim()}>
          {loading ? 'Analyzing...' : 'Analyze'}
        </button>
      </div>

      {error && <div className="error">{error}</div>}

      {header && (
        <div className="results">
          <h2>Results</h2>
          <ul className="insights">
            {insights.map((insight, i) => <li key={i}>{insight}</li>)}
          </ul>
          <table>
            <thead>
              <tr>{header.map((name, i) => <th key={i}>{name}</th>)}</tr>
            </thead>
            <tbody>
              {rows.slice(0, MAX_ROWS_SHOWN).map((row, i) => (
                <tr key={i}>
                  {row.map((cell, j) => <td key={j}>{cell === null ? '' : String(cell)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length > MAX_ROWS_SHOWN && (
            <p>Showing {MAX_ROWS_SHOWN} of {rows.length} rows. The new sheet has all of them.</p>
          )}
        </div>
      )}
    </div>
  );
};

export default App;
