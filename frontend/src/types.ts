// Local UI state shared between the App shell and the pages.

export type PageKey = 'data' | 'configure' | 'results' | 'history';

export interface ModelConfig {
  brand: string;
  market: string;
  target_col: string;
  media_cols: string[];
  control_cols: string[];
  model_type: string;
  adstock_decay: number;
  saturation_alpha: number;
  ridge_alpha: number;
  date_from: string;
  date_to: string;
}

export const DEFAULT_CONFIG: ModelConfig = {
  brand: '',
  market: '',
  target_col: 'sales',
  media_cols: [],
  control_cols: [],
  model_type: 'ridge',
  adstock_decay: 0.5,
  saturation_alpha: 1,
  ridge_alpha: 1,
  date_from: '',
  date_to: '',
};

// Live job state surfaced while polling /api/runs/{id}/status.
export interface LiveStatus {
  life: string | null;
  result: string | null;
}

export interface ToastState {
  msg: string;
  err: boolean;
}

// Toggle membership of `item` in `list`.
export function toggle<T>(list: T[], item: T): T[] {
  return list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
}

// Color palette used across the Recharts visualisations.
export const CHART_COLORS = [
  '#FF3621',
  '#2f6df6',
  '#1ec773',
  '#f0a000',
  '#8b5cf6',
  '#ec4899',
  '#06b6d4',
  '#84cc16',
  '#f97316',
  '#64748b',
];
