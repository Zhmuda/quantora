/** @jsx ui */
import { ui } from "../../i18n.js";
import { indicators } from "./indicators";
import React, { useEffect, useRef, useState } from "react";
import {
  CandlestickChart,
  ChartLine,
  Maximize2,
  Minimize2,
  Minus,
  Plus,
  RotateCcw,
} from "lucide-react";

const paint = { BUY: "#0aab8a", SELL: "#ed5264", HOLD: "#8065ea" };
const tone = (b) => (b.close >= b.open ? paint.BUY : paint.SELL);
const clamp = (n, a, b) => Math.max(a, Math.min(b, n));
const compact = new Intl.NumberFormat((document.documentElement.lang === "en" ? "en-US" : "ru-RU"), {
  notation: "compact",
  maximumFractionDigits: 1,
});
const date = (s) => s.slice(8, 10) + "." + s.slice(5, 7);
function Panel({ name, values, signal, w, width, x, index }) {
  const valid = values.filter(Number.isFinite);
  if (!valid.length) return <small>{name} · недостаточно свечей</small>;
  const hi = signal ? Math.max(0, ...valid, ...signal) : 100,
    lo = signal ? Math.min(0, ...valid, ...signal) : 0;
  const y = (v) => 9 + (74 * (hi - v)) / (hi - lo || 1);
  const d = (arr) =>
    arr
      .map((v, i) =>
        v == null
          ? ""
          : (i && arr[i - 1] != null ? "L" : "M") + x(i) + "," + y(v),
      )
      .join(" ");
  return (
    <>
      <small>
        {name} · {values[index]?.toFixed(2) ?? "—"}{" "}
        {signal && " / " + signal[index].toFixed(2)}
      </small>
      <svg className="osc" width="100%" height="92">
        {(signal ? [0] : [30, 70]).map((t) => (
          <g key={t}>
            <path
              d={`M0 ${y(t)}H${w}`}
              stroke="var(--muted)"
              strokeDasharray="4 5"
            />
            <text x={w + 8} y={y(t) + 4}>
              {t}
            </text>
          </g>
        ))}
        <path
          fill="none"
          stroke="var(--accent)"
          strokeWidth="1.6"
          d={d(values)}
        />
        {signal && (
          <path fill="none" stroke="#f0a231" strokeWidth="1.5" d={d(signal)} />
        )}
        <path stroke="currentColor" opacity=".5" d={`M${x(index)} 0V92`} />
      </svg>
    </>
  );
}
export default function PriceChart({
  bars,
  items,
  focus,
  select,
  interval = "DAY",
  news = [],
  trades = [],
}) {
  const intraday = interval !== "DAY" && interval !== "WEEK";
  const [periods, setPeriods] = useState([20, 50, 20]),
    [measure, setMeasure] = useState([]);
  const studies = React.useMemo(
    () => indicators(bars, periods[2], periods[0], periods[1], intraday),
    [bars, periods, intraday],
  );
  const panel = useRef(null), expandButton = useRef(null);
  const box = useRef(null),
    drag = useRef(null);
  const [width, setWidth] = useState(800),
    [wide, expand] = useState(false),
    [line, setLine] = useState(false);
  const [cursor, point] = useState(null),
    [tools, toggle] = useState({
      20: true,
      50: false,
      volume: true,
      signals: true,
    });
  const count = bars.length;
  const preset = (days) => ({
    days,
    first: intraday
      ? Math.max(0, count - days)
      : Math.max(
          0,
          bars.findIndex(
            (b) =>
              Date.parse(b.day) >=
              Date.parse(bars.at(-1).day) - days * 86400000,
          ),
        ),
    end: count,
  });
  const [{ days, first, end }, view] = useState(() => preset(90));
  useEffect(() => {
    if (!box.current) return;
    const observer = new ResizeObserver(([entry]) =>
      setWidth(Math.max(200, Math.floor(entry.contentRect.width))),
    );
    const node = box.current;
    observer.observe(node);
    const preventScroll = (e) => {
      if (!e.ctrlKey) e.preventDefault();
    };
    node.addEventListener("wheel", preventScroll, { passive: false });
    return () => {
      observer.disconnect();
      node.removeEventListener("wheel", preventScroll);
    };
  }, [count]);
  useEffect(() => {
    if (!wide) return;
    const outside = [];
    for (let node = panel.current; node && node !== document.body; node = node.parentElement) {
      for (const sibling of node.parentElement.children) {
        if (sibling !== node && !sibling.inert) {
          sibling.inert = true;
          outside.push(sibling);
        }
      }
    }
    expandButton.current?.focus();
    const exit = (e) => {
      if (e.key === "Escape") expand(false);
    };
    window.addEventListener("keydown", exit);
    return () => {
      window.removeEventListener("keydown", exit);
      outside.forEach(node => { node.inert = false; });
      expandButton.current?.focus({preventScroll:true});
    };
  }, [wide]);
  if (!count) return <p>Нет завершённых свечей.</p>;
  const data = bars.slice(first, end),
    n = data.length;
  const last = data.at(-1),
    index = clamp(cursor?.i ?? n - 1, 0, n - 1),
    bar = data[index];
  const change =
    (bar.close / (bars[first + index - 1]?.close ?? bar.open) - 1) * 100;
  const overlays = studies.lines
    .filter((o) => tools[o.group])
    .map((o) => ({ ...o, values: o.values.slice(first, end) }));
  const dayOf = (b) => b.day.slice(0, 10);
  function markIndex(s) {
    const minutes = {
      "1_MIN": 1,
      "5_MIN": 5,
      "15_MIN": 15,
      HOUR: 60,
      "4_HOUR": 240,
      WEEK: 10080,
    }[interval];
    const target = Date.parse(s);
    let a = 0,
      b = count;
    while (a < b) {
      const mid = Math.floor((a + b) / 2);
      const before =
        (minutes && s.length > 10) || interval === "WEEK"
          ? Date.parse(bars[mid].day) + minutes * 60000 <= target
          : bars[mid].day < s;
      if (before) a = mid + 1;
      else b = mid;
    }
    return a - first;
  }
  const marks = new Map();
  for (const [enabled, list, label] of [
    [tools.news, news, "Н"],
    [tools.trades, trades, "С"],
  ]) {
    if (!enabled) continue;
    for (const m of list) {
      const day = intraday ? m.day : m.day.slice(0, 10);
      if (day < dayOf(data[0])) continue;
      const i = markIndex(day);
      if (i < 0 || i >= n) continue;
      if (!marks.has(i)) marks.set(i, []);
      marks.get(i).push(label + " · " + m.title);
    }
  }
  function ruler(e) {
    if (!tools.ruler) return;
    const i =
      first +
      clamp(
        Math.round(
          (e.clientX - e.currentTarget.getBoundingClientRect().left) / step -
            0.65,
        ),
        0,
        n - 1,
      );
    markClose(i);
  }
  function markClose(i) {
    setMeasure((prev) => (prev.length === 1 ? [prev[0], i] : [i]));
  }
  const signals = new Map();
  if (tools.signals)
    for (const f of items) {
      if (f.created < dayOf(data[0]) || (end < count && f.created > last.day))
        continue;
      const pos = markIndex(f.created);
      if (pos < 0 || pos > n) continue;
      if (!signals.has(pos)) signals.set(pos, []);
      signals.get(pos).push(f);
    }
  const active = [...signals.values()].some((group) => group.includes(focus));
  const levels = active
    ? [
        ["Цель", focus.levels?.target, paint.BUY],
        ["Стоп", focus.levels?.stop, paint.SELL],
      ].filter(([, v]) => Number.isFinite(v))
    : [];
  const extras = [
    ...levels.map(([, v]) => v),
    ...overlays.flatMap((o) => o.values.filter(Number.isFinite)),
  ];
  const hi = Math.max(...data.map((b) => b.high), ...extras),
    lo = Math.min(...data.map((b) => b.low), ...extras);
  const pad = (hi - lo || hi) * 0.08 || 1,
    top = hi + pad,
    bottom = lo - pad;
  const digits = clamp(Math.ceil(-Math.log10((top - bottom) / 100)), 2, 8);
  const price = (v) =>
    v == null
      ? "—"
      : v.toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"), { maximumFractionDigits: digits });
  const w = Math.max(95, width - Math.max(78, price(top).length * 8 + 16)),
    h = wide
      ? Math.max(300, window.innerHeight - 265)
      : width < 520
        ? 315
        : 425;
  const base = h - 32,
    ground = tools.volume ? base - 72 : base;
  const step = w / (n + 1.5),
    x = (i) => (i + 0.65) * step,
    y = (v) => 32 + ((top - v) / (top - bottom)) * (ground - 32);
  const peak = Math.max(1, ...data.map((b) => b.volume || 0));
  const ticks = Math.min(n, Math.max(2, Math.floor(w / 90)));
  function move(start, size = n) {
    const i = clamp(Math.round(start), 0, count - size);
    point(null);
    view({ first: i, end: i + size });
  }
  function zoom(factor, anchor = 0.5) {
    const size = clamp(Math.round(n * factor), Math.min(6, count), count);
    move(first + (n - size) * anchor, size);
  }
  function reset(d = 90) {
    point(null);
    view(preset(d));
  }
  function track(e) {
    if (drag.current) {
      if (
        Math.abs(drag.current.x - e.clientX) < 3 &&
        first === drag.current.first
      )
        return;
      move(drag.current.first + (drag.current.x - e.clientX) / step);
      return;
    }
    const r = e.currentTarget.getBoundingClientRect();
    point({
      i: clamp(Math.round((e.clientX - r.left) / step - 0.65), 0, n - 1),
      y: e.clientY - r.top,
    });
  }
  function key(e) {
    if (e.target !== e.currentTarget) return;
    if (tools.ruler && e.key === "Enter") {
      e.preventDefault();
      markClose(first + index);
      return;
    }
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      const next = index + (e.key === "ArrowLeft" ? -1 : 1);
      if (next < 0 || next >= n) move(first + (next < 0 ? -1 : 1));
      point({ i: clamp(next, 0, n - 1) });
    } else if (e.key === "+" || e.key === "=") zoom(0.75);
    else if (e.key === "-") zoom(1.33);
    else if (e.key === "Home") reset(365);
    else if (e.key === "End") reset();
    else return;
    e.preventDefault();
  }
  const cy = clamp(cursor?.y ?? y(bar.close), 32, ground);
  const closing = y(last.close);
  const path = (arr) =>
    arr
      .map((p, i) =>
        p == null
          ? ""
          : (i && arr[i - 1] != null ? "L" : "M") + x(i) + "," + y(p),
      )
      .join(" ");
  const curve = path(data.map((b) => b.close));
  return (
    <div ref={panel} role={wide ? "dialog" : "group"} aria-modal={wide || undefined} aria-label="График цены" className={"candles" + (wide ? " expanded" : "")}>
      <div className="priceTools">
        <strong>
          {focus.symbol} · {intraday ? "МСК" : interval === "DAY" ? "1Д" : "1Н"}{" "}
          · {/PERPA$/i.test(focus.symbol) ? "пункты" : "₽"}
        </strong>
        <div className="assetMode">
          {[30, 90, 180, 365].map((d, i) => (
            <button key={d} aria-pressed={days === d} onClick={() => reset(d)}>
              {intraday ? d + " св." : ["1М", "3М", "6М", "1Г"][i]}
            </button>
          ))}
        </div>
        <div className="priceActions">
          {[
            [CandlestickChart, "Свечи", () => setLine(false), !line],
            [ChartLine, "Линия", () => setLine(true), line],
            [Minus, "Отдалить", () => zoom(1.35)],
            [Plus, "Приблизить", () => zoom(0.75)],
            [RotateCcw, "Сбросить вид", () => reset()],
            [
              wide ? Minimize2 : Maximize2,
              wide ? "Свернуть" : "Развернуть",
              () => expand(!wide),
            ],
          ].map(([Icon, title, click, on]) => (
            <button
              key={title}
              ref={Icon === Maximize2 || Icon === Minimize2 ? expandButton : undefined}
              aria-label={title}
              title={title}
              aria-pressed={on}
              onClick={click}
            >
              <Icon size={17} />
            </button>
          ))}
        </div>
      </div>
      <div className="priceTools switches">
        {[
          [20, "SMA " + periods[0]],
          [50, "SMA " + periods[1]],
          ["ema", "EMA " + periods[2]],
          ["bb", "Bollinger"],
          ["vwap", "VWAP"],
          ["rsi", "RSI"],
          ["macd", "MACD"],
          ["levels", "Уровни"],
          ["ruler", "Линейка"],
          ["news", "Новости"],
          ["trades", "Сделки"],
          ["volume", "Объём"],
          ["signals", "Прогнозы"],
        ].map(([k, title]) => (
          <button
            key={k}
            aria-pressed={!!tools[k]}
            onClick={() => {
              if (k === "ruler") setMeasure([]);
              toggle({ ...tools, [k]: !tools[k] });
            }}
          >
            {title}{" "}
            {tools[k] && typeof k === "number" && (
              <i
                style={{
                  background: overlays.find((o) => o.group === k).color,
                }}
              />
            )}
          </button>
        ))}
      </div>
      <details className="chartSettings">
        <summary>Периоды индикаторов</summary>
        <div className="line">
          {periods.map((v, i) => (
            <label key={i}>
              {["SMA 1", "SMA 2", "EMA, BB и уровни"][i]}
              <input
                type="number"
                min="2"
                max="250"
                defaultValue={v}
                onBlur={(e) => {
                  e.target.value = clamp(Math.round(+e.target.value), 2, 250);
                  setPeriods(
                    periods.map((x, j) =>
                      j === i ? clamp(Math.round(+e.target.value), 2, 250) : x,
                    ),
                  );
                }}
              />
            </label>
          ))}
        </div>
        <small>
          BB ±2σ, уровни по минимуму и максимуму периода, RSI 14, MACD 12/26/9.
          VWAP по типичной цене,{" "}
          {intraday ? "с начала дня МСК" : "по всей загруженной истории"}.
        </small>
      </details>
      {tools.ruler && (
        <p>
          {measure.length < 2
            ? "Выберите две свечи мышью или используйте стрелки и Enter на графике"
            : measure.map((i) => bars[i].day).join(" → ") +
              " · " +
              Math.abs(measure[1] - measure[0]) +
              " интервалов · " +
              (
                100 *
                (bars[measure[1]].close / bars[measure[0]].close - 1)
              ).toFixed(2) +
              "%"}
        </p>
      )}
      <div className="readout">
        <b>{bar.day}</b>
        {[
          ["О", bar.open],
          ["М", bar.high],
          ["Мин", bar.low],
          ["З", bar.close],
        ].map(([k, v]) => (
          <span key={k}>
            {k} <b>{price(v)}</b>
          </span>
        ))}
        <b className={change >= 0 ? "target" : "stop"}>
          {change >= 0 ? "+" : ""}
          {change.toFixed(2)}%
        </b>
        {tools.volume && (
          <span>
            Объём <b>{compact.format(bar.volume || 0)}</b>
          </span>
        )}
        {overlays.map((o) => (
          <span key={o.group + "-" + o.k}>
            {o.k} <b>{price(o.values[index])}</b>
          </span>
        ))}
      </div>
      <div ref={box} className="priceCanvas" onDoubleClick={() => reset()}>
        <svg
          width="100%"
          height={h}
          role="group"
          aria-label="График цен. Стрелки для просмотра, плюс и минус для масштаба"
          tabIndex={0}
          onKeyDown={key}
          onWheel={(e) => {
            if (!e.ctrlKey && Math.abs(e.deltaY) > 0)
              zoom(
                e.deltaY < 0 ? 0.85 : 1.18,
                clamp(
                  (e.clientX - e.currentTarget.getBoundingClientRect().left) /
                    w,
                  0,
                  1,
                ),
              );
          }}
          onClick={ruler}
          onPointerMove={track}
          onPointerLeave={() => {
            if (!drag.current) point(null);
          }}
          onPointerDown={(e) => {
            if (e.button !== 0) return;
            track(e);
            if (tools.ruler) return;
            drag.current = { x: e.clientX, first };
            e.currentTarget.setPointerCapture(e.pointerId);
          }}
          onLostPointerCapture={() => {
            drag.current = null;
          }}
          onPointerUp={() => {
            drag.current = null;
          }}
        >
          <defs>
            <linearGradient id="marketArea" x1="0" x2="0" y1="0" y2="1">
              <stop stopColor="#6d63ed" stopOpacity=".24" />
              <stop offset="100%" stopColor="#6d63ed" stopOpacity=".01" />
            </linearGradient>
          </defs>
          {Array.from({ length: 6 }, (_, i) => {
            const value = top - ((top - bottom) * i) / 5,
              py = y(value);
            return (
              <g key={i}>
                <path className="gridLine" d={`M0 ${py}H${w}`} />
                {Math.abs(py - closing) > 17 && (
                  <text x={w + 7} y={py + 4}>
                    {price(value)}
                  </text>
                )}
              </g>
            );
          })}
          {Array.from({ length: ticks }, (_, j) => {
            const i = Math.round(((n - 1) * j) / Math.max(1, ticks - 1));
            return (
              <g key={j}>
                <path className="gridLine" d={`M${x(i)} 25V${base}`} />
                <text
                  x={clamp(x(i), 22, w - 22)}
                  y={base + 20}
                  textAnchor="middle"
                >
                  {intraday ? data[i].day.slice(11) : date(data[i].day)}
                </text>
              </g>
            );
          })}
          <path className="gridLine" d={`M${w} 0V${base}H0`} />
          {data.map((b, i) => (
            <g key={b.day} fill={tone(b)} stroke={tone(b)}>
              {!line && (
                <>
                  <line x1={x(i)} x2={x(i)} y1={y(b.high)} y2={y(b.low)} />
                  <rect
                    stroke="none"
                    x={x(i) - step * 0.35}
                    y={y(Math.max(b.close, b.open))}
                    width={Math.max(1, step * 0.7)}
                    height={Math.max(1, Math.abs(y(b.close) - y(b.open)))}
                  />
                </>
              )}
              {tools.volume && (
                <rect
                  stroke="none"
                  opacity={i === index ? 0.85 : 0.38}
                  x={x(i) - step * 0.35}
                  y={base - (60 * (b.volume || 0)) / peak}
                  width={Math.max(1, step * 0.7)}
                  height={(60 * (b.volume || 0)) / peak}
                />
              )}
            </g>
          ))}
          {line && (
            <>
              <path
                d={curve + ` L${x(n - 1)} ${ground} H${x(0)} Z`}
                fill="url(#marketArea)"
              />
              <path
                d={curve}
                stroke="var(--accent)"
                fill="none"
                strokeWidth="2.2"
              />
            </>
          )}
          {overlays.map((o) => (
            <path
              key={o.group + "-" + o.k}
              d={path(o.values)}
              stroke={o.color}
              fill="none"
              strokeWidth="1.65"
            />
          ))}
          {levels.map(([label, v, color]) => (
            <g key={label}>
              <path
                d={`M0 ${y(v)}H${w}`}
                stroke={color}
                strokeDasharray="6 4"
              />
              <text x="6" y={y(v) - 5} style={{ fill: color, fontWeight: 700 }}>
                {label} {price(v)}
              </text>
            </g>
          ))}
          <path
            d={`M0 ${closing}H${w}`}
            stroke={tone(last)}
            strokeDasharray="3 3"
          />
          <rect
            x={w}
            y={closing - 11}
            width={width - w}
            height={22}
            rx="4"
            fill={tone(last)}
          />
          <text x={w + 6} y={closing + 4} className="badge">
            {price(last.close)}
          </text>
          {tools.volume && (
            <text x={w + 6} y={base - 46}>
              {compact.format(peak)}
            </text>
          )}
          {cursor && (
            <g pointerEvents="none">
              <path
                d={`M${x(index)} 26V${base}M0 ${cy}H${w}`}
                stroke="currentColor"
                opacity=".65"
                strokeDasharray="4 4"
              />
              <rect
                x={w}
                y={cy - 11}
                width={width - w}
                height="22"
                rx="4"
                fill="#46516a"
              />
              <text x={w + 6} y={cy + 4} className="badge">
                {price(top - ((cy - 32) / (ground - 32)) * (top - bottom))}
              </text>
              <g
                transform={`translate(${clamp(x(index), 43, w - 43)},${base + 15})`}
              >
                <rect
                  x="-43"
                  y="-11"
                  width="86"
                  height="22"
                  rx="4"
                  fill="#46516a"
                />
                <text className="badge" textAnchor="middle" y="4">
                  {intraday ? bar.day.slice(11) : bar.day}
                </text>
              </g>
            </g>
          )}
          {tools.ruler &&
            measure.map(
              (j, k) =>
                j >= first &&
                j < end && (
                  <circle
                    key={k}
                    cx={x(j - first)}
                    cy={y(bars[j].close)}
                    r="5"
                    fill="var(--accent)"
                  />
                ),
            )}
          {tools.ruler && measure.length === 2 && (
            <path
              stroke="var(--accent)"
              strokeWidth="2"
              d={measure
                .map(
                  (j, k) =>
                    (k ? "L" : "M") + x(j - first) + "," + y(bars[j].close),
                )
                .join(" ")}
              style={{ clipPath: "inset(0 " + (width - w) + "px 0 0)" }}
            />
          )}
          {[...marks].map(([i, labels]) => (
            <g key={i} transform={`translate(${x(i)},${base - 8})`}>
              <title>{labels.join("\n")}</title>
              <circle r="7" fill="var(--accent)" />
              <text textAnchor="middle" y="4" className="badge">
                {labels[0][0]}
              </text>
            </g>
          ))}
          {[...signals].map(([i, group]) => {
            const f = group.includes(focus) ? focus : group[0];
            const choose = () =>
              select(group[(group.indexOf(focus) + 1) % group.length]);
            return (
              <g key={i}>
                <path
                  pointerEvents="none"
                  d={`M${x(i)} 26V${ground}`}
                  stroke={paint[f.signal]}
                  opacity=".6"
                  strokeDasharray="4 5"
                />
                <g
                  role="button"
                  tabIndex={0}
                  aria-label={"Прогноз " + f.created}
                  onClick={choose}
                  onPointerDown={(e) => e.stopPropagation()}
                  onKeyDown={(e) => {
                    if (["Enter", " "].includes(e.key)) {
                      e.preventDefault();
                      choose();
                    }
                  }}
                  style={{ cursor: "pointer" }}
                >
                  <title>
                    {group
                      .map(
                        (r) =>
                          r.created +
                          " " +
                          r.signal +
                          " · " +
                          r.horizon +
                          " дн.",
                      )
                      .join("\n")}
                  </title>
                  <circle
                    cx={clamp(x(i), 12, w - 12)}
                    cy="14"
                    r="11"
                    fill={paint[f.signal]}
                    stroke={focus === f ? "currentColor" : "none"}
                  />
                  <text
                    className="badge"
                    textAnchor="middle"
                    x={clamp(x(i), 12, w - 12)}
                    y="18"
                  >
                    {group.length > 1 ? group.length : f.signal[0]}
                  </text>
                </g>
              </g>
            );
          })}
        </svg>
        {marks.has(index) && <small>{marks.get(index).join(" · ")}</small>}
        {tools.rsi && (
          <Panel
            name="RSI 14"
            values={studies.rsi.slice(first, end)}
            {...{ w, width, x, index }}
          />
        )}
        {tools.macd && (
          <Panel
            name="MACD"
            values={studies.macd.slice(first, end)}
            signal={studies.signal.slice(first, end)}
            {...{ w, width, x, index }}
          />
        )}
      </div>
      <div className="readout">
        <span>
          {data[0].day} — {last.day}
        </span>
        <input
          aria-label="Положение периода"
          type="range"
          min="0"
          max={count - n}
          disabled={count === n}
          value={first}
          onChange={(e) => move(+e.target.value)}
        />
      </div>
      <small>
        Колесо — масштаб · Перетаскивание — история · Двойной щелчок — сброс.
        Метки B / S / H — прогнозы, число — группа. Вне сессии метка привязана к
        следующей свече. Н — новость, С — виртуальная сделка. Для записей без
        времени показана первая свеча дня.
      </small>
      <p>
        Выбрано {focus.created} · {focus.signal} · {focus.horizon} дн.{" "}
        {levels.length ? (
          <>
            {" "}
            · {focus.levels.side}{" "}
            {levels.map(([k, v, c]) => (
              <b key={k} style={{ color: c }}>
                {" "}
                {k} {price(v)}
              </b>
            ))}
          </>
        ) : (
          tools.signals &&
          (active ? "· Уровни не заданы" : "· Вне периода графика")
        )}
      </p>
    </div>
  );
}
