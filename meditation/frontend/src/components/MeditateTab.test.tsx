import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { MeditateTab } from './MeditateTab';
import { activeSession, json, meditations, settings, sounds } from '../test/fixtures';

function renderPlayer(notify = vi.fn(), userSettings = settings) {
  return render(
    <MeditateTab
      active
      meditations={meditations}
      notify={notify}
      onSessionRecorded={vi.fn()}
      settings={userSettings}
      sounds={sounds}
    />,
  );
}

describe('Meditate keyboard, breathing, and playback behavior', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('api/v1/sessions') && init?.method === 'POST') return json(activeSession);
      if (url.includes('/pause')) return json({ ...activeSession, is_playing: false });
      if (url.includes('/resume') || url.includes('/heartbeat')) return json(activeSession);
      if (url.includes('/stop')) return json({ ...activeSession, ended_at: new Date().toISOString(), status: 'stopped_early' });
      if (url.includes('/complete')) return json({ ...activeSession, ended_at: new Date().toISOString(), status: 'completed', completed: true, completion_percent: 100 });
      if (url.endsWith('api/v1/breathing/phase')) return new Response(null, { status: 204 });
      throw new Error(`Unhandled request: ${url}`);
    }));
  });

  it('starts and pauses breathing with Space outside controls', () => {
    renderPlayer();
    const circle = screen.getByRole('button', { name: /Start breathing guide/ });
    expect(circle).toHaveAttribute('aria-pressed', 'false');

    fireEvent.keyDown(document.body, { key: ' ', code: 'Space' });
    expect(screen.getByRole('button', { name: /Pause breathing guide/ })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText('Breathing active')).toBeVisible();

    fireEvent.keyDown(document.body, { key: ' ', code: 'Space' });
    expect(screen.getByRole('button', { name: /Start breathing guide/ })).toHaveAttribute('aria-pressed', 'false');
  });

  it('does not hijack Space when an interactive control has focus', async () => {
    renderPlayer();
    const select = screen.getByLabelText('Meditation');
    select.focus();
    fireEvent.keyDown(select, { key: ' ', code: 'Space' });
    expect(screen.getByRole('button', { name: /Start breathing guide/ })).toHaveAttribute('aria-pressed', 'false');

    const volume = screen.getByLabelText('Meditation voice volume');
    volume.focus();
    fireEvent.keyDown(volume, { key: ' ', code: 'Space' });
    expect(screen.getByRole('button', { name: /Start breathing guide/ })).toHaveAttribute('aria-pressed', 'false');
  });

  it('advances from inhale to exhale after the configured phase duration', () => {
    vi.useFakeTimers();
    renderPlayer();
    fireEvent.keyDown(document.body, { key: ' ', code: 'Space' });
    expect(screen.getByText('Inhale')).toBeVisible();
    act(() => { vi.advanceTimersByTime(4_150); });
    expect(screen.getByText('Exhale')).toBeVisible();
  });

  it('starts and pauses a tracked audio session after a user gesture', async () => {
    const user = userEvent.setup();
    renderPlayer();
    await user.click(screen.getByRole('button', { name: 'Start meditation' }));
    expect(await screen.findByRole('button', { name: 'Pause meditation' })).toBeVisible();
    expect(window.HTMLMediaElement.prototype.play).toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Pause meditation' }));
    expect(await screen.findByRole('button', { name: 'Resume meditation' })).toBeVisible();
    await waitFor(() => expect(fetch).toHaveBeenCalledWith(
      'api/v1/sessions/session-123/pause',
      expect.objectContaining({ method: 'POST' }),
    ));
  });

  it('remembers valid selections only when the setting is enabled', async () => {
    const user = userEvent.setup();
    renderPlayer();
    await user.selectOptions(screen.getByLabelText('Meditation'), '2');
    await user.selectOptions(screen.getByLabelText('Background sound'), '2');
    expect(localStorage.getItem('meditation.lastMeditationId.v1')).toBe('2');
    expect(localStorage.getItem('meditation.lastSoundId.v1')).toBe('2');
  });

  it('applies newly saved defaults to the next idle session', async () => {
    const baseSettings = {
      ...settings,
      remember_last_meditation: false,
      remember_last_sound: false,
    };
    const view = renderPlayer(vi.fn(), baseSettings);

    view.rerender(
      <MeditateTab
        active
        meditations={meditations}
        notify={vi.fn()}
        onSessionRecorded={vi.fn()}
        settings={{
          ...baseSettings,
          default_meditation_id: 2,
          default_sound_id: 2,
          default_duration_sec: 900,
          voice_volume: 0.4,
          sound_volume: 0.5,
        }}
        sounds={sounds}
      />,
    );

    await waitFor(() => {
      expect(screen.getByLabelText('Meditation')).toHaveValue('2');
      expect(screen.getByLabelText('Background sound')).toHaveValue('2');
      expect(screen.getByLabelText('Duration')).toHaveValue('900');
      expect(screen.getByLabelText('Meditation voice volume')).toHaveValue('0.4');
      expect(screen.getByLabelText('Background sound volume')).toHaveValue('0.5');
    });
  });

  it('counts audible fade-out time before storing a terminal event', async () => {
    let clock = 1_000;
    vi.spyOn(performance, 'now').mockImplementation(() => clock);
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((callback) => {
      clock += 250;
      queueMicrotask(() => callback(clock));
      return clock;
    });
    renderPlayer(vi.fn(), { ...settings, fade_out_sec: 1 });

    fireEvent.click(screen.getByRole('button', { name: 'Start meditation' }));
    expect(await screen.findByRole('button', { name: 'Pause meditation' })).toBeVisible();
    clock = 3_000;
    fireEvent.click(screen.getByRole('button', { name: 'Stop early' }));

    await waitFor(() => {
      const stop = vi.mocked(fetch).mock.calls.find(([url]) => String(url).includes('/stop'));
      expect(stop).toBeDefined();
      expect(JSON.parse(String(stop?.[1]?.body)).listened_position_sec).toBe(3);
    });
  });
});
