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

The single primary card presents practice, duration, and optional sound
selection; a non-interactive breathing visualization; elapsed/total progress;
one dominant Play/Pause action; and small Restart and Finish actions. Sound
volume is visible while voice balance and mute remain collapsed.

Breathing starts, pauses, resumes, and resets with the session. Reduced motion
keeps phase/countdown information but avoids large scaling movement.

**Space contract:** when Meditate is active and focus is not on an interactive
or editable control, Space prevents page scroll and starts/pauses/resumes the
meditation session and breathing guide together. It never hijacks the
standard Space behavior of a focused button, slider, input, select, text area,
or editable element.

## History

One summary surface shows sessions this week, minutes this week, and current
streak. One chart shows actual minutes from the past seven days. Responsive
rows show date, practice, planned and actual duration, and status. Date/practice
filters and CSV/JSON exports are collapsed by default.

On narrow screens the cards wrap and history becomes a scrollable/table-card
presentation without reducing text below readable size.

## Settings

Four visible controls cover default duration, default background sound,
breathing guide, and interrupted-session recovery. One closed **Advanced**
section retains:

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
