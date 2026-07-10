import { useEffect, useId, useRef, type ReactNode } from 'react';
import { Icon, type IconName } from '../icons';

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return <span className="spinner" role="status"><span className="sr-only">{label}</span></span>;
}

export function EmptyState({ icon, title, children }: { icon: IconName; title: string; children: ReactNode }) {
  return (
    <div className="empty-state">
      <span className="empty-state__icon"><Icon name={icon} size={28} /></span>
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}

interface SwitchProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
  disabled?: boolean;
}

export function Switch({ checked, onChange, label, disabled }: SwitchProps) {
  return (
    <button
      aria-checked={checked}
      aria-label={label}
      className="switch"
      data-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      role="switch"
      type="button"
    >
      <span />
    </button>
  );
}

export function FormRow({
  icon,
  label,
  hint,
  children,
  htmlFor,
}: {
  icon: IconName;
  label: string;
  hint?: string;
  children: ReactNode;
  htmlFor?: string;
}) {
  return (
    <div className="form-row">
      <span className="form-row__icon"><Icon name={icon} size={19} /></span>
      <div className="form-row__copy">
        {htmlFor ? <label htmlFor={htmlFor}>{label}</label> : <span className="form-row__label">{label}</span>}
        {hint && <span className="form-row__hint">{hint}</span>}
      </div>
      <div className="form-row__control">{children}</div>
    </div>
  );
}

interface DialogProps {
  open: boolean;
  title: string;
  description?: string;
  children?: ReactNode;
  actions: ReactNode;
  onClose: () => void;
  danger?: boolean;
}

export function Dialog({ open, title, description, children, actions, onClose, danger }: DialogProps) {
  const titleId = useId();
  const descriptionId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const panel = panelRef.current;
    const focusable = panel?.querySelectorAll<HTMLElement>(
      'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
    );
    focusable?.[0]?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onCloseRef.current();
        return;
      }
      if (event.key !== 'Tab' || !focusable?.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      previous?.focus();
    };
  }, [open]);

  if (!open) return null;
  return (
    <div className="dialog-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div
        aria-describedby={description ? descriptionId : undefined}
        aria-labelledby={titleId}
        aria-modal="true"
        className="dialog"
        ref={panelRef}
        role="dialog"
      >
        <div className={`dialog__icon${danger ? ' dialog__icon--danger' : ''}`}>
          <Icon name={danger ? 'alert' : 'info'} size={24} />
        </div>
        <button aria-label="Close dialog" className="icon-button dialog__close" onClick={onClose} type="button">
          <Icon name="x" />
        </button>
        <h2 id={titleId}>{title}</h2>
        {description && <p id={descriptionId}>{description}</p>}
        {children}
        <div className="dialog__actions">{actions}</div>
      </div>
    </div>
  );
}

export function InlineError({ children, retry }: { children: ReactNode; retry?: () => void }) {
  return (
    <div className="inline-alert inline-alert--error" role="alert">
      <Icon name="alert" />
      <span>{children}</span>
      {retry && <button className="text-button" onClick={retry} type="button">Try again</button>}
    </div>
  );
}

export function Notice({ children }: { children: ReactNode }) {
  return <div className="inline-alert"><Icon name="info" /><span>{children}</span></div>;
}
