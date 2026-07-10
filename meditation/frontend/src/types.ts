export type AppTab = 'meditate' | 'history' | 'settings';

export interface Meditation {
  id: number;
  slug: string;
  name: string;
  description: string;
  category: string;
  default_duration_sec: number;
  audio_url?: string | null;
  guidance_audio_url?: string | null;
  enabled: boolean;
}

export interface Sound {
  id: number;
  slug: string;
  name: string;
  category: string;
  default_volume: number;
  loop_enabled: boolean;
  audio_url?: string | null;
  enabled: boolean;
  license_name?: string;
  attribution?: string;
}

export type SessionStatus = 'in_progress' | 'completed' | 'stopped_early' | 'interrupted' | 'paused';

export interface MeditationSession {
  id?: number;
  session_uuid: string;
  meditation_id: number;
  meditation_name: string;
  sound_id: number | null;
  sound_name: string | null;
  started_at: string;
  ended_at: string | null;
  planned_duration_sec: number;
  listened_duration_sec: number;
  paused_duration_sec: number;
  completion_percent: number;
  completed: boolean;
  status: SessionStatus;
  is_playing?: boolean;
}

export interface SessionPage {
  items: MeditationSession[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface ChartPoint {
  label: string;
  value: number;
}

export interface MeditationStats {
  sessions_this_week: number;
  total_minutes_this_week: number;
  sessions_this_month: number;
  total_meditation_sec: number;
  total_minutes_today: number;
  current_streak_days: number;
  longest_streak_days: number;
  minutes_by_day: ChartPoint[];
  sessions_by_week: ChartPoint[];
  completion_over_time: ChartPoint[];
}

export type ReducedMotionOverride = 'system' | 'reduce' | 'allow';

export interface UserSettings {
  default_meditation_id: number | null;
  default_duration_sec: number;
  end_chime_enabled: boolean;
  chime_volume: number;
  remember_last_meditation: boolean;
  remember_last_sound: boolean;
  auto_resume_interrupted: boolean;
  breathing_animation_enabled: boolean;
  inhale_sec: number;
  hold_sec: number;
  exhale_sec: number;
  pause_sec: number;
  start_breathing_with_session: boolean;
  breathing_cue_sound_enabled: boolean;
  reduced_motion_override: ReducedMotionOverride;
  default_sound_id: number | null;
  sound_volume: number;
  voice_volume: number;
  fade_in_sec: number;
  fade_out_sec: number;
  retention_days: number;
  home_assistant_entities_enabled: boolean;
  entity_update_interval_sec: number;
  fire_home_assistant_events: boolean;
}

export interface Diagnostics {
  addon_version?: string;
  schema_version?: string | number;
  home_assistant_connected?: boolean;
  database_size_bytes?: number;
  database_path?: string;
  meditation_count?: number;
  sound_count?: number;
  session_count?: number;
  last_entity_update?: string | null;
  architecture?: string;
  frontend_version?: string;
}

export interface Health {
  status: string;
  home_assistant_connected?: boolean;
}

export interface HistoryFilters {
  date_from: string;
  date_to: string;
  meditation_id: string;
  status: string;
  page: number;
  page_size: number;
}

export const DEFAULT_SETTINGS: UserSettings = {
  default_meditation_id: null,
  default_duration_sec: 300,
  end_chime_enabled: true,
  chime_volume: 0.55,
  remember_last_meditation: true,
  remember_last_sound: true,
  auto_resume_interrupted: false,
  breathing_animation_enabled: true,
  inhale_sec: 4,
  hold_sec: 0,
  exhale_sec: 6,
  pause_sec: 0,
  start_breathing_with_session: true,
  breathing_cue_sound_enabled: false,
  reduced_motion_override: 'system',
  default_sound_id: null,
  sound_volume: 0.7,
  voice_volume: 0.85,
  fade_in_sec: 1,
  fade_out_sec: 2,
  retention_days: 0,
  home_assistant_entities_enabled: true,
  entity_update_interval_sec: 30,
  fire_home_assistant_events: true,
};
