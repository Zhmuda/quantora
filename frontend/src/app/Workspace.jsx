/** @jsx ui */
import { ui } from "../i18n.js";
import Lab from "../features/lab/Lab";
import Economy from "../features/news/Economy";
import Desk from "../features/news/Desk";
import Companies from "../features/assets/Companies";
import Assets from "../features/assets/Assets";
import { Newspaper } from "lucide-react";
import Paper from "../features/trading/Paper";
import { Radio } from "lucide-react";
import Backtest from "../features/lab/Backtest";
import { ChartNoAxesCombined } from "lucide-react";
import Ideas, { Horizon } from "../features/trading/Ideas";

import { Research, context, headline } from "../features/assets/Research";
import React, { useEffect, useState } from "react";
import {
  CalendarDays,
  Play,
  History,
  SlidersHorizontal,
  ChevronDown,
  RotateCcw,
  ArrowRight,
  CheckCircle2,
  Layers,
} from "lucide-react";

export const profiles = {
  conservative: "Консервативный",
  balanced: "Средний",
  aggressive: "Агрессивный",
};
export const agents = {
  macro: "Макроаналитик · при наличии данных",
  technical: "Технический аналитик",
  news: "Новости",
  fundamental: "Фундаментальный аналитик",
  critic: "Критик",
  bull: "За рост · Bull",
  bear: "За снижение · Bear",
  risk: "Оценка рисков",
  coordinator: "Координатор",
};
const fields = {
  price: "Цена",
  change_1m_pct: "Изменение за месяц, %",
  sma50: "Средняя за 50 дней",
  sma200: "Средняя за 200 дней",
  rsi14: "RSI за 14 дней (0–100)",
  volume_ratio: "Объём к среднему",
  pe: "P/E компании",
  sector_pe: "P/E сектора",
  revenue_growth_pct: "Рост выручки, %",
  debt_to_equity: "Долг к капиталу",
  news_sentiment: "Тональность от −1 до 1",
};
const modelTitle = (m) =>
  m === "openrouter/free" ? "Автовыбор OpenRouter" : m.replace(":free", "");
const states = {
  running: "Ожидание ответа",
  retry: "Повтор",
  done: "Готово",
  error: "Ошибка",
};
export async function api(path, body, password) {
  const r = await fetch(
    "/api/" + path,
    body || password !== undefined
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Trade-UI": "1", ...(password !== undefined ? {"X-Admin-Password":encodeURIComponent(password)} : {}) },
          body: JSON.stringify(body),
        }
      : {},
  );
  if (!r.headers.get("content-type")?.includes("application/json"))
    throw Error("Проверьте подключение к FastAPI");
  const data = await r.json();
  if (r.status === 401 && password === undefined && !path.startsWith("auth/")) location.reload();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Проверьте поля " + (data.detail?.[0]?.loc?.at(-1) || "формы"),
    );
  return data;
}
export function Log({ events }) {
  return (
    <div className="log">
      {events.map((e, i) => (
        <div key={i}>
          <span>
            {Object.hasOwn(agents, e.role) ? agents[e.role] : e.role}
            {["bull", "bear"].includes(e.role) &&
              " · раунд " +
                (1 +
                  events
                    .slice(0, i)
                    .filter((x) => x.role === e.role && x.state === "done")
                    .length)}{" "}
            · попытка {e.attempt}
            <small>
              {e.requested &&
              typeof e.requested === "string" &&
              e.requested !== e.model
                ? e.requested + " → "
                : ""}
              {e.model}
            </small>
          </span>
          <span className={e.state}>
            {states[e.state]}
            <small>{e.message}</small>
          </span>
        </div>
      ))}
    </div>
  );
}
function Journal({ show, fail }) {
  const [data, set] = useState();
  useEffect(() => {
    api("history").then(set).catch(fail);
  }, []);
  if (!data) return <p>Загрузка журнала…</p>;
  async function record(e, id) {
    e.preventDefault();
    const price = Number(e.target.price.value);
    if (
      confirm(
        "Записать цену " +
          price +
          " для прогноза №" +
          id +
          "? Изменить её позже нельзя.",
      )
    ) {
      try {
        set(await api("history/" + id, { price }));
      } catch (err) {
        fail(err);
      }
    }
  }
  const settled = data.forecasts.filter(f => f.final_price != null && f.profile_signals?.balanced);
  return (
    <>
      <h3>История прогнозов</h3>
      {settled.length > 0 && <details>
        <summary>Сравнение профилей по завершённым прогнозам · {settled.length}</summary>
        {Object.entries(profiles).map(([key, label]) => {
          const calls = settled.filter(f => f.profile_signals[key] !== "HOLD");
          const hits = calls.filter(f => f.profile_signals[key] === "BUY" ? f.final_price > f.price : f.final_price < f.price);
          return <p key={key}>{label} · верных направлений {hits.length} из {calls.length} · HOLD {settled.length - calls.length}</p>;
        })}
        <small>Учитываются только отчёты, где сохранены все три варианта. HOLD не входит в точность направления.</small>
      </details>}
      <p>Высокий риск · {data.forecasts.filter(f => f.risk === "high").length} из {data.forecasts.filter(f => f.risk).length} с оценкой риска.
        {" "}Фильтр изменил сигнал на HOLD · {data.forecasts.filter(f => f.risk_block).length} из {data.forecasts.filter(f => f.risk && f.risk_block != null).length} с записью решения фильтра.</p>
      <div className="metrics">
        <span>
          Прогнозов <b>{data.forecasts.length}</b>
        </span>
        <span>
          Проверено BUY / SELL <b>{data.evaluated}</b>
        </span>
        <span>
          Точность направления{" "}
          <b>
            {data.direction_accuracy == null
              ? "—"
              : (100 * data.direction_accuracy).toFixed(1) + "%"}
          </b>
        </span>
      </div>
      <p>
        Сервер раз в час проверяет закрытие первой завершённой торговой сессии
        на дату окончания прогноза или позже. При отсутствии данных доступен
        ручной ввод. Для BUY учитывается рост, для SELL — снижение. HOLD
        исключён из расчёта.
      </p>
      <details>
        <summary>Ошибки агентов по всем тикерам</summary>
        {!Object.keys(data.agents || {}).length && (
          <p>Пока нет проверенных направленных прогнозов.</p>
        )}
        {Object.entries(data.agents || {}).map(([role, stats]) => (
          <div className="entry" key={role}>
            <b>{agents[role] || role}</b>
            {Object.entries(stats).map(([direction, v]) => (
              <span key={direction}>
                {direction} · ошибок {v.errors} из {v.total}
              </span>
            ))}
          </div>
        ))}
      </details>
      {!data.forecasts.length && (
        <p>
          Журнал пуст. Здесь появятся завершённые прогнозы по реальным тикерам.
        </p>
      )}
      {data.forecasts.map((f) => (
        <div key={f.id} className="entry">
          <button
            onClick={() =>
              api("history/" + f.id)
                .then(show)
                .catch(fail)
            }
          >
            {f.symbol} · {f.signal}{f.risk_block ? " · сработал фильтр" : ""} <ArrowRight size={16} />
          </button>
          <span>
            {f.created} · {f.horizon} дн. · цена {f.price}
          </span>
          {f.final_price != null ? (
            <span>
              {f.observed} · {f.final_price} ({f.change_pct}%) ·{" "}
              {f.correct == null
                ? "Без оценки"
                : f.correct
                  ? "Верно"
                  : "Ошибка"}
            </span>
          ) : f.due > data.today ? (
            <span>Проверить {f.due}</span>
          ) : (
            <form onSubmit={(e) => record(e, f.id)}>
              <input
                name="price"
                aria-label="Итоговая цена"
                required
                type="number"
                step="any"
                min="0.000000001"
                placeholder="Цена"
              />
              <button>Записать</button>
            </form>
          )}
        </div>
      ))}
    </>
  );
}
function Setup({
  config,
  launch,
  busy,
  fail,
  candidate,
  horizon,
  changeHorizon,
  rounds,
  choose,
  useHistory,
  remember,
}) {
  const [pending, setPending] = useState(false);
  const [compare,setCompare]=useState(false);
  useEffect(() => {
    setCompare(false);
    if (candidate) {
      production(false);
      display(null);
      set({ symbol: candidate.symbol });
      note("");
    }
  }, [candidate]);
  const [models, assign] = useState(() => {
    try {
      const m = JSON.parse(localStorage.getItem("trade.models"));
      if (Object.keys(agents).every((k) => config.choices.includes(m[k])))
        return m;
    } catch {}
    return config.defaults;
  });
  const [values, set] = useState({}),
    [source, note] = useState(""),
    [prod, production] = useState(false),
    [loading, wait] = useState(false);
  const [profile, setProfile] = useState("balanced");
  const [research, display] = useState(null);
  const contract = /PERPA$/i.test(values.symbol || "");
  const scan = candidate?.symbol === values.symbol && rounds ? candidate?.scan : null;
  const [quoteError, setQuoteError] = useState(false);
  const quoteMessage = source && (
    <p
      className={quoteError ? "quoteError" : undefined}
      role={quoteError ? "alert" : "status"}
    >
      {source}
    </p>
  );
  function ticker(symbol) {
    fail({ message: "" });
    display(null);
    set({ symbol: symbol.toUpperCase().trim() });
    note("");
    production(false);
  }
  const activeFields = { ...fields };
  if (research?.report?.bank) {
    delete activeFields.revenue_growth_pct;
    delete activeFields.debt_to_equity;
    activeFields.operating_income_growth_pct =
      "Рост чистого операционного дохода, %";
  }
  async function collect() {
    wait(true);
    try {
      const d = await api("research/" + encodeURIComponent(values.symbol));
      if (!contract && !d.report && !d.news.length) {
        fail(Error(d.warnings.join(" ")));
        return;
      }
      set((current) => {
        const next = { ...current };
        for (const k of [
          "pe",
          "sector_pe",
          "revenue_growth_pct",
          "debt_to_equity",
          "operating_income_growth_pct",
          "news_items",
          "news_sentiment",
        ])
          delete next[k];
        return {
          ...next,
          ...d.values,
          news_items: d.news.map(headline).join("\n"),
        };
      });
      display(d);
      fail({ message: "" });
    } catch (e) {
      fail(e);
    } finally {
      wait(false);
    }
  }
  function edit(k, v) {
    set({ ...values, [k]: v });
    if (k === "symbol" || Object.keys(fields).slice(0, 6).includes(k)) note("");
  }
  function change(m) {
    assign(m);
    localStorage.setItem("trade.models", JSON.stringify(m));
  }
  useEffect(() => {
    setQuoteError(false);
    const symbol = values.symbol;
    if (!config.tinvest || !/^[A-Z0-9_-]{1,20}$/.test(symbol || "")) {
      setPending(false);
      return;
    }
    let cancelled = false;
    setPending(true);
    note("Загружаем котировку T-Invest…");
    const timer = setTimeout(async () => {
      try {
        const d = await api(
          "quotes/" + encodeURIComponent(symbol) + "?production=" + prod,
        );
        if (cancelled) return;
        set((current) => ({
          ...current,
          votes: d.votes,
          voteSymbol: symbol,
          ...Object.fromEntries(
            Object.keys(fields)
              .slice(0, 6)
              .map((k) => [k, d.snapshot[k]]),
          ),
        }));
        note(
          (prod ? "Рабочий контур" : "Песочница") +
            " · Котировка " +
            d.quote_time +
            " · Свеча " +
            d.last_candle,
        );
      } catch (e) {
        if (!cancelled) {
          setQuoteError(true);
          note(e.message);
        }
      } finally {
        if (!cancelled) setPending(false);
      }
    }, 650);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [values.symbol, prod, config.tinvest]);
  function submit(e) {
    e.preventDefault();
    if (contract) {
      launch({
        horizon,
        rounds,
        models,
        profile,
        contract: values.symbol,
        news_ids: research?.news.length
          ? research.news
              .filter((n) =>
                (values.news_items || "").split("\n").includes(headline(n)),
              )
              .map((n) => n.id)
          : undefined,
        use_history: useHistory,
      });
      return;
    }
    const snapshot = {
      symbol: values.symbol,
      news_items: (values.news_items || "")
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean),
      financial_context: context(research),
      market_context: JSON.stringify({
        strategy_votes:
          values.voteSymbol === values.symbol ? values.votes : undefined,
        macro_headlines: research?.macro?.map((n) => n.date + " " + n.title),
      }),
      ...Object.fromEntries(
        Object.keys(activeFields).map((k) => [
          k,
          values[k] == null || values[k] === "" ? null : Number(values[k]),
        ]),
      ),
    };
    launch({ horizon, rounds, models, snapshot, profile, auto_collect: !research, adaptive: rounds >= 2, production: prod, use_history: useHistory, compare_scan:compare && scan && snapshot.price != null ? scan : null });
  }
  return (
    <form onSubmit={submit}>
      <h3>Новый анализ</h3>
      <p>Выберите компанию или введите тикер. При запуске проверим новости и отчётность. Показатели можно заполнить вручную.</p>
      <div className="tools">
        {[["SBER","Сбербанк"],["GAZP","Газпром"],["LKOH","Лукойл"]].map(([code,name]) =>
          <button key={code} type="button" disabled={busy || loading} aria-pressed={values.symbol === code}
            onClick={() => ticker(code)}>{name} · {code}</button>)}
      </div>
      {config.user.quota && <p role="status">Осталось анализов сегодня{" "}
        <b>{config.user.quota.remaining} / {config.user.quota.limit}</b>{" "}· Обновление в 00:00 МСК. При ошибке лимит не расходуется.</p>}
      <fieldset disabled={busy || loading}>
        <div className="formgrid">
          <label>
            Код актива на бирже (тикер)
            <input
              required
              pattern="[A-Za-z0-9_\-]{1,20}"
              placeholder="Например, SBER"
              value={(values.symbol || "").replace(/PERPA$/i, "perpA")}
              onChange={(e) => ticker(e.target.value)}
            />
          </label>
          <Horizon value={horizon} onChange={changeHorizon} />
          <label>
            Глубина анализа
            <select value={rounds} onChange={(e) => choose(+e.target.value)}>
              <option value={0}>Быстрый · без оценки риска</option>
              <option value={1}>Короткий · 1 раунд</option>
              <option value={2}>Стандартный · 2 раунда</option>
              {config.user.plan !== "free" && <option value={3}>Глубокий · 3 раунда</option>}
            </select>
          </label>
          {rounds > 0 && <label>
            Профиль риска
            <select value={profile} onChange={(e) => setProfile(e.target.value)}>
              {Object.entries(profiles).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </select>
          </label>}
        </div>
        {rounds > 0 && <p>{{
          conservative: "При среднем или высоком риске итогом будет HOLD.",
          balanced: "При высоком риске итогом будет HOLD.",
          aggressive: "При высоком риске нужны надёжные данные, два подтверждения и оценка направления от 0,5.",
        }[profile]}</p>}
        {!contract && rounds >= 2 && <p>{rounds === 3
          ? "Команда проверит дополнительные источники между раундами."
          : "Если возникнут вопросы, команда проверит дополнительные источники."} Это может увеличить время анализа.</p>}
        {contract ? (
          <div className="neoBox">
            <h3>Неоактив · фьючерс СПБ Биржи</h3>
            {quoteMessage}
            {values.price != null && (
              <div className="metrics">
                <span>
                  Котировка<b>{values.price} п.</b>
                </span>
                <span>
                  За месяц<b>{values.change_1m_pct?.toFixed(2)}%</b>
                </span>
                <span>
                  RSI 14<b>{values.rsi14?.toFixed(1)}</b>
                </span>
              </div>
            )}
            <button className="secondary" type="button" onClick={collect}>
              {loading ? "Загрузка…" : "Собрать новости"}
            </button>
            <Research api={api} data={research} values={values} edit={edit} />
            <p>
              {research?.news.length
                ? values.news_items
                  ? "В анализ войдут отмеченные новости."
                  : "Все отметки сняты. Анализ пройдёт без новостного аналитика."
                : "При запуске автоматически проверим новости базового актива."}
            </p>
            <p>
              Оцениваем движение цены контракта в пунктах. Плечо, финансирование
              и валютная переоценка в расчёт не входят.
            </p>
          </div>
        ) : (
          <>
            {quoteMessage}
            <details>
            <summary>Проверить и дополнить данные вручную</summary>
            <button
              className="secondary"
              type="button"
              disabled={!/^[A-Z0-9_-]{1,20}$/.test(values.symbol || "")}
              onClick={collect}
            >
              {loading ? "Загрузка…" : "Собрать новости и отчётность"}
            </button>
            <p>
              Загрузка заменит новости и финансовые показатели в форме.
              Котировки останутся без изменений.
            </p>
            <Research api={api} data={research} values={values} edit={edit} />
            {config.tinvest ? (
              <div className="line">
                <select
                  aria-label="Контур T-Invest"
                  value={String(prod)}
                  onChange={(e) => {
                    production(e.target.value === "true");
                    set((v) =>
                      Object.fromEntries(
                        Object.entries(v).filter(
                          ([k]) => !Object.keys(fields).slice(0, 6).includes(k),
                        ),
                      ),
                    );
                  }}
                >
                  <option value="false">Песочница</option>
                  {config.production && (
                    <option value="true">Рабочий контур</option>
                  )}
                </select>
                <span>
                  Котировки загружаются автоматически после ввода тикера
                </span>
              </div>
            ) : (
              <p>
                Для автозаполнения цен и индикаторов задайте
                T_INVEST_SANDBOX_TOKEN на сервере.
              </p>
            )}
            <p>Показатели и новости необязательны. Без цены отчёт не попадёт в журнал прогнозов.</p>
            <div className="formgrid numbers">
              {Object.entries(activeFields).map(([k, title]) => (
                <label key={k}>
                  {title}
                  <input
                    type="number"
                    step="any"
                    readOnly={
                      pending && Object.keys(fields).slice(0, 6).includes(k)
                    }
                    placeholder={k === "news_sentiment" ? "Оценит агент" : ""}
                    value={values[k] ?? ""}
                    onChange={(e) => edit(k, e.target.value)}
                  />
                </label>
              ))}
            </div>
            <label>
              Новости · по одной на строку
              <textarea
                maxLength={16000}
                value={values.news_items || ""}
                onChange={(e) => edit("news_items", e.target.value)}
              />
            </label>
            </details>
            {!values.price && !pending && <p>Без цены анализ доступен, но прогноз не сохранится в журнале.</p>}
          </>
        )}
        <details className="agentSettings">
          <summary>
            <SlidersHorizontal size={18} />
            Модели агентов
            <ChevronDown size={18} />
          </summary>
          <div className="line">
            <button type="button" onClick={() => change(config.defaults)}>
              <RotateCcw size={15} />
              По умолчанию
            </button>
          </div>
          <div className="formgrid">
            {Object.entries(agents)
              .filter(([k]) => !contract || k !== "macro")
              .map(([k, title]) => (
                <label key={k}>
                  {contract && k === "fundamental"
                    ? "Аналитик контракта"
                    : title}
                  <select
                    disabled={!rounds && ["bull", "bear", "risk"].includes(k)}
                    value={models[k]}
                    onChange={(e) => change({ ...models, [k]: e.target.value })}
                  >
                    {config.choices.map((m) => (
                      <option key={m} value={m}>
                        {modelTitle(m)}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
          </div>
          <p>
            При сбое агент повторит запрос, затем
            попробует резервную модель. Выбор сохраняется в этом браузере.
          </p>
        </details>
        <p>
          Снимок передаётся OpenRouter и поставщикам моделей. Не вводите
          секреты. Прогнозы сохраняются в истории.
        </p>
        {!config.ready && (
          <p>Добавьте OPENROUTER_API_KEY в .env и перезапустите сервер.</p>
        )}
        <p>
          Горизонт в календарных днях — {horizon}. Сравниваем цену в момент
          анализа с закрытием на целевую дату или следующей доступной сессии.
        </p>
        {scan && config.user.plan === "pro" && <label className="history-choice">
          <input type="checkbox" checked={compare} onChange={e=>setCompare(e.target.checked)}/>
          Сравнить варианты на одном прогнозе со снимком №{scan}. Ещё три запуска команды OpenRouter, включая аналитика аномалий. Результаты в лаборатории.
        </label>}
        <label className="history-choice">
          <input
            type="checkbox"
            checked={useHistory}
            onChange={(e) => remember(e.target.checked)}
          />
          Передавать моделям число проверенных прогнозов и ошибок их роли по
          этому тикеру
        </label>
        <button
          disabled={config.user.quota?.remaining === 0 || !config.ready || pending || (contract && !values.price)}
          className="primary"
        >
          <Play size={16} />
          Запустить анализ
        </button>
      </fieldset>
    </form>
  );
}
export function AdminPage() {
  return (
    <main className="workspace">
      <div className="tools"><a href="/">← К Quantora</a></div>
      <Lab page="admin" api={api} />
    </main>
  );
}

export default function Workspace({ show, page, go, config }) {
  const [horizon, changeHorizon] = useState(30),
    [rounds, choose] = useState(2),
    [useHistory, remember] = useState(true);
  const [candidate, pick] = useState(null);
  const [ids, track] = useState(() => (sessionStorage.getItem("trade.job") || "").split(",").filter(Boolean));
  const [jobs, setJobs] = useState({});
  const pending = ids.filter(id => !jobs[id] || jobs[id].state === "running").length;
  const capacity = config.user.plan === "free" ? 2 : 1;
  const [quota, setQuota] = useState(config.user.quota);
  useEffect(() => {
    if (page !== "setup" || !quota) return;
    let stopped = false;
    const refresh = () => api("config").then(fresh => {
      if (stopped) return;
      if (fresh.user.login !== config.user.login) location.reload();
      else setQuota(fresh.user.quota);
    }).catch(e => warn(e.message));
    refresh();
    window.addEventListener("focus", refresh);
    const timer = setTimeout(refresh, Math.max(1000, Date.parse(quota.reset) - Date.now() + 1000));
    return () => {
      stopped = true;
      window.removeEventListener("focus", refresh);
      clearTimeout(timer);
    };
  }, [page, quota?.reset, config.user.login, pending]);
  const [error, warn] = useState(""),
    [busy, block] = useState(false);
  const fail = (e) => warn(e.message);
  const full = pending >= capacity;
  useEffect(() => {
    if (ids.length) go("run");
    else if (sessionStorage.getItem("trade.first")) go("setup");
    sessionStorage.removeItem("trade.first");
  }, []);
  useEffect(() => {
    if (ids.length) sessionStorage.setItem("trade.job", ids.join(","));
    else sessionStorage.removeItem("trade.job");
  }, [ids]);
  function dismiss(id) {
    track(current => current.filter(key => key !== id));
    setJobs(current => {
      const next = {...current};
      delete next[id];
      return next;
    });
  }
  function openResult(id, d) {
    show({...d.report, feedbackId: config.user.plan === "free" && d.report.opinions?.length ? id : null});
    api("jobs/" + id + "/opened", {}).catch(() => {});
    warn(d.message);
    dismiss(id);
  }
  useEffect(() => {
    let stop = false;
    const timers = new Map();
    async function poll(id) {
      try {
        const d = await api("jobs/" + id);
        if (stop) return;
        setJobs(current => ({...current, [id]:d}));
        if (d.state !== "running") {
          if (d.state === "done" && !d.queue && ids.length === 1 && page === "run")
            openResult(id, d);
          return;
        }
      } catch (e) {
        if (stop) return;
        fail(e);
        if (e.message.includes("не найден")) {
          dismiss(id);
          return;
        }
      }
      timers.set(id, setTimeout(() => poll(id), 1200));
    }
    for (const id of ids)
      if (!jobs[id] || jobs[id].state === "running") poll(id);
    return () => {
      stop = true;
      timers.forEach(timer => clearTimeout(timer));
    };
  }, [ids, page]);
  async function launch(body) {
    block(true);
    warn("");
    try {
      const d = await api("jobs", body);
      track(current => [...current.filter(id => !jobs[id] || jobs[id].state !== "error"), d.id]);
      go("run");
      window.scrollTo(0, 0);
    } catch (e) {
      fail(e);
    } finally {
      block(false);
    }
  }
  return (
    <div className="workspace">
      {(["desk", "economy", "strategies", "anomalies", "lab"].includes(page) ||
        ["paper", "books", "backtest"].includes(page) ||
        ["setup", "history"].includes(page)) && (
        <div className="tools">
          {(["desk", "economy", "strategies", "anomalies", "lab"].includes(page)
            ? [
                ["desk", "Новости", Newspaper],
                ["economy", "Экономика и дивиденды", CalendarDays],
                ["strategies", "Сигналы стратегий", ChartNoAxesCombined],
                ["anomalies", "Всплески в новостях", Newspaper],
                ["lab", "Лаборатория", Layers],
              ]
            : ["setup", "history"].includes(page)
              ? [
                  ["assets", "К списку активов", Layers],
                  ["setup", "Новый анализ", Play],
                  ["history", "История прогнозов", History],
                ]
              : [
                  ["paper", "Наблюдение", Radio],
                  ["books", "Виртуальные портфели", Layers],
                  ["backtest", "Проверка на истории", ChartNoAxesCombined],
                ]
          ).map(([k, title, Icon]) => (
            <button
              key={k}
              aria-pressed={page === k}
              onClick={() => {
                go(k);
                warn("");
              }}
            >
              <Icon size={17} />
              {title}
            </button>
          ))}
        </div>
      )}
      {page !== "run" && ids.length > 0 && (
        <button className="joblink" onClick={() => go("run")}>
          <CheckCircle2 size={16} />
          {pending ? "Ход анализа" : "Результаты"} · {ids.length}
        </button>
      )}
      {page === "economy" && <Economy api={api}/>}
      {page === "companies" && (
        <Companies api={api} pick={symbol => { pick({symbol}); go("setup"); window.scrollTo(0, 0); }} />
      )}
      {["assets", "report", "company"].includes(page) && (
        <div hidden={page === "report"}>
          <Assets
            {...{ api, go, show }}
            page={page}
            active={page === "assets"}
          />
        </div>
      )}
      {error && <div role="alert">{error}</div>}
      {config && (
        <section className="panel" hidden={page !== "setup"}>
          <Setup
            {...{
              horizon,
              changeHorizon,
              rounds,
              choose,
              useHistory,
              remember,
            }}
            candidate={candidate}
            config={{...config, user: {...config.user, quota}}}
            launch={launch}
            busy={busy || full}
            fail={fail}
          />
        </section>
      )}
      {config && (
        <div hidden={page !== "ideas"}>
          <Ideas
            {...{ horizon, changeHorizon, rounds, useHistory }}
            blocked={busy || full}
            launch={(body) => {
              const saved = JSON.parse(localStorage.getItem("trade.models") || "null");
              const models = Object.values(saved || {}).every(m => config.choices.includes(m)) ? saved : null;
              launch({ ...body, models: { ...config.defaults, ...models } });
            }}
            config={config}
            api={api}
            pick={(symbol) => {
              pick({ symbol });
              go("setup");
              window.scrollTo(0, 0);
            }}
          />
        </div>
      )}
      {config && (
        <div hidden={page !== "backtest"}>
          <Backtest api={api} config={config} />
        </div>
      )}
      {["desk", "strategies", "books"].includes(page) && (
        <Desk operator={config.user.plan === "admin"} api={api} tab={{ desk: 0, strategies: 1, books: 2 }[page]} />
      )}
      {["anomalies", "lab"].includes(page) && (
        <Lab operator={config.user.plan === "admin"} key={page} api={api} page={page} pick={item => {pick(item);go("setup");}} />
      )}
      {page === "paper" && <Paper config={config} api={api} show={show} />}
      {page === "history" && (
        <section className="panel">
          <Journal show={show} fail={fail} />
        </section>
      )}
      {page === "run" && !full && (
        <button disabled={busy} onClick={() => go("setup")}>Новый анализ</button>
      )}
      {page === "run" && ids.map(id => {
        const job = jobs[id];
        if (!job) return <p key={id}>Загрузка…</p>;
        const done = job.events.filter(e => e.state === "done").length;
        return <section key={id} className="panel" aria-live="polite">
          <h3>
            {job?.symbol} ·{" "}
            {job?.ahead > 0 ? <>В очереди · впереди {job.ahead}</> : job?.state === "error"
              ? "Анализ остановлен"
              : job?.state === "done"
                ? "Обработка завершена"
                : "Анализ выполняется"}
          </h3>
          {job?.queue && (
            <>
              <p>
                Обработано{" "}
                {job.queue.filter((j) => j.state !== "running").length} из{" "}
                {job.count}
              </p>
              {job.queue.map((j) => (
                <section key={j.symbol} className="panel">
                  <h3>
                    {j.symbol} ·{" "}
                    {j.report?.signal ||
                      (j.state === "running" ? "Анализ" : "Пропущено")}
                  </h3>
                  {j.message && <p>{j.message}</p>}
                  {j.report && (
                    <button onClick={() => show(j.report)}>
                      Открыть отчёт
                    </button>
                  )}
                  {j.state === "running" && !j.events.length && (
                    <p>Сбор новостей, отчётности и проверка сигнала…</p>
                  )}
                  <Log events={j.events} />
                </section>
              ))}
            </>
          )}
          {job?.ahead > 0 && <p>Анализ начнётся автоматически. Можно перейти в другой раздел.</p>}
          {job && !job.queue && !job.ahead && (
            <>
              <div className="milestone">
                <span className="badge">Пройдено этапов · {done} из {job.total}</span>
                {job.total > 0 && <progress aria-label="Выполненные этапы анализа" max={job.total} value={done} />}
              </div>
              <Log events={job.events} />
              <p>{job.message}</p>
            </>
          )}
          {job.state === "done" && job.report &&
            <button className="primary" onClick={() => openResult(id, job)}>Открыть отчёт</button>}
          {job.state !== "running" && <button onClick={() => dismiss(id)}>Закрыть</button>}
        </section>;
      })}
    </div>
  );
}
