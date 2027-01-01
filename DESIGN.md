# Design Guide

The product is judged on design and presentation, and the user is a coach who reads a
screen in under a minute. Design for fast reading and trust.

## Principles

1. **Evidence first.** Every number sits next to its sample size. Low-sample numbers are
   visibly greyed, never highlighted.
2. **One question per screen.** Each screen answers a single coach question in its title.
3. **Compare to the norm.** Show the league baseline beside team numbers so a coach can
   tell what is unusual.
4. **Plain language.** "Takes first drake at 7:30 (median, 18 games)" beats "mean TTD 450s".
5. **No chatbot, no black box.** Rule-based text built from computed numbers only.

## Screens

| # | Screen | Coach question | Primary view |
|---|---|---|---|
| — | Overview (`Home`) | What is in this snapshot? | Hero, snapshot totals, coverage charts |
| 1 | Opponent setup (`Dashboard`) | Who are we preparing for? | Matchup strip, heuristic win blend, top splits |
| 2 | Draft tendencies | What do they repeat? | Ban and pick charts/tables, per-player pools |
| 3 | Fearless pool collapse | What happens by Game 3? | Game 3 lock gauge, shrinkage chart, fallback picks |
| 4 | Macro fingerprint | How do their games start? | Timing cards with league baseline |
| 5 | The bridge | What changes when we deny X? | Condition versus outcome cards with label |
| 6 | Game plan | What do I bring to the meeting? | One printable page |
| 7 | Fearless series board (`D1`) | What's left in this series? | Games 1–4 lock picker, remaining pool, ban list |
| 8 | Win estimate & anti-strat (`D4`) | What drives wins and bans? | Fixed-weight log-odds shift chart, anti-strat ranking |

## Visual style

- Dark espresso background (`#0B0805`) with warm cream text (`#F5EAD2`); Shurima gold (`#D9B25F`)
  and sun-orange (`#E8873A`) accents; muted stone grey (`#B3A384`) for league baselines and thin
  samples. Do not use team or Riot logos or assets.
- Colour-blind-safe pairs only (blue and orange for two teams). Never rely on colour alone:
  add labels, markers or patterns.
- Typeface: `Cinzel` (Georgia fallback) for display headings and titles; clean system sans for body text and labels. Numbers use tabular figures.
- Spacing: generous; at most four metric cards per row; charts have titles, units and
  axis labels.
- Configure the theme in `.streamlit/config.toml` and keep custom CSS in one file.

## Components

- **Metric card:** big value, unit, small `n games` line, baseline marker.
- **Confidence badge:** `Strong`, `Suggestive`, `Not enough data` with the rule in a tooltip.
- **Bridge card:** "When [condition], [outcome] moves from X to Y (n = a vs b)" plus the
  interval and the league baseline.
- **Thin-sample state:** grey value with a note, never a recommendation.
- **Empty state:** says what to change in the filters.

## Copy

- Short sentences, coach vocabulary, no jargon from the data layer.
- Always say "in N games" and "association, not cause" in the bridge footer.
- Never write "Cloud9 uses this".

## Game plan page

One A4 or Letter page: opponent, filters used, top bans with `n`, expected game flow,
two bridge insights with labels, and a footer with data source and date. Print styles must
render cleanly (use the artifact or browser print; no custom print button).

## Accessibility

- Contrast ratio at least 4.5:1 for text.
- Chart text no smaller than 12 px.
- Tables readable by screen reader (real headers).
