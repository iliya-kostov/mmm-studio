// Status pill: maps a Databricks job life-cycle/result state (or a registry
// `status` string) onto one of the four pill styles defined in styles.css.

interface PillResolved {
  cls: string;
  label: string;
}

function resolve(
  life?: string | null,
  result?: string | null,
  status?: string | null,
): PillResolved {
  const n = (status || '').toUpperCase();

  if (result === 'SUCCESS' || n === 'SUCCEEDED' || n === 'SUCCESS' || n === 'COMPLETED') {
    return { cls: 'pill-success', label: 'SUCCEEDED' };
  }
  if (
    result === 'FAILED' ||
    result === 'TIMEDOUT' ||
    result === 'CANCELED' ||
    n === 'FAILED' ||
    n === 'ERROR'
  ) {
    return { cls: 'pill-failed', label: result || n || 'FAILED' };
  }
  if (life === 'RUNNING' || life === 'TERMINATING' || n === 'RUNNING') {
    return { cls: 'pill-running', label: 'RUNNING' };
  }
  if (
    life === 'PENDING' ||
    life === 'QUEUED' ||
    life === 'BLOCKED' ||
    n === 'PENDING' ||
    n === 'QUEUED'
  ) {
    return { cls: 'pill-pending', label: 'PENDING' };
  }
  if (life) return { cls: 'pill-running', label: life };
  return { cls: 'pill-pending', label: n || 'PENDING' };
}

interface StatusPillProps {
  life?: string | null;
  result?: string | null;
  status?: string | null;
}

export function StatusPill({ life, result, status }: StatusPillProps) {
  const { cls, label } = resolve(life, result, status);
  return (
    <span className={`pill ${cls}`}>
      <span className="dot" /> {label}
    </span>
  );
}
