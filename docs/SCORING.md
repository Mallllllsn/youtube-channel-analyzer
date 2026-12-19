# Scoring — formulas are published, nothing is magic

Overall = 0.25*Activity + 0.20*Consistency + 0.25*Packaging + 0.30*Performance.
This is our rule set, NOT an official YouTube formula. Every audit response
includes `score_transparency`: formula + evidence numbers per component.

**Missing data:** a component with no data is `null` (shown as "—"),
never a default 50. The overall score renormalizes the weights of the
available components and the report notes which components were missing.
If no component has data, overall is `null` too.

- **Activity**: 50 base; last-upload recency (+30 <=2d, +20 <=7d, +5 <=30d,
  -20 <=90d, -40 older); upload rate (+20 >=7/week, +15 >=3, +8 >=1, -15 <0.25).
  `null` when no upload timestamps are available.
- **Consistency (smooth, no cliffs)**: piecewise-linear on the longest
  recent upload gap through anchors
  `0d→98, 2d→95, 7d→80, 14d→62, 30d→42, 90d→25, 180d→10`
  (flat 10 beyond 180d), minus a gradual variation penalty
  `min(cv*8, 15)` where cv = stdev(gaps)/mean(gaps).
  A 1-day change in the longest gap moves the score by at most ~3 points —
  there is no cliff where 7 days = 80 but 8 days suddenly drops.
  `null` when fewer than 3 gaps are known.
- **Packaging**: 50 base; avg title 30-70 chars +20; >=20% titles with a
  number +8; >=10% with a question +7; >30% CAPS titles -10; one word in
  >=50% of titles -12; Hindi-only titles -5. `null` with no titles.
- **Performance**: 50 base; avg views/subscriber bands (+35 >=1, +25 >=0.3,
  +12 >=0.1, -15 <0.02; bonus halved under 100 subscribers because the
  ratio is a small-sample effect there); growth bands
  (+15 >=50%, +8 >=10%, -8 <=-10%, -15 <=-50%).
  `null` when neither views/subscriber nor growth can be computed.
- **Growth**: recent 10 vs previous 10 by **median views/day**
  (age-normalized, median so one viral video cannot swing it), so newer
  videos are not punished for being young.
- **Best upload day**: computed in the chosen timezone (default
  **Asia/Kolkata / IST**; `--tz` on CLI, selector in web UI), by median
  views/day, and only claimed when that day has **>=4 videos** —
  otherwise the report says "data अभी कम है / not enough data yet".
  Always labelled **weak evidence**.
- **Views > subscribers praise**: suppressed under 100 subscribers
  (small sample); shown only as a general tip there.
- **Evidence labels**: every recommendation is labelled
  **"आपके data से / From your data"** (measured on this channel) or
  **"आम सलाह / General tip"** (general practice, not proven on this
  channel). Title-number advice is data-backed only when the channel has
  >=3 numbered and >=3 unnumbered titles with views and the numbered
  median beats the unnumbered median by >20%; otherwise it is a general tip.
- **Shorts detection**: membership of the `/shorts` tab is the truth.
  Duration <=60s is used only when tab membership is unknown.
- **Title score** (per title): 50 base; length 30-70 +20 (20-90 +10, else
  -10); number +8; question +7; mostly CAPS -12; >3 hashtags -6;
  Hindi+English mix +5.
- **CSV audit**: weighted CTR = sum(CTR*impressions)/sum(impressions) over
  rows having both; quartile comparisons are within your own export only.
  Missing metrics stay missing — never treated as zero. Studio "Total"
  rows are excluded and counted in `total_rows_excluded`.
