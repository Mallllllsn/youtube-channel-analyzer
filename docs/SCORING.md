# Scoring — formulas are published, nothing is magic

Overall = 0.25*Activity + 0.20*Consistency + 0.25*Packaging + 0.30*Performance.
This is our rule set, NOT an official YouTube formula. Every audit response
includes `score_transparency`: formula + evidence numbers per component.

- **Activity**: 50 base; last-upload recency (+30 <=2d, +20 <=7d, +5 <=30d,
  -20 <=90d, -40 older); upload rate (+20 >=7/week, +15 >=3, +8 >=1, -15 <0.25).
- **Consistency**: longest recent gap (<=2d:95, <=7d:80, <=14d:62, <=30d:42,
  <=90d:25, else 10) minus gap-variation penalty (max 15).
- **Packaging**: 50 base; avg title 30-70 chars +20; >=20% titles with a
  number +8; >=10% with a question +7; >30% CAPS titles -10; one word in
  >=50% of titles -12; Hindi-only titles -5.
- **Performance**: 50 base; avg views/subscriber bands (+35 >=1, +25 >=0.3,
  +12 >=0.1, -15 <0.02; halved under 100 subscribers); growth bands
  (+15 >=50%, +8 >=10%, -8 <=-10%, -15 <=-50%).
- **Growth (v2 fix)**: recent 10 vs previous 10 by **views/day**
  (age-normalized), so newer videos are not punished for being young.
- **Best upload day**: only shown when a day has >=3 videos, always
  labelled **weak evidence**.
- **Title score** (per title): 50 base; length 30-70 +20 (20-90 +10, else
  -10); number +8; question +7; mostly CAPS -12; >3 hashtags -6;
  Hindi+English mix +5.
- **CSV audit**: weighted CTR = sum(CTR*impressions)/sum(impressions) over
  rows having both; quartile comparisons are within your own export only.
  Missing metrics stay missing — never treated as zero. Studio "Total"
  rows are excluded and counted in `total_rows_excluded`.
