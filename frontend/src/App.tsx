import { DragEvent, FormEvent, useEffect, useRef, useState } from 'react';
import { Answer, ask, Dataset, DEMO, getStatus, openSample, uploadFile } from './api';
import { kindOf, suggestQuestions } from './columns';
import Ruling from './Ruling';

interface Entry {
  id: number;
  question: string;
  answer?: Answer;
  error?: string;
}

function Timer() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  return <span aria-hidden="true">{seconds} s</span>;
}

export default function App() {
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [model, setModel] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [opening, setOpening] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [fileError, setFileError] = useState('');
  const [question, setQuestion] = useState('');
  const [entries, setEntries] = useState<Entry[]>([]);
  const fileInput = useRef<HTMLInputElement>(null);
  const nextId = useRef(1);

  const waiting = entries.some((entry) => !entry.answer && !entry.error);

  useEffect(() => {
    getStatus()
      .then((status) => {
        setDataset(status.dataset);
        setModel(status.model);
      })
      .catch((error) => setFileError(error.message))
      .finally(() => setReady(true));
  }, []);

  const open = async (load: () => Promise<Dataset>) => {
    if (waiting || opening) return;
    setOpening(true);
    setFileError('');
    try {
      setDataset(await load());
      setEntries([]);
    } catch (error) {
      setFileError((error as Error).message);
    }
    setOpening(false);
  };

  const chooseFile = (files: FileList | null) => {
    if (files?.[0]) open(() => uploadFile(files[0]));
  };

  const drop = (event: DragEvent) => {
    event.preventDefault();
    setDragging(false);
    chooseFile(event.dataTransfer.files);
  };

  const submit = async (text: string) => {
    text = text.trim();
    if (!text || waiting) return;
    const id = nextId.current++;
    setQuestion('');
    setEntries((all) => [{ id, question: text }, ...all]);
    const finish = (result: Partial<Entry>) =>
      setEntries((all) => all.map((entry) => (entry.id === id ? { ...entry, ...result } : entry)));
    try {
      finish({ answer: await ask(text) });
    } catch (error) {
      finish({ error: (error as Error).message });
    }
  };

  if (!ready) return null;

  const dropTarget = {
    onDragOver: (event: DragEvent) => { event.preventDefault(); setDragging(true); },
    onDragLeave: () => setDragging(false),
    onDrop: drop,
  };
  const picker = (
    <input
      ref={fileInput} type="file" accept=".csv,.xlsx,.xls" hidden
      onChange={(event) => { chooseFile(event.target.files); event.target.value = ''; }}
    />
  );

  if (!dataset) {
    return (
      <main className={`welcome ${dragging ? 'dragging' : ''}`} {...dropTarget}>
        <p className="name">Arbiter</p>
        <h1>Ask your spreadsheet a question. See how it got the answer.</h1>
        <p className="intro">
          Drop a CSV or Excel file anywhere on this page.{' '}
          {DEMO
            ? 'It is sent to the server only to work out each answer, and is never saved. Please don\u2019t use confidential data in this demo.'
            : 'It stays on this computer, and every answer comes with the query behind it.'}
        </p>
        <div className="actions">
          <button className="primary" disabled={opening} onClick={() => fileInput.current!.click()}>
            {opening ? 'Opening file' : 'Choose a file'}
          </button>
          <button className="link" disabled={opening} onClick={() => open(openSample)}>Try it with sample data</button>
        </div>
        {fileError && <p className="error" role="alert">{fileError}</p>}
        {picker}
      </main>
    );
  }

  const { filename, profile } = dataset;
  return (
    <div className={`workspace ${dragging ? 'dragging' : ''}`} {...dropTarget}>
      <aside>
        <p className="name">Arbiter</p>
        <h2>{filename}</h2>
        <p>{profile.rows.toLocaleString('en-US')} rows, {profile.columns} columns</p>
        <button className="link" disabled={waiting || opening} onClick={() => fileInput.current!.click()}>
          {opening ? 'Opening file' : 'Open another file'}
        </button>
        {fileError && <p className="error" role="alert">{fileError}</p>}
        {picker}
        <details className="columns" open={window.innerWidth > 860}>
          <summary>Columns</summary>
          <ul>
            {profile.column_names.map((name) => (
              <li key={name}>
                <span>{name}</span>
                <span className="kind">
                  {kindOf(profile.dtypes[name])}
                  {profile.missing_values[name] > 0 && `, ${profile.missing_values[name]} empty`}
                </span>
              </li>
            ))}
          </ul>
        </details>
        <p className="model">
          {DEMO ? (
            <>
              This demo answers with built-in rules, not an AI model, so simple questions work best. The{' '}
              <a href="https://github.com/Premanshu-Kumar/Arbiter">full version</a> runs an AI model on your own computer.
            </>
          ) : model
            ? `Answers are written by ${model}, running on this computer.`
            : 'No AI model found, so answers use built-in rules. Simple questions work best.'}
        </p>
      </aside>

      <main>
        <form onSubmit={(event: FormEvent) => { event.preventDefault(); submit(question); }}>
          <label htmlFor="question">What do you want to know?</label>
          <div className="ask">
            <input
              id="question" value={question} autoComplete="off" autoFocus
              onChange={(event) => setQuestion(event.target.value)}
            />
            <button className="primary" disabled={waiting || !question.trim()}>Ask</button>
          </div>
        </form>
        <div className="suggestions">
          {suggestQuestions(profile).map((text) => (
            <button key={text} disabled={waiting} onClick={() => submit(text)}>{text}</button>
          ))}
        </div>

        <div aria-live="polite">
          {entries.map((entry) =>
            entry.answer ? (
              <Ruling key={entry.id} question={entry.question} answer={entry.answer} />
            ) : (
              <article className="ruling" key={entry.id}>
                <h2>{entry.question}</h2>
                {entry.error
                  ? <p className="error" role="alert">{entry.error}</p>
                  : <p className="working">Working it out. This usually takes {DEMO ? 'a few seconds' : '10 to 40 seconds'}. <Timer /></p>}
              </article>
            )
          )}
        </div>
      </main>
    </div>
  );
}
