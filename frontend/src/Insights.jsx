import React, { useState, useEffect } from "react";
import { ChevronDown, Activity } from "lucide-react";
const names = {
  macro: "Макроэкономика",
  technical: "Техника",
  fundamental: "Финансы / контракт",
  news: "Новости",
  coordinator: "Координатор",
};
const types = { BUY: "Рост", HOLD: "Удерживать", SELL: "Снижение" };
const pct = (n) =>
  n == null
    ? "—"
    : n.toLocaleString("ru-RU", { maximumFractionDigits: 2 }) + "%";
const fmt = (n) =>
  n == null ? "—" : n.toLocaleString("ru-RU", { maximumFractionDigits: 3 });
export function Consensus({ opinions }) {
  return (
    <details className="panel trace votes">
      <summary>
        <ChevronDown size={17} />
        Голоса аналитиков
        {Object.entries(types).map(([key, label]) => (
          <span key={key} className={"decision " + key}>
            {label} · {opinions.filter((o) => o.signal === key).length}
          </span>
        ))}
      </summary>
      <p>
        Каждый аналитик даёт один голос. Координатор отдельно учитывает
        уверенность, прошлые ошибки и риск.
      </p>
      {opinions.map((o) => (
        <div key={o.agent} className="voteLine">
          <b>{names[o.agent] || o.agent}</b>
          <span>{o.signal}</span>
          <meter min="0" max="1" value={o.confidence} />
          {pct(100 * o.confidence)}
        </div>
      ))}
    </details>
  );
}
function Ranking({ rows }) {
  const [days, set] = useState("");
  const ranks = new Map();
  for (const r of rows) {
    if (days && +days !== r.horizon) continue;
    const k = r.role + " " + r.model;
    const item = ranks.get(k) || { ...r, total: 0, correct: 0 };
    item.total += r.total;
    item.correct += r.correct;
    ranks.set(k, item);
  }
  return (
    <details className="rank">
      <summary>
        <ChevronDown size={16} />
        Рейтинг агентов
      </summary>
      <p>
        Верные направления BUY и SELL среди проверенных прогнозов по роли и
        фактической модели. Малую выборку стоит оценивать осторожно.
      </p>
      <select
        aria-label="Горизонт рейтинга"
        value={days}
        onChange={(e) => set(e.target.value)}
      >
        <option value="">Все горизонты</option>
        {[3, 7, 14, 30, 90].map((d) => (
          <option value={d} key={d}>
            {d} дн.
          </option>
        ))}
      </select>
      {!ranks.size && <p>Проверенных направлений пока нет.</p>}
      {[...ranks.values()]
        .sort(
          (a, b) =>
            b.correct / b.total - a.correct / a.total || b.total - a.total,
        )
        .map((r) => (
          <div className="rankRow" key={r.role + r.model}>
            <b>{names[r.role] || r.role}</b>
            <span>{r.model}</span>
            <span>
              {r.correct} из {r.total}
            </span>
            <b>{pct((100 * r.correct) / r.total)}</b>
          </div>
        ))}
    </details>
  );
}
let lastCheck = { status: {}, stamp: "" };
export function Dashboard({ api, rows, reload }) {
  const [stats, set] = useState(),
    [status, check] = useState(lastCheck.status),
    [checking, B] = useState(false),
    [stamp, D] = useState(lastCheck.stamp),
    [error, E] = useState("");
  useEffect(() => {
    let ok = true;
    api("overview")
      .then((v) => {
        if (ok) {
          set(v);
          E("");
        }
      })
      .catch((e) => {
        if (ok) E(e.message);
      });
    return () => {
      ok = false;
    };
  }, [reload]);
  async function test() {
    B(true);
    try {
      lastCheck = {
        status: await api("connections", {}),
        stamp: new Date().toLocaleTimeString("ru-RU"),
      };
      check(lastCheck.status);
      D(lastCheck.stamp);
    } catch (e) {
      lastCheck = { status: {}, stamp: "" };
      D(e.message);
      check({});
    } finally {
      B(false);
    }
  }
  const checked = rows.filter((f) => f.correct != null);
  const exp = stats?.experiments;
  return (
    <div className="overview">
      <div className="kpis">
        <div>
          <small>Активные идеи</small>
          <b>
            {
              rows.filter(
                (f) =>
                  f.final_price == null &&
                  f.signal !== "HOLD" &&
                  f.due >= new Date().toISOString().slice(0, 10),
              ).length
            }
          </b>
          <small>Действующие BUY и SELL</small>
        </div>
        <div>
          <small>Точность направлений</small>
          <b>
            {pct(
              checked.length
                ? (100 * checked.filter((f) => f.correct).length) /
                    checked.length
                : null,
            )}
          </b>
          <small>Проверено {checked.length} прогнозов</small>
        </div>
        <div>
          <small>Доходность экспериментов</small>
          <b>{pct(exp?.net)}</b>
          <small>Средняя · закрыто {exp?.count ?? "—"} сделок</small>
        </div>
        <div>
          <small>Суммарный результат</small>
          <b>{exp?.profit != null ? fmt(exp.profit) + " ₽" : "—"}</b>
          <small>По 10 000 ₽ на сценарий</small>
        </div>
      </div>
      <div className="serviceBar">
        {["T-Invest", "OpenRouter", "Telegram", "Gemini"].map((n) => (
          <span
            key={n}
            title={
              status[n] == null
                ? "Нет проверки"
                : status[n]
                  ? "Доступен"
                  : "Нет ответа или настроек"
            }
          >
            <i data-ok={status[n]} />
            {n}
            {status[n] === false ? " · сбой" : ""}
          </span>
        ))}
        <small>{stamp}</small>
        <button disabled={checking} onClick={test}>
          <Activity size={15} />
          {checking ? "Проверяем…" : "Проверить связь"}
        </button>
      </div>
      {error && <p>{error}</p>}
      {stats && <Ranking rows={stats.ranking} />}
    </div>
  );
}
function Candles({ bars, items, focus, select }) {
  const [period, P] = useState(90),
    [hover, H] = useState(null);
  const latest = bars.at(-1);
  if (!latest) return <p>Нет завершённых свечей.</p>;
  const end = Math.max(Date.parse(latest.day), Date.parse(items[0].created));
  const data = bars.filter((b) => Date.parse(b.day) >= end - period * 86400000);
  if (!data.length) return <button onClick={() => P(365)}>Показать год</button>;
  const markers = items.filter(
    (f) => f.created >= data[0].day && Date.parse(f.created) <= end,
  );
  const levels = markers.includes(focus) ? focus.levels : {};
  const extra = [levels?.target, levels?.stop].filter(Number.isFinite);
  const top = Math.max(...data.map((c) => c.high), ...extra),
    bottom = Math.min(...data.map((c) => c.low), ...extra);
  const y = (p) => 35 + (210 * (top - p)) / (top - bottom || 1);
  const gap = 812 / (data.length + 1),
    x = (i) => 14 + gap * (i + 0.5);
  const bar = data[hover] || data.at(-1);
  const colors = { BUY: "#149b78", SELL: "#ed5669", HOLD: "#8573ed" };
  function point(e) {
    const rect = e.currentTarget.getBoundingClientRect();
    H(
      Math.max(
        0,
        Math.min(
          data.length - 1,
          Math.floor((((e.clientX - rect.left) * 930) / rect.width - 14) / gap),
        ),
      ),
    );
  }
  return (
    <div className="candles">
      <div className="assetFoot">
        <h3>Дневные свечи · {/PERPA$/i.test(focus.symbol) ? "пункты" : "₽"}</h3>
        <div className="assetMode">
          {[30, 90, 180, 365].map((d) => (
            <button
              key={d}
              aria-pressed={period === d}
              onClick={() => {
                P(d);
                H(null);
              }}
            >
              {d === 365 ? "Год" : d + " дн."}
            </button>
          ))}
        </div>
      </div>
      <p>
        {bar.day} · Откр. {fmt(bar.open)} · Макс. {fmt(bar.high)} · Мин.{" "}
        {fmt(bar.low)} · Закр. {fmt(bar.close)}
      </p>
      <div className="plot">
        <svg
          viewBox="0 0 930 285"
          aria-label="График дневных цен"
          onPointerMove={point}
          onPointerDown={point}
          onPointerLeave={() => H(null)}
        >
          {[0, 1, 2, 3, 4].map((i) => (
            <g key={i}>
              <path
                d={"M14 " + (35 + i * 52.5) + "h814"}
                stroke="currentColor"
                opacity=".15"
              />
              <text x="837" y={40 + i * 52.5}>
                {fmt(top - ((top - bottom) * i) / 4)}
              </text>
            </g>
          ))}
          {data.map((c, i) => (
            <g
              key={c.day}
              stroke={c.close >= c.open ? colors.BUY : colors.SELL}
            >
              <path d={"M" + x(i) + " " + y(c.high) + "V" + y(c.low)} />
              <path
                d={
                  "M" +
                  x(i) +
                  " " +
                  y(c.open) +
                  "V" +
                  (y(c.close) + (c.close === c.open ? 1 : 0))
                }
                strokeWidth={Math.min(18, gap * 0.67)}
              />
            </g>
          ))}
          {data[hover] && (
            <path
              d={"M" + x(hover) + " 25V255"}
              stroke="currentColor"
              strokeDasharray="3 3"
            />
          )}
          {["target", "stop"].map(
            (k, i) =>
              Number.isFinite(levels?.[k]) && (
                <path
                  key={k}
                  stroke={i ? colors.SELL : colors.BUY}
                  strokeWidth="2"
                  strokeDasharray="8 4"
                  d={"M14 " + y(levels[k]) + "h814"}
                />
              ),
          )}
          {Array.from(new Set(markers.map((f) => f.created))).map((day) => {
            const group = markers.filter((f) => f.created === day);
            const f = group.includes(focus) ? focus : group[0];
            const i = data.findIndex((b) => b.day >= day);
            const left = x(i < 0 ? data.length : i);
            return (
              <g
                key={day}
                onClick={() => select(f)}
                style={{ cursor: "pointer" }}
              >
                <title>
                  {day} ·{" "}
                  {group
                    .map((v) => v.signal + " " + v.horizon + " дн.")
                    .join(", ")}
                </title>
                <path
                  d={"M" + left + " 22V249"}
                  stroke={colors[f.signal]}
                  strokeDasharray="4 4"
                />
                <circle cx={left} cy={13} r="11" fill={colors[f.signal]} />
                <text
                  x={left}
                  y={18}
                  textAnchor="middle"
                  style={{ fill: "white" }}
                >
                  {group.length > 1 ? group.length : f.signal[0]}
                </text>
              </g>
            );
          })}
          <text x="12" y="277">
            {data[0].day}
          </text>
          <text x="828" y="277" textAnchor="end">
            {latest.day}
          </text>
        </svg>
      </div>
      <small>
        B · BUY　H · HOLD　S · SELL　Число на метке — несколько решений за день.
        Вне сессии метка относится к следующей свече.
      </small>
      <p>
        Выбрано {focus.created} · {focus.signal} · {focus.horizon} дн.{" "}
        {extra.length ? (
          <>
            {" "}
            · Сценарий {levels.side} ·{" "}
            <b className="target">Цель {fmt(levels.target)}</b> ·{" "}
            <b className="stop">Стоп {fmt(levels.stop)}</b>
          </>
        ) : markers.includes(focus) ? (
          "· Уровни не заданы"
        ) : (
          "· Вне периода графика"
        )}
      </p>
    </div>
  );
}
export function Company({ api, rows, id, close, open }) {
  const [selected, select] = useState(id),
    [chart, set] = useState(),
    [info, I] = useState(),
    [error, E] = useState("");
  const focus =
    rows.find((r) => r.id === selected) || rows.find((r) => r.id === id);
  const symbol = focus.symbol,
    items = rows.filter((r) => r.symbol === symbol);
  useEffect(() => {
    let valid = true;
    api("chart/" + symbol)
      .then((v) => {
        if (valid) set(v);
      })
      .catch((e) => {
        if (valid) E(e.message);
      });
    api("research/" + symbol)
      .then((v) => {
        if (valid) I(v);
      })
      .catch((e) => {
        if (valid) I({ warnings: [e.message] });
      });
    return () => {
      valid = false;
    };
  }, [symbol]);
  const v = info?.values || {};
  return (
    <div className="company">
      <button className="joblink" onClick={close}>
        ← К списку активов
      </button>
      <div className="assetHead">
        <h1>
          {symbol.replace(/PERPA$/i, "perpA")} ·{" "}
          {chart?.name || "Карточка актива"}
        </h1>
        <button className="primary" onClick={() => open(focus.id)}>
          Открыть отчёт
        </button>
      </div>
      <section className="panel">
        {chart ? (
          <Candles
            bars={chart.bars}
            items={items}
            focus={focus}
            select={(r) => select(r.id)}
          />
        ) : (
          error || "Загружаем свечи T-Invest…"
        )}
      </section>
      <section className="panel">
        <h3>История решений</h3>
        {items.map((r) => (
          <div className="companyRow" key={r.id}>
            <button
              aria-pressed={r.id === focus.id}
              onClick={() => select(r.id)}
            >
              {r.created} · {r.horizon} дн. · {r.signal} ·{" "}
              {pct(r.confidence == null ? null : 100 * r.confidence)}
            </button>
            <span>
              {fmt(r.price)} {/PERPA$/i.test(symbol) ? "п." : "₽"} ·{" "}
              {r.change_pct == null ? "Ожидает проверки" : pct(r.change_pct)}
            </span>
            <button onClick={() => open(r.id)}>Отчёт →</button>
          </div>
        ))}
      </section>
      <section className="panel">
        <h3>
          {/PERPA$/i.test(symbol)
            ? "Новости базового актива"
            : "Финансы и новости"}
        </h3>
        {!info ? (
          "Собираем актуальные данные…"
        ) : (
          <>
            {info.report && (
              <p>
                МСФО {info.report.year} · P/E {fmt(v.pe)} ·{" "}
                {info.report.bank
                  ? "Рост операционного дохода"
                  : "Рост выручки"}{" "}
                {pct(v.operating_income_growth_pct ?? v.revenue_growth_pct)} ·
                Прибыль LTM {fmt(info.report.profit)} млрд{" "}
                {info.report.currency} ·{" "}
                <a href={info.report_url} target="_blank" rel="noreferrer">
                  Источник
                </a>
              </p>
            )}
            {info.warnings?.map((w) => (
              <p key={w}>{w}</p>
            ))}
            {info.news?.map((n) => (
              <a
                className="newsLink"
                href={n.url}
                key={n.url}
                target="_blank"
                rel="noreferrer"
              >
                <small>
                  {n.date.slice(0, 10)} · {n.source}
                </small>
                {n.title}
              </a>
            ))}
          </>
        )}
      </section>
    </div>
  );
}
