# Calibration

Calibration decides the inhale and exhale durations the participant will be
paced to for the rest of the session. It runs once for each speed the session
uses — normal before slow when both run — and the mode is chosen in the setup
menu before anything starts. A one-speed session calibrates only that speed.
The 2-back + meditation protocol always uses **manual** calibration at the
slow speed, aiming for a comfortable, slowish breath.

Every completed calibration is **saved automatically as a timing preset named
after the session ID**, and the screen after calibration says so. Choosing
**Saved timings** in the setup menu skips calibration and paces from a preset
instead; Start is blocked with a reason if the chosen preset lacks a speed the
session uses.

Both modes produce the same four values: `(inhale_s, exhale_s, hold_in,
hold_out)`. One set per speed. Technique (regular vs ujjayi) does **not** get
its own calibration; a speed's durations are reused for both of its conditions.

## Tap mode (default)

The participant times their own comfortable breath; the software averages it.

**Procedure.** An instruction screen appears; the researcher presses `Space` to
begin. The participant then holds `Space` while inhaling and releases while
exhaling, for the configured number of breaths (default 10, set in the menu).
After the final exhale they press `Space` once more to mark its end — without
that last press the final exhale has no end time and would not be recorded.

The screen shows `Breath X of N` and a live `Inhaling` / `Exhaling` / `Ready`
state.

**What is measured.** Inhale = press to release. Exhale = release to next
press. A stray key-up with no matching press is ignored, so the researcher's
own press to start the screen does not contaminate the first breath.

**Results screen.** A timeline graph of every recorded breath: blue inhale
segments, orange exhale segments, widths proportional to real duration, each
labelled with its duration, with a time axis underneath. Below it: mean inhale
and mean exhale with population SDs, and the derived BPM.

`R` redoes the whole thing. `Enter` accepts.

**Holds are always zero in tap mode.** There is no control for them. The hold
machinery is still present in `compute_phase` and in manual mode.

Look at the SDs before accepting. A large SD means the participant's breathing
was inconsistent or they mistimed the key, and the mean may not represent a
breath they can actually hold for three minutes.

## Manual mode

The researcher sets the durations while the participant follows the circle and
reports comfort.

The pacer runs live. Adjustments take effect immediately and restart the cycle
so the new timing can be felt from the start of a breath.

| Key | Effect |
|---|---|
| `Q` / `W` | Inhale shorter / longer (0.1 s steps) |
| `A` / `S` | Exhale shorter / longer (0.1 s steps) |
| `[` / `]` | Post-inhale hold shorter / longer (0.25 s steps) |
| `;` / `'` | Post-exhale hold shorter / longer (0.25 s steps) |
| `0` | Zero both holds |
| `Enter` | Lock and continue |

The screen shows all four durations, the derived BPM, and the suggested range
for the current speed. The BPM readout turns red outside the suggested range.
**The range is advisory — any value can be locked.**

Starting points come from `config.py`: 1.5 s / 2.5 s for normal, 3.5 s / 5.5 s
for slow, with 0.25 s holds. Inhale and exhale are floored at 0.1 s; holds are
clamped to 0–10 s.

Every keypress writes a `calibration_adjust` row, so the full search path is in
the data, not just the final value.

## Durations are the input, not rate

BPM is computed, never set:

```
cycle = inhale + hold_in + exhale + hold_out
BPM   = 60 / cycle
```

This was a deliberate change from an earlier design where BPM was the control
and holds were subtracted from the breath time — meaning adding a hold silently
shortened the inhale and exhale. Now a hold lengthens the cycle and leaves the
breath itself untouched. The hard BPM limits were removed at the same time, for
the same reason: with holds added on top, a comfortable breath can legitimately
fall outside the suggested band.

## Choosing a mode

Tap mode finds a rate the participant demonstrably produces on their own, and
records the variability. Manual mode gives direct control, allows holds, and
lets the researcher converge on a rate by conversation. Tap mode cannot
configure holds at all.

Both modes log everything they do; the mode used is recorded in
`calibration_setup`.

**Saved timings** reuse an earlier calibration exactly — useful for a
returning participant, or to hold every participant to one fixed pace.
Nothing is measured in that session, so `calibration_setup` names the preset
and `timings_loaded` records what was paced.
