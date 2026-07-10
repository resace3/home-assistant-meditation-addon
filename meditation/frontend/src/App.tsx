import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api';
import { HistoryTab } from './components/HistoryTab';
import { MeditateTab } from './components/MeditateTab';
import { SettingsTab } from './components/SettingsTab';
import { InlineError, Spinner } from './components/ui';
import { Toast, type ToastMessage } from './components/Toast';
import { Icon, type IconName } from './icons';
import type { AppTab, Health, Meditation, Sound, UserSettings } from './types';

const tabs: Array<{ id: AppTab; label: string; icon: IconName }> = [
  { id: 'meditate', label: 'Meditate', icon: 'play' },
  { id: 'history', label: 'History', icon: 'history' },
  { id: 'settings', label: 'Settings', icon: 'settings' },
];

function tabFromHash(): AppTab {
  const value = window.location.hash.replace('#', '');
  return tabs.some((tab) => tab.id === value) ? value as AppTab : 'meditate';
}

export default function App() {
  const [activeTab, setActiveTab] = useState<AppTab>(tabFromHash);
  const [meditations, setMeditations] = useState<Meditation[]>([]);
  const [sounds, setSounds] = useState<Sound[]>([]);
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [loading, setLoading] = useState(true);
  const [startupError, setStartupError] = useState('');
  const [historyRevision, setHistoryRevision] = useState(0);
  const [toast, setToast] = useState<ToastMessage | null>(null);
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const notify = useCallback((message: string, tone: ToastMessage['tone'] = 'info') => {
    setToast({ id: Date.now(), message, tone });
  }, []);

  const loadApp = useCallback(async () => {
    setLoading(true);
    setStartupError('');
    try {
      const [meditationData, soundData, settingsData] = await Promise.all([
        api.meditations(),
        api.sounds(),
        api.settings(),
      ]);
      setMeditations(meditationData);
      setSounds(soundData);
      setSettings(settingsData);
    } catch (error) {
      setStartupError(error instanceof Error ? error.message : 'The meditation add-on could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadApp();
    void api.health().then(setHealth).catch(() => setHealth({ status: 'unavailable' }));
  }, [loadApp]);

  useEffect(() => {
    const onHashChange = () => setActiveTab(tabFromHash());
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const selectTab = useCallback((tab: AppTab) => {
    setActiveTab(tab);
    if (window.location.hash !== `#${tab}`) window.history.replaceState(null, '', `#${tab}`);
  }, []);

  const onTabKeyDown = (index: number, event: React.KeyboardEvent<HTMLButtonElement>) => {
    let target: number;
    if (event.key === 'ArrowRight') target = (index + 1) % tabs.length;
    else if (event.key === 'ArrowLeft') target = (index - 1 + tabs.length) % tabs.length;
    else if (event.key === 'Home') target = 0;
    else if (event.key === 'End') target = tabs.length - 1;
    else return;
    event.preventDefault();
    const tab = tabs[target];
    if (tab) selectTab(tab.id);
    tabRefs.current[target]?.focus();
  };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <header className="app-header">
        <div className="brand">
          <span className="brand__mark"><Icon name="lotus" size={42} /></span>
          <div>
            <h1>Meditation Add-on</h1>
            <p>Guided meditations with relaxing sounds</p>
          </div>
        </div>
        <div
          aria-label={health?.status === 'ok' ? 'Add-on connected' : 'Add-on connection unavailable'}
          className={`connection-dot${health?.status === 'ok' ? ' connection-dot--online' : ''}`}
          title={health?.status === 'ok' ? 'Connected' : 'Connection unavailable'}
        >
          <span />
          <span className="connection-dot__label">{health?.status === 'ok' ? 'Connected' : 'Offline'}</span>
        </div>
      </header>

      <nav aria-label="Meditation sections" className="tabs" role="tablist">
        {tabs.map((tab, index) => (
          <button
            aria-controls={`${tab.id}-panel`}
            aria-selected={activeTab === tab.id}
            className="tab"
            id={`${tab.id}-tab`}
            key={tab.id}
            onClick={() => selectTab(tab.id)}
            onKeyDown={(event) => onTabKeyDown(index, event)}
            ref={(element) => { tabRefs.current[index] = element; }}
            role="tab"
            tabIndex={activeTab === tab.id ? 0 : -1}
            type="button"
          >
            <Icon name={tab.icon} />
            <span>{tab.label}</span>
          </button>
        ))}
      </nav>

      <main id="main-content">
        {loading && (
          <div className="app-loading" role="status"><Spinner /><span>Preparing your meditation space…</span></div>
        )}
        {!loading && startupError && (
          <InlineError retry={() => void loadApp()}>{startupError}</InlineError>
        )}
        {!loading && !startupError && settings && (
          <>
            <section
              aria-labelledby="meditate-tab"
              className="tab-panel"
              hidden={activeTab !== 'meditate'}
              id="meditate-panel"
              role="tabpanel"
              tabIndex={0}
            >
              <MeditateTab
                active={activeTab === 'meditate'}
                meditations={meditations}
                notify={notify}
                onSessionRecorded={() => setHistoryRevision((value) => value + 1)}
                settings={settings}
                sounds={sounds}
              />
            </section>
            <section
              aria-labelledby="history-tab"
              className="tab-panel"
              hidden={activeTab !== 'history'}
              id="history-panel"
              role="tabpanel"
              tabIndex={0}
            >
              <HistoryTab
                active={activeTab === 'history'}
                meditations={meditations}
                notify={notify}
                onMeditate={() => selectTab('meditate')}
                revision={historyRevision}
              />
            </section>
            <section
              aria-labelledby="settings-tab"
              className="tab-panel"
              hidden={activeTab !== 'settings'}
              id="settings-panel"
              role="tabpanel"
              tabIndex={0}
            >
              <SettingsTab
                active={activeTab === 'settings'}
                health={health}
                meditations={meditations}
                notify={notify}
                onHistoryCleared={() => setHistoryRevision((value) => value + 1)}
                onSettingsChange={setSettings}
                settings={settings}
                sounds={sounds}
              />
            </section>
          </>
        )}
      </main>
      <Toast onDismiss={() => setToast(null)} toast={toast} />
    </div>
  );
}
