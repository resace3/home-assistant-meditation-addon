# UI reference and acceptance checklist

![Supplied reference layout](reference-ui.png)

This is the supplied design reference. It defines the visual hierarchy and
three-tab structure; it is not shipped as the interface background and is not
evidence of an installed build.

## Shared shell

- lotus-style mark, “Meditation Add-on”, and the subtitle “Guided meditations
  with relaxing sounds”;
- Meditate, History, and Settings tabs with current-tab semantics;
- light surface, white cards, blue accent, soft borders, moderate radii, readable
  typography, restrained shadows, and generous spacing;
- responsive single-column composition on narrow screens;
- dark-mode variables where supported;
- semantic landmarks and a useful page title.

## Meditate

The primary card presents meditation/duration/ambience selection, breathing
circle, current phase/countdown, Space hint, progress, elapsed/remaining time,
seek, play/pause/resume, stop/finish/restart, mute, separate cue/ambience volume,
and optional end chime.

Audio and breathing states remain visually distinct. The circle is a real
button/touch target. Reduced motion keeps state/countdown information but avoids
large scaling movement.

**Space contract:** when Meditate is active and focus is not on an interactive
or editable control, Space prevents page scroll and starts/pauses/resumes the
breathing state machine from its current phase/time. It never hijacks the
standard Space behavior of a focused button, slider, input, select, text area,
or editable element.

## History

Summary cards show this week/month, total time, current streak, and longest
streak from stored actual time. History is newest first with date/time,
meditation, planned/actual duration, completion, ambience, and status. Filters,
incremental pagination, details, confirmed deletion, CSV/JSON export, empty and
error states, plus accessible text summaries accompany charts.

On narrow screens the cards wrap and history becomes a scrollable/table-card
presentation without reducing text below readable size.

## Settings

Sections cover:

- general defaults, chime, last selections, and interrupted-session behavior;
- inhale/hold/exhale/pause, breathing animation/cues, start coupling, reduced
  motion, and reset;
- default ambience, spoken-guidance and sound volumes, fades, and preview;
- storage location/size, export, retention, clear/reset, and privacy statement;
- Home Assistant entities, update interval, events, connection, and diagnostics.

Validation explains errors next to the field, preserves keyboard focus, and
blocks nonsensical active phases outside 1–20 seconds or optional phases outside
0–20 seconds.

## Accessibility acceptance

- All operations are real native controls or have equivalent keyboard semantics.
- Visible focus meets contrast needs; tab order follows visual order.
- Touch targets are approximately 44 × 44 CSS pixels.
- Status is not conveyed by color alone.
- Audio, breathing, icon-only, delete, and dialog buttons have accessible names.
- Modal focus is contained and restored to the opener.
- Charts have text summaries/tables.
- `prefers-reduced-motion` is respected unless the user explicitly chooses a
  persisted override.
- Browser zoom and 320 CSS-pixel width do not hide required operations.

## Installed end-to-end acceptance

Run this only after an actual Home Assistant install. Record evidence rather
than assuming a local unit test proves Ingress/Recorder behavior.

1. Open through Ingress; verify all three tabs and no console errors.
2. Select Calm & Relax, Gentle Rain, and a short test duration.
3. Click Play; verify audio begins only after that gesture and one session row is created.
4. Press Space outside a control; verify inhale/exhale and countdown.
5. Press Space again; verify exact-phase breathing pause, then resume.
6. Focus a slider/button and press Space; verify normal control behavior.
7. Pause meditation audio; wait beyond one heartbeat and confirm listened time does not rise.
8. Resume, wait for a heartbeat, then stop; verify all audio stops.
9. Open History; verify actual time, completion, ambience, and stopped/completed status.
10. Verify summaries and chart text update; inspect details and exports.
11. Change inhale/exhale values, reload, and verify persistence.
12. Restart only Meditation and verify history/settings persist.
13. Discover actual Home Assistant meditation states; run another short session.
14. Verify active on/off, phase, last-session attributes, and aggregate changes.
15. Verify Recorder-visible state history after processing.
16. Review App logs for unsanitized secrets/errors and confirm the expected GitHub visibility.

Testing on both desktop and a narrow touch viewport is required before calling
mobile behavior verified.
