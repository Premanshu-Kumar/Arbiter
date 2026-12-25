import type { Answer, Cell } from './api';
import Chart from './Chart';

const ROWS_SHOWN = 100;

function format(cell: Cell): string {
  if (cell === null) return 'empty';
  if (typeof cell === 'number') {
    return cell.toLocaleString('en-US', { maximumFractionDigits: 4, useGrouping: Math.abs(cell) >= 10000 });
  }
  // Dates arrive as 2024-01-31T00:00:00.000
  return String(cell).replace(/^(\d{4}-\d\d-\d\d)T00:00:00(\.0+)?Z?$/, '$1');
}

function downloadCsv(answer: Answer, question: string) {
  const quote = (cell: Cell) => {
    let text = cell === null ? '' : String(cell);
    // A spreadsheet would run text such as "=A1" as a formula
    if (typeof cell === 'string' && /^[=+@-]/.test(text)) text = `'${text}`;
    return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const csv = [answer.columns, ...answer.rows].map((row) => row.map(quote).join(',')).join('\r\n');
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv' }));
  link.download = `${question.replace(/[^a-z0-9]+/gi, '_').slice(0, 50)}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function CrossCheck({ agreed }: { agreed: boolean | null }) {
  if (agreed === true) return <p className="check agreed">A second method gave the same result.</p>;
  if (agreed === false) {
    return (
      <p className="check disputed">
        A second method gave a different result. Check the query before you rely on this answer.
      </p>
    );
  }
  return <p className="check">This answer was not confirmed by a second method.</p>;
}

export default function Ruling({ question, answer }: { question: string; answer: Answer }) {
  const single = answer.rows.length === 1 && answer.columns.length === 1;
  // The fallback summary repeats the question and the insights, which are shown anyway
  const summary = answer.summary.startsWith('Result for:') ? '' : answer.summary;
  const numeric = answer.columns.map((_, i) => answer.rows.some((row) => typeof row[i] === 'number'));

  return (
    <article className="ruling">
      <h2>{question}</h2>
      {single && <p className="figure"><mark>{format(answer.rows[0][0])}</mark></p>}
      {summary && <p className="summary">{summary}</p>}
      {!summary && !single && (
        <ul className="insights">{answer.insights.map((insight) => <li key={insight}>{insight}</li>)}</ul>
      )}

      {answer.chart && <Chart chart={answer.chart} columns={answer.columns} label={question} />}

      {!single && answer.rows.length === 0 && <p>No rows match this question.</p>}
      {!single && answer.rows.length > 0 && (
        <>
          <div className="table" tabIndex={0} role="region" aria-label="Result table">
            <table>
              <thead>
                <tr>{answer.columns.map((name, i) => <th key={i} className={numeric[i] ? 'number' : ''}>{name}</th>)}</tr>
              </thead>
              <tbody>
                {answer.rows.slice(0, ROWS_SHOWN).map((row, r) => (
                  <tr key={r}>
                    {row.map((cell, i) => (
                      <td key={i} className={`${numeric[i] ? 'number' : ''} ${cell === null ? 'quiet' : ''}`}>{format(cell)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="under-table">
            <button className="link" onClick={() => downloadCsv(answer, question)}>Download table as CSV</button>
            {answer.row_count > ROWS_SHOWN && (
              <span className="quiet">
                Showing {ROWS_SHOWN} of {answer.row_count.toLocaleString('en-US')} rows.
                {answer.row_count > answer.rows.length && ` The download has the first ${answer.rows.length.toLocaleString('en-US')}.`}
              </span>
            )}
          </div>
        </>
      )}

      <CrossCheck agreed={answer.cross_check} />
      {answer.code && (
        <details>
          <summary>How this was worked out</summary>
          <p>
            Arbiter ran this {answer.code_type === 'sql' ? 'SQL query' : 'code'} on your file and answered
            in {answer.seconds} seconds.
          </p>
          <pre tabIndex={0}><code>{answer.code}</code></pre>
        </details>
      )}
    </article>
  );
}
