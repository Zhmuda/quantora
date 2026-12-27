function ema(values, n) {
  let value = values[0];
  return values.map((v) => (value += ((v - value) * 2) / (n + 1)));
}
function rolling(values, n, fn) {
  return values.map((_, i) =>
    i < n - 1 ? null : fn(values.slice(i + 1 - n, i + 1)),
  );
}
const mean = (a) => a.reduce((sum, x) => sum + x, 0) / a.length;
export function indicators(bars, n, fast, slow, intraday) {
  if (!bars.length) return { lines: [], rsi: [], macd: [], signal: [] };
  const close = bars.map((b) => b.close),
    lines = [];
  const add = (group, k, color, values) =>
    lines.push({ group, k, color, values });
  add(20, "SMA " + fast, "#f0a231", rolling(close, fast, mean));
  add(50, "SMA " + slow, "#5689ef", rolling(close, slow, mean));
  add("ema", "EMA " + n, "#d96cbd", ema(close, n));
  const center = rolling(close, n, mean);
  const spread = rolling(close, n, (a) => {
    const m = mean(a);
    return 2 * Math.sqrt(mean(a.map((v) => (v - m) ** 2)));
  });
  for (const sign of [-1, 1])
    add(
      "bb",
      sign === 1 ? "BB+" : "BB−",
      "#758acb",
      center.map((v, i) => (v == null ? null : v + sign * spread[i])),
    );
  add(
    "levels",
    "Поддержка",
    "#119879",
    rolling(bars, n, (a) => Math.min(...a.map((b) => b.low))),
  );
  add(
    "levels",
    "Сопротивление",
    "#e35a75",
    rolling(bars, n, (a) => Math.max(...a.map((b) => b.high))),
  );
  let volume = 0,
    turnover = 0,
    last;
  add(
    "vwap",
    "VWAP",
    "#8b6cec",
    bars.map((b) => {
      const day = b.day.slice(0, 10);
      if (intraday && last !== day) {
        last = day;
        volume = turnover = 0;
      }
      volume += b.volume;
      turnover += (b.volume * (b.high + b.low + b.close)) / 3;
      return volume ? turnover / volume : null;
    }),
  );
  let gain = 0,
    loss = 0;
  const rsi = close.map((v, i) => {
    if (!i) return null;
    const delta = v - close[i - 1];
    gain =
      i <= 14
        ? gain + Math.max(delta, 0) / 14
        : (13 * gain + Math.max(delta, 0)) / 14;
    loss =
      i <= 14
        ? loss + Math.max(-delta, 0) / 14
        : (13 * loss + Math.max(-delta, 0)) / 14;
    return i < 14 ? null : gain + loss ? (100 * gain) / (gain + loss) : 50;
  });
  const long = ema(close, 26),
    macd = ema(close, 12).map((v, i) => v - long[i]);
  return { lines, rsi, macd, signal: ema(macd, 9) };
}
