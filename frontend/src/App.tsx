import { useEffect, useRef, useState } from 'react';
import { CircleAlert, CircleCheck } from 'lucide-react';
import { api } from './api';
import type {
  OptionsResponse,
  PreviewResponse,
  RegistryRow,
  ResultsResponse,
  TableInfo,
} from './api';
import { DEFAULT_CONFIG } from './types';
import type { LiveStatus, ModelConfig, PageKey, ToastState } from './types';
import { Sidebar } from './components/Sidebar';
import { SelectData } from './pages/SelectData';
import { ConfigureModel } from './pages/ConfigureModel';
import { Results } from './pages/Results';
import { RunHistory } from './pages/RunHistory';

const POLL_INTERVAL_MS = 4000;
const TOAST_TIMEOUT_MS = 4500;
const TERMINAL_LIFE_STATES = ['INTERNAL_ERROR', 'SKIPPED'];

export default function App() {
  const [page, setPage] = useState<PageKey>('data');
  const [collapsed, setCollapsed] = useState(false);
  const [workspaceHost, setWorkspaceHost] = useState('');

  const [tables, setTables] = useState<TableInfo[]>([]);
  const [selected, setSelected] = useState('');
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [options, setOptions] = useState<OptionsResponse | null>(null);
  const [config, setConfig] = useState<ModelConfig>(DEFAULT_CONFIG);

  const [generating, setGenerating] = useState(false);
  const [liveStatus, setLiveStatus] = useState<LiveStatus | null>(null);
  const [results, setResults] = useState<ResultsResponse | null>(null);

  const [runs, setRuns] = useState<RegistryRow[]>([]);
  const [runsLoading, setRunsLoading] = useState(false);

  const [toast, setToast] = useState<ToastState | null>(null);
  const pollRef = useRef<number | null>(null);

  const showToast = (msg: string, err = false) => {
    setToast({ msg, err });
    window.setTimeout(() => setToast(null), TOAST_TIMEOUT_MS);
  };

  // Initial load: workspace host + available tables.
  useEffect(() => {
    api
      .config()
      .then((c) => setWorkspaceHost(c.workspace_host))
      .catch(() => {});
    api
      .tables()
      .then((c) => {
        setTables(c.tables);
        if (c.tables.length) setSelected(c.tables[0].table);
      })
      .catch((e: Error) => showToast(`Failed to load tables: ${e.message}`, true));
  }, []);

  // Load options whenever the selected table changes and seed config defaults.
  useEffect(() => {
    if (!selected) return;
    api
      .options(selected)
      .then((o) => {
        setOptions(o);
        setConfig((prev) => ({
          ...prev,
          brand: o.brands[0] ?? '',
          market: o.markets[0] ?? '',
          target_col: o.target_default,
          media_cols: o.media_cols,
          control_cols: o.control_cols,
        }));
      })
      .catch((e: Error) => showToast(`Failed to load options: ${e.message}`, true));
  }, [selected]);

  const loadRuns = () => {
    setRunsLoading(true);
    api
      .runs()
      .then((c) => setRuns(c.runs))
      .catch(() => {})
      .finally(() => setRunsLoading(false));
  };

  useEffect(() => {
    if (page === 'history') loadRuns();
  }, [page]);

  const canGenerate =
    !!selected && !!config.brand && !!config.market && config.media_cols.length > 0;

  const pollStatus = (jobRunId: number, runId: string) => {
    if (pollRef.current) window.clearInterval(pollRef.current);
    pollRef.current = window.setInterval(async () => {
      try {
        const s = await api.status(jobRunId);
        setLiveStatus({ life: s.life_cycle_state, result: s.result_state });
        const terminal =
          s.result_state || TERMINAL_LIFE_STATES.includes(s.life_cycle_state || '');
        if (terminal) {
          if (pollRef.current) window.clearInterval(pollRef.current);
          setGenerating(false);
          if (s.result_state === 'SUCCESS') {
            showToast('Model run succeeded.');
            api.results(runId).then(setResults).catch(() => {});
          } else {
            showToast(`Run finished: ${s.result_state}`, true);
            api.results(runId).then(setResults).catch(() => {});
          }
        }
      } catch {
        // transient errors are ignored; the next tick retries.
      }
    }, POLL_INTERVAL_MS);
  };

  const handleGenerate = async () => {
    if (!canGenerate) {
      showToast('Select a brand, market and at least one media channel.', true);
      return;
    }
    setGenerating(true);
    setLiveStatus({ life: 'PENDING', result: null });
    setPage('results');
    setResults(null);
    try {
      const r = await api.generate({
        input_table: selected,
        brand: config.brand,
        market: config.market,
        target_col: config.target_col,
        media_cols: config.media_cols,
        control_cols: config.control_cols,
        date_from: config.date_from || null,
        date_to: config.date_to || null,
        model_type: config.model_type,
        adstock_decay: config.adstock_decay,
        saturation_alpha: config.saturation_alpha,
        ridge_alpha: config.ridge_alpha,
      });
      showToast(`Run started · ${r.run_id.slice(0, 8)}…`);
      pollStatus(r.job_run_id, r.run_id);
    } catch (e) {
      showToast(`Generate failed: ${(e as Error).message}`, true);
      setGenerating(false);
      setLiveStatus({ life: null, result: 'FAILED' });
    }
  };

  // Clear any active poll on unmount.
  useEffect(() => () => {
    if (pollRef.current) window.clearInterval(pollRef.current);
  }, []);

  const openRun = (runId: string) => {
    setLiveStatus(null);
    setResults(null);
    setPage('results');
    api
      .results(runId)
      .then(setResults)
      .catch((e: Error) => showToast(`Failed to load results: ${e.message}`, true));
  };

  const handlePreview = () => {
    setPage('data');
    if (selected) api.preview(selected).then(setPreview).catch(() => {});
  };

  return (
    <div className="app-shell">
      <Sidebar
        page={page}
        setPage={setPage}
        collapsed={collapsed}
        setCollapsed={setCollapsed}
        onPreview={handlePreview}
        onGenerate={handleGenerate}
        canGenerate={canGenerate}
        generating={generating}
      />
      <main className="main">
        <div className="main-inner">
          {page === 'data' && (
            <SelectData
              tables={tables}
              selected={selected}
              setSelected={setSelected}
              preview={preview}
              setPreview={setPreview}
            />
          )}
          {page === 'configure' && (
            <ConfigureModel options={options} config={config} setConfig={setConfig} />
          )}
          {page === 'results' && (
            <Results data={results} workspaceHost={workspaceHost} liveStatus={liveStatus} />
          )}
          {page === 'history' && (
            <RunHistory runs={runs} loading={runsLoading} onRefresh={loadRuns} onOpen={openRun} />
          )}
        </div>
      </main>
      {toast && (
        <div className="toast">
          {toast.err ? (
            <CircleAlert size={18} color="#ff7a66" />
          ) : (
            <CircleCheck size={18} color="#1ec773" />
          )}
          {toast.msg}
        </div>
      )}
    </div>
  );
}
