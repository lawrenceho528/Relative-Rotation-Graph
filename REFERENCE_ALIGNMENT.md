# Reference Alignment

The chart intentionally mirrors StockCharts' Relative Rotation Graph behavior at
https://stockcharts.com/freecharts/rrg and the TradingView Pine-style EMA conventions.

## Implemented behavior

- Relative strength: `RS = asset close / SPY close`.
- RS-Ratio: `EMA(RS / EMA(RS, Length), Smooth) * 100`, plotted on the horizontal axis around 100.
- RS-Momentum: `RS-Ratio / EMA(RS-Ratio, Smooth) * 100`, plotted on the vertical axis around 100.
- Quadrants: Leading, Weakening, Lagging, Improving, all centered on 100/100.
- Fixed default scale from 90 to 110 with pannable/zoomable viewport.
- Fading tail history dots and smooth tail curves ending at the selected date.
- Length and Smooth selectors using Pine-style EMA periods (10, 14, 20, 50, 100, 150, 200).

## Circular model (Classic / Circular switch)

The Classic model above is unchanged and remains the default. The Circular model is
an opt-in alternative built for rounder, clockwise rotation paths:

- RS-Ratio: identical to Classic.
- RS-Momentum: `RS-Ratio / EMA(RS-Ratio, Smooth / d) * 100`, with `d = 4` on daily and
  `d = 2` on weekly and monthly (minimum 2 bars). The faster EMA makes RS-Momentum lead
  RS-Ratio by close to a quarter cycle. Classic uses `EMA(RS-Ratio, Smooth)`, which lags
  enough to slide symbols along the Lagging-Leading diagonal.
- Both axes then get the same short EMA (5 bars daily, 2 bars weekly and monthly).
  Equal lag on both axes keeps the loop shape and removes day-to-day jitter, at the cost
  of a few bars of extra delay.
- RS-Momentum's deviation from 100 is multiplied by one shared gain: the median, across
  the symbols on screen, of the RS-Ratio spread divided by the RS-Momentum spread (each
  series skips its EMA warm-up). Both axes then swing by about the same amount, and every
  symbol on screen gets the same gain, so they stay comparable with each other.
- The chart draws one unit the same length on both axes (Classic keeps the original
  geometry, where the vertical axis is compressed by the 862 x 560 plot shape).

Because RS-Momentum uses a faster EMA, symbols cross the 100 line on the vertical axis
sooner and more often than in Classic, so quadrant changes come earlier.
`scripts/rrg-circular-audit.py` mirrors this model in Python and checks it on a fixed
synthetic cycle and on the bundled data.

## Interaction alignment

- Horizontal time scrubbing: dragging inside the chart pans the viewport without changing
  the selected date; the date slider, previous/next buttons, and playback control time.
- Two-finger pinch zooms and pans the chart continuously; single-finger drag pans.
- Tapping a marker or a ranking row selects that symbol and updates the detail panel.
- Individual symbols can be hidden/shown; Hide All and Show All are provided.

The precomputed `rrg` payload in `public/data/rrg.json` and the browser-side
`computeRrgPoints` recalculation implement the identical Pine-style formula, so changing
Length, Smooth, or timeframe always recalculates from the bundled daily closes.
