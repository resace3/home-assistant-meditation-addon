import { DEFAULT_SETTINGS, type Meditation, type MeditationSession, type Sound, type UserSettings } from '../types';

export const meditations: Meditation[] = [
  {
    id: 1,
    slug: 'calm-relax',
    name: 'Calm & Relax',
    description: 'Relax your mind and body',
    category: 'calm',
    default_duration_sec: 600,
    audio_url: 'api/v1/audio/meditations/calm-relax',
    enabled: true,
  },
  {
    id: 2,
    slug: 'deep-sleep',
    name: 'Deep Sleep',
    description: 'Ease into restful sleep',
    category: 'sleep',
    default_duration_sec: 900,
    audio_url: 'api/v1/audio/meditations/deep-sleep',
    enabled: true,
  },
];

export const sounds: Sound[] = [
  {
    id: 1,
    slug: 'gentle-rain',
    name: 'Gentle Rain',
    category: 'nature',
    default_volume: 0.7,
    loop_enabled: true,
    audio_url: 'api/v1/audio/sounds/gentle-rain',
    enabled: true,
  },
  {
    id: 2,
    slug: 'forest',
    name: 'Forest',
    category: 'nature',
    default_volume: 0.7,
    loop_enabled: true,
    audio_url: 'api/v1/audio/sounds/forest',
    enabled: true,
  },
];

export const settings: UserSettings = {
  ...DEFAULT_SETTINGS,
  default_meditation_id: 1,
  default_sound_id: 1,
  fade_in_sec: 0,
  fade_out_sec: 0,
};

export const activeSession: MeditationSession = {
  id: 1,
  session_uuid: 'session-123',
  meditation_id: 1,
  meditation_name: 'Calm & Relax',
  sound_id: 1,
  sound_name: 'Gentle Rain',
  started_at: '2026-07-10T10:00:00Z',
  ended_at: null,
  planned_duration_sec: 600,
  listened_duration_sec: 0,
  paused_duration_sec: 0,
  completion_percent: 0,
  completed: false,
  status: 'in_progress',
  is_playing: true,
};

export function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}
