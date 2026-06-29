// Typed fetch wrappers + shared interfaces for the MMM Studio backend.
// All calls go to the relative /api/... namespace served by the FastAPI app
// (Vite proxies /api -> http://localhost:8000 during development).

export interface Column {
  name: string;
  type: string;
}

export interface TableInfo {
  table: string;
  columns: Column[];
}

export interface TablesResponse {
  tables: TableInfo[];
}

export interface PreviewResponse {
  columns: string[];
  rows: Record<string, unknown>[];
}

export interface OptionsResponse {
  brands: string[];
  markets: string[];
  date_min: string | null;
  date_max: string | null;
  media_cols: string[];
  control_cols: string[];
  all_columns: string[];
  target_default: string;
}

export interface GenerateRequest {
  input_table: string;
  brand: string;
  market: string;
  target_col: string;
  media_cols: string[];
  control_cols: string[];
  date_from: string | null;
  date_to: string | null;
  model_type: string;
  adstock_decay: number;
  saturation_alpha: number;
  ridge_alpha: number;
}

export interface GenerateResponse {
  run_id: string;
  job_run_id: number;
}

export interface StatusResponse {
  life_cycle_state: string | null;
  result_state: string | null;
}

export interface RegistryRow {
  run_id: string;
  job_run_id: number | null;
  requested_by: string | null;
  requested_at: string | null;
  input_table: string | null;
  brand: string | null;
  market: string | null;
  target_col: string | null;
  model_type: string | null;
  status: string | null;
  r2: number | string | null;
  mape: number | string | null;
  rmse: number | string | null;
  model_version: number | string | null;
  mlflow_run_id: string | null;
  experiment_id: string | null;
  registered_model: string | null;
  finished_at: string | null;
  message: string | null;
}

export interface RoiRow {
  channel: string;
  spend: number | string;
  contribution: number | string;
  roi: number | string;
  contribution_pct: number | string;
}

export interface ContributionRow {
  week_start: string;
  channel: string;
  contribution: number | string;
}

export interface ResponseCurveRow {
  channel: string;
  spend_multiplier: number | string;
  spend_level: number | string;
  predicted_response: number | string;
}

export interface FitRow {
  week_start: string;
  actual: number | string;
  predicted: number | string;
}

export interface ResultsResponse {
  run_id: string;
  registry: RegistryRow | null;
  roi_by_channel: RoiRow[];
  contributions: ContributionRow[];
  response_curves: ResponseCurveRow[];
  fit_actual_vs_pred: FitRow[];
}

export interface RunsResponse {
  runs: RegistryRow[];
}

export interface ConfigResponse {
  workspace_host: string;
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail || detail;
    } catch {
      // keep statusText
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  config: () => request<ConfigResponse>('/api/config'),
  tables: () => request<TablesResponse>('/api/tables'),
  preview: (table: string) =>
    request<PreviewResponse>(`/api/tables/${encodeURIComponent(table)}/preview`),
  options: (table: string) =>
    request<OptionsResponse>(`/api/tables/${encodeURIComponent(table)}/options`),
  generate: (body: GenerateRequest) =>
    request<GenerateResponse>('/api/generate', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  status: (jobRunId: number) =>
    request<StatusResponse>(`/api/runs/${jobRunId}/status`),
  results: (runId: string) =>
    request<ResultsResponse>(`/api/results/${encodeURIComponent(runId)}`),
  runs: () => request<RunsResponse>('/api/runs'),
};

// Format a numeric-ish value with a fixed max number of fraction digits,
// rendering an em-dash for null / empty / non-numeric values.
export function fmtNum(value: number | string | null | undefined, digits = 3): string {
  if (value == null || value === '') return '—';
  const n = typeof value === 'string' ? parseFloat(value) : value;
  if (Number.isNaN(n)) return '—';
  return n.toLocaleString(undefined, { maximumFractionDigits: digits });
}

// Format an ISO timestamp for the run-history table.
export function fmtDate(value: string | null | undefined): string {
  if (!value) return '—';
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString();
}
