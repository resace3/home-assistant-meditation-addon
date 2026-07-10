import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, ingressSafeUrl } from '../api';
import { useBreathing, type BreathingPhase } from '../hooks/useBreathing';
import { Icon } from '../icons';
import type { Meditation, MeditationSession, Sound, UserSettings } from '../types';
import { EmptyState, InlineError, Spinner } from './ui';

type PlaybackState = 'idle' | 'restoring' | 'starting' | 'playing' | 'paused' | 'ending' | 'finished';

interface StoredSession {
  uuid: string;
  meditationId: number;
  soundId: number | null;
  duration: number;
}

interface MeditateTabProps {
  active: boolean;
  meditations: Meditation[];
  sounds: Sound[];
  settings: UserSettings;
  notify: (message: string, tone?: 'success' | 'error' | 'info') => void;
  onSessionRecorded: () => void;
}

const ACTIVE_SESSION_KEY = 'meditation.activeSession.v1';
const LAST_MEDITATION_KEY = 'meditation.lastMeditationId.v1';
const LAST_SOUND_KEY = 'meditation.lastSoundId.v1';
const VOICE_VOLUME_KEY = 'meditation.voiceVolume.v1';
const SOUND_VOLUME_KEY = 'meditation.soundVolume.v1';
const SESSION_DURATIONS = [180, 300, 600, 900, 1200];

function uuid(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function rememberedId(key: string, enabled: boolean, available: Array<{ id: number }>, fallback: number): number {
  if (!enabled) return fallback;
  const stored = Number(localStorage.getItem(key));
  return available.some((item) => item.id === stored) ? stored : fallback;
}

function rememberedVolume(key: string, fallback: number): number {
  const raw = localStorage.getItem(key);
  if (raw === null) return fallback;
  const stored = Number(raw);
  return Number.isFinite(stored) && stored >= 0 && stored <= 1 ? stored : fallback;
}

function practiceName(meditation: Meditation): string {
  if (meditation.slug === 'focus-clarity') return 'Focus';
  if (meditation.slug === 'stress-relief') return 'Box Breathing';
  return meditation.name;
}

function soundName(sound: Sound): string {
  if (sound.slug === 'ocean-waves') return 'Ocean';
  if (sound.slug === 'soft-brown-noise') return 'Soft Noise';
  return sound.name;
}

function formatClock(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  const minutes = Math.floor(safe / 60);
  return `${String(minutes).padStart(2, '0')}:${String(safe % 60).padStart(2, '0')}`;
}

function isInteractiveTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable || target.closest('[contenteditable="true"]')) return true;
  return Boolean(target.closest('input, textarea, select, button, audio, video, a[href], [role="button"], [role="switch"], [role="slider"]'));
}

function playChime(volume: number) {
  const AudioContextClass = window.AudioContext ?? (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioContextClass) return;
  const context = new AudioContextClass();
  const gain = context.createGain();
  gain.gain.setValueAtTime(clamp(volume, 0, 1) * 0.22, context.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.001, context.currentTime + 1.1);
  gain.connect(context.destination);
  [659.25, 880].forEach((frequency, index) => {
    const oscillator = context.createOscillator();
    oscillator.frequency.value = frequency;
    oscillator.type = 'sine';
    oscillator.connect(gain);
    oscillator.start(context.currentTime + index * 0.12);
    oscillator.stop(context.currentTime + 1.15);
  });
  window.setTimeout(() => void context.close(), 1400);
}

function playBreathingCue() {
  const AudioContextClass = window.AudioContext ?? (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioContextClass) return;
  const context = new AudioContextClass();
  const oscillator = context.createOscillator();
  const gain = context.createGain();
  oscillator.frequency.value = 440;
  gain.gain.setValueAtTime(0.035, context.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.001, context.currentTime + 0.18);
  oscillator.connect(gain).connect(context.destination);
  oscillator.start();
  oscillator.stop(context.currentTime + 0.2);
  window.setTimeout(() => void context.close(), 300);
}

export function MeditateTab({
  active,
  meditations,
  sounds,
  settings,
  notify,
  onSessionRecorded,
}: MeditateTabProps) {
  const visibleSounds = useMemo(
    () => sounds.filter((item) => item.slug !== 'night-ambience'),
    [sounds],
  );
  const supportedDefaultDuration = SESSION_DURATIONS.includes(settings.default_duration_sec)
    ? settings.default_duration_sec
    : 300;
  const defaultMeditation = settings.default_meditation_id && meditations.some((item) => item.id === settings.default_meditation_id)
    ? settings.default_meditation_id
    : meditations[0]?.id ?? 0;
  const defaultSound = settings.default_sound_id && visibleSounds.some((item) => item.id === settings.default_sound_id)
    ? settings.default_sound_id
    : visibleSounds[0]?.id ?? 0;
  const initialMeditation = rememberedId(LAST_MEDITATION_KEY, settings.remember_last_meditation, meditations, defaultMeditation);
  const initialSound = rememberedId(LAST_SOUND_KEY, settings.remember_last_sound, visibleSounds, defaultSound);
  const [meditationId, setMeditationId] = useState(initialMeditation);
  const [soundId, setSoundId] = useState(initialSound);
  const [duration, setDuration] = useState(supportedDefaultDuration);
  const [voiceVolume, setVoiceVolume] = useState(() => rememberedVolume(VOICE_VOLUME_KEY, settings.voice_volume));
  const [soundVolume, setSoundVolume] = useState(() => rememberedVolume(SOUND_VOLUME_KEY, settings.sound_volume));
  const [muted, setMuted] = useState(false);
  const [playback, setPlayback] = useState<PlaybackState>('idle');
  const [session, setSession] = useState<MeditationSession | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [trackingWarning, setTrackingWarning] = useState('');
  const [audioError, setAudioError] = useState('');
  const voiceRef = useRef<HTMLAudioElement>(null);
  const soundRef = useRef<HTMLAudioElement>(null);
  const accruedRef = useRef(0);
  const activeStartedRef = useRef<number | null>(null);
  const finishingRef = useRef(false);
  const startingRef = useRef(false);
  const restoredRef = useRef(false);
  const breathingWasActiveRef = useRef(false);
  const fadeRef = useRef<{ frame: number; resolve: () => void } | null>(null);

  const selectedMeditation = meditations.find((item) => item.id === meditationId) ?? meditations[0];
  const selectedSound = visibleSounds.find((item) => item.id === soundId);

  useEffect(() => {
    if (playback !== 'idle' && playback !== 'finished') return;
    setMeditationId(rememberedId(
      LAST_MEDITATION_KEY,
      settings.remember_last_meditation,
      meditations,
      defaultMeditation,
    ));
    setSoundId(rememberedId(
      LAST_SOUND_KEY,
      settings.remember_last_sound,
      visibleSounds,
      defaultSound,
    ));
    setDuration(supportedDefaultDuration);
    setVoiceVolume(rememberedVolume(VOICE_VOLUME_KEY, settings.voice_volume));
    setSoundVolume(rememberedVolume(SOUND_VOLUME_KEY, settings.sound_volume));
  }, [
    defaultMeditation,
    defaultSound,
    meditations,
    playback,
    settings.remember_last_meditation,
    settings.remember_last_sound,
    settings.sound_volume,
    settings.voice_volume,
    supportedDefaultDuration,
    visibleSounds,
  ]);

  useEffect(() => {
    if (settings.remember_last_meditation && meditationId) localStorage.setItem(LAST_MEDITATION_KEY, String(meditationId));
    else localStorage.removeItem(LAST_MEDITATION_KEY);
  }, [meditationId, settings.remember_last_meditation]);

  useEffect(() => {
    if (settings.remember_last_sound && soundId) localStorage.setItem(LAST_SOUND_KEY, String(soundId));
    else localStorage.removeItem(LAST_SOUND_KEY);
  }, [settings.remember_last_sound, soundId]);

  useEffect(() => localStorage.setItem(VOICE_VOLUME_KEY, String(voiceVolume)), [voiceVolume]);
  useEffect(() => localStorage.setItem(SOUND_VOLUME_KEY, String(soundVolume)), [soundVolume]);

  const onPhaseChange = useCallback((phase: BreathingPhase) => {
    if (settings.breathing_cue_sound_enabled && (phase === 'inhale' || phase === 'exhale')) playBreathingCue();
    void api.breathingPhase(phase, session?.session_uuid).catch(() => undefined);
  }, [session?.session_uuid, settings.breathing_cue_sound_enabled]);

  const breathing = useBreathing({
    inhale: settings.inhale_sec,
    hold: settings.hold_sec,
    exhale: settings.exhale_sec,
    pause: settings.pause_sec,
  }, settings.breathing_animation_enabled, onPhaseChange);

  const effectiveReducedMotion = settings.reduced_motion_override === 'reduce';

  const getElapsed = useCallback(() => {
    if (activeStartedRef.current === null) return accruedRef.current;
    return accruedRef.current + (performance.now() - activeStartedRef.current) / 1000;
  }, []);

  const syncElapsed = useCallback(() => {
    const value = getElapsed();
    accruedRef.current = value;
    activeStartedRef.current = null;
    setElapsed(value);
    return value;
  }, [getElapsed]);

  const stopAudio = useCallback((reset = false) => {
    if (fadeRef.current) {
      cancelAnimationFrame(fadeRef.current.frame);
      fadeRef.current.resolve();
      fadeRef.current = null;
    }
    [voiceRef.current, soundRef.current].forEach((audio) => {
      if (!audio) return;
      audio.pause();
      if (reset) {
        try { audio.currentTime = 0; } catch { /* metadata may not be loaded yet */ }
      }
    });
  }, []);

  useEffect(() => () => stopAudio(), [stopAudio]);

  const fadeAudioLevels = useCallback((voiceTarget: number, soundTarget: number, seconds: number) => {
    if (fadeRef.current) {
      cancelAnimationFrame(fadeRef.current.frame);
      fadeRef.current.resolve();
      fadeRef.current = null;
    }
    const voice = voiceRef.current;
    const sound = soundRef.current;
    if (seconds <= 0 || (!voice && !sound)) {
      if (voice) voice.volume = clamp(voiceTarget, 0, 1);
      if (sound) sound.volume = clamp(soundTarget, 0, 1);
      return Promise.resolve();
    }
    const voiceStart = voice?.volume ?? 0;
    const soundStart = sound?.volume ?? 0;
    const started = performance.now();
    return new Promise<void>((resolve) => {
      const tick = (now: number) => {
        const progress = clamp((now - started) / (seconds * 1000), 0, 1);
        if (voice) voice.volume = clamp(voiceStart + (voiceTarget - voiceStart) * progress, 0, 1);
        if (sound) sound.volume = clamp(soundStart + (soundTarget - soundStart) * progress, 0, 1);
        if (progress >= 1) {
          fadeRef.current = null;
          resolve();
          return;
        }
        const frame = requestAnimationFrame(tick);
        fadeRef.current = { frame, resolve };
      };
      const frame = requestAnimationFrame(tick);
      fadeRef.current = { frame, resolve };
    });
  }, []);

  const playAudio = useCallback(async () => {
    const candidates = [voiceRef.current, soundRef.current].filter((audio): audio is HTMLAudioElement => (
      audio !== null
      && Boolean(audio.getAttribute('src'))
      && (audio !== voiceRef.current || !audio.ended)
    ));
    if (!candidates.length) throw new Error('Audio is not available for this selection.');
    if (voiceRef.current) voiceRef.current.volume = settings.fade_in_sec > 0 ? 0 : voiceVolume;
    if (soundRef.current) soundRef.current.volume = settings.fade_in_sec > 0 ? 0 : soundVolume;
    const results = await Promise.allSettled(candidates.map((audio) => audio.play()));
    if (results.some((result) => result.status === 'rejected')) {
      candidates.forEach((audio) => audio.pause());
      throw new Error('Your browser blocked audio. Select Play again to allow sound.');
    }
    if (settings.fade_in_sec > 0) void fadeAudioLevels(voiceVolume, soundVolume, settings.fade_in_sec);
  }, [fadeAudioLevels, settings.fade_in_sec, soundVolume, voiceVolume]);

  useEffect(() => {
    if (voiceRef.current) {
      voiceRef.current.volume = clamp(voiceVolume, 0, 1);
      voiceRef.current.muted = muted;
    }
  }, [muted, voiceVolume]);

  useEffect(() => {
    if (soundRef.current) {
      soundRef.current.volume = clamp(soundVolume, 0, 1);
      soundRef.current.muted = muted;
    }
  }, [muted, soundVolume]);

  useEffect(() => {
    if (playback !== 'playing') return;
    const timer = window.setInterval(() => setElapsed(getElapsed()), 250);
    return () => window.clearInterval(timer);
  }, [getElapsed, playback]);

  const persistActive = useCallback((current: MeditationSession | null) => {
    if (!current || current.status === 'completed' || current.status === 'stopped_early' || current.status === 'interrupted') {
      localStorage.removeItem(ACTIVE_SESSION_KEY);
      return;
    }
    const stored: StoredSession = {
      uuid: current.session_uuid,
      meditationId: current.meditation_id,
      soundId: current.sound_id,
      duration: current.planned_duration_sec,
    };
    localStorage.setItem(ACTIVE_SESSION_KEY, JSON.stringify(stored));
  }, []);

  useEffect(() => {
    if (restoredRef.current || !meditations.length) return;
    restoredRef.current = true;
    const raw = localStorage.getItem(ACTIVE_SESSION_KEY);
    if (!raw) return;
    let stored: StoredSession;
    try { stored = JSON.parse(raw) as StoredSession; } catch {
      localStorage.removeItem(ACTIVE_SESSION_KEY);
      return;
    }
    setPlayback('restoring');
    void api.session(stored.uuid).then(async (restored) => {
      if (restored.status === 'interrupted' && settings.auto_resume_interrupted) {
        const remaining = Math.max(60, Math.round(restored.planned_duration_sec - restored.listened_duration_sec));
        setMeditationId(stored.meditationId);
        setSoundId(visibleSounds.some((item) => item.id === stored.soundId) ? stored.soundId ?? 0 : 0);
        setDuration(remaining);
        accruedRef.current = 0;
        setElapsed(0);
        setSession(null);
        localStorage.removeItem(ACTIVE_SESSION_KEY);
        setPlayback('idle');
        notify(`Your interrupted practice is ready as a new ${Math.ceil(remaining / 60)} minute session. Select Play when you are ready.`, 'info');
        return;
      }
      if (!['in_progress', 'paused'].includes(restored.status)) {
        localStorage.removeItem(ACTIVE_SESSION_KEY);
        setPlayback('idle');
        return;
      }
      const paused = restored.status === 'in_progress'
        ? await api.lifecycle(restored.session_uuid, 'pause', { event_id: uuid(), listened_position_sec: restored.listened_duration_sec }).catch(() => restored)
        : restored;
      setSession(paused);
      setMeditationId(stored.meditationId);
      setSoundId(visibleSounds.some((item) => item.id === stored.soundId) ? stored.soundId ?? 0 : 0);
      setDuration(stored.duration);
      accruedRef.current = paused.listened_duration_sec;
      setElapsed(paused.listened_duration_sec);
      setPlayback('paused');
      notify(
        settings.auto_resume_interrupted
          ? 'Your interrupted session is ready. Select Resume to continue audio.'
          : 'An earlier session was recovered in a paused state.',
        'info',
      );
    }).catch(() => {
      localStorage.removeItem(ACTIVE_SESSION_KEY);
      setPlayback('idle');
    });
  }, [meditations.length, notify, settings.auto_resume_interrupted, visibleSounds]);

  useEffect(() => {
    if (breathingWasActiveRef.current && !breathing.active) {
      void api.breathingPhase('idle', session?.session_uuid).catch(() => undefined);
    }
    breathingWasActiveRef.current = breathing.active;
  }, [breathing.active, session?.session_uuid]);

  useEffect(() => {
    if (playback !== 'playing' || !session) return;
    const heartbeat = () => {
      const current = getElapsed();
      void api.lifecycle(session.session_uuid, 'heartbeat', {
        event_id: uuid(),
        listened_position_sec: Math.round(current * 10) / 10,
      }).then(() => setTrackingWarning('')).catch(() => setTrackingWarning('Tracking is temporarily offline; the session will retry.'));
    };
    const timer = window.setInterval(heartbeat, 15_000);
    const onPageHide = () => {
      void api.lifecycle(session.session_uuid, 'heartbeat', {
        event_id: uuid(),
        listened_position_sec: Math.round(getElapsed() * 10) / 10,
      }, true).catch(() => undefined);
    };
    window.addEventListener('pagehide', onPageHide);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener('pagehide', onPageHide);
    };
  }, [getElapsed, playback, session]);

  const finish = useCallback(async (action: 'stop' | 'complete') => {
    if (!session || finishingRef.current || playback === 'ending') return;
    finishingRef.current = true;
    const wasPlaying = playback === 'playing';
    setPlayback('ending');
    breathing.reset();
    try {
      if (wasPlaying) {
        await fadeAudioLevels(0, 0, settings.fade_out_sec);
      }
      const listened = Math.min(duration, syncElapsed());
      stopAudio(true);
      const updated = await api.lifecycle(session.session_uuid, action, {
        event_id: uuid(),
        listened_position_sec: Math.round(listened * 10) / 10,
      });
      setSession(updated);
      persistActive(null);
      setPlayback('finished');
      onSessionRecorded();
      if (action === 'complete' && settings.end_chime_enabled) playChime(settings.chime_volume);
      notify(action === 'complete' ? 'Meditation completed. Nicely done.' : 'Session ended and your listened time was saved.', 'success');
    } catch (error) {
      setPlayback('paused');
      notify(error instanceof Error ? error.message : 'The session could not be saved.', 'error');
    } finally {
      finishingRef.current = false;
    }
  }, [breathing, duration, fadeAudioLevels, notify, onSessionRecorded, persistActive, playback, session, settings.chime_volume, settings.end_chime_enabled, settings.fade_out_sec, stopAudio, syncElapsed]);

  useEffect(() => {
    if (playback === 'playing' && elapsed >= duration && !finishingRef.current) void finish('complete');
  }, [duration, elapsed, finish, playback]);

  const startSession = useCallback(async (force = false) => {
    if (!selectedMeditation || startingRef.current || (!force && ['starting', 'playing', 'ending'].includes(playback))) return;
    startingRef.current = true;
    setPlayback('starting');
    setAudioError('');
    setTrackingWarning('');
    accruedRef.current = 0;
    activeStartedRef.current = null;
    setElapsed(0);
    stopAudio(true);
    let created: MeditationSession | null = null;
    try {
      created = await api.startSession({
        meditation_id: selectedMeditation.id,
        sound_id: selectedSound?.id ?? null,
        planned_duration_sec: duration,
        idempotency_key: uuid(),
      });
      setSession(created);
      persistActive(created);
      await playAudio();
      activeStartedRef.current = performance.now();
      setPlayback('playing');
      breathing.start();
    } catch (error) {
      stopAudio();
      if (created) {
        void api.lifecycle(created.session_uuid, 'stop', { event_id: uuid(), listened_position_sec: 0 }).catch(() => undefined);
        persistActive(null);
      }
      setPlayback('idle');
      const message = error instanceof Error ? error.message : 'The session could not start.';
      setAudioError(message);
      notify(message, 'error');
    } finally {
      startingRef.current = false;
    }
  }, [breathing, duration, notify, persistActive, playAudio, playback, selectedMeditation, selectedSound?.id, stopAudio]);

  const pauseSession = useCallback(async () => {
    if (!session || playback !== 'playing') return;
    const listened = syncElapsed();
    stopAudio();
    if (breathing.active) breathing.toggle();
    setPlayback('paused');
    try {
      const updated = await api.lifecycle(session.session_uuid, 'pause', {
        event_id: uuid(),
        listened_position_sec: Math.round(listened * 10) / 10,
      });
      setSession(updated);
      persistActive(updated);
    } catch (error) {
      setTrackingWarning(error instanceof Error ? error.message : 'Pause could not be synchronized.');
    }
  }, [breathing, persistActive, playback, session, stopAudio, syncElapsed]);

  const resumeSession = useCallback(async () => {
    if (!session || playback !== 'paused') return;
    setAudioError('');
    try {
      await playAudio();
      const updated = await api.lifecycle(session.session_uuid, 'resume', {
        event_id: uuid(),
        listened_position_sec: Math.round(accruedRef.current * 10) / 10,
      });
      setSession(updated);
      persistActive(updated);
      activeStartedRef.current = performance.now();
      setPlayback('playing');
      breathing.start();
    } catch (error) {
      stopAudio();
      const message = error instanceof Error ? error.message : 'The session could not resume.';
      setAudioError(message);
      notify(message, 'error');
    }
  }, [breathing, notify, persistActive, playAudio, playback, session, stopAudio]);

  const restartSession = useCallback(async () => {
    if (playback === 'starting' || playback === 'ending') return;
    const previous = session;
    const listened = syncElapsed();
    stopAudio(true);
    breathing.reset();
    if (previous && ['in_progress', 'paused'].includes(previous.status)) {
      await api.lifecycle(previous.session_uuid, 'stop', {
        event_id: uuid(),
        listened_position_sec: Math.round(listened * 10) / 10,
      }).catch(() => undefined);
      onSessionRecorded();
    }
    setSession(null);
    setPlayback('idle');
    accruedRef.current = 0;
    setElapsed(0);
    await startSession(true);
  }, [breathing, onSessionRecorded, playback, session, startSession, stopAudio, syncElapsed]);

  useEffect(() => {
    if (!active) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.key !== ' ' && event.code !== 'Space') || event.altKey || event.ctrlKey || event.metaKey || event.repeat) return;
      if (isInteractiveTarget(event.target)) return;
      event.preventDefault();
      if (playback === 'playing') void pauseSession();
      else if (playback === 'paused') void resumeSession();
      else if (playback === 'idle' || playback === 'finished') void startSession();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [active, pauseSession, playback, resumeSession, startSession]);

  if (!selectedMeditation) {
    return <EmptyState icon="lotus" title="No meditations available">Enable or add a meditation in the add-on data before starting a session.</EmptyState>;
  }

  const isBusy = playback === 'starting' || playback === 'ending' || playback === 'restoring';
  const isPlaying = playback === 'playing';
  const canConfigure = playback === 'idle' || playback === 'finished';
  const progress = duration > 0 ? clamp((elapsed / duration) * 100, 0, 100) : 0;
  const voiceUrl = ingressSafeUrl(selectedMeditation.audio_url ?? selectedMeditation.guidance_audio_url ?? '');
  const soundUrl = ingressSafeUrl(selectedSound?.audio_url ?? '');
  const motion = settings.reduced_motion_override === 'allow' ? 'allow' : effectiveReducedMotion ? 'reduce' : 'system';
  const sessionState = playback === 'playing'
    ? 'Session playing'
    : playback === 'paused'
      ? 'Session paused'
      : playback === 'finished'
        ? session?.status === 'completed' ? 'Session completed' : 'Session stopped early'
        : isBusy ? 'Preparing session' : 'Ready';

  return (
    <div className="meditate-view">
      <section className="meditation-card card" aria-label="Meditation player">
        <header className="meditation-intro">
          <h1 id="meditation-heading">Take five quiet minutes</h1>
          <p>Choose a practice, press play, and breathe.</p>
        </header>

        <div className="meditation-choices">
          <div className="select-field">
            <label htmlFor="meditation-select">Practice</label>
            <select
              disabled={!canConfigure}
              id="meditation-select"
              onChange={(event) => setMeditationId(Number(event.target.value))}
              value={meditationId}
            >
              {meditations.map((item) => <option key={item.id} value={item.id}>{practiceName(item)}</option>)}
            </select>
          </div>
          <div className="select-field">
            <label htmlFor="duration-select">Duration</label>
            <select disabled={!canConfigure} id="duration-select" onChange={(event) => setDuration(Number(event.target.value))} value={duration}>
              {SESSION_DURATIONS.map((seconds) => <option key={seconds} value={seconds}>{seconds / 60} minutes</option>)}
            </select>
          </div>
          <div className="select-field">
            <label htmlFor="sound-select">Background sound</label>
            <select disabled={!canConfigure} id="sound-select" onChange={(event) => setSoundId(Number(event.target.value))} value={soundId}>
              <option value="0">None</option>
              {visibleSounds.map((item) => <option key={item.id} value={item.id}>{soundName(item)}</option>)}
            </select>
          </div>
        </div>
        <p className="practice-description">{selectedMeditation.description}</p>

        <div className="breathing-stage">
          <div
            aria-label={settings.breathing_animation_enabled
              ? `${breathing.state.label}, ${Math.max(1, Math.ceil(breathing.state.remainingMs / 1000))} seconds`
              : 'Breathing guide off'}
            className={`breathing-circle breathing-circle--${breathing.state.phase}`}
            data-active={breathing.active}
            data-motion={motion}
            role="img"
            style={{ '--phase-duration': `${breathing.state.durationMs}ms` } as React.CSSProperties}
          >
            <span className="breathing-circle__content">
              <strong>{settings.breathing_animation_enabled ? breathing.state.label : 'Breathe'}</strong>
              <span>{settings.breathing_animation_enabled ? `${Math.max(1, Math.ceil(breathing.state.remainingMs / 1000))}` : ''}</span>
            </span>
          </div>
          <span className="sr-only" aria-live="polite">{breathing.active ? breathing.state.label : ''}</span>
        </div>

        <div className="session-progress">
          <div className="session-progress__times"><span>{formatClock(elapsed)}</span><span>{formatClock(duration)}</span></div>
          <progress aria-label="Meditation session progress" max="100" value={progress}>{Math.round(progress)}%</progress>
        </div>

        {trackingWarning && <div className="compact-warning" role="status"><Icon name="alert" size={17} />{trackingWarning}</div>}
        {audioError && <InlineError>{audioError}</InlineError>}

        <div className="primary-transport" aria-label="Meditation playback controls">
          {isPlaying ? (
            <button aria-label="Pause meditation" className="play-button" onClick={() => void pauseSession()} type="button"><Icon name="pause" size={32} /></button>
          ) : (
            <button
              aria-label={playback === 'paused' ? 'Resume meditation' : 'Start meditation'}
              className="play-button"
              disabled={isBusy}
              onClick={() => void (playback === 'paused' ? resumeSession() : startSession())}
              type="button"
            >
              {isBusy ? <Spinner label="Preparing session" /> : <Icon name="play" size={32} />}
            </button>
          )}
          <span className="session-state" aria-live="polite">{sessionState}</span>
          <p className="keyboard-hint">Press <kbd>Space</kbd> to play or pause</p>
        </div>

        <div className="session-actions">
          <button className="button button--quiet" disabled={!session || isBusy} onClick={() => void restartSession()} type="button"><Icon name="restart" />Restart</button>
          <button className="button button--quiet" disabled={!session || isBusy || playback === 'finished'} onClick={() => void finish(elapsed >= duration * 0.95 ? 'complete' : 'stop')} type="button"><Icon name="check" />Finish</button>
        </div>

        <div className="sound-volume">
          <div><label htmlFor="sound-volume">Sound volume</label><output>{Math.round(soundVolume * 100)}%</output></div>
          <input disabled={!selectedSound} id="sound-volume" max="1" min="0" onChange={(event) => setSoundVolume(Number(event.target.value))} step="0.01" type="range" value={soundVolume} />
        </div>

        <details className="audio-balance">
          <summary>Audio balance</summary>
          <div className="mixer-control">
            <div><label htmlFor="voice-volume">Guided voice</label><output>{Math.round(voiceVolume * 100)}%</output></div>
            <input id="voice-volume" max="1" min="0" onChange={(event) => setVoiceVolume(Number(event.target.value))} step="0.01" type="range" value={voiceVolume} />
          </div>
          <button aria-pressed={muted} className="button button--quiet" onClick={() => setMuted((value) => !value)} type="button">
            <Icon name={muted ? 'mute' : 'volume'} />{muted ? 'Unmute audio' : 'Mute audio'}
          </button>
        </details>

        <audio
          aria-label="Meditation voice audio"
          onError={() => setAudioError('The meditation voice audio could not be loaded.')}
          preload="metadata"
          ref={voiceRef}
          src={voiceUrl || undefined}
        />
        <audio
          aria-label="Background sound audio"
          loop={selectedSound?.loop_enabled ?? true}
          onError={() => setAudioError('The background sound could not be loaded.')}
          preload="metadata"
          ref={soundRef}
          src={soundUrl || undefined}
        />
      </section>
    </div>
  );
}
