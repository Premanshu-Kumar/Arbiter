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

async function request(path: string, options?: RequestInit): Promise<any> {
  let response: Response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error('The backend is not running. Start it with start_web.bat, then try again.');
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
  const body = await request('/api/status');
  return {
    dataset: body.has_data ? { filename: body.filename, profile: body.profile } : null,
    model: body.model,
  };
}

export function uploadFile(file: File): Promise<Dataset> {
  const form = new FormData();
  form.append('file', file);
  return request('/api/upload', { method: 'POST', body: form });
}

export function openSample(): Promise<Dataset> {
  return request('/api/sample', { method: 'POST' });
}

export function ask(question: string): Promise<Answer> {
  return request('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  });
}
