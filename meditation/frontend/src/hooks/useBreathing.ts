import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

export type BreathingPhase = 'inhale' | 'hold' | 'exhale' | 'pause';

export interface BreathingPhaseState {
  phase: BreathingPhase;
  label: string;
  durationMs: number;
  remainingMs: number;
}

interface Durations {
  inhale: number;
  hold: number;
  exhale: number;
  pause: number;
}

const labels: Record<BreathingPhase, string> = {
  inhale: 'Inhale',
  hold: 'Hold',
  exhale: 'Exhale',
  pause: 'Pause',
};

export function useBreathing(durations: Durations, enabled: boolean, onPhaseChange?: (phase: BreathingPhase) => void) {
  const phases = useMemo(() => {
    const sequence: Array<{ phase: BreathingPhase; durationMs: number }> = [
      { phase: 'inhale', durationMs: durations.inhale * 1000 },
      { phase: 'hold', durationMs: durations.hold * 1000 },
      { phase: 'exhale', durationMs: durations.exhale * 1000 },
      { phase: 'pause', durationMs: durations.pause * 1000 },
    ];
    return sequence.filter((phase) => phase.durationMs > 0);
  }, [durations.exhale, durations.hold, durations.inhale, durations.pause]);

  const first = useMemo(() => phases[0] ?? { phase: 'inhale' as const, durationMs: 4000 }, [phases]);
  const [index, setIndex] = useState(0);
  const [remainingMs, setRemainingMs] = useState(first.durationMs);
  const [active, setActive] = useState(false);
  const lastTick = useRef(0);
  const onPhaseChangeRef = useRef(onPhaseChange);

  useEffect(() => {
    onPhaseChangeRef.current = onPhaseChange;
  }, [onPhaseChange]);

  useEffect(() => {
    setIndex(0);
    setRemainingMs(first.durationMs);
    setActive(false);
  }, [first.durationMs, first.phase]);

  useEffect(() => {
    if (!enabled && active) setActive(false);
  }, [active, enabled]);

  useEffect(() => {
    if (!active || !enabled || phases.length === 0) return;
    lastTick.current = performance.now();
    const timer = window.setInterval(() => {
      const now = performance.now();
      const elapsed = Math.max(0, now - lastTick.current);
      lastTick.current = now;
      setRemainingMs((current) => {
        if (current > elapsed) return current - elapsed;
        const nextIndex = (index + 1) % phases.length;
        const next = phases[nextIndex] ?? first;
        const overshoot = Math.max(0, elapsed - current);
        setIndex(nextIndex);
        onPhaseChangeRef.current?.(next.phase);
        return Math.max(1, next.durationMs - overshoot);
      });
    }, 250);
    return () => window.clearInterval(timer);
  }, [active, enabled, first, index, phases]);

  const toggle = useCallback(() => {
    if (!enabled) return;
    setActive((current) => {
      const next = !current;
      if (next && !current) onPhaseChangeRef.current?.((phases[index] ?? first).phase);
      return next;
    });
  }, [enabled, first, index, phases]);

  const start = useCallback(() => {
    if (!enabled) return;
    setActive((current) => {
      if (!current) onPhaseChangeRef.current?.((phases[index] ?? first).phase);
      return true;
    });
  }, [enabled, first, index, phases]);

  const reset = useCallback(() => {
    setActive(false);
    setIndex(0);
    setRemainingMs(first.durationMs);
  }, [first.durationMs]);

  const current = phases[index] ?? first;
  const state: BreathingPhaseState = {
    phase: current.phase,
    label: labels[current.phase],
    durationMs: current.durationMs,
    remainingMs,
  };

  return { active, state, toggle, start, reset };
}
