/** @jsx ui */
import { ui, translate } from "../../i18n.js";
import PriceChart from "../../components/charts/PriceChart";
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
const scoreValues = { BUY: 1, HOLD: 0, SELL: -1 };
const pct = (n) =>
  n == null
    ? "—"
    : n.toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"), { maximumFractionDigits: 2 }) + "%";
const fmt = (n) =>
  n == null ? "—" : n.toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"), { maximumFractionDigits: 3 });
const signed = (n) => Number(n || 0).toLocaleString(document.documentElement.lang === "en" ? "en-US" : "ru-RU", { signDisplay: "always", minimumFractionDigits: 3, maximumFractionDigits: 3 });
export function Consensus({ opinions, weights = {}, audit }) {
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
        Сумма вкладов с учётом уверенности и веса равна общему score.
      </p>
      {Number.isFinite(audit?.weighted_score) && <div className="entry">
        <p>Итоговый score <b>{signed(audit.weighted_score)}</b> · порог направления ±{fmt(audit.threshold)} · по score: <b>{translate(types[audit.score_direction] || audit.score_direction)}</b>.</p>
        <p>Голоса: {Object.entries(types).map(([key, label]) => `${translate(label)} ${opinions.filter((o) => o.signal === key).length}`).join(" · ")} · координатор предложил {translate(types[audit.coordinator_signal] || audit.coordinator_signal)} · итог {translate(types[audit.final_signal] || audit.final_signal)}.</p>
        {audit.checks?.map((check) => <p key={check.name}>
          {translate(({ score_threshold: "Порог score", analyst_support: "Поддержка аналитиков", no_high_conflict: "Нет критического противоречия" })[check.name] || check.name)}: <b>{translate(check.required ? check.passed ? "Пройдена" : "Не пройдена" : "Не требовалась")}</b>
        </p>)}
        {audit.high_conflicts?.length > 0 && <p>Критические противоречия: {audit.high_conflicts.join(" · ")}</p>}
        {audit.profile_block && <p>Фильтр профиля риска: {audit.profile_block}</p>}
      </div>}
      {opinions.map((o) => {
        const weight = weights[o.agent] ?? 1;
        const contribution = scoreValues[o.signal] * o.confidence * weight / (opinions.length || 1);
        return <div key={o.agent} className="voteLine">
          <b>{names[o.agent] || o.agent}</b>
          <span>{o.signal}</span>
          <span>Оценка голоса {signed(scoreValues[o.signal])}</span>
          <span>Уверенность {pct(100 * o.confidence)}</span>
          <span>Исторический вес {fmt(weight)}×</span>
          <b>Вклад {signed(contribution)}</b>
          <meter min="0" max="1" value={o.confidence} />
        </div>;
      })}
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
        stamp: new Date().toLocaleTimeString((document.documentElement.lang === "en" ? "en-US" : "ru-RU")),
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
          <small>Верных прогнозов направления</small>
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
          <small>Средний результат на практике</small>
          <b>{pct(exp?.net)}</b>
          <small>Средняя · закрыто {exp?.count ?? "—"} сделок</small>
        </div>
        <div>
          <small>Виртуальный результат</small>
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
export function Company({ api, rows, id, close, open }) {
  const [selected, select] = useState(id),
    [chart, set] = useState(),
    [info, I] = useState(),
    [error, E] = useState("");
  const focus =
    rows.find((r) => r.id === selected) || rows.find((r) => r.id === id);
  const [interval, frame] = useState("DAY");
  const symbol = focus.symbol,
    items = rows.filter((r) => r.symbol === symbol);
  useEffect(() => {
    let valid = true;
    set(null);
    E("");
    api("chart/" + symbol + "?interval=" + interval)
      .then((v) => {
        if (valid) set(v);
      })
      .catch((e) => {
        if (valid) E(e.message);
      });
    return () => {
      valid = false;
    };
  }, [symbol, interval]);
  useEffect(() => {
    let valid = true;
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
        <div className="priceTools frames" aria-label="Интервал свечей">
          {Object.entries({
            "1_MIN": "1 мин",
            "5_MIN": "5 мин",
            "15_MIN": "15 мин",
            HOUR: "1 ч",
            "4_HOUR": "4 ч",
            DAY: "1Д",
            WEEK: "1Н",
          }).map(([k, title]) => (
            <button
              key={k}
              aria-pressed={interval === k}
              onClick={() => frame(k)}
            >
              {title}
            </button>
          ))}
        </div>
        {chart ? (
          <PriceChart
            key={symbol + interval}
            interval={interval}
            news={chart.news}
            trades={chart.trades}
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
