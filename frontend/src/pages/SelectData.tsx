import { useEffect, useState } from 'react';
import { Database, Table2 } from 'lucide-react';
import { api } from '../api';
import type { PreviewResponse, TableInfo } from '../api';

interface SelectDataProps {
  tables: TableInfo[];
  selected: string;
  setSelected: (table: string) => void;
  preview: PreviewResponse | null;
  setPreview: (preview: PreviewResponse | null) => void;
}

export function SelectData({
  tables,
  selected,
  setSelected,
  preview,
  setPreview,
}: SelectDataProps) {
  const [loading, setLoading] = useState(false);
  const current = tables.find((t) => t.table === selected);

  useEffect(() => {
    if (selected) {
      setLoading(true);
      api
        .preview(selected)
        .then(setPreview)
        .catch(() => setPreview(null))
        .finally(() => setLoading(false));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected]);

  return (
    <>
      <div className="page-head">
        <div className="page-title">Select Data</div>
        <div className="page-desc">
          Choose the Unity Catalog input table that powers your marketing mix model.
        </div>
      </div>

      <div className="card">
        <div className="card-title">Input table</div>
        <div className="card-sub">
          Tables available in <code>your inputs schema</code>
        </div>
        <div className="field" style={{ maxWidth: 420, marginBottom: 0 }}>
          <select value={selected} onChange={(e) => setSelected(e.target.value)}>
            {tables.length === 0 && <option>Loading…</option>}
            {tables.map((t) => (
              <option key={t.table} value={t.table}>
                {t.table}
              </option>
            ))}
          </select>
        </div>
      </div>

      {current && (
        <div className="card">
          <div className="card-title">
            <Table2 size={15} style={{ verticalAlign: '-2px', marginRight: 6 }} />
            Schema
          </div>
          <div className="card-sub">{current.columns.length} columns</div>
          <div className="chips">
            {current.columns.map((col) => (
              <span key={col.name} className="chip readonly" title={col.type}>
                {col.name} <span style={{ opacity: 0.6 }}>· {col.type}</span>
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-title">Sample rows</div>
        <div className="card-sub">
          {loading ? 'Loading preview…' : `First ${preview?.rows.length ?? 0} rows`}
        </div>
        {preview && preview.rows.length > 0 ? (
          <div className="tbl-wrap">
            <table className="data">
              <thead>
                <tr>
                  {preview.columns.map((c) => (
                    <th key={c}>{c}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.rows.map((row, i) => (
                  <tr key={i}>
                    {preview.columns.map((c) => (
                      <td key={c}>{String(row[c] ?? '')}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          !loading && (
            <div className="empty">
              <Database size={28} className="empty-icon" />
              <div>No preview available.</div>
            </div>
          )
        )}
      </div>
    </>
  );
}
