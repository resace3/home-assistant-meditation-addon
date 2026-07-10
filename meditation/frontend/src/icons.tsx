import type { SVGProps } from 'react';

export type IconName =
  | 'alert' | 'back' | 'breath' | 'calendar' | 'chart' | 'check' | 'chevron'
  | 'clock' | 'database' | 'download' | 'forward' | 'history' | 'home' | 'info'
  | 'leaf' | 'link' | 'lock' | 'lotus' | 'music' | 'mute' | 'pause' | 'play'
  | 'refresh' | 'restart' | 'save' | 'settings' | 'sparkles' | 'stop' | 'streak'
  | 'trash' | 'voice' | 'volume' | 'x';

const paths: Record<Exclude<IconName, 'lotus'>, React.ReactNode> = {
  alert: <><path d="M12 3 2.8 19a1.3 1.3 0 0 0 1.1 2h16.2a1.3 1.3 0 0 0 1.1-2L12 3Z"/><path d="M12 9v4m0 4h.01"/></>,
  back: <><path d="M9 9H4V4"/><path d="M4 9a8 8 0 1 1 2.3 7.7"/><path d="M10 12h4l-2 3"/></>,
  breath: <><path d="M3 12h4l2-5 4 10 2-5h6"/></>,
  calendar: <><path d="M5 3v3m14-3v3M3 9h18"/><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M8 13h.01m4 0h.01m4 0h.01M8 17h.01m4 0h.01"/></>,
  chart: <><path d="M4 19V9m6 10V5m6 14v-7m4 7H2"/></>,
  check: <path d="m5 12 4 4L19 6"/>,
  chevron: <path d="m9 18 6-6-6-6"/>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  database: <><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/></>,
  download: <><path d="M12 3v12m-5-5 5 5 5-5"/><path d="M4 19h16"/></>,
  forward: <><path d="M15 9h5V4"/><path d="M20 9a8 8 0 1 0-2.3 7.7"/><path d="M10 12h4l-2 3"/></>,
  history: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l4 2"/></>,
  home: <><path d="m3 11 9-8 9 8"/><path d="M5 10v10h14V10M9 20v-6h6v6"/></>,
  info: <><circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10h.01"/></>,
  leaf: <><path d="M20 4C11 4 5 8 5 15c0 3 2 5 5 5 7 0 10-7 10-16Z"/><path d="M5 20c2-5 6-8 11-11"/></>,
  link: <><path d="M10 13a5 5 0 0 0 7.1.1l2-2a5 5 0 0 0-7.1-7.1l-1.1 1.1"/><path d="M14 11a5 5 0 0 0-7.1-.1l-2 2A5 5 0 0 0 12 20l1.1-1.1"/></>,
  lock: <><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></>,
  music: <><path d="M9 18V6l10-2v12"/><circle cx="6" cy="18" r="3"/><circle cx="16" cy="16" r="3"/></>,
  mute: <><path d="M11 5 6 9H3v6h3l5 4V5Z"/><path d="m16 9 5 6m0-6-5 6"/></>,
  pause: <><path d="M8 5v14M16 5v14"/></>,
  play: <path d="m8 5 11 7-11 7V5Z"/>,
  refresh: <><path d="M20 6v5h-5"/><path d="M19 11a8 8 0 1 0 .2 3"/></>,
  restart: <><path d="M4 4v6h6"/><path d="M5.5 15a8 8 0 1 0 .5-8l-2 3"/></>,
  save: <><path d="M5 3h12l3 3v15H4V3h1Z"/><path d="M8 3v6h8V3M8 21v-7h8v7"/></>,
  settings: <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-1.6v-.2h4V3a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z"/></>,
  sparkles: <><path d="m12 3 1.2 3.8L17 8l-3.8 1.2L12 13l-1.2-3.8L7 8l3.8-1.2L12 3Z"/><path d="m5 14 .7 2.3L8 17l-2.3.7L5 20l-.7-2.3L2 17l2.3-.7L5 14Zm14-1 .6 1.9 1.9.6-1.9.6L19 18l-.6-1.9-1.9-.6 1.9-.6L19 13Z"/></>,
  stop: <rect x="6" y="6" width="12" height="12" rx="1"/>,
  streak: <path d="M13 22c4-1 7-4.5 7-9 0-4-2-7-5-10 0 4-2 6-4 8 0-2-1-4-3-5-1 4-4 6-4 10 0 3 2 5 5 6-1-2-.5-4 1-6 0 2 1 3 2 4 1-2 2-3 2-5 2 3 2 5-1 7Z"/>,
  trash: <><path d="M4 7h16M9 7V4h6v3m3 0-1 14H7L6 7"/><path d="M10 11v6m4-6v6"/></>,
  voice: <><path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z"/><path d="M5 11v1a7 7 0 0 0 14 0v-1M12 19v3m-4 0h8"/></>,
  volume: <><path d="M11 5 6 9H3v6h3l5 4V5Z"/><path d="M15 9a4 4 0 0 1 0 6m3-9a8 8 0 0 1 0 12"/></>,
  x: <path d="m6 6 12 12M18 6 6 18"/>,
};

function Lotus() {
  return <>
    <path d="M12 20c-1-6 0-11 0-16 4 3 5 7 3 11" />
    <path d="M12 20C8 16 7 11 7 7c4 1 6 4 6 8" />
    <path d="M12 20c4-4 5-9 5-13-4 1-6 4-6 8" />
    <path d="M12 20C7 20 4 17 3 13c4-1 7 0 9 3" />
    <path d="M12 20c5 0 8-3 9-7-4-1-7 0-9 3" />
  </>;
}

interface IconProps extends SVGProps<SVGSVGElement> {
  name: IconName;
  size?: number;
}

export function Icon({ name, size = 20, ...props }: IconProps) {
  return (
    <svg
      aria-hidden="true"
      fill="none"
      height={size}
      viewBox="0 0 24 24"
      width={size}
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth="1.8"
      {...props}
    >
      {name === 'lotus' ? <Lotus /> : paths[name]}
    </svg>
  );
}
