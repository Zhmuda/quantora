/** @jsx ui */
import { ui } from "./i18n.js";
import logo from "./quantora.svg?inline";
import { Evidence } from "./features/assets/Evidence";
import { Consensus } from "./features/assets/Insights";
import { Moon, Sun, Building2, Compass, Lightbulb, FlaskConical, Settings, PanelLeft } from "lucide-react";
import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  Info,
  Newspaper,
  ChartColumn,
  Scale,
  TrendingUp,
  TrendingDown,
  ShieldAlert,
  Layers,
  ChevronDown,
  Check,
  MessagesSquare,
  CalendarDays,
} from "lucide-react";
import "@fontsource-variable/manrope/index.css";
import { Account, Landing, source } from "./app/Account";
import Workspace, { api, AdminPage, Log, agents, profiles } from "./app/Workspace";

import "./style.css";
import "./styles/investor.css";
import "./styles/landing.css";

const roles = {
  macro: [Activity, "Макроэкономика", "Индекс и внешние события"],
  technical: [Activity, "Технический анализ", "Цена, тренд и объём торгов"],
  news: [Newspaper, "Анализ новостей", "События и их влияние на цену"],
  fundamental: [
    ChartColumn,
    "Фундаментальный анализ",
    "Оценка компании, выручка и долг",
  ],
};
const levels = { high: "Высокий", medium: "Средний", low: "Низкий" };
const signals = { HOLD: "Удерживать", BUY: "Покупать", SELL: "Продавать" };
const percent = (n) => Math.round(n * 100) + "%";
const list = (a) => (
  <ul>
    {a.map((x, i) => (
      <li key={i}>{x}</li>
    ))}
  </ul>
);
function Wave() {
  return (
    <svg
      className="wave"
      aria-hidden="true"
      viewBox="0 0 800 270"
      preserveAspectRatio="none"
    >
      <defs>
        <linearGradient id="ink">
          <stop stopColor="#7061ff" stopOpacity="0" />
          <stop offset=".42" stopColor="#826dff" />
          <stop offset=".77" stopColor="#b7aaff" />
          <stop offset="1" stopColor="#628aff" />
        </linearGradient>
      </defs>
      {Array.from({ length: 59 }, (_, i) => (
        <path
          key={i}
          fill="none"
          stroke="url(#ink)"
          strokeWidth=".95"
          opacity={0.84 - i * 0.01}
          d={`M0 ${155 + i * 2} C180 ${260 - i * 3} 230 ${45 + i * 4} 385 ${127 + i * 1.5} S605 ${-105 + i * 6} 840 ${91 + i * 2}`}
        />
      ))}
    </svg>
  );
}
function Turn({ t }) {
  const up = t.side === "bull",
    Icon = up ? TrendingUp : TrendingDown;
  return (
    <article className={up ? "up" : "down"}>
      <strong>
        <Icon size={21} />
        {up ? "За рост" : "За снижение"}
      </strong>
      <p>{t.argument}</p>
      <details>
        <summary>Аргументы и условия пересмотра</summary>
        {list(t.evidence)}
        {t.invalidation}
      </details>
    </article>
  );
}
function Feedback({ id }) {
  const [state, setState] = useState("");
  async function rate(useful) {
    setState("pending");
    try {
      await api("jobs/" + id + "/feedback?useful=" + useful, {});
      setState("saved");
    } catch {
      setState("error");
    }
  }
  if (state === "saved") return <p role="status">Спасибо за отзыв!</p>;
  return <div className="tools">
    <strong>Отчёт помог разобраться в компании?</strong>
    <button disabled={state === "pending"} onClick={() => rate(true)}>Да</button>
    <button disabled={state === "pending"} onClick={() => rate(false)}>Нет</button>
    {state === "error" && <span role="alert">Не удалось записать отзыв.</span>}
  </div>;
}

function Report({ d }) {
  const [round, setRound] = useState(1);
  const rounds = d.debate?.length / 2 || 0;
  const steps = d.opinions.map((o) => [
    ...(o.agent === "fundamental" && /PERPA$/i.test(d.symbol)
      ? [ChartColumn, "Анализ контракта", "Ликвидность и ограничения фьючерса"]
      : roles[o.agent]),
    <>
      {o.signal} · Уверенность {percent(o.confidence)}
      <p>{o.rationale}</p>Факты{list(o.evidence)}Риски{list(o.risks)}Допущения
      {list(o.assumptions)}
    </>,
  ]);
  steps.push([
    Scale,
    "Проверка противоречий",
    "Критик сравнивает выводы аналитиков",
    d.conflicts.length
      ? d.conflicts.map((c, i) => (
          <p key={i}>
            <b>
              {c.topic} · {levels[c.severity]} приоритет
            </b>
            <br />
            {c.description} {c.question}
          </p>
        ))
      : "Противоречий нет",
  ]);
  for (const t of d.debate || [])
    steps.push([
      t.side === "bull" ? TrendingUp : TrendingDown,
      "Раунд " +
        t.round_number +
        " · " +
        (t.side === "bull" ? "За рост" : "За снижение"),
      t.side === "bull"
        ? "Что может поддержать цену"
        : "Что может вызвать падение",
      <Turn t={t} />,
    ]);
  if (d.risk)
    steps.push([
      ShieldAlert,
      "Оценка рисков",
      "Что снижает надёжность прогноза",
      d.risk.rationale,
    ]);
  steps.push([
    Layers,
    "Итог координатора",
    "Как сформировалось решение",
    d.thesis,
  ]);
  return (
    <main id="overview">
      <div className="heading">
        <h1>
          Анализ актива <span>{d.symbol.replace(/PERPA$/i, "perpA")}</span>
        </h1>
        <div>
          <CalendarDays size={17} /> Горизонт{" "}
          {Number.isInteger(d.horizon) ? d.horizon : 30} дн.{" "}
        </div>
      </div>
      <section className="hero">
        <Wave />
        <div className="content">
          <div className="label">Итоговое решение</div>
          <h2>
            {signals[d.signal]} <small>{d.signal}</small>
          </h2>
          <div className="stats">
            <div>
              Уверенность модели
              <b>
                {percent(d.confidence)}
                <i>
                  <em style={{ width: percent(d.confidence) }} />
                </i>
              </b>
            </div>
            <div>
              Сила сигнала<b>{d.score.toFixed(2).replace(".", ",")}</b>
            </div>
            <div>
              Уровень риска
              <b>
                <ShieldAlert size={20} />
                {d.risk ? levels[d.risk.severity] : "Нет оценки"}
              </b>
            </div>
          </div>
        </div>
        <div className="done">
          <Check size={15} /> Анализ завершён
        </div>
      </section>
      {d.execution?.checked_at && <section className="panel">
        <h3>Коротко о результате</h3>
        <small>Анализ от {new Date(d.execution.checked_at * 1000).toLocaleString(document.documentElement.lang)}</small>
        {d.execution.auto_analysis && <p><b>Автоматический анализ для калибровки</b></p>}
        <p>{d.thesis}</p>
        {d.debate?.slice(-2).map(t => <p key={t.side}><b>{t.side === "bull" ? "За рост" : "За снижение"}</b> · {t.argument}</p>)}
        {d.risk && <p><b>Риск</b> · {d.risk.rationale}</p>}
        {d.debate?.slice(-2).some(t => t.invalidation) && <details>
          <summary>Когда пересмотреть прогноз</summary>
          {list(d.debate.slice(-2).map(t => t.invalidation).filter(Boolean))}
        </details>}
        {d.required_checks?.length > 0 && <><b>Что проверить перед решением</b>{list(d.required_checks)}</>}
        {!d.execution.has_price && <p>Нет начальной цены. Прогноз не сохранён в журнале.</p>}
        {!d.execution.news?.length && <p>Нет новостей для оценки.</p>}
        {d.feedbackId && <Feedback id={d.feedbackId}/>}
      </section>}
      {d.execution?.profile && <p>Профиль риска · {profiles[d.execution.profile]}
        {d.execution.risk_block && <> · {d.execution.proposed} → HOLD. {d.execution.risk_block}</>}
        {d.risk?.severity === "high" && d.signal !== "HOLD" && <strong> · Высокий риск сохраняется</strong>}
      </p>}
      {d.execution?.profile_signals?.balanced && <details>
        <summary>Как меняется сигнал при другом профиле риска</summary>
        {Object.entries(profiles).map(([key, label]) => <p key={key}>
          {label}{key === d.execution.profile ? " · ваш выбор" : ""} — <b>{d.execution.profile_signals[key]}</b>
        </p>)}
        <small>Один анализ, три фильтра риска. В журнале учитывается выбранный профиль.</small>
      </details>}
      {d.execution?.research?.length > 0 && <details open>
        <summary>Дополнительные проверки · {d.execution.research.length}</summary>
        {d.execution.research.map((r, i) => <div key={i} className="entry">
          <b>{r.round ? "После раунда " + r.round : "До анализа"} · {agents[r.agent]}</b>
          <p>{r.question}</p>
          {r.after && <p>{r.before || "Нет оценки"} → {r.after} · {r.rationale}</p>}
          <small>{r.source}</small>
        </div>)}
      </details>}
      <Consensus opinions={d.opinions} weights={d.execution?.weights} audit={d.execution?.score_audit} />
      {Number.isFinite(d.execution?.scenario?.target) && (
        <section className="panel trace">
          Исходный сценарий скринера · {String(d.execution.scenario.side)} ·
          цена {Number(d.execution.scenario.price)} · цель{" "}
          {d.execution.scenario.target} · стоп{" "}
          {Number(d.execution.scenario.stop)} · риск / прибыль 1 :{" "}
          {Number(d.execution.scenario.ratio)}
        </section>
      )}
      {d.execution?.compare_scan && <details>
        <summary>Сравнение вариантов · снимок №{d.execution.compare_scan}</summary>
        {Object.entries(d.execution.comparisons).map(([k,v])=><p key={k}>{k} · {v??"Ошибка модели"}</p>)}
      </details>}
      {d.execution?.weights && (
        <p>
          Веса аналитиков ·{" "}
          {Object.entries(d.execution.weights)
            .map(
              ([k, v]) =>
                (({
                  technical: "Техника",
                  macro: "Макрофон",
                  news: "Новости",
                  fundamental: /PERPA$/i.test(d.symbol)?"Контракт":"Финансы",
                })[k] || k) +
                " × " +
                Number(v).toFixed(2),
            )
            .join(" · ")}
        </p>
      )}
      {d.execution?.report_evidence?.length > 0 && (
        <details className="panel">
          <summary>Материалы для финансового аналитика</summary>
          <Evidence rows={d.execution.report_evidence}/>
        </details>
      )}
      {d.execution?.events && (
        <details className="panel trace">
          <summary>
            Модели и попытки запросов <ChevronDown size={16} />
          </summary>
          {typeof d.execution.financial_context === "string" && (
            <p>{d.execution.financial_context}</p>
          )}
          {Array.isArray(d.execution.news) &&
            list(d.execution.news.filter((x) => typeof x === "string"))}
          <Log events={d.execution.events} />
        </details>
      )}
      <div className="columns">
        <section id="steps" className="panel">
          <h3>
            Этапы анализа{" "}
            <small>
              {steps.length} из {steps.length}
            </small>
          </h3>
          {steps.map(([Icon, title, sub, body], i) => (
            <details className="step" key={i}>
              <summary>
                <span className="icon">
                  <Icon size={21} />
                </span>
                <span>
                  <b>
                    {i + 1}. {title}
                  </b>
                  <small>{sub}</small>
                </span>
                <Check className="check" size={18} />
                <ChevronDown size={16} />
              </summary>
              <div className="body">{body}</div>
            </details>
          ))}
        </section>
        <aside>
          {rounds > 0 && (
            <section className="panel" id="debate">
              <h3>
                <MessagesSquare size={23} />
                Дебаты агентов
              </h3>
              <div className="tabs">
                {Array.from({ length: rounds }, (_, i) => (
                  <button
                    key={i}
                    aria-pressed={round === i + 1}
                    onClick={() => setRound(i + 1)}
                  >
                    Раунд {i + 1}
                  </button>
                ))}
              </div>
              {d.debate
                .filter((t) => t.round_number === round)
                .map((t) => (
                  <Turn key={round + t.side} t={t} />
                ))}
            </section>
          )}
          <section id="risk" className="panel">
            <h3>
              <ShieldAlert size={22} />
              Что проверить
            </h3>
            {list([
              ...new Set([...(d.risk?.checks || []), ...d.required_checks]),
            ])}
          </section>
          <section className="panel">
            <h3>
              <Info size={21} />
              Как читать результат
            </h3>
            Сила сигнала от −1 до +1 показывает, в какую сторону склоняются
            аналитики. Ноль означает нейтральную оценку. Уверенность отражает
            мнение модели и не гарантирует точность прогноза. Решение при высоком риске зависит от выбранного профиля.
          </section>
        </aside>
      </div>
      <footer>
        Аналитический отчёт · Не является индивидуальной инвестиционной
        рекомендацией
      </footer>
    </main>
  );
}
function App() {
  const [dark, theme] = useState(
    () => localStorage.getItem("kontur.theme") === "dark",
  );
  React.useLayoutEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("kontur.theme", dark ? "dark" : "light");
  }, [dark]);
  const [auth, openAuth] = useState(null);
  const [compact, fold] = useState(false);
  const local = location.protocol === "file:";
  const [page, go] = useState("assets");
  const [origin, back] = useState("assets");
  const [data, set] = useState(null),
    [key, reset] = useState(0);
  const admin = ["/admin", "/admin/"].includes(location.pathname);
  const [config, configure] = useState();
  const [failure, fail] = useState("");
  React.useEffect(() => {
    if (!local && !admin) api("config").then(configure).catch(e => fail(e.message));
  }, []);
  const visited = React.useRef(false);
  React.useEffect(() => {
    if (!config || visited.current || config.user.plan === "admin") return;
    visited.current = true;
    api("visit?source=" + source, {}).catch(() => {});
  }, [config]);
  if (admin) return <AdminPage />;
  if (!local && !config) return <main className="workspace">{failure || "Загрузка…"}</main>;
  const guest = config?.user.plan === "guest";
  function show(d) {
    back(["paper", "history", "company"].includes(page) ? page : "assets");
    go("report");
    set(d);
    reset((k) => k + 1);

    window.scrollTo(0, 0);
  }
  return (
    <>
      <header className={guest ? "guestNav" : local ? "" : compact ? "rail compact" : "rail"}>
        <nav aria-label="Основные разделы">
          <button aria-label="Quantora" className="brand" onClick={() => go("assets")}>
            <img src={logo} width="34" height="34" alt="" />
            <b>Quantora</b>
          </button>
          {!local && !guest && (
            <div className="sections">
              {[
                [
                  "assets",
                  "Мои разборы",
                  ["assets", "company", "setup", "report", "history", "run"],
                ],
                ["companies", "Компании", ["companies"]],
                ["ideas", "Поиск идей", ["ideas"]],
                ["desk", "Рынок", ["desk", "economy", "strategies", "anomalies", "lab"]],
                ["paper", "Практика", ["paper", "books", "backtest"]],
              ].map(([key, title, pages]) => (
                <button
                  key={key}
                  title={title} aria-label={title}
                  aria-current={pages.includes(page) ? "page" : undefined}
                  onClick={() => go(key)}
                >
                  {React.createElement({assets: Compass, companies: Building2, ideas: Lightbulb, desk: Newspaper, paper: FlaskConical}[key], {size:19})}
                  <span>{title}</span>
                </button>
              ))}
            </div>
          )}
          <div className="navActions">
            {guest && <>
              <button onClick={() => openAuth("login")}>Войти</button>
              <button className="join" onClick={() => openAuth("register")}>Регистрация</button>
            </>}
            {!local && !guest && <button className="theme" aria-label="Настройки" title="Настройки" onClick={() => go("settings")}><Settings size={19}/></button>}
            {!local && !guest && <button className="fold" aria-label={compact ? "Развернуть меню" : "Свернуть меню"} aria-expanded={!compact} onClick={() => fold(!compact)}><PanelLeft size={19}/></button>}
            <button
              className="theme"
              aria-label="Тёмная тема"
              title={dark ? "Светлая тема" : "Тёмная тема"}
              aria-pressed={dark}
              onClick={() => theme(!dark)}
            >
              {dark ? <Sun size={20} /> : <Moon size={20} />}
            </button>
          </div>
        </nav>
      </header>
      {local && (
        <div className="notice">
          Для анализа откройте сайт через локальный сервер.
        </div>
      )}
      {guest && page !== "report" && <Landing {...{show, openAuth}}/>}
      {guest && auth && <Account api={api} user={config.user} mode={auth} close={() => openAuth(null)}/>}
      {!local && !guest && page === "settings" &&
        <Account api={api} user={config.user} show={show}/>}
      {!local && !guest && (
        <Workspace config={config} show={show} page={page} go={go} />
      )}
      {data && page === "report" && (
        <div>
          {!local && (
            <div className="returnbar">
              <button onClick={() => go(origin)}>
                ←{" "}
                {
                  {
                    company: "К карточке актива",
                    assets: guest ? "На главную" : "К списку активов",
                    history: "К истории",
                    paper: "К экспериментам",
                    run: "К результатам запуска",
                  }[origin]
                }
              </button>
              {["overview", "steps", "debate", "risk"].map((id, i) =>
                id === "debate" && !data.debate?.length ? null : (
                  <a key={id} href={"#" + id}>
                    {["Обзор", "Этапы", "Дебаты", "Риски"][i]}
                  </a>
                ),
              )}
            </div>
          )}
          <Report key={key} d={data} />
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
