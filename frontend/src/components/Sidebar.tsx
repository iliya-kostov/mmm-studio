import {
  Activity,
  ChartColumn,
  ChevronLeft,
  ChevronRight,
  Database,
  History,
  Mail,
  Play,
  SlidersHorizontal,
  Zap,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import type { PageKey } from '../types';

interface NavEntry {
  key: PageKey;
  n: number;
  icon: LucideIcon;
  title: string;
  sub: string;
}

const NAV: NavEntry[] = [
  { key: 'data', n: 1, icon: Database, title: 'Select Data', sub: 'Choose your input table' },
  { key: 'configure', n: 2, icon: SlidersHorizontal, title: 'Configure Model', sub: 'Parameters & model type' },
  { key: 'results', n: 3, icon: ChartColumn, title: 'Results', sub: 'Contributions, ROI & curves' },
  { key: 'history', n: 4, icon: History, title: 'Run History', sub: 'Past generations' },
];

interface SidebarProps {
  page: PageKey;
  setPage: (page: PageKey) => void;
  collapsed: boolean;
  setCollapsed: (collapsed: boolean) => void;
  onPreview: () => void;
  onGenerate: () => void;
  canGenerate: boolean;
  generating: boolean;
}

export function Sidebar({
  page,
  setPage,
  collapsed,
  setCollapsed,
  onPreview,
  onGenerate,
  canGenerate,
  generating,
}: SidebarProps) {
  return (
    <aside className={`sidebar ${collapsed ? 'collapsed' : ''}`}>
      <div className="brand">
        <div className="brand-logo">
          <Activity size={20} />
        </div>
        <div className="brand-text">
          <div className="brand-title">MMM Studio</div>
          <div className="brand-tag">Self-serve Marketing Mix Modeling</div>
        </div>
        <button
          className="collapse-btn"
          onClick={() => setCollapsed(!collapsed)}
          title="Toggle sidebar"
        >
          {collapsed ? <ChevronRight size={15} /> : <ChevronLeft size={15} />}
        </button>
      </div>

      <div className="section-label">Navigation</div>
      <nav className="nav">
        {NAV.map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.key}
              className={`nav-item ${page === item.key ? 'active' : ''}`}
              onClick={() => setPage(item.key)}
              title={item.title}
            >
              <Icon size={19} className="nav-icon" />
              <div className="nav-text">
                <div className="nav-title">{item.title}</div>
                <div className="nav-sub">{item.sub}</div>
              </div>
              <span className="nav-badge">{item.n}</span>
            </button>
          );
        })}
      </nav>

      <div className="actions">
        <div className="section-label" style={{ padding: '4px 6px 2px' }}>
          Actions
        </div>
        <button className="btn-action btn-green" onClick={onPreview}>
          <Play size={16} fill="currentColor" />
          <span>Preview Data</span>
        </button>
        <button
          className="btn-action btn-orange"
          onClick={onGenerate}
          disabled={!canGenerate || generating}
        >
          {generating ? <span className="spinner" /> : <Zap size={16} fill="currentColor" />}
          <span>{generating ? 'Generating…' : 'Generate Model'}</span>
        </button>
      </div>

      <div className="footer">
        <div className="footer-label">BUILT BY</div>
        <div className="footer-email">
          <Mail size={14} /> your-team@example.com
        </div>
        <div className="footer-note">Contact for questions or feedback</div>
      </div>
    </aside>
  );
}
