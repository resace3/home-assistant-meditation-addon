import type {
  Diagnostics,
  Health,
  HistoryFilters,
  Meditation,
  MeditationSession,
  MeditationStats,
  SessionPage,
  Sound,
  UserSettings,
} from './types';
import { DEFAULT_SETTINGS } from './types';

const API_ROOT = 'api/v1';
const MUTATION_HEADER = { 'X-Meditation-Request': '1' };

function eventId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export class ApiError extends Error {
  readonly status: number;
  readonly detail?: unknown;

  constructor(message: string, status = 0, detail?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

function endpoint(path: string): string {
  return `${API_ROOT}/${path.replace(/^\/+/, '')}`;
}

export function ingressSafeUrl(path: string): string {
  if (!path) return '';
  const value = path.trim();
  if (/^https?:\/\//i.test(value)) {
    const url = new URL(value);
    return url.origin === window.location.origin ? url.href : '';
  }
  return value.replace(/^\/+/, '');
}

function queryString(values: Record<string, string | number | undefined>): string {
  const query = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => {
    if (value !== undefined && value !== '') query.set(key, String(value));
  });
  const encoded = query.toString();
  return encoded ? `?${encoded}` : '';
}

function errorMessage(payload: unknown, fallback: string): string {
  if (payload && typeof payload === 'object') {
    const record = payload as Record<string, unknown>;
    if (record.error && typeof record.error === 'object') {
      const nested = record.error as Record<string, unknown>;
      if (typeof nested.message === 'string') return nested.message;
      if (typeof nested.details === 'string') return nested.details;
    }
    const detail = record.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((item) => (item && typeof item === 'object' && 'msg' in item ? String(item.msg) : String(item)))
        .join('; ');
    }
    if (typeof record.message === 'string') return record.message;
  }
  return fallback;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  if (init.body !== undefined) headers.set('Content-Type', 'application/json');

  let response: Response;
  try {
    response = await fetch(endpoint(path), {
      credentials: 'same-origin',
      cache: 'no-store',
      ...init,
      headers,
    });
  } catch (error) {
    throw new ApiError(error instanceof Error ? error.message : 'Unable to reach the meditation add-on.');
  }

  const contentType = response.headers.get('content-type') ?? '';
  const payload = response.status === 204
    ? undefined
    : contentType.includes('application/json')
      ? await response.json().catch(() => undefined)
      : await response.text().catch(() => undefined);

  if (!response.ok) {
    throw new ApiError(errorMessage(payload, `Request failed (${response.status}).`), response.status, payload);
  }

  return payload as T;
}

function unwrap<T>(value: unknown): T {
  if (value && typeof value === 'object' && 'data' in value) return (value as { data: T }).data;
  return value as T;
}

function numberValue(value: unknown, fallback = 0): number {
  const parsed = typeof value === 'number' ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function booleanValue(value: unknown, fallback = false): boolean {
  if (typeof value === 'boolean') return value;
  if (value === 1 || value === '1' || value === 'true') return true;
  if (value === 0 || value === '0' || value === 'false') return false;
  return fallback;
}

function normalizeMeditation(value: any): Meditation {
  return {
    id: numberValue(value.id),
    slug: String(value.slug ?? value.id ?? ''),
    name: String(value.name ?? 'Untitled meditation'),
    description: String(value.description ?? ''),
    category: String(value.category ?? 'general'),
    default_duration_sec: numberValue(value.default_duration_sec ?? value.defaultDurationSec, 600),
    audio_url: value.audio_url ?? value.guidance_audio_url ?? null,
    guidance_audio_url: value.guidance_audio_url ?? value.audio_url ?? null,
    enabled: booleanValue(value.enabled, true),
  };
}

function normalizeSound(value: any): Sound {
  const rawVolume = numberValue(value.default_volume, 0.7);
  return {
    id: numberValue(value.id),
    slug: String(value.slug ?? value.id ?? ''),
    name: String(value.name ?? 'Untitled sound'),
    category: String(value.category ?? 'ambient'),
    default_volume: rawVolume > 1 ? rawVolume / 100 : rawVolume,
    loop_enabled: booleanValue(value.loop_enabled, true),
    audio_url: value.audio_url ?? null,
    enabled: booleanValue(value.enabled, true),
    license_name: value.license_name ? String(value.license_name) : undefined,
    attribution: value.attribution ? String(value.attribution) : undefined,
  };
}

export function normalizeSession(value: any): MeditationSession {
  const meditation = value.meditation ?? {};
  const sound = value.sound ?? {};
  return {
    id: value.id === undefined ? undefined : numberValue(value.id),
    session_uuid: String(value.session_uuid ?? value.uuid ?? ''),
    meditation_id: numberValue(value.meditation_id ?? meditation.id),
    meditation_name: String(value.meditation_name ?? meditation.name ?? 'Meditation'),
    sound_id: value.sound_id == null ? null : numberValue(value.sound_id),
    sound_name: value.sound_name ?? sound.name ?? null,
    started_at: String(value.started_at ?? value.created_at ?? new Date().toISOString()),
    ended_at: value.ended_at ? String(value.ended_at) : null,
    planned_duration_sec: numberValue(value.planned_duration_sec, 0),
    listened_duration_sec: numberValue(value.listened_duration_sec, 0),
    paused_duration_sec: numberValue(value.paused_duration_sec, 0),
    completion_percent: numberValue(value.completion_percent, 0),
    completed: booleanValue(value.completed, value.status === 'completed'),
    status: String(value.status ?? 'in_progress') as MeditationSession['status'],
    is_playing: value.is_playing === undefined ? undefined : booleanValue(value.is_playing),
  };
}

function chartPoints(value: unknown): Array<{ label: string; value: number }> {
  if (!Array.isArray(value)) return [];
  return value.map((point, index) => {
    if (point && typeof point === 'object') {
      const row = point as Record<string, unknown>;
      return {
        label: String(row.label ?? row.date ?? row.week_start ?? row.week ?? index + 1),
        value: numberValue(row.value ?? row.minutes ?? row.sessions ?? row.completion_percent),
      };
    }
    return { label: String(index + 1), value: numberValue(point) };
  });
}

function normalizeSettings(value: any): UserSettings {
  const motion = ['system', 'reduce', 'allow'].includes(value?.reduced_motion_override)
    ? value.reduced_motion_override as UserSettings['reduced_motion_override']
    : DEFAULT_SETTINGS.reduced_motion_override;
  return {
    default_meditation_id: value?.default_meditation_id == null ? DEFAULT_SETTINGS.default_meditation_id : numberValue(value.default_meditation_id),
    default_duration_sec: numberValue(value?.default_duration_sec, DEFAULT_SETTINGS.default_duration_sec),
    end_chime_enabled: booleanValue(value?.end_chime_enabled, DEFAULT_SETTINGS.end_chime_enabled),
    chime_volume: numberValue(value?.chime_volume, DEFAULT_SETTINGS.chime_volume),
    remember_last_meditation: booleanValue(value?.remember_last_meditation, DEFAULT_SETTINGS.remember_last_meditation),
    remember_last_sound: booleanValue(value?.remember_last_sound, DEFAULT_SETTINGS.remember_last_sound),
    auto_resume_interrupted: booleanValue(value?.auto_resume_interrupted, DEFAULT_SETTINGS.auto_resume_interrupted),
    breathing_animation_enabled: booleanValue(value?.breathing_animation_enabled, DEFAULT_SETTINGS.breathing_animation_enabled),
    inhale_sec: numberValue(value?.inhale_sec, DEFAULT_SETTINGS.inhale_sec),
    hold_sec: numberValue(value?.hold_sec, DEFAULT_SETTINGS.hold_sec),
    exhale_sec: numberValue(value?.exhale_sec, DEFAULT_SETTINGS.exhale_sec),
    pause_sec: numberValue(value?.pause_sec, DEFAULT_SETTINGS.pause_sec),
    start_breathing_with_session: booleanValue(value?.start_breathing_with_session, DEFAULT_SETTINGS.start_breathing_with_session),
    breathing_cue_sound_enabled: booleanValue(value?.breathing_cue_sound_enabled, DEFAULT_SETTINGS.breathing_cue_sound_enabled),
    reduced_motion_override: motion,
    default_sound_id: value?.default_sound_id == null ? DEFAULT_SETTINGS.default_sound_id : numberValue(value.default_sound_id),
    sound_volume: numberValue(value?.sound_volume, DEFAULT_SETTINGS.sound_volume),
    voice_volume: numberValue(value?.voice_volume, DEFAULT_SETTINGS.voice_volume),
    fade_in_sec: numberValue(value?.fade_in_sec, DEFAULT_SETTINGS.fade_in_sec),
    fade_out_sec: numberValue(value?.fade_out_sec, DEFAULT_SETTINGS.fade_out_sec),
    retention_days: numberValue(value?.retention_days, DEFAULT_SETTINGS.retention_days),
    home_assistant_entities_enabled: booleanValue(value?.home_assistant_entities_enabled, DEFAULT_SETTINGS.home_assistant_entities_enabled),
    entity_update_interval_sec: numberValue(value?.entity_update_interval_sec, DEFAULT_SETTINGS.entity_update_interval_sec),
    fire_home_assistant_events: booleanValue(value?.fire_home_assistant_events, DEFAULT_SETTINGS.fire_home_assistant_events),
  };
}

function settingsPayload(settings: Partial<UserSettings>): Partial<UserSettings> {
  const result: Partial<UserSettings> = {};
  (Object.keys(DEFAULT_SETTINGS) as Array<keyof UserSettings>).forEach((key) => {
    if (Object.prototype.hasOwnProperty.call(settings, key)) {
      Object.assign(result, { [key]: settings[key] });
    }
  });
  return result;
}

export const api = {
  health: async (): Promise<Health> => unwrap(await request<Health>('health')),

  meditations: async (): Promise<Meditation[]> => {
    const payload = unwrap<any>(await request('meditations'));
    const values = Array.isArray(payload) ? payload : payload?.items ?? [];
    return values.map(normalizeMeditation).filter((item: Meditation) => item.enabled);
  },

  sounds: async (): Promise<Sound[]> => {
    const payload = unwrap<any>(await request('sounds'));
    const values = Array.isArray(payload) ? payload : payload?.items ?? [];
    return values.map(normalizeSound).filter((item: Sound) => item.enabled);
  },

  settings: async (): Promise<UserSettings> => {
    const payload = unwrap<Partial<UserSettings>>(await request('settings'));
    return normalizeSettings(payload);
  },

  updateSettings: async (settings: Partial<UserSettings>): Promise<UserSettings> => {
    const payload = unwrap<Partial<UserSettings>>(await request('settings', {
      method: 'PUT',
      headers: MUTATION_HEADER,
      body: JSON.stringify(settingsPayload(settings)),
    }));
    return normalizeSettings(payload);
  },

  sessions: async (filters: HistoryFilters): Promise<SessionPage> => {
    const payload = unwrap<any>(await request(`sessions${queryString({
      date_from: filters.date_from,
      date_to: filters.date_to,
      meditation_id: filters.meditation_id,
      status: filters.status,
      page: filters.page,
      page_size: filters.page_size,
    })}`));
    const values = Array.isArray(payload) ? payload : payload?.items ?? [];
    const page = numberValue(payload?.page, filters.page);
    const total = numberValue(payload?.total, values.length);
    const pageSize = numberValue(payload?.page_size, filters.page_size);
    return {
      items: values.map(normalizeSession),
      total,
      page,
      page_size: pageSize,
      pages: numberValue(payload?.pages, Math.max(1, Math.ceil(total / Math.max(1, pageSize)))),
    };
  },

  session: async (uuid: string): Promise<MeditationSession> =>
    normalizeSession(unwrap(await request(`sessions/${encodeURIComponent(uuid)}`))),

  startSession: async (body: {
    meditation_id: number;
    sound_id: number | null;
    planned_duration_sec: number;
    idempotency_key: string;
    session_uuid?: string;
  }): Promise<MeditationSession> => normalizeSession(unwrap(await request('sessions', {
    method: 'POST',
    headers: MUTATION_HEADER,
    body: JSON.stringify(body),
  }))),

  lifecycle: async (
    uuid: string,
    action: 'heartbeat' | 'pause' | 'resume' | 'stop' | 'complete',
    body: { event_id: string; listened_position_sec?: number },
    keepalive = false,
  ): Promise<MeditationSession> => normalizeSession(unwrap(await request(
    `sessions/${encodeURIComponent(uuid)}/${action}`,
    {
      method: 'POST',
      headers: MUTATION_HEADER,
      body: JSON.stringify(body),
      keepalive,
    },
  ))),

  breathingPhase: async (phase: 'inhale' | 'hold' | 'exhale' | 'pause' | 'idle', sessionUuid?: string): Promise<void> => {
    await request('breathing/phase', {
      method: 'POST',
      headers: MUTATION_HEADER,
      body: JSON.stringify({ event_id: eventId(), phase, session_uuid: sessionUuid ?? null }),
    });
  },

  deleteSession: async (uuid: string): Promise<void> => {
    await request(`sessions/${encodeURIComponent(uuid)}`, { method: 'DELETE', headers: MUTATION_HEADER });
  },

  clearHistory: async (): Promise<void> => {
    await request('sessions', { method: 'DELETE', headers: MUTATION_HEADER });
  },

  purgeHistory: async (): Promise<{ deleted_sessions: number; deleted_events: number }> =>
    request('sessions/purge', {
      method: 'POST',
      headers: MUTATION_HEADER,
      body: JSON.stringify({ confirmation: 'DELETE_ALL_MEDITATION_HISTORY' }),
    }),

  stats: async (): Promise<MeditationStats> => {
    const value = unwrap<any>(await request('stats'));
    return {
      sessions_this_week: numberValue(value.sessions_this_week),
      total_minutes_this_week: numberValue(value.total_minutes_this_week),
      sessions_this_month: numberValue(value.sessions_this_month),
      total_meditation_sec: numberValue(value.total_meditation_sec ?? value.total_listened_sec ?? value.total_duration_sec),
      total_minutes_today: numberValue(value.total_minutes_today),
      current_streak_days: numberValue(value.current_streak_days ?? value.current_streak),
      longest_streak_days: numberValue(value.longest_streak_days ?? value.longest_streak),
      minutes_by_day: chartPoints(value.minutes_by_day),
      sessions_by_week: chartPoints(value.sessions_by_week),
      completion_over_time: chartPoints(value.completion_over_time ?? value.completion_percentage_over_time),
    };
  },

  diagnostics: async (): Promise<Diagnostics> => {
    const value = unwrap<any>(await request('diagnostics'));
    const counts = value.counts ?? {};
    const connection = value.home_assistant_connected ?? value.home_assistant_connection;
    return {
      addon_version: value.addon_version ?? value.add_on_version,
      schema_version: value.schema_version,
      home_assistant_connected: typeof connection === 'string'
        ? ['connected', 'ok', 'available', 'true'].includes(connection.toLowerCase())
        : booleanValue(connection),
      database_size_bytes: numberValue(value.database_size_bytes),
      database_path: value.database_path,
      meditation_count: numberValue(value.meditation_count ?? counts.meditations),
      sound_count: numberValue(value.sound_count ?? counts.sounds),
      session_count: numberValue(value.session_count ?? counts.meditation_sessions ?? counts.sessions),
      last_entity_update: value.last_entity_update ?? value.last_successful_entity_update ?? null,
      architecture: value.architecture,
      frontend_version: value.frontend_version,
    };
  },

  exportCsvUrl: endpoint('export.csv'),
  exportJsonUrl: endpoint('export.json'),
  diagnosticsUrl: endpoint('diagnostics?download=1'),
};
