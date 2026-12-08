"""Audit for the Circular RRG model (the "Classic / Circular" switch in src/app.js).

The Classic model is covered by rrg-formula-audit.py and must stay unchanged.
This audit mirrors the Circular model in Python and proves, on a deterministic
synthetic cycle (no market data), that it rotates rounder than Classic:

- RS-Momentum leads RS-Ratio by close to a quarter cycle (low Ratio/Momentum
  correlation instead of the Classic diagonal),
- both axes swing by about the same amount (amplitude ratio near 1),
- the path turns clockwise (Improving -> Leading -> Weakening -> Lagging).

It also runs the Circular model over the bundled real data for every timeframe
and checks that every point is finite and the shared gain stays in bounds.
"""

import datetime
import json
import math
import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]
APP_JS = (ROOT / "src" / "app.js").read_text(encoding="utf-8")
INDEX_HTML = (ROOT / "index.html").read_text(encoding="utf-8")
DATA = json.loads((ROOT / "public" / "data" / "rrg.json").read_text(encoding="utf-8"))["symbols"]

CHART_CENTER = 100.0
DEFAULT_LENGTH = 14
DEFAULT_SMOOTH = 20
TIMEFRAMES = {"daily": 1250, "weekly": 260, "monthly": 120}
# Must match CIRCULAR_MODEL and CIRCULAR_GAIN_LIMITS in src/app.js.
CIRCULAR_MODEL = {
    "daily": {"fastDivisor": 4, "axisSmoothing": 5},
    "weekly": {"fastDivisor": 2, "axisSmoothing": 2},
    "monthly": {"fastDivisor": 2, "axisSmoothing": 2},
}
GAIN_MIN, GAIN_MAX, GAIN_MIN_SAMPLES = 1.0, 25.0, 24


def main():
    check_wiring()
    fixture = run_cycle_fixture()
    real = run_real_data()
    print(
        "RRG circular audit passed: "
        f"fixture[classicCorr={fixture['classic_corr']:.3f} circularCorr={fixture['circular_corr']:.3f} "
        f"classicAmp={fixture['classic_amp']:.3f} circularAmp={fixture['circular_amp']:.3f} "
        f"classicRound={fixture['classic_round']:.3f} circularRound={fixture['circular_round']:.3f}] "
        f"real[{real}]"
    )


def check_wiring():
    for snippet in (
        'data-rrg-model="classic"',
        'data-rrg-model="circular"',
        'aria-label="RRG model"',
    ):
        require(snippet in INDEX_HTML, f"index.html is missing the model switch: {snippet}")
    for snippet in (
        'const RRG_MODELS = ["classic", "circular"];',
        "daily: { fastDivisor: 4, axisSmoothing: 5 }",
        "weekly: { fastDivisor: 2, axisSmoothing: 2 }",
        "monthly: { fastDivisor: 2, axisSmoothing: 2 }",
        "const CIRCULAR_GAIN_LIMITS = { min: 1, max: 25, minSamples: 24 };",
        "function computeCircularSeries",
        "function circularMomentumGain",
        'state.rrgModel === "circular"',
        "writeStorage(RRG_MODEL_STORAGE_KEY, model)",
        "rebuildCurrentModel({ keepDate: true })",
        # Classic geometry and formula stay untouched.
        "const plot = { left: 74, top: 40, width: 862, height: 560 }",
        "ratioValue / smoothedRatioValue",
    ):
        require(snippet in APP_JS, f"src/app.js is missing expected Circular-model code: {snippet}")
    require('return RRG_MODELS.includes(stored) ? stored : "classic";' in APP_JS, "Classic must stay the default model")


def run_cycle_fixture():
    # Benchmark flat at 100; the asset's relative strength follows a pure sine
    # cycle of 120 bars. Measure the last two full cycles, well past warm-up.
    period, bars = 120, 840
    benchmark = [100.0] * bars
    asset = [100.0 * (1 + 0.05 * math.sin(2 * math.pi * t / period)) for t in range(bars)]
    window = slice(bars - 2 * period, bars)

    classic = classic_points(asset, benchmark, DEFAULT_LENGTH, DEFAULT_SMOOTH)
    classic_x = [p[0] - CHART_CENTER for p in classic[window]]
    classic_y = [p[1] - CHART_CENTER for p in classic[window]]
    gain, circular = circular_series([asset], benchmark, DEFAULT_LENGTH, DEFAULT_SMOOTH, CIRCULAR_MODEL["daily"])
    circular_x = [p[0] - CHART_CENTER for p in circular[0][window]]
    circular_y = [p[1] - CHART_CENTER for p in circular[0][window]]

    result = {
        "classic_corr": correlation(classic_x, classic_y),
        "circular_corr": correlation(circular_x, circular_y),
        "classic_amp": stdev(classic_y) / stdev(classic_x),
        "circular_amp": stdev(circular_y) / stdev(circular_x),
        "classic_round": roundness(classic_x, classic_y),
        "circular_round": roundness(circular_x, circular_y),
    }
    require(GAIN_MIN <= gain <= GAIN_MAX, f"fixture gain {gain} outside limits")
    require(abs(result["circular_corr"]) < 0.25, f"circular fixture is still diagonal: corr={result['circular_corr']:.3f}")
    require(
        abs(result["circular_corr"]) < abs(result["classic_corr"]),
        "circular fixture must be less diagonal than classic",
    )
    require(0.9 <= result["circular_amp"] <= 1.1, f"circular axes must swing equally: amp={result['circular_amp']:.3f}")
    require(result["circular_round"] > 0.8, f"circular fixture loop is not round: {result['circular_round']:.3f}")
    require(
        result["circular_round"] > result["classic_round"],
        "circular fixture must be rounder than classic",
    )
    require(signed_area(circular_x, circular_y) < 0, "circular fixture must rotate clockwise")
    require(signed_area(classic_x, classic_y) < 0, "classic fixture must rotate clockwise")
    return result


def run_real_data():
    summary = []
    for timeframe, history in TIMEFRAMES.items():
        benchmark_rows = sample(DATA["SPY"], timeframe)
        dates = [row["date"] for row in benchmark_rows[-history:]]
        benchmark = align(benchmark_rows, dates)
        symbols = [symbol for symbol in DATA if symbol != "SPY"]
        closes = [align(sample(DATA[symbol], timeframe), dates) for symbol in symbols]
        gain, series = circular_series(closes, benchmark, DEFAULT_LENGTH, DEFAULT_SMOOTH, CIRCULAR_MODEL[timeframe])
        require(GAIN_MIN <= gain <= GAIN_MAX, f"{timeframe} gain {gain} outside limits")
        require(gain > GAIN_MIN, f"{timeframe} gain fell back to the minimum; the estimate found no usable series")
        count = 0
        for symbol, points in zip(symbols, series):
            for point in points:
                if point is None:
                    continue
                require(all(math.isfinite(value) for value in point), f"{timeframe} {symbol} produced a non-finite point")
                count += 1
            require(any(point is not None for point in points), f"{timeframe} {symbol} produced no circular points")
        summary.append(f"{timeframe}:gain={gain:.2f},points={count}")
    return " ".join(summary)


# ---- Mirrors of src/app.js -------------------------------------------------

def ema(values, period):
    multiplier = 2 / (period + 1)
    previous = None
    output = []
    for value in values:
        if value is None or not math.isfinite(value):
            output.append(None)
            continue
        previous = value if previous is None else value * multiplier + previous * (1 - multiplier)
        output.append(previous)
    return output


def classic_points(closes, benchmark, length_period, smooth_period):
    relative_strength = [
        close / bench if close and bench and close > 0 and bench > 0 else None
        for close, bench in zip(closes, benchmark)
    ]
    smoothed = ema(relative_strength, length_period)
    rs_ratio = [None if v is None or s is None else v / s for v, s in zip(relative_strength, smoothed)]
    ratio = [None if v is None else v * 100 for v in ema(rs_ratio, smooth_period)]
    smoothed_ratio = ema(ratio, smooth_period)
    return [
        None if r is None or s is None else (r, (r / s) * 100)
        for r, s in zip(ratio, smoothed_ratio)
    ]


def circular_series(closes_by_symbol, benchmark, length_period, smooth_period, config):
    fast_length = max(2, round_half_up(smooth_period / config["fastDivisor"]))
    components = []
    for closes in closes_by_symbol:
        ratio = [None if p is None else p[0] for p in classic_points(closes, benchmark, length_period, smooth_period)]
        fast_ratio = ema(ratio, fast_length)
        momentum = [
            None if r is None or f is None else (r / f) * 100 - CHART_CENTER
            for r, f in zip(ratio, fast_ratio)
        ]
        components.append(
            (
                ema([None if r is None else r - CHART_CENTER for r in ratio], config["axisSmoothing"]),
                ema(momentum, config["axisSmoothing"]),
            )
        )
    gain = circular_gain(components, length_period + 2 * smooth_period)
    points = [
        [
            None if x is None or y is None else (CHART_CENTER + x, CHART_CENTER + y * gain)
            for x, y in zip(ratio_axis, momentum_axis)
        ]
        for ratio_axis, momentum_axis in components
    ]
    return gain, points


def circular_gain(components, warmup_bars):
    ratios = []
    for ratio_axis, momentum_axis in components:
        valid = sum(1 for x, y in zip(ratio_axis, momentum_axis) if x is not None and y is not None)
        skip = min(warmup_bars, valid // 2)
        xs, ys, seen = [], [], 0
        for x, y in zip(ratio_axis, momentum_axis):
            if x is None or y is None:
                continue
            seen += 1
            if seen <= skip:
                continue
            xs.append(x)
            ys.append(y)
        if len(xs) < GAIN_MIN_SAMPLES:
            continue
        spread = stdev(ys)
        if spread > 0:
            ratios.append(stdev(xs) / spread)
    if not ratios:
        return GAIN_MIN
    ratios.sort()
    middle = len(ratios) // 2
    median = ratios[middle] if len(ratios) % 2 else (ratios[middle - 1] + ratios[middle]) / 2
    return min(GAIN_MAX, max(GAIN_MIN, median)) if math.isfinite(median) else 1.0


def round_half_up(value):
    # JavaScript Math.round semantics for positive values.
    return math.floor(value + 0.5)


def sample(rows, timeframe):
    if timeframe == "daily":
        return list(rows)
    periods = {}
    for row in rows:
        day = datetime.date.fromisoformat(row["date"])
        key = day.isocalendar()[:2] if timeframe == "weekly" else row["date"][:7]
        periods[key] = row
    return sorted(periods.values(), key=lambda row: row["date"])


def align(rows, dates):
    by_date = {row["date"]: row["close"] for row in rows}
    ordered = sorted(rows, key=lambda row: row["date"])
    first = ordered[0]["date"] if ordered else None
    pointer, last, output = 0, None, []
    for day in dates:
        if day in by_date:
            last = by_date[day]
            output.append(last)
            continue
        if first and day < first:
            output.append(None)
            continue
        while pointer < len(ordered) and ordered[pointer]["date"] <= day:
            last = ordered[pointer]["close"]
            pointer += 1
        output.append(last)
    return output


# ---- Shape metrics ---------------------------------------------------------

def stdev(values):
    mean = sum(values) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))


def correlation(xs, ys):
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / len(xs)
    return cov / (stdev(xs) * stdev(ys))


def roundness(xs, ys):
    """Minor/major axis ratio of the path's covariance ellipse (1 = circle, 0 = line)."""
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs) / len(xs)
    syy = sum((y - my) ** 2 for y in ys) / len(ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / len(xs)
    half_trace, det = (sxx + syy) / 2, sxx * syy - sxy * sxy
    spread = math.sqrt(max(half_trace * half_trace - det, 0))
    return math.sqrt(max(half_trace - spread, 0) / (half_trace + spread))


def signed_area(xs, ys):
    """Shoelace area with y pointing up: negative means clockwise."""
    return sum(xs[i] * ys[i + 1] - xs[i + 1] * ys[i] for i in range(len(xs) - 1)) / 2


def require(condition, message):
    if not condition:
        raise AssertionError(message)


if __name__ == "__main__":
    main()
