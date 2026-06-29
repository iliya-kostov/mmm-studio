import type { OptionsResponse } from '../api';
import type { ModelConfig } from '../types';
import { toggle } from '../types';

interface ConfigureModelProps {
  options: OptionsResponse | null;
  config: ModelConfig;
  setConfig: (config: ModelConfig) => void;
}

export function ConfigureModel({ options, config, setConfig }: ConfigureModelProps) {
  const update = (patch: Partial<ModelConfig>) => setConfig({ ...config, ...patch });

  if (!options) {
    return (
      <>
        <div className="page-head">
          <div className="page-title">Configure Model</div>
          <div className="page-desc">Loading options for the selected table…</div>
        </div>
        <div className="card">
          <div className="empty">Loading…</div>
        </div>
      </>
    );
  }

  // Target options: any non-spend column that is not a dimension key.
  const targetCols = options.all_columns.filter(
    (c) =>
      !c.startsWith('spend_') &&
      !['week_start', 'brand', 'market', 'region'].includes(c),
  );

  return (
    <>
      <div className="page-head">
        <div className="page-title">Configure Model</div>
        <div className="page-desc">
          Set the segment, variables, model family, and transform hyperparameters.
        </div>
      </div>

      <div className="card">
        <div className="card-title">Segment</div>
        <div className="card-sub">Filter the data to a brand and market</div>
        <div className="grid-2">
          <div className="field">
            <label className="field-label">Brand</label>
            <select value={config.brand} onChange={(e) => update({ brand: e.target.value })}>
              {options.brands.map((b) => (
                <option key={b}>{b}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label className="field-label">Market</label>
            <select value={config.market} onChange={(e) => update({ market: e.target.value })}>
              {options.markets.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </div>
        </div>
        <div className="field" style={{ maxWidth: 320, marginBottom: 0 }}>
          <label className="field-label">Target column</label>
          <select
            value={config.target_col}
            onChange={(e) => update({ target_col: e.target.value })}
          >
            {targetCols.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </div>
      </div>

      <div className="card">
        <div className="card-title">
          Media channels <span className="field-hint">(spend variables)</span>
        </div>
        <div className="card-sub">
          Select the paid-media channels to attribute. Defaults to all 8.
        </div>
        <div className="chips">
          {options.media_cols.map((c) => (
            <span
              key={c}
              className={`chip ${config.media_cols.includes(c) ? 'on' : ''}`}
              onClick={() => update({ media_cols: toggle(config.media_cols, c) })}
            >
              {c}
            </span>
          ))}
        </div>
      </div>

      <div className="card">
        <div className="card-title">Control variables</div>
        <div className="card-sub">Non-media drivers included as controls</div>
        <div className="chips">
          {options.control_cols.map((c) => (
            <span
              key={c}
              className={`chip ${config.control_cols.includes(c) ? 'on' : ''}`}
              onClick={() => update({ control_cols: toggle(config.control_cols, c) })}
            >
              {c}
            </span>
          ))}
        </div>
      </div>

      <div className="card">
        <div className="card-title">Model</div>
        <div className="card-sub">Choose the model family</div>
        <div className="seg">
          <button
            className={config.model_type === 'ridge' ? 'on' : ''}
            onClick={() => update({ model_type: 'ridge' })}
          >
            Ridge
          </button>
          <button
            className={config.model_type === 'log_log' ? 'on' : ''}
            onClick={() => update({ model_type: 'log_log' })}
          >
            Log-Log
          </button>
        </div>
      </div>

      <div className="card">
        <div className="card-title">Hyperparameters</div>
        <div className="card-sub">Adstock, saturation and regularization</div>

        <div className="field">
          <label className="field-label">
            Adstock decay{' '}
            <span className="field-hint">carryover of media effect (0–0.95)</span>
          </label>
          <div className="slider-row">
            <input
              type="range"
              min={0}
              max={0.95}
              step={0.05}
              value={config.adstock_decay}
              onChange={(e) => update({ adstock_decay: parseFloat(e.target.value) })}
            />
            <span className="slider-val">{config.adstock_decay.toFixed(2)}</span>
          </div>
        </div>

        <div className="field">
          <label className="field-label">
            Saturation alpha{' '}
            <span className="field-hint">diminishing returns shape (0.5–3)</span>
          </label>
          <div className="slider-row">
            <input
              type="range"
              min={0.5}
              max={3}
              step={0.1}
              value={config.saturation_alpha}
              onChange={(e) => update({ saturation_alpha: parseFloat(e.target.value) })}
            />
            <span className="slider-val">{config.saturation_alpha.toFixed(1)}</span>
          </div>
        </div>

        <div className="field" style={{ marginBottom: 0 }}>
          <label className="field-label">
            Ridge alpha{' '}
            <span className="field-hint">L2 regularization strength (0.01–10)</span>
          </label>
          <div className="slider-row">
            <input
              type="range"
              min={0.01}
              max={10}
              step={0.01}
              value={config.ridge_alpha}
              onChange={(e) => update({ ridge_alpha: parseFloat(e.target.value) })}
            />
            <span className="slider-val">{config.ridge_alpha.toFixed(2)}</span>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-title">
          Date range <span className="field-hint">(optional)</span>
        </div>
        <div className="card-sub">
          Leave blank to use the full history
          {options.date_min && (
            <>
              {' '}
              ({options.date_min} → {options.date_max})
            </>
          )}
        </div>
        <div className="grid-2">
          <div className="field" style={{ marginBottom: 0 }}>
            <label className="field-label">From</label>
            <input
              type="date"
              value={config.date_from}
              min={options.date_min ?? undefined}
              max={options.date_max ?? undefined}
              onChange={(e) => update({ date_from: e.target.value })}
            />
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label className="field-label">To</label>
            <input
              type="date"
              value={config.date_to}
              min={options.date_min ?? undefined}
              max={options.date_max ?? undefined}
              onChange={(e) => update({ date_to: e.target.value })}
            />
          </div>
        </div>
      </div>
    </>
  );
}
