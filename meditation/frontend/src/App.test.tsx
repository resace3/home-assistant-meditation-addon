import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';
import { json, meditations, settings, sounds } from './test/fixtures';

function mockApi(options: { sessions?: unknown[]; failMeditations?: boolean } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith('api/v1/health')) return json({ status: 'ok', home_assistant_connected: true });
    if (url.endsWith('api/v1/meditations')) return options.failMeditations ? json({ error: { message: 'Seed data unavailable' } }, 503) : json(meditations);
    if (url.endsWith('api/v1/sounds')) return json(sounds);
    if (url.endsWith('api/v1/settings')) {
      if (init?.method === 'PUT') return json({ ...settings, ...JSON.parse(String(init.body)) });
      return json({ ...settings, database_location: '/data/meditation.db', updated_at: '2026-07-10T00:00:00Z' });
    }
    if (url.includes('api/v1/sessions?')) return json({ items: options.sessions ?? [], total: options.sessions?.length ?? 0, page: 1, page_size: 10, pages: 1 });
    if (url.endsWith('api/v1/stats')) return json({ sessions_this_week: 0, sessions_this_month: 0, total_listened_sec: 0, current_streak_days: 0, longest_streak_days: 0, minutes_by_day: [], sessions_by_week: [], completion_over_time: [] });
    if (url.includes('api/v1/diagnostics')) return json({ add_on_version: '1.0.0', schema_version: 1, home_assistant_connection: 'connected', counts: { meditations: 2, sounds: 2, sessions: 0 }, database_size_bytes: 4096 });
    if (url.endsWith('api/v1/sessions/purge') && init?.method === 'POST') return json({ deleted_sessions: 2, deleted_events: 8 });
    if (url.endsWith('api/v1/sessions') && init?.method === 'DELETE') return new Response(null, { status: 204 });
    throw new Error(`Unhandled request: ${url}`);
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

describe('application navigation and data views', () => {
  beforeEach(() => { window.history.replaceState(null, '', '#meditate'); });

  it('navigates all tabs with clicks and arrow keys', async () => {
    mockApi();
    const user = userEvent.setup();
    render(<App />);
    const meditateTab = await screen.findByRole('tab', { name: 'Meditate' });
    await waitFor(() => expect(screen.getByLabelText('Meditation player')).toBeInTheDocument());

    const historyTab = screen.getByRole('tab', { name: 'History' });
    await user.click(historyTab);
    expect(historyTab).toHaveAttribute('aria-selected', 'true');
    expect(await screen.findByRole('heading', { name: 'History' })).toBeVisible();

    fireEvent.keyDown(historyTab, { key: 'ArrowRight' });
    const settingsTab = screen.getByRole('tab', { name: 'Settings' });
    expect(settingsTab).toHaveFocus();
    expect(settingsTab).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('heading', { name: 'Settings' })).toBeVisible();

    fireEvent.keyDown(settingsTab, { key: 'Home' });
    expect(meditateTab).toHaveFocus();
    expect(meditateTab).toHaveAttribute('aria-selected', 'true');
  });

  it('loads a useful empty history state', async () => {
    mockApi({ sessions: [] });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByLabelText('Meditation player');
    await user.click(screen.getByRole('tab', { name: 'History' }));
    expect(await screen.findByRole('heading', { name: 'No meditation sessions yet.' })).toBeVisible();
    expect(screen.getByRole('link', { name: /CSV/ })).toHaveAttribute('href', 'api/v1/export.csv');
  });

  it('persists settings without echoing response-only metadata', async () => {
    const fetchMock = mockApi();
    const user = userEvent.setup();
    render(<App />);
    await screen.findByLabelText('Meditation player');
    await user.click(screen.getByRole('tab', { name: 'Settings' }));
    await user.click(screen.getByText('Advanced'));
    const switchControl = await screen.findByRole('switch', { name: 'End-of-session chime' });
    await user.click(switchControl);
    await user.click(screen.getByRole('button', { name: 'Save settings' }));
    await screen.findByText('Settings saved to Home Assistant persistent storage.');

    const put = fetchMock.mock.calls.find(([url, init]) => String(url).endsWith('api/v1/settings') && init?.method === 'PUT');
    expect(put).toBeDefined();
    const body = JSON.parse(String(put?.[1]?.body));
    expect(body.end_chime_enabled).toBe(false);
    expect(body).not.toHaveProperty('database_location');
    expect(body).not.toHaveProperty('updated_at');
    expect((put?.[1]?.headers as Headers).get('X-Meditation-Request')).toBe('1');
  });

  it('resets settings with valid seeded defaults and keeps history separate', async () => {
    const fetchMock = mockApi();
    const user = userEvent.setup();
    render(<App />);
    await screen.findByLabelText('Meditation player');
    await user.click(screen.getByRole('tab', { name: 'Settings' }));
    await user.click(screen.getByText('Advanced'));
    const dataHeading = await screen.findByRole('heading', { name: 'Data & privacy' });
    const dataSection = dataHeading.closest('section');
    expect(dataSection).not.toBeNull();
    await user.click(within(dataSection!).getByRole('button', { name: 'Reset settings' }));
    const dialog = screen.getByRole('dialog', { name: 'Reset all settings?' });
    await user.click(within(dialog).getByRole('button', { name: 'Reset all settings' }));
    await screen.findByText('All settings were reset to safe defaults.');
    const put = fetchMock.mock.calls.find(([url, init]) => String(url).endsWith('api/v1/settings') && init?.method === 'PUT');
    const body = JSON.parse(String(put?.[1]?.body));
    expect(body.default_meditation_id).toBe(1);
    expect(body.default_sound_id).toBe(1);
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false);
  });

  it('shows nested API error messages with a retry action', async () => {
    mockApi({ failMeditations: true });
    render(<App />);
    expect(await screen.findByText('Seed data unavailable')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeEnabled();
  });

  it('requires typed confirmation before permanently erasing history', async () => {
    const fetchMock = mockApi();
    const user = userEvent.setup();
    render(<App />);
    await screen.findByLabelText('Meditation player');
    await user.click(screen.getByRole('tab', { name: 'Settings' }));
    await user.click(screen.getByText('Advanced'));
    await user.click(screen.getByRole('button', { name: 'Permanently erase history' }));

    const dialog = screen.getByRole('dialog', { name: 'Permanently erase all history?' });
    const erase = within(dialog).getByRole('button', { name: 'Erase permanently' });
    expect(erase).toBeDisabled();
    await user.type(within(dialog).getByLabelText(/Type DELETE ALL MEDITATION HISTORY/), 'DELETE ALL MEDITATION HISTORY');
    await waitFor(() => expect(erase).toBeEnabled());
    await user.click(erase);

    await screen.findByText('2 meditation sessions and 8 lifecycle events were permanently erased.');
    const purge = fetchMock.mock.calls.find(([url, init]) => String(url).endsWith('api/v1/sessions/purge') && init?.method === 'POST');
    expect(JSON.parse(String(purge?.[1]?.body))).toEqual({ confirmation: 'DELETE_ALL_MEDITATION_HISTORY' });
  });
});
