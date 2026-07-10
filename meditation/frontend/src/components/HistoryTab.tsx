import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api';
import { Icon } from '../icons';
import type { ChartPoint, HistoryFilters, Meditation, MeditationSession, MeditationStats, SessionPage } from '../types';
import { Dialog, EmptyState, InlineError, Spinner } from './ui';

interface HistoryTabProps {
  active: boolean;
  meditations: Meditation[];
  revision: number;
  notify: (message: string, tone?: 'success' | 'error' | 'info') => void;
  onMeditate: () => void;
}

const EMPTY_PAGE: SessionPage = { items: [], total: 0, page: 1, page_size: 10, pages: 1 };
const EMPTY_STATS: MeditationStats = {
  sessions_this_week: 0,
  total_minutes_this_week: 0,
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

function shortChartLabel(label: string): string {
  const date = new Date(`${label}T00:00:00`);
  if (Number.isNaN(date.getTime())) return label;
  return new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' }).format(date);
}

function Chart({ title, description, points, suffix = '' }: {
  title: string;
  description: string;
  points: ChartPoint[];
  suffix?: string;
}) {
  const max = Math.max(1, ...points.map((point) => point.value));
  const summary = points.length
    ? points.map((point) => `${point.label}: ${Math.round(point.value * 10) / 10}${suffix}`).join(', ')
    : 'No activity is available for this period.';

  return (
    <figure className="chart-card">
      <figcaption><strong>{title}</strong><span>{description}</span></figcaption>
      {points.length ? (
        <div aria-label={`${title}. ${summary}`} className="mini-chart" role="img">
          {points.map((point, index) => (
            <div className="mini-chart__day" key={`${point.label}-${index}`}>
              <strong>{Math.round(point.value)}{suffix}</strong>
              <span className="mini-chart__track"><span style={{ height: `${Math.max(2, (point.value / max) * 100)}%` }} /></span>
              <small>{shortChartLabel(point.label)}</small>
            </div>
          ))}
        </div>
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

export function HistoryTab({ active, meditations, revision, notify, onMeditate }: HistoryTabProps) {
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
  const hasFilters = Boolean(filters.date_from || filters.date_to || filters.meditation_id || filters.status);

  return (
    <div className="history-view">
      <div className="page-intro">
        <div><h1>History</h1><p>A quiet record of your practice, stored on this Home Assistant device.</p></div>
        <details className="secondary-menu"><summary><Icon name="download" />Export</summary><div><a download href={api.exportCsvUrl}>CSV</a><a download href={api.exportJsonUrl}>JSON</a></div></details>
      </div>

      <section aria-label="Meditation summary" className="history-summary card">
        <div><strong>{stats.sessions_this_week}</strong><span>Sessions this week</span></div>
        <div><strong>{Math.round(stats.total_minutes_this_week)}</strong><span>Minutes this week</span></div>
        <div><strong>{stats.current_streak_days} {stats.current_streak_days === 1 ? 'day' : 'days'}</strong><span>Current streak</span></div>
      </section>

      <section aria-label="Minutes meditated during the past seven days" className="history-section card">
        <Chart description="Actual minutes listened during the past seven days" points={minutesByDay} title="Minutes this week" suffix="m" />
      </section>

      <section aria-labelledby="session-history-heading" className="history-section card">
        <div className="section-heading">
          <div><h2 id="session-history-heading">Recent sessions</h2></div>
          <span className="record-count">{page.total} {page.total === 1 ? 'session' : 'sessions'}</span>
        </div>

        <details className="history-filters">
          <summary><Icon name="settings" />Filter</summary>
          <div className="filters" aria-label="History filters">
            <div><label htmlFor="history-from">From</label><input id="history-from" onChange={(event) => updateFilter('date_from', event.target.value)} type="date" value={filters.date_from} /></div>
            <div><label htmlFor="history-to">To</label><input id="history-to" min={filters.date_from || undefined} onChange={(event) => updateFilter('date_to', event.target.value)} type="date" value={filters.date_to} /></div>
            <div><label htmlFor="history-meditation">Practice</label><select id="history-meditation" onChange={(event) => updateFilter('meditation_id', event.target.value)} value={filters.meditation_id}><option value="">All practices</option>{meditations.map((meditation) => <option key={meditation.id} value={meditation.id}>{meditation.name}</option>)}</select></div>
            {hasFilters && <button className="text-button filter-reset" onClick={() => setFilters(initialFilters)} type="button"><Icon name="x" size={16} />Clear filters</button>}
          </div>
        </details>

        {error && <InlineError retry={() => void load()}>{error}</InlineError>}
        {loading && !loaded && <div className="content-loading"><Spinner /><span>Loading meditation history…</span></div>}
        {!loading && loaded && !page.items.length && (
          <EmptyState icon="history" title={hasFilters ? 'No matching sessions' : 'No meditation sessions yet.'}>
            {hasFilters ? 'Try widening the date range or clearing a filter.' : 'Your completed and interrupted sessions will appear here.'}
            {!hasFilters && <button className="button button--primary" onClick={onMeditate} type="button">Meditate</button>}
          </EmptyState>
        )}
        {page.items.length > 0 && (
          <div className={`session-list${loading ? ' session-list--loading' : ''}`}>
            {page.items.map((item) => {
              const date = dateParts(item.started_at);
              return (
                <button className="session-row" key={item.session_uuid} onClick={() => setDetails(item)} type="button">
                  <span className="session-row__date"><strong>{date.date}</strong><small>{date.time}</small></span>
                  <span className="session-row__practice"><strong>{item.meditation_name}</strong><small>{formatDuration(item.planned_duration_sec)} planned</small></span>
                  <span className="session-row__listened"><strong>{formatDuration(item.listened_duration_sec)}</strong><small>listened</small></span>
                  <span className={`status-pill status-pill--${item.status}`}>{statusLabel(item.status)}</span>
                  <Icon name="chevron" />
                </button>
              );
            })}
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
