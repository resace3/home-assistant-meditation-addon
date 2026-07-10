import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api';
import { Icon, type IconName } from '../icons';
import type { ChartPoint, HistoryFilters, Meditation, MeditationSession, MeditationStats, SessionPage } from '../types';
import { Dialog, EmptyState, InlineError, Spinner } from './ui';

interface HistoryTabProps {
  active: boolean;
  meditations: Meditation[];
  revision: number;
  notify: (message: string, tone?: 'success' | 'error' | 'info') => void;
}

const EMPTY_PAGE: SessionPage = { items: [], total: 0, page: 1, page_size: 10, pages: 1 };
const EMPTY_STATS: MeditationStats = {
  sessions_this_week: 0,
  sessions_this_month: 0,
  total_meditation_sec: 0,
  total_minutes_today: 0,
  current_streak_days: 0,
  longest_streak_days: 0,
  minutes_by_day: [],
  sessions_by_week: [],
  completion_over_time: [],
};

const initialFilters: HistoryFilters = {
  date_from: '',
  date_to: '',
  meditation_id: '',
  status: '',
  page: 1,
  page_size: 10,
};

function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  if (total < 60) return `${total}s`;
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  return hours ? `${hours}h ${minutes}m` : `${minutes} min`;
}

function formatTotal(seconds: number): string {
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`;
  return `${Math.floor(seconds / 3600)}h ${Math.round((seconds % 3600) / 60)}m`;
}

function dateParts(value: string): { date: string; time: string } {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return { date: 'Unknown', time: '—' };
  return {
    date: new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', year: 'numeric' }).format(date),
    time: new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' }).format(date),
  };
}

function statusLabel(status: string): string {
  return ({
    completed: 'Completed',
    stopped_early: 'Stopped early',
    interrupted: 'Interrupted',
    in_progress: 'In progress',
    paused: 'Paused',
  } as Record<string, string>)[status] ?? status.replaceAll('_', ' ');
}

function StatCard({ icon, label, value, detail, tone }: { icon: IconName; label: string; value: string | number; detail: string; tone?: string }) {
  return (
    <article className="stat-card">
      <span className={`stat-card__icon${tone ? ` stat-card__icon--${tone}` : ''}`}><Icon name={icon} /></span>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </article>
  );
}

function Chart({ title, description, points, kind = 'line', suffix = '' }: {
  title: string;
  description: string;
  points: ChartPoint[];
  kind?: 'line' | 'bar';
  suffix?: string;
}) {
  const width = 600;
  const height = 180;
  const paddingX = 34;
  const paddingTop = 20;
  const paddingBottom = 38;
  const max = Math.max(1, ...points.map((point) => point.value));
  const plotHeight = height - paddingTop - paddingBottom;
  const step = points.length > 1 ? (width - paddingX * 2) / (points.length - 1) : 0;
  const coordinates = points.map((point, index) => ({
    x: points.length === 1 ? width / 2 : paddingX + step * index,
    y: paddingTop + plotHeight - (point.value / max) * plotHeight,
    ...point,
  }));
  const summary = points.length
    ? points.map((point) => `${point.label}: ${Math.round(point.value * 10) / 10}${suffix}`).join(', ')
    : 'No activity is available for this period.';

  return (
    <figure className="chart-card">
      <figcaption><strong>{title}</strong><span>{description}</span></figcaption>
      {points.length ? (
        <svg aria-label={`${title}. ${summary}`} className="chart" role="img" viewBox={`0 0 ${width} ${height}`}>
          <line className="chart__grid" x1={paddingX} x2={width - paddingX} y1={paddingTop + plotHeight} y2={paddingTop + plotHeight} />
          <line className="chart__grid chart__grid--faint" x1={paddingX} x2={width - paddingX} y1={paddingTop + plotHeight / 2} y2={paddingTop + plotHeight / 2} />
          {kind === 'line' && coordinates.length > 1 && (
            <polyline className="chart__line" points={coordinates.map(({ x, y }) => `${x},${y}`).join(' ')} />
          )}
          {coordinates.map(({ x, y, label, value }, index) => (
            <g key={`${label}-${index}`}>
              {kind === 'bar' ? (
                <rect className="chart__bar" height={paddingTop + plotHeight - y} rx="5" width={Math.min(44, Math.max(18, step * 0.55 || 44))} x={x - Math.min(44, Math.max(18, step * 0.55 || 44)) / 2} y={y} />
              ) : (
                <circle className="chart__dot" cx={x} cy={y} r="4.5" />
              )}
              <text className="chart__value" textAnchor="middle" x={x} y={Math.max(13, y - 9)}>{Math.round(value)}{suffix}</text>
              <text className="chart__label" textAnchor="middle" x={x} y={height - 13}>{label}</text>
            </g>
          ))}
        </svg>
      ) : <div className="chart__empty"><Icon name="chart" /><span>No activity yet</span></div>}
      <p className="sr-only">{summary}</p>
    </figure>
  );
}

function fallbackCharts(sessions: MeditationSession[]) {
  const today = new Date();
  const days: ChartPoint[] = [];
  for (let offset = 6; offset >= 0; offset -= 1) {
    const day = new Date(today);
    day.setHours(0, 0, 0, 0);
    day.setDate(day.getDate() - offset);
    const next = new Date(day);
    next.setDate(next.getDate() + 1);
    const value = sessions
      .filter((session) => new Date(session.started_at) >= day && new Date(session.started_at) < next)
      .reduce((sum, session) => sum + session.listened_duration_sec / 60, 0);
    days.push({ label: new Intl.DateTimeFormat(undefined, { weekday: 'short' }).format(day), value });
  }
  return {
    minutes: days,
    completion: sessions.slice().reverse().slice(-8).map((session) => ({
      label: new Intl.DateTimeFormat(undefined, { month: 'numeric', day: 'numeric' }).format(new Date(session.started_at)),
      value: session.completion_percent,
    })),
  };
}

export function HistoryTab({ active, meditations, revision, notify }: HistoryTabProps) {
  const [filters, setFilters] = useState<HistoryFilters>(initialFilters);
  const [page, setPage] = useState<SessionPage>(EMPTY_PAGE);
  const [stats, setStats] = useState<MeditationStats>(EMPTY_STATS);
  const [loading, setLoading] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState('');
  const [details, setDetails] = useState<MeditationSession | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<MeditationSession | null>(null);
  const [deleting, setDeleting] = useState(false);
  const requestId = useRef(0);

  const load = useCallback(async () => {
    if (!active) return;
    const id = ++requestId.current;
    setLoading(true);
    setError('');
    try {
      const [sessions, statistics] = await Promise.all([api.sessions(filters), api.stats()]);
      if (id !== requestId.current) return;
      setPage(sessions);
      setStats(statistics);
      setLoaded(true);
    } catch (caught) {
      if (id === requestId.current) setError(caught instanceof Error ? caught.message : 'History could not be loaded.');
    } finally {
      if (id === requestId.current) setLoading(false);
    }
  }, [active, filters]);

  useEffect(() => { void load(); }, [load, revision]);

  const updateFilter = (key: keyof HistoryFilters, value: string | number) => {
    setFilters((current) => ({ ...current, [key]: value, page: key === 'page' ? Number(value) : 1 }));
  };

  const removeSession = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await api.deleteSession(deleteTarget.session_uuid);
      setDeleteTarget(null);
      setDetails(null);
      notify('The session was removed from your visible history.', 'success');
      await load();
    } catch (caught) {
      notify(caught instanceof Error ? caught.message : 'The history entry could not be deleted.', 'error');
    } finally {
      setDeleting(false);
    }
  };

  const fallback = useMemo(() => fallbackCharts(page.items), [page.items]);
  const minutesByDay = stats.minutes_by_day.length ? stats.minutes_by_day : fallback.minutes;
  const completion = stats.completion_over_time.length ? stats.completion_over_time : fallback.completion;
  const sessionWeeks = stats.sessions_by_week;
  const hasFilters = Boolean(filters.date_from || filters.date_to || filters.meditation_id || filters.status);

  return (
    <div className="history-view">
      <div className="page-intro">
        <div><span className="eyebrow">Your practice</span><h2>Meditation history</h2><p>Progress based on actual listened time, stored locally in Home Assistant.</p></div>
        <div className="button-group">
          <a className="button button--quiet" download href={api.exportCsvUrl}><Icon name="download" />CSV</a>
          <a className="button button--quiet" download href={api.exportJsonUrl}><Icon name="download" />JSON</a>
        </div>
      </div>

      <section aria-label="Meditation summary" className="stats-grid">
        <StatCard detail="sessions" icon="clock" label="This week" value={stats.sessions_this_week} />
        <StatCard detail="sessions" icon="calendar" label="This month" tone="blue" value={stats.sessions_this_month} />
        <StatCard detail="meditated" icon="breath" label="Total time" tone="green" value={formatTotal(stats.total_meditation_sec)} />
        <StatCard detail="days" icon="streak" label="Current streak" tone="orange" value={stats.current_streak_days} />
        <StatCard detail="days" icon="sparkles" label="Longest streak" tone="purple" value={stats.longest_streak_days} />
      </section>

      <section aria-labelledby="charts-heading" className="history-section">
        <div className="section-heading"><div><span className="eyebrow">Trends</span><h2 id="charts-heading">Stats & charts</h2></div></div>
        <div className="charts-grid">
          <Chart description="Actual minutes in the last 7 days" kind="bar" points={minutesByDay} title="Minutes by day" suffix="m" />
          <Chart description="Completed and stopped sessions" kind="bar" points={sessionWeeks} title="Sessions by week" />
          <Chart description="Planned time that you listened" points={completion} title="Completion over time" suffix="%" />
        </div>
      </section>

      <section aria-labelledby="session-history-heading" className="history-section history-section--table">
        <div className="section-heading">
          <div><span className="eyebrow">Detailed records</span><h2 id="session-history-heading">Session history</h2></div>
          <span className="record-count">{page.total} {page.total === 1 ? 'session' : 'sessions'}</span>
        </div>

        <div className="filters" aria-label="History filters">
          <div><label htmlFor="history-from">From</label><input id="history-from" onChange={(event) => updateFilter('date_from', event.target.value)} type="date" value={filters.date_from} /></div>
          <div><label htmlFor="history-to">To</label><input id="history-to" min={filters.date_from || undefined} onChange={(event) => updateFilter('date_to', event.target.value)} type="date" value={filters.date_to} /></div>
          <div><label htmlFor="history-meditation">Meditation</label><select id="history-meditation" onChange={(event) => updateFilter('meditation_id', event.target.value)} value={filters.meditation_id}><option value="">All meditations</option>{meditations.map((meditation) => <option key={meditation.id} value={meditation.id}>{meditation.name}</option>)}</select></div>
          <div><label htmlFor="history-status">Status</label><select id="history-status" onChange={(event) => updateFilter('status', event.target.value)} value={filters.status}><option value="">All statuses</option><option value="completed">Completed</option><option value="stopped_early">Stopped early</option><option value="interrupted">Interrupted</option><option value="in_progress">In progress</option></select></div>
          {hasFilters && <button className="text-button filter-reset" onClick={() => setFilters(initialFilters)} type="button"><Icon name="x" size={16} />Clear filters</button>}
        </div>

        {error && <InlineError retry={() => void load()}>{error}</InlineError>}
        {loading && !loaded && <div className="content-loading"><Spinner /><span>Loading meditation history…</span></div>}
        {!loading && loaded && !page.items.length && (
          <EmptyState icon="history" title={hasFilters ? 'No matching sessions' : 'Your history starts here'}>
            {hasFilters ? 'Try widening the date range or clearing a filter.' : 'Complete or stop a meditation and its actual listened time will appear here.'}
          </EmptyState>
        )}
        {page.items.length > 0 && (
          <div className={`table-wrap${loading ? ' table-wrap--loading' : ''}`}>
            <table>
              <thead><tr><th>Date</th><th>Start</th><th>Meditation</th><th>Planned</th><th>Listened</th><th>Completion</th><th>Sound</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>
                {page.items.map((item) => {
                  const date = dateParts(item.started_at);
                  return (
                    <tr key={item.session_uuid}>
                      <td data-label="Date">{date.date}</td>
                      <td data-label="Start">{date.time}</td>
                      <td data-label="Meditation"><strong>{item.meditation_name}</strong></td>
                      <td data-label="Planned">{formatDuration(item.planned_duration_sec)}</td>
                      <td data-label="Listened">{formatDuration(item.listened_duration_sec)}</td>
                      <td data-label="Completion"><div className="completion-cell"><span>{Math.round(item.completion_percent)}%</span><progress aria-label={`${item.meditation_name} completion`} max="100" value={item.completion_percent} /></div></td>
                      <td data-label="Sound">{item.sound_name ?? 'None'}</td>
                      <td data-label="Status"><span className={`status-pill status-pill--${item.status}`}>{statusLabel(item.status)}</span></td>
                      <td className="table-action"><button aria-label={`View ${item.meditation_name} session details`} className="icon-button" onClick={() => setDetails(item)} type="button"><Icon name="chevron" /></button></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {page.total > page.page_size && (
          <nav aria-label="History pages" className="pagination">
            <button aria-label="Previous page" className="button button--quiet" disabled={filters.page <= 1 || loading} onClick={() => updateFilter('page', filters.page - 1)} type="button"><span aria-hidden="true">‹</span> Previous</button>
            <span>Page {filters.page} of {page.pages}</span>
            <button aria-label="Next page" className="button button--quiet" disabled={filters.page >= page.pages || loading} onClick={() => updateFilter('page', filters.page + 1)} type="button">Next <span aria-hidden="true">›</span></button>
          </nav>
        )}
      </section>

      <Dialog
        actions={<><button className="button button--danger-quiet" onClick={() => { setDeleteTarget(details); setDetails(null); }} type="button"><Icon name="trash" />Delete record</button><button className="button button--primary" onClick={() => setDetails(null)} type="button">Done</button></>}
        onClose={() => setDetails(null)}
        open={Boolean(details)}
        title="Session details"
      >
        {details && (
          <dl className="details-list">
            <div><dt>Meditation</dt><dd>{details.meditation_name}</dd></div>
            <div><dt>Started</dt><dd>{dateParts(details.started_at).date} at {dateParts(details.started_at).time}</dd></div>
            <div><dt>Planned duration</dt><dd>{formatDuration(details.planned_duration_sec)}</dd></div>
            <div><dt>Actual listened</dt><dd>{formatDuration(details.listened_duration_sec)}</dd></div>
            <div><dt>Paused time</dt><dd>{formatDuration(details.paused_duration_sec)}</dd></div>
            <div><dt>Completion</dt><dd>{Math.round(details.completion_percent)}%</dd></div>
            <div><dt>Sound</dt><dd>{details.sound_name ?? 'None'}</dd></div>
            <div><dt>Status</dt><dd>{statusLabel(details.status)}</dd></div>
          </dl>
        )}
      </Dialog>

      <Dialog
        actions={<><button className="button button--quiet" disabled={deleting} onClick={() => setDeleteTarget(null)} type="button">Cancel</button><button className="button button--danger" disabled={deleting} onClick={() => void removeSession()} type="button">{deleting ? <><Spinner label="Deleting" />Deleting…</> : 'Delete permanently'}</button></>}
        danger
        description="This removes the selected session from normal history and statistics. Export first if you may need it later."
        onClose={() => !deleting && setDeleteTarget(null)}
        open={Boolean(deleteTarget)}
        title="Remove this history entry?"
      />
    </div>
  );
}
