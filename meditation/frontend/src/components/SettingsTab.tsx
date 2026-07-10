import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, ingressSafeUrl } from '../api';
import { Icon } from '../icons';
import { DEFAULT_SETTINGS, type Diagnostics, type Health, type Meditation, type Sound, type UserSettings } from '../types';
import { Dialog, FormRow, InlineError, Notice, Spinner, Switch } from './ui';

interface SettingsTabProps {
  active: boolean;
  health: Health | null;
  meditations: Meditation[];
  sounds: Sound[];
  settings: UserSettings;
  onSettingsChange: (settings: UserSettings) => void;
  onHistoryCleared: () => void;
  notify: (message: string, tone?: 'success' | 'error' | 'info') => void;
}

type NumericSetting = {
  [K in keyof UserSettings]: UserSettings[K] extends number ? K : never
}[keyof UserSettings];

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function bytes(value?: number): string {
  if (value === undefined || value < 0) return 'Unavailable';
  if (value < 1024) return `${value} B`;
  if (value < 1024 ** 2) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / 1024 ** 2).toFixed(1)} MB`;
}

function previewTone(volume: number) {
  const AudioContextClass = window.AudioContext ?? (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioContextClass) return false;
  const context = new AudioContextClass();
  const gain = context.createGain();
  gain.gain.setValueAtTime(clamp(volume, 0, 1) * 0.2, context.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.001, context.currentTime + 0.9);
  gain.connect(context.destination);
  [660, 880].forEach((frequency, index) => {
    const oscillator = context.createOscillator();
    oscillator.frequency.value = frequency;
    oscillator.connect(gain);
    oscillator.start(context.currentTime + index * 0.1);
    oscillator.stop(context.currentTime + 1);
  });
  window.setTimeout(() => void context.close(), 1200);
  return true;
}

function Section({ id, title, description, children }: { id: string; title: string; description: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="settings-section card">
      <div className="settings-section__heading"><div><h2 id={id}>{title}</h2><p>{description}</p></div></div>
      <div className="settings-section__body">{children}</div>
    </section>
  );
}

export function SettingsTab({
  active,
  health,
  meditations,
  sounds,
  settings,
  onSettingsChange,
  onHistoryCleared,
  notify,
}: SettingsTabProps) {
  const [draft, setDraft] = useState(settings);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [diagnostics, setDiagnostics] = useState<Diagnostics | null>(null);
  const [diagnosticsError, setDiagnosticsError] = useState('');
  const [previewing, setPreviewing] = useState(false);
  const [clearDialog, setClearDialog] = useState(false);
  const [purgeDialog, setPurgeDialog] = useState(false);
  const [purgeConfirmation, setPurgeConfirmation] = useState('');
  const [resetDialog, setResetDialog] = useState(false);
  const [destructiveBusy, setDestructiveBusy] = useState(false);
  const previewRef = useRef<HTMLAudioElement>(null);

  useEffect(() => setDraft(settings), [settings]);

  const loadDiagnostics = useCallback(async () => {
    if (!active) return;
    setDiagnosticsError('');
    try {
      setDiagnostics(await api.diagnostics());
    } catch (caught) {
      setDiagnosticsError(caught instanceof Error ? caught.message : 'Diagnostics are unavailable.');
    }
  }, [active]);

  useEffect(() => { void loadDiagnostics(); }, [loadDiagnostics]);

  const errors = useMemo(() => {
    const values: string[] = [];
    if (draft.default_duration_sec < 60 || draft.default_duration_sec > 7200) values.push('Default duration must be between 1 and 120 minutes.');
    if (draft.inhale_sec < 1 || draft.inhale_sec > 20) values.push('Inhale must be between 1 and 20 seconds.');
    if (draft.exhale_sec < 1 || draft.exhale_sec > 20) values.push('Exhale must be between 1 and 20 seconds.');
    if (draft.hold_sec < 0 || draft.hold_sec > 20) values.push('Hold must be between 0 and 20 seconds.');
    if (draft.pause_sec < 0 || draft.pause_sec > 20) values.push('Pause must be between 0 and 20 seconds.');
    if (draft.fade_in_sec < 0 || draft.fade_in_sec > 10 || draft.fade_out_sec < 0 || draft.fade_out_sec > 10) values.push('Fade times must be between 0 and 10 seconds.');
    if (draft.retention_days < 0 || draft.retention_days > 3650) values.push('Retention must be 0 or between 1 and 3,650 days.');
    if (draft.entity_update_interval_sec < 10 || draft.entity_update_interval_sec > 3600) values.push('Entity updates must be between 10 and 3,600 seconds.');
    return values;
  }, [draft]);

  const isDirty = JSON.stringify(draft) !== JSON.stringify(settings);

  const update = <K extends keyof UserSettings>(key: K, value: UserSettings[K]) => {
    setDraft((current) => ({ ...current, [key]: value }));
    setError('');
  };

  const updateNumber = (key: NumericSetting, value: string) => update(key, Number(value) as UserSettings[NumericSetting]);

  const save = async () => {
    if (errors.length) {
      setError(errors[0] ?? 'Review the highlighted settings.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const saved = await api.updateSettings(draft);
      setDraft(saved);
      onSettingsChange(saved);
      notify('Settings saved to Home Assistant persistent storage.', 'success');
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Settings could not be saved.');
    } finally {
      setSaving(false);
    }
  };

  const resetBreathing = () => {
    setDraft((current) => ({
      ...current,
      breathing_animation_enabled: DEFAULT_SETTINGS.breathing_animation_enabled,
      inhale_sec: DEFAULT_SETTINGS.inhale_sec,
      hold_sec: DEFAULT_SETTINGS.hold_sec,
      exhale_sec: DEFAULT_SETTINGS.exhale_sec,
      pause_sec: DEFAULT_SETTINGS.pause_sec,
      start_breathing_with_session: DEFAULT_SETTINGS.start_breathing_with_session,
      breathing_cue_sound_enabled: DEFAULT_SETTINGS.breathing_cue_sound_enabled,
      reduced_motion_override: DEFAULT_SETTINGS.reduced_motion_override,
    }));
    notify('Breathing values restored. Select Save settings to apply them.', 'info');
  };

  const selectedPreviewSound = sounds.find((sound) => sound.id === draft.default_sound_id) ?? sounds[0];
  const previewUrl = ingressSafeUrl(selectedPreviewSound?.audio_url ?? '');

  const togglePreview = async () => {
    const audio = previewRef.current;
    if (!audio || !previewUrl) {
      notify('No preview audio is available for this sound.', 'error');
      return;
    }
    if (previewing) {
      audio.pause();
      audio.currentTime = 0;
      setPreviewing(false);
      return;
    }
    audio.volume = draft.sound_volume;
    try {
      await audio.play();
      setPreviewing(true);
    } catch {
      notify('Your browser blocked the preview. Select Preview again to allow audio.', 'error');
    }
  };

  const clearHistory = async () => {
    setDestructiveBusy(true);
    try {
      await api.clearHistory();
      setClearDialog(false);
      onHistoryCleared();
      void loadDiagnostics();
      notify('Meditation sessions were removed from your visible history.', 'success');
    } catch (caught) {
      notify(caught instanceof Error ? caught.message : 'History could not be cleared.', 'error');
    } finally {
      setDestructiveBusy(false);
    }
  };

  const purgeHistory = async () => {
    setDestructiveBusy(true);
    try {
      const result = await api.purgeHistory();
      setPurgeDialog(false);
      setPurgeConfirmation('');
      onHistoryCleared();
      void loadDiagnostics();
      notify(
        `${result.deleted_sessions} meditation sessions and ${result.deleted_events} lifecycle events were permanently erased.`,
        'success',
      );
    } catch (caught) {
      notify(caught instanceof Error ? caught.message : 'History could not be permanently erased.', 'error');
    } finally {
      setDestructiveBusy(false);
    }
  };

  const resetAll = async () => {
    setDestructiveBusy(true);
    try {
      const safeDefaults: UserSettings = {
        ...DEFAULT_SETTINGS,
        default_meditation_id: meditations[0]?.id ?? settings.default_meditation_id,
        default_sound_id: sounds[0]?.id ?? settings.default_sound_id,
      };
      const saved = await api.updateSettings(safeDefaults);
      setDraft(saved);
      onSettingsChange(saved);
      setResetDialog(false);
      notify('All settings were reset to safe defaults.', 'success');
    } catch (caught) {
      notify(caught instanceof Error ? caught.message : 'Settings could not be reset.', 'error');
    } finally {
      setDestructiveBusy(false);
    }
  };

  return (
    <div className="settings-view">
      <div className="page-intro page-intro--sticky-action">
        <div><h1>Settings</h1><p>Simple defaults for your next session.</p></div>
        {isDirty ? <button className="button button--quiet save-button" disabled={saving || errors.length > 0} onClick={() => void save()} type="button">
          {saving ? <><Spinner label="Saving settings" />Saving…</> : <><Icon name="save" />Save settings</>}
        </button> : <span className="saved-status"><Icon name="check" />Saved</span>}
      </div>

      {error && <InlineError>{error}</InlineError>}
      {errors.length > 0 && <div className="validation-summary" role="alert"><Icon name="alert" /><div><strong>Review these values</strong><ul>{errors.map((item) => <li key={item}>{item}</li>)}</ul></div></div>}

      <div className="settings-grid">
        <Section description="The essentials for starting a meditation." id="settings-general" title="General">
          <FormRow hint="Duration used for new sessions" htmlFor="default-duration" icon="clock" label="Default session duration">
            <select id="default-duration" onChange={(event) => updateNumber('default_duration_sec', event.target.value)} value={draft.default_duration_sec}>
              {[180, 300, 600, 900, 1200].map((seconds) => <option key={seconds} value={seconds}>{seconds / 60} min</option>)}
            </select>
          </FormRow>
          <FormRow hint="Relaxing loop used for new sessions" htmlFor="default-sound" icon="music" label="Default background sound">
            <select id="default-sound" onChange={(event) => update('default_sound_id', Number(event.target.value) || null)} value={draft.default_sound_id ?? 0}><option value="0">None</option>{sounds.filter((sound) => sound.slug !== 'night-ambience').map((sound) => <option key={sound.id} value={sound.id}>{sound.name}</option>)}</select>
          </FormRow>
          <FormRow hint="Show the breathing circle during sessions" icon="breath" label="Breathing guide"><Switch checked={draft.breathing_animation_enabled} label="Show breathing guide" onChange={(value) => update('breathing_animation_enabled', value)} /></FormRow>
          <FormRow hint="Offer to continue a safe paused session" icon="history" label="Resume interrupted session"><Switch checked={draft.auto_resume_interrupted} label="Resume interrupted session" onChange={(value) => update('auto_resume_interrupted', value)} /></FormRow>
        </Section>

        <details className="advanced-settings">
          <summary>Advanced</summary>
          <div className="advanced-settings__body">
        <Section description="Optional session behavior retained for compatibility." id="settings-session-advanced" title="Session behavior">
          <FormRow hint="Used when remember-last is turned off" htmlFor="default-meditation" icon="lotus" label="Default meditation">
            <select id="default-meditation" onChange={(event) => update('default_meditation_id', Number(event.target.value))} value={draft.default_meditation_id ?? ''}>
              {meditations.map((meditation) => <option key={meditation.id} value={meditation.id}>{meditation.name}</option>)}
            </select>
          </FormRow>
          <FormRow hint="Play a soft local tone when meditation ends" icon="music" label="End-of-session chime">
            <Switch checked={draft.end_chime_enabled} label="End-of-session chime" onChange={(value) => update('end_chime_enabled', value)} />
          </FormRow>
          <FormRow hint={`${Math.round(draft.chime_volume * 100)}%`} htmlFor="chime-volume" icon="volume" label="Chime volume">
            <div className="range-with-action"><input disabled={!draft.end_chime_enabled} id="chime-volume" max="1" min="0" onChange={(event) => updateNumber('chime_volume', event.target.value)} step="0.05" type="range" value={draft.chime_volume} /><button className="button button--mini" disabled={!draft.end_chime_enabled} onClick={() => { if (!previewTone(draft.chime_volume)) notify('Chime preview is unavailable in this browser.', 'error'); }} type="button">Preview</button></div>
          </FormRow>
          <FormRow hint="Open the last meditation you selected" icon="refresh" label="Remember last meditation"><Switch checked={draft.remember_last_meditation} label="Remember last meditation" onChange={(value) => update('remember_last_meditation', value)} /></FormRow>
        </Section>

        <Section description="Set the rhythm used by the tappable breathing circle and Space shortcut." id="settings-breathing" title="Breathing (press Space)">
          <div className="duration-grid">
            {([
              ['inhale_sec', 'Inhale', 1],
              ['hold_sec', 'Hold (optional)', 0],
              ['exhale_sec', 'Exhale', 1],
              ['pause_sec', 'Pause (optional)', 0],
            ] as Array<[NumericSetting, string, number]>).map(([key, label, min]) => (
              <label key={key}>{label}<span><input aria-invalid={draft[key] < min || draft[key] > 20} max="20" min={min} onChange={(event) => updateNumber(key, event.target.value)} type="number" value={draft[key]} /> sec</span></label>
            ))}
          </div>
          <FormRow hint="Begin breathing when session audio starts" icon="play" label="Start with meditation"><Switch checked={draft.start_breathing_with_session} label="Start breathing guide with meditation" onChange={(value) => update('start_breathing_with_session', value)} /></FormRow>
          <FormRow hint="Play a quiet tone on inhale and exhale" icon="volume" label="Breathing cue sound"><Switch checked={draft.breathing_cue_sound_enabled} label="Breathing cue sound" onChange={(value) => update('breathing_cue_sound_enabled', value)} /></FormRow>
          <FormRow hint="System follows the browser preference" htmlFor="reduced-motion" icon="sparkles" label="Motion preference">
            <select id="reduced-motion" onChange={(event) => update('reduced_motion_override', event.target.value as UserSettings['reduced_motion_override'])} value={draft.reduced_motion_override}><option value="system">Use system setting</option><option value="reduce">Always reduce motion</option><option value="allow">Always allow motion</option></select>
          </FormRow>
          <div className="section-footer"><button className="button button--quiet" onClick={resetBreathing} type="button"><Icon name="restart" />Reset breathing settings</button></div>
        </Section>

        <Section description="Balance two separate browser-native audio players." id="settings-sounds" title="Sounds">
          <FormRow hint={`${Math.round(draft.sound_volume * 100)}%`} htmlFor="background-volume-setting" icon="volume" label="Background sound volume"><input id="background-volume-setting" max="1" min="0" onChange={(event) => updateNumber('sound_volume', event.target.value)} step="0.01" type="range" value={draft.sound_volume} /></FormRow>
          <FormRow hint={`${Math.round(draft.voice_volume * 100)}%`} htmlFor="voice-volume-setting" icon="voice" label="Voice volume"><input id="voice-volume-setting" max="1" min="0" onChange={(event) => updateNumber('voice_volume', event.target.value)} step="0.01" type="range" value={draft.voice_volume} /></FormRow>
          <FormRow hint="Reuse the last background sound" icon="refresh" label="Remember last sound"><Switch checked={draft.remember_last_sound} label="Remember last sound" onChange={(value) => update('remember_last_sound', value)} /></FormRow>
          <div className="paired-fields">
            <label htmlFor="fade-in">Fade in <span><input id="fade-in" max="10" min="0" onChange={(event) => updateNumber('fade_in_sec', event.target.value)} step="1" type="number" value={draft.fade_in_sec} /> sec</span></label>
            <label htmlFor="fade-out">Fade out <span><input id="fade-out" max="10" min="0" onChange={(event) => updateNumber('fade_out_sec', event.target.value)} step="1" type="number" value={draft.fade_out_sec} /> sec</span></label>
          </div>
          <div className="sound-preview"><div><span className={previewing ? 'sound-preview__pulse' : ''}><Icon name="music" /></span><p><strong>{selectedPreviewSound?.name ?? 'No sound'}</strong><small>{selectedPreviewSound?.category ?? 'Background audio'}</small></p></div><button aria-pressed={previewing} className="button button--quiet" onClick={() => void togglePreview()} type="button"><Icon name={previewing ? 'stop' : 'play'} />{previewing ? 'Stop preview' : 'Preview sound'}</button></div>
          <audio onEnded={() => setPreviewing(false)} onError={() => setPreviewing(false)} preload="metadata" ref={previewRef} src={previewUrl || undefined} />
        </Section>

        <Section description="All detailed records remain on this Home Assistant device." id="settings-data" title="Data & privacy">
          <Notice>Detailed sessions and settings are stored in <code>/data/meditation.db</code>. Only selected entity states are published to Home Assistant Recorder.</Notice>
          <Notice>Clear history is a recoverable soft deletion. Permanently erase history destroys the session and lifecycle rows and cannot be undone.</Notice>
          <dl className="diagnostics-list">
            <div><dt>Database location</dt><dd><code>/data/meditation.db</code></dd></div>
            <div><dt>Current database size</dt><dd>{bytes(diagnostics?.database_size_bytes)}</dd></div>
            <div><dt>Stored sessions</dt><dd>{diagnostics?.session_count ?? 'Unavailable'}</dd></div>
          </dl>
          <FormRow hint="0 keeps records until you delete them" htmlFor="retention-days" icon="database" label="Automatic retention">
            <span className="number-suffix"><input aria-invalid={draft.retention_days < 0 || draft.retention_days > 3650} id="retention-days" max="3650" min="0" onChange={(event) => updateNumber('retention_days', event.target.value)} type="number" value={draft.retention_days} /><span>days</span></span>
          </FormRow>
          <div className="data-actions">
            <a className="button button--quiet" download href={api.exportJsonUrl}><Icon name="download" />Export all data</a>
            <button className="button button--danger-quiet" onClick={() => setClearDialog(true)} type="button"><Icon name="trash" />Clear history</button>
            <button className="button button--danger-quiet" onClick={() => setPurgeDialog(true)} type="button"><Icon name="alert" />Permanently erase history</button>
            <button className="button button--quiet" onClick={() => setResetDialog(true)} type="button"><Icon name="restart" />Reset settings</button>
          </div>
          <details className="privacy-details"><summary>Privacy statement</summary><p>No meditation history is sent to a public cloud service. The browser uses same-origin API routes through Home Assistant Ingress, and the Supervisor token never enters frontend code. Exports are created only when you request them.</p></details>
        </Section>

        <Section description="Control the states and events exposed to Home Assistant." id="settings-ha" title="Home Assistant integration">
          <div className={`connection-card${health?.home_assistant_connected || diagnostics?.home_assistant_connected ? ' connection-card--online' : ''}`}><span><Icon name="home" /></span><div><strong>{health?.home_assistant_connected || diagnostics?.home_assistant_connected ? 'Home Assistant connected' : 'Home Assistant connection unavailable'}</strong><small>{diagnostics?.last_entity_update ? `Last entity update ${new Date(diagnostics.last_entity_update).toLocaleString()}` : 'Connection is checked by the add-on backend.'}</small></div></div>
          <FormRow hint="Publish meditation statistics as entities" icon="link" label="Home Assistant entities"><Switch checked={draft.home_assistant_entities_enabled} label="Enable Home Assistant entities" onChange={(value) => update('home_assistant_entities_enabled', value)} /></FormRow>
          <FormRow hint="10 to 3,600 seconds" htmlFor="entity-interval" icon="clock" label="Entity update interval"><span className="number-suffix"><input aria-invalid={draft.entity_update_interval_sec < 10 || draft.entity_update_interval_sec > 3600} disabled={!draft.home_assistant_entities_enabled} id="entity-interval" max="3600" min="10" onChange={(event) => updateNumber('entity_update_interval_sec', event.target.value)} type="number" value={draft.entity_update_interval_sec} /><span>sec</span></span></FormRow>
          <FormRow hint="Session lifecycle events; breathing phase events are rate limited" icon="sparkles" label="Fire Home Assistant events"><Switch checked={draft.fire_home_assistant_events} label="Fire Home Assistant events" onChange={(value) => update('fire_home_assistant_events', value)} /></FormRow>
          {diagnosticsError && <InlineError retry={() => void loadDiagnostics()}>{diagnosticsError}</InlineError>}
          <dl className="diagnostics-list diagnostics-list--compact"><div><dt>Add-on version</dt><dd>{diagnostics?.addon_version ?? 'Unavailable'}</dd></div><div><dt>Schema version</dt><dd>{diagnostics?.schema_version ?? 'Unavailable'}</dd></div><div><dt>Architecture</dt><dd>{diagnostics?.architecture ?? 'Unavailable'}</dd></div></dl>
          <div className="section-footer"><a className="button button--quiet" download href={api.diagnosticsUrl}><Icon name="download" />Download safe diagnostics</a><button className="button button--quiet" onClick={() => void loadDiagnostics()} type="button"><Icon name="refresh" />Refresh status</button></div>
        </Section>
          </div>
        </details>
      </div>

      <Dialog actions={<><button className="button button--quiet" disabled={destructiveBusy} onClick={() => setClearDialog(false)} type="button">Cancel</button><button className="button button--danger" disabled={destructiveBusy} onClick={() => void clearHistory()} type="button">{destructiveBusy ? <><Spinner label="Clearing history" />Clearing…</> : 'Clear history'}</button></>} danger description="This removes every meditation session from normal history and statistics. Your settings and bundled audio remain. Export your data first if you may need it later." onClose={() => !destructiveBusy && setClearDialog(false)} open={clearDialog} title="Clear all meditation history?" />
      <Dialog
        actions={<><button className="button button--quiet" disabled={destructiveBusy} onClick={() => { setPurgeDialog(false); setPurgeConfirmation(''); }} type="button">Cancel</button><button className="button button--danger" disabled={destructiveBusy || purgeConfirmation !== 'DELETE ALL MEDITATION HISTORY'} onClick={() => void purgeHistory()} type="button">{destructiveBusy ? <><Spinner label="Permanently erasing history" />Erasing…</> : 'Erase permanently'}</button></>}
        danger
        description="This permanently deletes every meditation session and lifecycle event from /data/meditation.db. It cannot be undone, and it is blocked while a session is active. Export first if you may need the data."
        onClose={() => { if (!destructiveBusy) { setPurgeDialog(false); setPurgeConfirmation(''); } }}
        open={purgeDialog}
        title="Permanently erase all history?"
      >
        <label className="dialog-confirmation" htmlFor="purge-confirmation">Type <strong>DELETE ALL MEDITATION HISTORY</strong> to confirm<input autoComplete="off" id="purge-confirmation" onChange={(event) => setPurgeConfirmation(event.target.value)} spellCheck={false} value={purgeConfirmation} /></label>
      </Dialog>
      <Dialog actions={<><button className="button button--quiet" disabled={destructiveBusy} onClick={() => setResetDialog(false)} type="button">Cancel</button><button className="button button--danger" disabled={destructiveBusy} onClick={() => void resetAll()} type="button">{destructiveBusy ? <><Spinner label="Resetting settings" />Resetting…</> : 'Reset all settings'}</button></>} danger description="This restores every preference to the add-on defaults. Your meditation history is not affected." onClose={() => !destructiveBusy && setResetDialog(false)} open={resetDialog} title="Reset all settings?" />
    </div>
  );
}
