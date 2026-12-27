/** @jsx ui */
import { ui } from "../../i18n.js";
import { Dashboard, Company } from "./Insights";
import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
  ShieldQuestion,
  Shield,
  History,
  RefreshCw,
} from "lucide-react";
const signals = { BUY: "Покупать", SELL: "Продавать", HOLD: "Удерживать" };
const risks = {
  high: ["Высокий", ShieldAlert],
  medium: ["Средний", Shield],
  low: ["Низкий", ShieldCheck],
};
function Gauge({ value }) {
  if (!Number.isFinite(value)) return <>—</>;
  const pct = Math.round(value * 100);
  return (
    <div className="dial" aria-label={"Уверенность модели " + pct + "%"}>
      <svg viewBox="0 0 60 35" aria-hidden="true">
        <path
          d="M5 30a25 25 0 0 1 50 0"
          stroke="#e6e7f3"
          strokeWidth="7"
          fill="none"
          strokeLinecap="round"
        />
        {pct > 0 && (
          <path
            d="M5 30a25 25 0 0 1 50 0"
            pathLength="100"
            strokeDasharray={pct + " 100"}
            stroke="#6955eb"
            strokeWidth="7"
            fill="none"
            strokeLinecap="round"
          />
        )}
        <path
          d="M30 30H13"
          transform={"rotate(" + pct * 1.8 + " 30 30)"}
          stroke="#23233e"
          strokeWidth="2.5"
          strokeLinecap="round"
        />
        <circle cx="30" cy="30" r="3.6" fill="#23233e" />
      </svg>
      {pct}%
    </div>
  );
}
export default function Assets({ api, go, show, active, page }) {
  const [company, choose] = useState(),
    [data, set] = useState(),
    [error, warn] = useState(""),
    [query, Q] = useState(""),
    [signal, S] = useState(""),
    [all, A] = useState(false),
    [reload, R] = useState(0),
    [busy, B] = useState(false);
  useEffect(() => {
    if (!active) return;
    choose(null);
    let valid = true;
    warn("");
    api("history")
      .then((d) => {
        if (valid) set(d.forecasts.filter((f) => f.symbol !== "DEMO"));
      })
      .catch((e) => {
        if (valid) warn(e.message);
      });
    return () => {
      valid = false;
    };
  }, [active, reload]);
  const rows = all
    ? data || []
    : Array.from(
        new Map([...(data || [])].reverse().map((f) => [f.symbol, f])).values(),
      ).sort((a, b) => b.id - a.id);
  const visible = rows.filter(
    (f) =>
      f.symbol.includes(query.trim().toUpperCase()) &&
      (!signal || f.signal === signal),
  );
  async function open(id) {
    B(true);
    try {
      show(await api("history/" + id));
    } catch (e) {
      warn(e.message);
    } finally {
      B(false);
    }
  }
  if (
    (page === "company" || page === "report") &&
    data?.some((r) => r.id === company)
  )
    return (
      <section className="assets">
        {error && <p>{error}</p>}
        <Company
          api={api}
          rows={data}
          id={company}
          close={() => go("assets")}
          open={open}
        />
      </section>
    );
  return (
    <section className="assets">
      <div className="assetHead">
        <h1>Мои разборы</h1>
        <button className="primary" onClick={() => go("setup")}>
          <Plus size={18} />
          Новый анализ
        </button>
      </div>

      {data && !data.length && (
        <section className="journey">
          <div>
            <span className="badge">Первый разбор</span>
            <h2>С чего начать?</h2>
            <p>Нажмите «Новый анализ». На примере одной компании разберём, что влияет на цену её акций.</p>
            <ol><li>Выберите компанию</li><li>Посмотрите аргументы</li><li>Сравните с результатом позже</li></ol>
          </div>
          <svg viewBox="0 0 200 160" aria-hidden="true">
            <circle cx="98" cy="80" r="73" fill="var(--tint)"/>
            <path d="M15 115 Q68 153 85 108 T174 43" stroke="var(--accent)" strokeWidth="3" strokeDasharray="4 7" fill="none"/>
            <g transform="rotate(-12 95 78)">
              <rect x="51" y="30" width="88" height="103" rx="15" fill="var(--surface)" stroke="var(--accent)" strokeWidth="3"/>
              <path d="M68 52h42M68 65h24M68 110V89m14 21V78m14 32V95" stroke="var(--accent)" strokeWidth="6" strokeLinecap="round"/>
            </g>
            <path d="m143 102 25 26" stroke="var(--accent)" strokeWidth="12" strokeLinecap="round"/>
            <circle cx="126" cy="85" r="26" fill="var(--surface)" stroke="var(--accent)" strokeWidth="7"/>
            <path d="M126 70l4 11 11 4-11 4-4 11-4-11-11-4 11-4Z" fill="#e6a229"/>
          </svg>
        </section>
      )}
      {data && (data.length ? <Dashboard api={api} rows={data} reload={reload} /> :
        <details className="firstStats">
          <summary>Статистика и подключения</summary>
          <Dashboard api={api} rows={data} reload={reload} />
        </details>
      )}
      <div className="panel assetPanel">
        <div className="assetFilters">
          <div className="assetMode">
            {["По активам", "Все анализы"].map((s, i) => (
              <button key={s} aria-pressed={all === !!i} onClick={() => A(!!i)}>
                {s}
              </button>
            ))}
          </div>
          <div className="findAsset">
            <Search size={16} />
            <input
              type="search"
              aria-label="Поиск по тикеру"
              placeholder="Найти тикер"
              value={query}
              onChange={(e) => Q(e.target.value)}
            />
          </div>
          <select
            aria-label="Решение"
            value={signal}
            onChange={(e) => S(e.target.value)}
          >
            <option value="">Все решения</option>
            {Object.entries(signals).map(([s, v]) => (
              <option key={s} value={s}>
                {v}
              </option>
            ))}
          </select>
          <button
            title="Обновить список"
            aria-label="Обновить список"
            onClick={() => R(reload + 1)}
          >
            <RefreshCw size={17} />
          </button>
        </div>
        {error && <p role="alert">{error}</p>}
        {!data && !error && <p>Загружаем анализы…</p>}
        {data && !data.length && (
          <div className="emptyAssets">
            <h3>Здесь будут ваши отчёты</h3>
            <p>После анализа можно вернуться к прогнозу и проверить, как изменилась цена.</p>
          </div>
        )}
        {!!data?.length && !visible.length && (
          <button
            onClick={() => {
              Q("");
              S("");
            }}
          >
            Совпадений нет · Сбросить фильтры
          </button>
        )}
        {!!visible.length && (
          <>
            <div className="assetRow assetLabels">
              <span>Актив ↗</span>
              <span>Решение</span>
              <span>Уверенность модели</span>
              <span>Риск</span>
              <span>Дата анализа</span>
            </div>
            {visible.map((f) => {
              const [risk, Icon] = risks[f.risk] || [
                "Нет оценки",
                ShieldQuestion,
              ];
              return (
                <div key={f.id} className="assetRow assetItem">
                  <button
                    className="assetName"
                    title="Карточка актива"
                    onClick={() => {
                      choose(f.id);
                      go("company");
                      window.scrollTo(0, 0);
                    }}
                  >
                    {f.symbol.replace(/PERPA$/i, "perpA")}
                    <small>{f.horizon} дн.</small>
                  </button>
                  <span className={"decision " + f.signal}>
                    {signals[f.signal]} · {f.signal}
                  </span>
                  <Gauge value={f.confidence} />
                  <span className={"riskTag " + f.risk}>
                    <Icon size={18} />
                    {risk}
                  </span>
                  <time dateTime={f.created}>
                    {f.created.split("-").reverse().join(".")}
                  </time>
                  <button
                    className="assetOpen"
                    disabled={busy}
                    onClick={() => open(f.id)}
                  >
                    Отчёт <ArrowRight size={16} />
                  </button>
                </div>
              );
            })}
            <p>
              {all
                ? "Все сохранённые решения"
                : "Последнее решение по каждому активу"}{" "}
              · Показано {visible.length} из {rows.length}
            </p>
          </>
        )}
      </div>
      <div className="assetFoot">
        <button onClick={() => go("history")}>
          <History size={17} />
          История и точность прогнозов
        </button>
      </div>
    </section>
  );
}
