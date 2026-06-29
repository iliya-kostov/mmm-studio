import { History, RefreshCw } from 'lucide-react';
import { fmtDate, fmtNum } from '../api';
import type { RegistryRow } from '../api';
import { StatusPill } from '../components/StatusPill';

interface RunHistoryProps {
  runs: RegistryRow[];
  loading: boolean;
  onRefresh: () => void;
  onOpen: (runId: string) => void;
}

export function RunHistory({ runs, loading, onRefresh, onOpen }: RunHistoryProps) {
  return (
    <>
      <div
        className="page-head"
        style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}
      >
        <div>
          <div className="page-title">Run History</div>
          <div className="page-desc">
            Past model generations from the run registry. Click a row to open its results.
          </div>
        </div>
        <button
          className="btn-action"
          style={{ width: 'auto', padding: '9px 14px', background: '#0E1726' }}
          onClick={onRefresh}
        >
          <RefreshCw size={14} /> <span>Refresh</span>
        </button>
      </div>

      <div className="card">
        {runs.length === 0 ? (
          <div className="empty">
            <History size={30} className="empty-icon" />
            <div>{loading ? 'Loading…' : 'No runs yet.'}</div>
            {!loading && (
              <div style={{ marginTop: 6, fontSize: 12.5 }}>
                Generate your first model to see it here.
              </div>
            )}
          </div>
        ) : (
          <div className="tbl-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>Brand</th>
                  <th>Market</th>
                  <th>Model</th>
                  <th>R²</th>
                  <th>MAPE</th>
                  <th>RMSE</th>
                  <th>Version</th>
                  <th>Status</th>
                  <th>Requested</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.run_id} className="clickable" onClick={() => onOpen(r.run_id)}>
                    <td style={{ fontWeight: 600 }}>{r.brand ?? '—'}</td>
                    <td>{r.market ?? '—'}</td>
                    <td>{r.model_type ?? '—'}</td>
                    <td>{fmtNum(r.r2, 3)}</td>
                    <td>{fmtNum(r.mape, 2)}</td>
                    <td>{fmtNum(r.rmse, 1)}</td>
                    <td>{r.model_version ? `v${r.model_version}` : '—'}</td>
                    <td>
                      <StatusPill status={r.status} />
                    </td>
                    <td>{fmtDate(r.requested_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}
