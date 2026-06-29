import { useMemo } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ChartColumn, ExternalLink } from 'lucide-react';
import { fmtNum } from '../api';
import type { ResultsResponse } from '../api';
import type { LiveStatus } from '../types';
import { CHART_COLORS } from '../types';
import { StatusPill } from '../components/StatusPill';

interface ResultsProps {
  data: ResultsResponse | null;
  workspaceHost: string;
  liveStatus: LiveStatus | null;
}

export function Results({ data, workspaceHost, liveStatus }: ResultsProps) {
  // Pivot contributions into one row per week, one series per channel.
  const { contribData, channels } = useMemo(() => {
    if (!data) return { contribData: [] as Record<string, number | string>[], channels: [] as string[] };
    const byWeek: Record<string, Record<string, number | string>> = {};
    const ch = new Set<string>();
    for (const row of data.contributions) {
      ch.add(row.channel);
      const key = row.week_start;
      byWeek[key] = byWeek[key] || { week_start: key };
      byWeek[key][row.channel] = Number(row.contribution);
    }
    return {
      contribData: Object.values(byWeek).sort((a, b) =>
        (a.week_start as string) < (b.week_start as string) ? -1 : 1,
      ),
      channels: Array.from(ch),
    };
  }, [data]);

  // Pivot response curves into one row per spend multiplier, one series per channel.
  const { curveData, curveChannels } = useMemo(() => {
    if (!data) return { curveData: [] as Record<string, number>[], curveChannels: [] as string[] };
    const byMult: Record<string, Record<string, number>> = {};
    const ch = new Set<string>();
    for (const row of data.response_curves) {
      ch.add(row.channel);
      const key = String(row.spend_multiplier);
      byMult[key] = byMult[key] || { spend_multiplier: Number(row.spend_multiplier) };
      byMult[key][row.channel] = Number(row.predicted_response);
    }
    return {
      curveData: Object.values(byMult).sort((a, b) => a.spend_multiplier - b.spend_multiplier),
      curveChannels: Array.from(ch),
    };
  }, [data]);

  const roiData = useMemo(
    () =>
      (data?.roi_by_channel ?? []).map((r) => ({
        ...r,
        roi: Number(r.roi),
        spend: Number(r.spend),
        contribution: Number(r.contribution),
      })),
    [data],
  );

  const fitData = useMemo(
    () =>
      (data?.fit_actual_vs_pred ?? []).map((r) => ({
        week_start: r.week_start,
        actual: Number(r.actual),
        predicted: Number(r.predicted),
      })),
    [data],
  );

  if (!data) {
    return (
      <>
        <div className="page-head">
          <div className="page-title">Results</div>
          <div className="page-desc">
            Contributions, ROI and response curves for a generated model.
          </div>
        </div>
        <div className="card">
          <div className="empty">
            <ChartColumn size={30} className="empty-icon" />
            <div>No model selected yet.</div>
            <div style={{ marginTop: 6, fontSize: 12.5 }}>
              Generate a model or open one from Run History.
            </div>
          </div>
        </div>
      </>
    );
  }

  const reg = data.registry;
  const hasOutputs =
    contribData.length > 0 || roiData.length > 0 || curveData.length > 0 || fitData.length > 0;

  const experimentLink =
    reg?.experiment_id && workspaceHost
      ? `${workspaceHost}/ml/experiments/${reg.experiment_id}`
      : null;
  const mlflowRunLink =
    reg?.experiment_id && reg?.mlflow_run_id && workspaceHost
      ? `${workspaceHost}/ml/experiments/${reg.experiment_id}/runs/${reg.mlflow_run_id}`
      : null;

  return (
    <>
      <div className="page-head">
        <div className="page-title">Results</div>
        <div className="page-desc">
          {reg ? (
            <>
              {reg.brand} · {reg.market} · {reg.model_type}
            </>
          ) : (
            'Model results'
          )}{' '}
          <span style={{ marginLeft: 10 }}>
            <StatusPill
              life={liveStatus?.life}
              result={liveStatus?.result}
              status={reg?.status}
            />
          </span>
        </div>
      </div>

      <div className="metric-grid">
        <div className="metric">
          <div className="metric-label">R²</div>
          <div className="metric-value">{fmtNum(reg?.r2, 3)}</div>
          <div className="metric-sub">Goodness of fit</div>
        </div>
        <div className="metric">
          <div className="metric-label">MAPE</div>
          <div className="metric-value">{fmtNum(reg?.mape, 2)}</div>
          <div className="metric-sub">Mean abs. % error</div>
        </div>
        <div className="metric">
          <div className="metric-label">RMSE</div>
          <div className="metric-value">{fmtNum(reg?.rmse, 1)}</div>
          <div className="metric-sub">Root mean sq. error</div>
        </div>
        <div className="metric">
          <div className="metric-label">Model version</div>
          <div className="metric-value">{reg?.model_version ? `v${reg.model_version}` : '—'}</div>
          <div className="metric-sub" style={{ display: 'flex', gap: 12 }}>
            {mlflowRunLink && (
              <a className="link" href={mlflowRunLink} target="_blank" rel="noreferrer">
                MLflow run <ExternalLink size={11} style={{ verticalAlign: '-1px' }} />
              </a>
            )}
            {experimentLink && (
              <a className="link" href={experimentLink} target="_blank" rel="noreferrer">
                Experiment <ExternalLink size={11} style={{ verticalAlign: '-1px' }} />
              </a>
            )}
          </div>
        </div>
      </div>

      {!hasOutputs && (
        <div className="banner banner-info">
          Outputs are not available yet. If the run is still in progress, results will appear once
          it succeeds.
        </div>
      )}

      {contribData.length > 0 && (
        <div className="card chart-card">
          <div className="card-title">Channel contribution over time</div>
          <ResponsiveContainer width="100%" height={320}>
            <AreaChart data={contribData} margin={{ top: 6, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eef1f6" />
              <XAxis dataKey="week_start" tick={{ fontSize: 11 }} minTickGap={28} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              {channels.map((c, i) => (
                <Area
                  key={c}
                  type="monotone"
                  dataKey={c}
                  stackId="1"
                  stroke={CHART_COLORS[i % CHART_COLORS.length]}
                  fill={CHART_COLORS[i % CHART_COLORS.length]}
                  fillOpacity={0.65}
                />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}

      {roiData.length > 0 && (
        <div className="card chart-card">
          <div className="card-title">ROI by channel</div>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={roiData} margin={{ top: 6, right: 16, left: 0, bottom: 40 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eef1f6" />
              <XAxis
                dataKey="channel"
                tick={{ fontSize: 11 }}
                angle={-25}
                textAnchor="end"
                interval={0}
                height={60}
              />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="roi" radius={[6, 6, 0, 0]}>
                {roiData.map((_, i) => (
                  <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      {curveData.length > 0 && (
        <div className="card chart-card">
          <div className="card-title">Response / saturation curves</div>
          <div className="card-sub">Predicted response vs spend multiplier, per channel</div>
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={curveData} margin={{ top: 6, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eef1f6" />
              <XAxis
                dataKey="spend_multiplier"
                tick={{ fontSize: 11 }}
                label={{
                  value: 'spend multiplier',
                  position: 'insideBottom',
                  offset: -2,
                  fontSize: 11,
                }}
              />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              {curveChannels.map((c, i) => (
                <Line
                  key={c}
                  type="monotone"
                  dataKey={c}
                  stroke={CHART_COLORS[i % CHART_COLORS.length]}
                  dot={false}
                  strokeWidth={2}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {fitData.length > 0 && (
        <div className="card chart-card">
          <div className="card-title">Actual vs predicted</div>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={fitData} margin={{ top: 6, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eef1f6" />
              <XAxis dataKey="week_start" tick={{ fontSize: 11 }} minTickGap={28} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Line type="monotone" dataKey="actual" stroke="#0E1726" dot={false} strokeWidth={2} />
              <Line
                type="monotone"
                dataKey="predicted"
                stroke="#FF3621"
                dot={false}
                strokeWidth={2}
                strokeDasharray="5 4"
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </>
  );
}
