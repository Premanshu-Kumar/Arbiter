export interface Profile {
  rows: number;
  columns: number;
  column_names: string[];
  dtypes: Record<string, string>;
  missing_values: Record<string, number>;
}

export interface Dataset {
  filename: string;
  profile: Profile;
}

export type Cell = string | number | boolean | null;

export interface Answer {
  columns: string[];
  rows: Cell[][];
  row_count: number;
  summary: string;
  insights: string[];
  chart: { data: object[]; layout: Record<string, any> } | null;
  code: string;
  code_type: string;
  cross_check: boolean | null;
  seconds: number;
}

// The public demo (demo/public_app.py) keeps nothing on the server, so this page
// holds the file and sends it along with every question
export const DEMO = import.meta.env.VITE_DEMO === '1';
const DEMO_MAX_BYTES = 4 * 1024 * 1024;
let demoFile: File | null = null;

async function openInDemo(file: File): Promise<Dataset> {
  if (file.size > DEMO_MAX_BYTES) throw new Error('This demo takes files up to 4 MB.');
  const form = new FormData();
  form.append('file', file);
  const { profile } = await request('/api/open', { method: 'POST', body: form });
  demoFile = file;
  return { filename: file.name, profile };
}

async function request(path: string, options?: RequestInit): Promise<any> {
  let response: Response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error(DEMO
      ? 'The demo could not be reached. Check your connection, then try again.'
      : 'The backend is not running. Start it with start_web.bat, then try again.');
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    throw new Error(typeof detail === 'string' ? detail : `The backend returned error ${response.status}.`);
  }
  if (body?.success === false) {
    throw new Error(body.error);
  }
  return body;
}

export async function getStatus(): Promise<{ dataset: Dataset | null; model: string | null }> {
  if (DEMO) {
    request('/api/status').catch(() => {});   // wakes the server up while the visitor reads
    return { dataset: null, model: null };
  }
  const body = await request('/api/status');
  return {
    dataset: body.has_data ? { filename: body.filename, profile: body.profile } : null,
    model: body.model,
  };
}

export function uploadFile(file: File): Promise<Dataset> {
  if (DEMO) return openInDemo(file);
  const form = new FormData();
  form.append('file', file);
  return request('/api/upload', { method: 'POST', body: form });
}

export async function openSample(): Promise<Dataset> {
  if (DEMO) {
    const response = await fetch('/api/sample').catch(() => null);
    if (!response?.ok) throw new Error('The sample data could not be loaded. Try again.');
    return openInDemo(new File([await response.blob()], 'sample.csv'));
  }
  return request('/api/sample', { method: 'POST' });
}

export function ask(question: string): Promise<Answer> {
  if (DEMO) {
    const form = new FormData();
    form.append('file', demoFile!);
    form.append('question', question);
    return request('/api/ask', { method: 'POST', body: form });
  }
  return request('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  });
}
