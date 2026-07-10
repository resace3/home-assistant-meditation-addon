import { useEffect } from 'react';
import { Icon } from '../icons';

export interface ToastMessage {
  id: number;
  message: string;
  tone?: 'success' | 'error' | 'info';
}

export function Toast({ toast, onDismiss }: { toast: ToastMessage | null; onDismiss: () => void }) {
  useEffect(() => {
    if (!toast) return;
    const timeout = window.setTimeout(onDismiss, 4500);
    return () => window.clearTimeout(timeout);
  }, [onDismiss, toast]);

  if (!toast) return null;
  return (
    <div aria-atomic="true" aria-live="polite" className={`toast toast--${toast.tone ?? 'info'}`} role="status">
      <Icon name={toast.tone === 'error' ? 'alert' : toast.tone === 'success' ? 'check' : 'info'} />
      <span>{toast.message}</span>
      <button aria-label="Dismiss message" className="icon-button" onClick={onDismiss} type="button">
        <Icon name="x" size={17} />
      </button>
    </div>
  );
}
