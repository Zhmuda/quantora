/** @jsx ui */
import { ui } from "../../i18n.js";
import { ExcerptAdmin } from "../assets/Evidence";
import { Health, Expectations, Studies, Simulator } from "../news/DataDesk";
import React, { useEffect, useState } from "react";
const fmt = (x) =>
  typeof x === "number"
    ? x.toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"), { maximumFractionDigits: 2 })
    : (x ?? "—");
const stamp = (s) => s.slice(0, 19).replace("T", " ");
const defaults = {
  start: new Date(Date.now() - 90 * 86400000).toISOString().slice(0, 10),
  side: "LONG",
  news: true,
  z: 2,
  volume: 1.5,
  move: 1,
  low: 0,
  high: 65,
  horizon: 7,
  stop: 2,
  target: 5,
  fee: 0.05,
  slippage: 0.05,
  borrow: 20,
};
const labels = {
  z: "Мин. |Z| по направлению",
  volume: "Мин. объём, ×",
  move: "Макс. |изменение|, %",
  low: "RSI от",
  high: "RSI до",
  stop: "Стоп, %",
  target: "Цель, %",
  fee: "Комиссия за сторону, %",
  slippage: "Проскальзывание, %",
  borrow: "Заём, % годовых",
};
function Table({ rows, columns, action }) {
  if (!rows?.length) return <p>Пока нет данных.</p>;
  return (
    <div className="plot">
      <table>
        <thead>
          <tr>
            {Object.values(columns).map((x) => (
              <th key={x}>{x}</th>
            ))}
            {action && <th>Анализ</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {Object.keys(columns).map((key) => (
                <td key={key}>
                  {key === "thesis" ? (
                    <details style={{ whiteSpace: "normal", width: 260 }}>
                      <summary>Аргументы</summary>
                      {row[key]}
                    </details>
                  ) : (
                    fmt(row[key])
                  )}
                </td>
              ))}
              {action && (
                <td>
                  <button onClick={() => action(row)}>К дебатам</button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function ProductMetrics({api, password, run}) {
  const [data, setData] = useState();
  const load = () => run(async () => setData(await api("admin/metrics", {}, password)));
  useEffect(() => { load(); }, []);
  if (!data) return <button onClick={load}>Загрузить показатели</button>;
  const {counts, channels, cohorts} = data;
  const names = {direct:"Без метки", telegram:"Telegram", search:"Поиск", social:"Соцсети", other:"Другие"};
  const usd = n => n == null ? "—" : n.toLocaleString("ru-RU", {maximumFractionDigits:6}) + " USD";
  return <section>
    <div className="line"><h3>Сегодня · МСК</h3><button onClick={load}>Обновить</button></div>
    {data.disk_alert && <p role="alert">На диске осталось меньше 15% места.</p>}
    <p>Дневной порог расходов — {data.budget ? usd(data.budget) : "не задан"}</p>
    {data.budget_alert && <p role="alert">Достигнут дневной порог расходов.</p>}
    <p>Активных аккаунтов — {data.active} · Расходы по ответам моделей — {usd(data.cost)} · На успешный анализ — {usd(data.unit)}</p>
    {!!data.missing && <p>Сумма неполная. Запросов без цены — {data.missing}.</p>}
    <h3>Путь новых пользователей · 30 дней</h3>
    <p>Просмотры демо включают перезагрузки. Остальные столбцы показывают уникальные аккаунты по источнику регистрации.</p>
    <div style={{overflowX:"auto"}}><table>
      <thead><tr>{["Источник","Просмотры демо","Регистрации","Запустили","Получили результат","Открыли"].map(x => <th key={x}>{x}</th>)}</tr></thead>
      <tbody>{Object.entries(channels).map(([name, row]) => <tr key={name}>
        <th scope="row">{names[name]}</th>{["demo","register","start","done","open"].map(k => <td key={k}>{row[k]}</td>)}
      </tr>)}</tbody>
    </table></div>
    {!Object.keys(channels).length && <p>Пока нет просмотров и регистраций.</p>}
    <p>От регистрации до первого открытия · медиана {fmt(data.first)} с</p>
    <h3>Все бесплатные аккаунты · 30 дней</h3>
    <p>Запуски — {counts.start || 0} · Успешные — {counts.done || 0} · Без результата — {counts.error || 0} · Открытия из истории — {counts.history || 0}</p>
    <p>Среднее ожидание в очереди — {fmt(data.wait)} с · Обработка — {fmt(data.duration)} с</p>
    <p>Отчёт помог разобраться — {counts.helpful || 0} · Не помог — {counts.unhelpful || 0}</p>
    <h3>Возвраты по дате регистрации</h3>
    <p>Доля пользователей, вернувшихся именно в указанный день. Прочерк означает, что день ещё не закончился.</p>
    <div style={{overflowX:"auto"}}><table>
      <thead><tr><th>Регистрация</th><th>Аккаунты</th><th>День 1</th><th>День 7</th><th>День 30</th></tr></thead>
      <tbody>{Object.entries(cohorts).reverse().map(([day, row]) => <tr key={day}>
        <th scope="row">{day}</th><td>{row.size}</td>
        {["d1","d7","d30"].map(k => <td key={k}>{row[k] == null ? "—" : fmt(100*row[k]/row.size)+"%"}</td>)}
      </tr>)}</tbody>
    </table></div>
    {!Object.keys(cohorts).length && <p>Пока нет регистраций за период наблюдения.</p>}
  </section>;
}

function SupportInbox({api, run, password}) {
  const [tickets, setTickets] = useState();
  function load(body = null) {
    run(async () => setTickets(await api("admin/support", body, password)));
  }
  useEffect(() => { load(); }, []);
  return <section>
    <div className="line"><h3>Ожидают ответа</h3><button onClick={() => load()}>Обновить</button></div>
    {tickets?.length === 0 && <p>Открытых обращений нет.</p>}
    {tickets?.map(row => <form key={row.ticket} className="panel" style={{overflowWrap:"anywhere"}}
      onSubmit={e => { e.preventDefault(); load({ticket:row.ticket,message:e.currentTarget.elements.message.value}); }}>
      <b>{row.login}</b> · {new Date(row.created * 1000).toLocaleString()}
      <p style={{whiteSpace:"pre-wrap"}}>{row.message}</p>
      <label>Ответ<textarea name="message" required maxLength={2000} rows={4}/></label>
      <button>Ответить и закрыть</button>
    </form>)}
  </section>;
}

function Admin({ api, run }) {
  const [tab, setTab] = useState("Источники");
  const [collector, setCollector] = useState();
  const settings = collector?.config;
  function edit(patch) {
    setCollector({ ...collector, config: { ...settings, ...patch } });
  }
  const [password, P] = useState(""),
    [config, C] = useState(),
    [notice, N] = useState("");
  function load(body) {
    run(async () => {
      const data = await api("admin/sources", body, password);
      if (!body) setCollector(await api("admin/collector", null, password));
      C({
        channels: data.channels.join("\n"),
        rss: data.rss.join("\n"),
        crypto: (data.crypto || []).join("\n"),
      });
      N(
        body
          ? "Источники сохранены. Изменения применятся при следующем сборе."
          : "",
      );
    });
  }
  if (!config)
    return (
      <form
        onSubmit={(e) => {
          e.preventDefault();
          load(null);
        }}
      >
        <h2>Администрирование</h2>
        <p>Источники новостей и оценка публикаций</p>
        <div className="line">
          <label>
            Пароль{" "}
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => P(e.target.value)}
            />
          </label>
          <button className="primary">Войти</button>
        </div>
      </form>
    );
  return (
    <>
      <div className="line">
        <h2>Управление Quantora</h2>
        <button
          onClick={() => {
            C(null);
            P("");
            setTab("Источники");
          }}
        >
          Выйти
        </button>
      </div>
      <button onClick={() => run(async () => {
        await api("admin/enter", {}, password);
        sessionStorage.removeItem("trade.job");
        location.assign("/");
      })}>Войти как администратор на 30 минут</button>
      <div className="tools">
        {["Показатели", "Поддержка", "Источники", "Диагностика", "Ожидания", "Выдержки"].map((t) => (
          <button key={t} aria-pressed={tab === t} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
      </div>
      {tab === "Поддержка" ? (
        <SupportInbox {...{api, password, run}}/>
      ) : tab === "Показатели" ? (
        <ProductMetrics {...{api, password, run}}/>
      ) : tab === "Выдержки" ? (
        <ExcerptAdmin {...{api, password, run}}/>
      ) : tab === "Диагностика" ? (
        <Health {...{ api, run, password, defaults }} />
      ) : tab === "Ожидания" ? (
        <Expectations {...{ api, run, password }} />
      ) : (
        <>
          <p>
            Одна запись на строку. Удалите строку, чтобы отключить источник.
            Архив сохранится. SMART-LAB и NewsAPI подключаются отдельно.
          </p>
          <div className="labgrid">
            {Object.entries({
              channels: "Telegram · до 20 каналов",
              rss: "RSS / Atom · до 10 HTTPS-лент",
              crypto: "Криптоконтракты · до 32 тикеров",
            }).map(([key, text]) => (
              <label key={key}>
                {text}
                <textarea
                  rows="7"
                  placeholder={
                    {
                      channels: "@markettwits",
                      rss: "https://example.org/rss",
                      crypto: "BTCUSDperpA\nETHUSDperpA",
                    }[key]
                  }
                  spellCheck={false}
                  value={config[key]}
                  onChange={(e) => C({ ...config, [key]: e.target.value })}
                />
                <small>
                  {
                    {
                      channels:
                        "Публичный канал. Подойдут markettwits, @markettwits или https://t.me/markettwits. Выберите один формат.",
                      rss: "Прямая ссылка на публичную XML-ленту без параметров, авторизации и перенаправлений. example.org — пример.",
                      crypto:
                        "Полный тикер фьючерса на криптовалюту из справочника T-Invest. Если следите только за акциями, оставьте поле пустым.",
                    }[key]
                  }
                </small>
              </label>
            ))}
          </div>
          <p>
            Список криптоконтрактов определяет группу «Крипто» в рейтинге.
            Остальные контракты PERPA относятся к неоакциям. Для сбора данных
            добавьте нужные тикеры также в «Рынок → Новости» и сохраните список.
          </p>
          <button
            className="primary"
            onClick={() =>
              load(
                Object.fromEntries(
                  Object.entries(config).map(([k, v]) => [
                    k,
                    (k === "crypto" ? v.toUpperCase() : v)
                      .split(/\s+/)
                      .filter(Boolean),
                  ]),
                ),
              )
            }
          >
            Сохранить источники
          </button>
          <h3>Оценка заголовков</h3>
          <p>
            Один запрос к Gemini для 30 последних неоценённых пар «тикер —
            заголовок» из списка мониторинга. Запрос может быть платным.
          </p>
          <button
            onClick={() =>
              run(async () => {
                const r = await api("anomalies/score", {}, password);
                N("Новых оценок: " + r.added);
              })
            }
          >
            Оценить через Gemini
          </button>
          <h3>Сбор данных для исследований</h3>
          <p>
            По списку из «Новости». Сохраняет публикации и снимки с ценами
            отдельно от дебатов. Работает при запущенном сервере. Нулевой лимит
            отключает автоматические обращения к Gemini. Источники могут
            расходовать квоты.
          </p>
          <div className="labgrid">
            <label>
              Собирать автоматически
              <input
                type="checkbox"
                checked={settings.enabled}
                onChange={(e) => edit({ enabled: e.target.checked })}
              />
            </label>
            <label>
              Интервал, минут
              <select
                value={settings.interval}
                onChange={(e) => edit({ interval: +e.target.value })}
              >
                {[60, 120, 360, 720, 1440].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
            <label>
              Лимит запросов Gemini в сутки
              <input
                type="number"
                min="0"
                max="24"
                value={settings.limit}
                onChange={(e) => edit({ limit: +e.target.value })}
              />
            </label>
          </div>
          <button
            onClick={() =>
              run(async () => {
                setCollector(await api("admin/collector", settings, password));
                N("Настройки сбора сохранены");
              })
            }
          >
            Сохранить режим сбора
          </button>
          <p>
            Попыток оценки сегодня · {collector.used}. Последний сбор ·{" "}
            {collector.last ? stamp(collector.last.time) : "ещё не было"}
          </p>
          {collector.last?.warnings.map((w) => (
            <p key={w}>{w}</p>
          ))}
          <p role="status">{notice}</p>
        </>
      )}
    </>
  );
}
export default function Lab({ api, page, pick, operator }) {
  const [proposal, setProposal] = useState(""),
    [review, setReview] = useState("");
  const [data, D] = useState(),
    [busy, B] = useState(false),
    [error, E] = useState(""),
    [rule, R] = useState(defaults),
    [report, F] = useState(),
    [audit, A] = useState();
  async function run(fn) {
    B(true);
    E("");
    try {
      await fn();
    } catch (e) {
      E(e.message);
    } finally {
      B(false);
    }
  }
  const load = async (key = "") =>
    D(await api("anomalies" + (key ? "?key=" + key : "")));
  useEffect(() => {
    if (page === "admin") return;
    run(async () => {
      await load();
      if (page === "lab") A(await api("lab/audit"));
    });
  }, []);
  const snap = data?.snapshot;
  const update = (patch) => {
    setProposal("");
    R({ ...rule, ...patch });
    F(null);
  };
  const matches = snap?.rows.filter(
    (r) =>
      r.group === "Акции" &&
      r.price &&
      (!rule.news ||
        (r.z != null && r.z * (rule.side === "LONG" ? 1 : -1) >= rule.z)) &&
      r.volume >= rule.volume &&
      Math.abs(r.move) <= rule.move &&
      r.rsi >= rule.low &&
      r.rsi <= rule.high,
  );
  return (
    <section className="panel lab">
      {error && <p role="alert">{error}</p>}
      {busy && <p role="status">Обработка…</p>}
      <fieldset disabled={busy}>
        {page === "admin" ? (
          <Admin api={api} run={run} />
        ) : page === "anomalies" ? (
          <>
            <h2>Всплески в новостях</h2>
            <p>
              Список активов задаётся в «Новости». Для Z нужны 3 оценки сегодня
              и минимум 20 подходящих дней. База — до 30 предыдущих дней с тремя
              оценками и более. Время московское.
            </p>
            <div className="line">
              <button hidden={!operator}
                className="primary"
                onClick={() =>
                  run(async () => {
                    await api("anomalies/scan", {});
                    await load();
                  })
                }
              >
                Сохранить снимок с ценами
              </button>
              {snap && (
                <label>
                  Снимок
                  <select
                    value={
                      data.scans.find((x) => x.created === snap.created)?.id
                    }
                    onChange={(e) => run(() => load(e.target.value))}
                  >
                    {data.scans.map((s) => (
                      <option key={s.id} value={s.id}>
                        {stamp(s.created)}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>
            <h3>Сегодня · покрытие архива</h3>
            <Table
              rows={data?.coverage}
              columns={{
                symbol: "Актив",
                total: "Публикаций",
                n: "Оценено",
                days: "Дней базы",
                mean: "Тональность",
                z: "Z",
                reason: "Ограничение",
              }}
            />
            {snap && (
              <>
                <h3>Режим IMOEX · {snap.regime}</h3>
                <p>
                  Верхняя и нижняя трети внутри группы при наличии 8 активов с
                  ценой и Z. Переход к анализу не запускает дебаты.
                </p>
                <Table
                  rows={snap.rows}
                  columns={{
                    symbol: "Актив",
                    group: "Группа",
                    candidate: "Кандидат",
                    reason: "Ограничение",
                    z: "Z",
                    n: "Оценок",
                    mean: "Тональность",
                    price: "Цена",
                    move: "Сессия, %",
                    sources: "Источники",
                  }}
                  action={(row) =>
                    pick({
                      symbol: row.symbol,
                      scan:
                        row.group === "Акции" && row.price && row.z != null
                          ? data.scans.find((s) => s.created === snap.created)
                              ?.id
                          : null,
                    })
                  }
                />
                <h3>Рыночные аномалии</h3>
                <p>
                  Последняя завершённая сессия. Объём относительно 20 сессий.
                  Сила и изменение корреляции рассчитаны к IMOEX. Для сектора
                  сравниваем с другими акциями отрасли в списке за 20 и 40
                  предыдущих сессий.
                </p>
                <Table
                  rows={snap.rows}
                  columns={{
                    symbol: "Актив",
                    last_candle: "Свеча",
                    side: "Тренд",
                    volume: "Объём ×",
                    price_z: "Z цены",
                    volatility: "Z |движения|",
                    mentions: "Z упоминаний",
                    relative: "Сила, п.п.",
                    corr: "Δ корреляции",
                    sector: "Сектор",
                    sector_corr: "Δ к сектору",
                    rsi: "RSI",
                  }}
                />
              </>
            )}
          </>
        ) : (
          <>
            <h2>Лаборатория стратегий</h2>
            <Studies {...{ api, rule, run, operator }} />
            <Simulator {...{ api, run }} />
            <p>
              Только акции. Первое наблюдение каждого тикера за день. Вход на
              следующем открытии, выход по стопу, цели или сроку. Параметры для
              исследований.
            </p>
            <div className="line">
              <button onClick={() => update({ ...defaults })}>
                Новостной импульс
              </button>
              <button
                onClick={() =>
                  update({
                    ...defaults,
                    news: false,
                    move: 100,
                    volume: 2,
                    high: 100,
                  })
                }
              >
                Всплеск объёма
              </button>
              {snap && (
                <button
                  disabled={
                    !snap.rows.some((r) => r.price && r.group === "Акции")
                  }
                  onClick={() =>
                    run(async () => {
                      const p = await api(
                        "lab/research/" + data.scans[0].id,
                        {},
                      );
                      update({
                        ...defaults,
                        ...p.rule,
                        start: snap.created.slice(0, 10),
                      });
                      setProposal(p.reason);
                    })
                  }
                >
                  Предложить правило через OpenRouter
                </button>
              )}
              {proposal && <p>{proposal}</p>}
              {data?.hypotheses?.length > 0 && (
                <p>
                  Гипотезы по последнему снимку. Для независимой проверки
                  выберите дату после него.
                </p>
              )}
              {data?.hypotheses?.map(({ name, ...params }) => (
                <button
                  key={name}
                  onClick={() => update({ ...defaults, ...params })}
                >
                  {name}
                </button>
              ))}
            </div>
            <div className="labgrid">
              <label>
                Начало
                <input
                  type="date"
                  value={rule.start}
                  onChange={(e) => update({ start: e.target.value })}
                />
              </label>
              <label>
                Направление
                <select
                  value={rule.side}
                  onChange={(e) => update({ side: e.target.value })}
                >
                  <option>LONG</option>
                  <option>SHORT</option>
                </select>
              </label>
              <label>
                Горизонт, дней
                <select
                  value={rule.horizon}
                  onChange={(e) => update({ horizon: +e.target.value })}
                >
                  {[3, 7, 14, 30, 90].map((h) => (
                    <option key={h}>{h}</option>
                  ))}
                </select>
              </label>
              <label>
                Учитывать новости
                <input
                  type="checkbox"
                  checked={rule.news}
                  onChange={(e) => update({ news: e.target.checked })}
                />
              </label>
              {Object.entries(labels).map(([k, title]) => (
                <label key={k}>
                  {title}
                  <input
                    type="number"
                    min="0"
                    step="any"
                    disabled={k === "z" && !rule.news}
                    value={rule[k]}
                    onChange={(e) => update({ [k]: e.target.value })}
                  />
                </label>
              ))}
            </div>
            <p>
              Последний снимок ·{" "}
              {matches?.map((x) => x.symbol).join(", ") || "нет совпадений"}
            </p>
            <button
              className="primary"
              onClick={() => run(async () => F(await api("lab", rule)))}
            >
              Проверить на снимках
            </button>
            {report && (
              <>
                <h3>Дней наблюдений · {report.days}</h3>
                <p>
                  Одна позиция на весь капитал, при совпадении сигналов
                  приоритет по тикеру. Просадка по закрытиям сделок. Без
                  дивидендов и проверки доступности шорта. Незавершённые сделки
                  входят в пропуски. IMOEX за период наблюдений ·{" "}
                  {fmt(report.index)} %. Последние 30% дат показаны отдельно для
                  проверки стабильности.
                </p>
                <Table
                  rows={report.results}
                  columns={{
                    name: "Стратегия",
                    n: "Сделок",
                    skipped: "Пропущено",
                    net: "Итог, %",
                    drawdown: "Просадка, %",
                    turnover: "Оборот, ×",
                    recent: "Последние 30%, среднее",
                    mean: "Среднее, %",
                    win: "В плюс, %",
                  }}
                />
                <Table
                  rows={report.trades}
                  columns={{
                    symbol: "Актив",
                    opened: "Вход",
                    closed: "Выход",
                    reason: "Причина",
                    net: "Итог, %",
                  }}
                />
              </>
            )}
            <h3>Сравнение на одинаковых снимках</h3>
            <p>
              Включается при переходе из аномалий к дебатам. HOLD и WAIT дают
              ноль. Неполных сравнений исключено · {audit?.incomplete ?? 0}.
              Доходность по направлению без расходов.
            </p>
            <Table
              rows={audit?.paired}
              columns={{
                role: "Вариант",
                n: "Снимков",
                win: "В плюс, %",
                mean: "Изменение, %",
              }}
            />
            <h3>Разбор прогнозов</h3>
            <p>
              Закрытые прогнозы BUY/SELL. Изменение цены по направлению прогноза
              без издержек. Состав выборок может отличаться.
            </p>
            <Table
              rows={audit?.roles}
              columns={{
                role: "Участник",
                n: "Прогнозов",
                win: "Верно, %",
                mean: "Изменение, %",
              }}
            />
            <h3>Последние ошибки координатора</h3>
            <p>
              Экстремумы по завершённым сессиям после прогноза, в направлении
              позиции. Данные загружаются только по запросу.
            </p>
            <button
              onClick={() =>
                run(async () => A(await api("lab/audit/paths", {})))
              }
            >
              Проверить движения цен
            </button>
            {audit?.errors?.length > 0 && (
              <>
                <p>
                  Аудитор получит аргументы, тикеры и результаты до пяти
                  последних ошибок.
                </p>
                <button
                  onClick={() =>
                    run(async () =>
                      setReview((await api("lab/review", {})).review),
                    )
                  }
                >
                  Разобрать через OpenRouter
                </button>
                {review && <p style={{ whiteSpace: "pre-wrap" }}>{review}</p>}
              </>
            )}
            <Table
              rows={audit?.errors}
              columns={{
                id: "№",
                symbol: "Актив",
                vote: "Решение",
                move: "Движение, %",
                reason: "Категория",
                favorable: "В плюс, %",
                adverse: "В минус, %",
                thesis: "Исходный тезис",
              }}
            />
          </>
        )}
      </fieldset>
    </section>
  );
}
