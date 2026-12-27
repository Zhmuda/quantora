/** @jsx ui */
import { ui } from "../../i18n.js";
import React, { useState, useEffect } from "react";
const show = (n) =>
  n == null
    ? "—"
    : typeof n === "number"
      ? n.toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"), { maximumFractionDigits: 3 })
      : n;
const time = (s) => (s ? s.slice(0, 16).replace("T", " ") : "—");
export function Grid({ rows, cols }) {
  if (!rows?.length) return <p>Пока нет данных.</p>;
  return (
    <div className="plot">
      <table>
        <thead>
          <tr>
            {Object.values(cols).map((k) => (
              <th key={k}>{k}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {Object.keys(cols).map((k) => (
                <td key={k}>{show(r[k])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function Instruments({ api, run, symbols, change }) {
  const [list, L] = useState(),
    [search, Q] = useState(""),
    [sector, S] = useState("");
  const rows =
    list?.rows.filter(
      (r) =>
        (!sector || sector === r.sector) &&
        [r.name, r.symbol, r.group]
          .join(" ")
          .toLowerCase()
          .includes(search.toLowerCase()),
    ) || [];
  return (
    <details className="dataBlock">
      <summary
        onClick={() => {
          if (!list) run(async () => L(await api("universe")));
        }}
      >
        Выбрать из T-Invest · {symbols.length} / 32
      </summary>
      {list && (
        <>
          <div className="line">
            <input
              placeholder="Компания или тикер"
              aria-label="Поиск инструмента"
              value={search}
              onChange={(e) => Q(e.target.value)}
            />
            <select
              aria-label="Сектор"
              value={sector}
              onChange={(e) => S(e.target.value)}
            >
              <option value="">Все секторы</option>
              {[...new Set(list.rows.map((r) => r.sector))].sort().map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
            <button
              onClick={() =>
                change(
                  [
                    ...new Set([...symbols, ...rows.map((r) => r.symbol)]),
                  ].slice(0, 32),
                )
              }
            >
              Дополнить до 32
            </button>
            <button onClick={() => change([])}>Очистить выбор</button>
          </div>
          <p>
            {list.warning} Изменения применятся после сохранения списка
            мониторинга.
          </p>
          <div className="choices">
            {rows.map((r) => (
              <label key={r.symbol}>
                <input
                  type="checkbox"
                  checked={symbols.includes(r.symbol)}
                  disabled={symbols.length >= 32 && !symbols.includes(r.symbol)}
                  onChange={(e) =>
                    change(
                      e.target.checked
                        ? [...symbols, r.symbol]
                        : symbols.filter((x) => x !== r.symbol),
                    )
                  }
                />
                <span>
                  <b>{r.symbol}</b> · {r.name}
                  <small>
                    {r.group} · {r.sector}
                  </small>
                </span>
              </label>
            ))}
          </div>
        </>
      )}
    </details>
  );
}

function Estimates({ rows }) {
  return (
    <Grid
      cols={{
        metric: "Показатель",
        period: "Период",
        unit: "Единица",
        estimated: "Ожидание",
        actual: "Факт",
        diff: "Δ, %",
        source: "Источник",
        created: "Записано",
        reported: "Внесён факт",
      }}
      rows={rows?.map((r) => ({
        ...r,
        diff:
          r.actual != null && r.estimated
            ? (100 * (r.actual - r.estimated)) / Math.abs(r.estimated)
            : null,
        created: time(r.created),
        reported: time(r.reported),
      }))}
    />
  );
}
export function Expectations({ api, run, password }) {
  const [symbol, S] = useState("SBER"),
    [rows, R] = useState([]);
  function submit(e) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget));
    run(async () =>
      R(await api("admin/estimate", { ...data, symbol }, password)),
    );
  }
  return (
    <>
      <h3>Консенсус и фактические значения</h3>
      <p>
        Сначала зафиксируйте прогноз и его источник, после публикации внесите
        факт в тех же единицах. Оба значения сохраняются без редактирования.
        Архив доступен на странице новостей.
      </p>
      <div className="line">
        <label>
          Тикер
          <input
            value={symbol}
            onChange={(e) => {
              S(e.target.value.toUpperCase());
              R([]);
            }}
          />
        </label>
        <button
          onClick={() =>
            run(async () =>
              R((await api("stories/" + encodeURIComponent(symbol))).estimates),
            )
          }
        >
          Загрузить записи
        </button>
      </div>
      <form onSubmit={submit}>
        <div className="labgrid">
          <label>
            Метрика
            <select name="metric">
              {["Прибыль", "Выручка", "Дивиденды", "EPS"].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          {Object.entries({
            period: "Период",
            unit: "Единица измерения",
            source: "Публичный источник",
            estimated: "Ожидание",
          }).map(([k, v]) => (
            <label key={k}>
              {v}
              <input
                required
                name={k}
                type={k === "estimated" ? "number" : "text"}
                step="any"
              />
            </label>
          ))}
        </div>
        <button className="primary">Зафиксировать прогноз</button>
      </form>
      {rows
        .filter((x) => x.actual == null)
        .map((x) => (
          <form
            key={x.id}
            className="line"
            onSubmit={(e) => {
              e.preventDefault();
              const actual = e.currentTarget.elements.actual.value;
              run(async () =>
                R(await api("admin/fact/" + x.id, { actual }, password)),
              );
            }}
          >
            <label>
              {x.metric} · {x.period} · {x.estimated} {x.unit}
              <input
                required
                type="number"
                step="any"
                name="actual"
                placeholder="Факт"
              />
            </label>
            <button>Записать факт</button>
          </form>
        ))}
      <Estimates rows={rows} />
    </>
  );
}
export function Health({ api, run, password, defaults }) {
  const [data, D] = useState(),
    [quota, Q] = useState(),
    [msg, M] = useState("");
  async function load() {
    D(await api("admin/health", null, password));
  }
  useEffect(() => {
    run(load);
  }, []);
  if (!data) return <button onClick={() => run(load)}>Обновить</button>;
  const c = data.counts;
  const r = data.resources;
  const usd = (value) => value == null ? "—" : value.toLocaleString(
    document.documentElement.lang, { maximumSignificantDigits: 10 }
  ) + " USD";
  return (
    <>
      <div className="line">
        <h3>Состояние данных</h3>
        <button onClick={() => run(load)}>Обновить</button>
      </div>
      <div className="labgrid health">
        {[
          ["В архиве", c.total],
          ["События", c.events],
          ["Новых за сутки", c.fresh || 0],
          ["Повторов за сутки", c.duplicates],
          ["Оценено", c.scored],
        ].map(([label, n]) => (
          <div key={label}>
            <small>{label}</small>
            <b>{show(n)}</b>
          </div>
        ))}
      </div>
      <h3>Источники</h3>
      <p>
        Объём ответов с повторами за час, сутки и неделю. В архиве считаются
        новые пары «тикер — публикация» за сутки. Проверка источника использует
        его квоту.
      </p>
      <Grid
        rows={data.sources.map((r) => ({
          ...r,
          hour: r.hour || 0,
          day: r.day || 0,
          status: r.ok == null ? "Нет проверок" : r.ok ? "Доступен" : r.error,
          last: time(r.last),
          test: (
            <button
              onClick={() =>
                run(async () => {
                  M("");
                  try {
                    let res = await api(
                      "admin/probe",
                      { name: r.name },
                      password,
                    );
                    M(r.name + " · получено " + res.count);
                  } finally {
                    await load();
                  }
                })
              }
            >
              Проверить
            </button>
          ),
        }))}
        cols={{
          name: "Источник",
          status: "Состояние",
          last: "Последний успех",
          hour: "1 ч",
          day: "24 ч",
          week: "7 дн.",
          unique: "В архив",
          test: "Проверка",
        }}
      />
      <p role="status">{msg}</p>
      <h3>Модели за сутки</h3>
      <Grid
        rows={data.models.map((r) => ({ ...r, last: time(r.last) }))}
        cols={{
          name: "Модель",
          calls: "Запросы",
          errors: "Ошибки",
          last: "Последний",
        }}
      />
      <button
        onClick={() =>
          run(async () => Q(await api("admin/quota", {}, password)))
        }
      >
        Расходы и лимит OpenRouter
      </button>
      {quota && (
        <>
          <Grid
            rows={[
              { label: "Сегодня", value: usd(quota.usage_daily) },
              { label: "За неделю", value: usd(quota.usage_weekly) },
              { label: "За месяц", value: usd(quota.usage_monthly) },
              { label: "За всё время", value: usd(quota.usage) },
              { label: "Лимит расходов ключа", value: usd(quota.limit) },
              { label: "Осталось по лимиту", value: usd(quota.limit_remaining) },
            ]}
            cols={{ label: "Расходы OpenRouter", value: "Сумма" }}
          />
          <p>Лимит относится только к этому API-ключу. Баланс аккаунта учитывается отдельно.</p>
          {quota.limit != null && (
            <p>{quota.limit_reset == null ? "Без автоматического сброса" :
              ({ daily: "Сброс каждый день", weekly: "Сброс каждую неделю", monthly: "Сброс каждый месяц" })[quota.limit_reset] || "—"}</p>
          )}
        </>
      )}
      <h3>Лаборатория по расписанию</h3>
      <p>
        После 21:00 МСК раз в сутки при работающем сервере. Использует
        сохранённые снимки и исторические свечи, без заявок и запросов к
        моделям. Для запуска нужны 24 дня наблюдений. Горизонт 7 дней, стоп 2%,
        цель 5%, комиссия и проскальзывание по 0,05% на сторону, заём 20%
        годовых.
      </p>
      <button
        onClick={() =>
          run(async () => {
            await api(
              "admin/autolab",
              {
                enabled: !data.autolab.enabled,
                rule: data.autolab.rule || {
                  ...defaults,
                  move: 100,
                  high: 100,
                },
              },
              password,
            );
            await load();
          })
        }
      >
        {data.autolab.enabled
          ? "Выключить ежедневную проверку"
          : "Включить ежедневную проверку"}
      </button>
      <h3>Ресурсы сервера</h3>
      {r && (
        <>
          <p>Свободно на диске · {show(r.free / 2 ** 30)} / {show(r.total / 2 ** 30)} ГиБ</p>
          {r.available != null && r.ram != null && (
            <p>Доступно ОЗУ · {show(r.available / 2 ** 20)} / {show(r.ram / 2 ** 20)} МиБ</p>
          )}
          {r.free < 2 ** 31 && <strong role="alert">На диске осталось меньше 2 ГиБ</strong>}
          {r.days == null
            ? <p>Для прогноза нужны замеры за неделю и рост занятого места.</p>
            : <p>Дней до заполнения при текущем темпе · {r.days}</p>}
        </>
      )}
      {data.tables?.length > 0 && (
        <Grid
          rows={data.tables.map((t) => ({ ...t, size: t.size / 1048576 }))}
          cols={{ name: "Таблица PostgreSQL с индексами", size: "МиБ" }}
        />
      )}
      <h3>Локальные базы</h3>
      <Grid
        rows={data.files.map((f) => ({ ...f, size: f.size / 1048576 }))}
        cols={{ name: "Файл", size: "МиБ" }}
      />
      <h3>Журнал</h3>
      <Grid
        rows={data.logs.map((r) => ({
          ...r,
          stamp: time(r.stamp),
          ok: r.ok ? "OK" : "Ошибка",
        }))}
        cols={{
          stamp: "Время МСК",
          name: "Операция",
          ok: "Статус",
          amount: "Количество",
          detail: "Подробности",
        }}
      />
    </>
  );
}
export function Stories({ api, run, symbol }) {
  const [review, setReview] = useState();
  const [data, D] = useState();
  async function load() {
    setReview(null);
    D(await api("stories/" + symbol));
  }
  return (
    <details className="dataBlock lab">
      <summary
        onClick={() => {
          if (!data) run(load);
        }}
      >
        События, ожидания и рейтинг источников · {symbol}
      </summary>
      {data && (
        <>
          <div className="line">
            <button onClick={() => run(load)}>Обновить</button>
            <button
              disabled={/PERPA$/i.test(symbol)}
              onClick={() =>
                run(async () =>
                  D({ ...data, ranking: await api("reaction/" + symbol, {}) }),
                )
              }
            >
              Сопоставить с часовыми свечами
            </button>
          </div>
          <p>
            Для дополнительной проверки можно передать до 25 заголовков и 10
            записей ожиданий в OpenRouter.
          </p>
          <button
            disabled={!data.groups.length}
            onClick={() =>
              run(async () =>
                setReview(await api("stories/" + symbol + "/review", {})),
              )
            }
          >
            Сопоставить по смыслу через OpenRouter
          </button>
          {review && (
            <article>
              <h3>События и повторы</h3>
              <p>{review.groups}</p>
              <h3>Новизна и значимость</h3>
              <p>{review.novelty}</p>
              <h3>Противоречия</h3>
              <p>{review.conflicts}</p>
            </article>
          )}
          <h3>Источники за 30 дней</h3>
          <p>
            Первый по времени публикации среди известных источников. Реакция
            цены от первого часового закрытия после получения до закрытия через
            1 и 24 часа. Пропуски не заполняются. N — число измерений.
          </p>
          <Grid
            rows={data.ranking}
            cols={{
              source: "Источник",
              events: "Событий",
              first: "Первым",
              share: "Доля, %",
              one: "1 ч, %",
              n1: "N₁",
              day: "24 ч, %",
              n24: "N₂₄",
            }}
          />
          <h3>Ожидания</h3>
          <Estimates rows={data.estimates} />
          <h3>Сюжеты · {data.groups.length}</h3>
          <p>
            Группировка по теме, словам и числам. Значимость, горизонт и
            противоречия — предварительные оценки.
          </p>
          {data.groups.map((g) => (
            <details key={g.id}>
              <summary>
                {g.title} · {g.links.length}
              </summary>
              <p>
                №{g.id} · {g.topic} · {g.first} · {time(g.release)} ·{" "}
                {g.links.length === 1
                  ? "Единичная публикация"
                  : "Повторов: " + (g.links.length - 1)}{" "}
                · значимость {g.importance || "—"} · горизонт {g.horizon || "—"}{" "}
                {g.conflict && " · возможное противоречие с №" + g.conflict}
              </p>
              {g.links.map((l, i) => (
                <a key={i} href={l.url} target="_blank" rel="noreferrer">
                  {l.source} · {time(l.date)}
                </a>
              ))}
            </details>
          ))}
        </>
      )}
    </details>
  );
}

export function Flow({ api, symbol }) {
  const [result, R] = useState(),
    [message, M] = useState("");
  async function get(analyst = false) {
    M("Загрузка…");
    R(null);
    try {
      R(await api("tape/" + symbol + (analyst ? "/analyst" : ""), {}));
      M("");
    } catch (e) {
      M(e.message);
    }
  }
  return (
    <details className="lab dataBlock">
      <summary>Smart Money · стакан, сделки и аномалии</summary>
      <p>
        Срез по запросу. Дисбаланс десяти уровней стакана, сделки за 30 минут и
        завершённые 15-минутные свечи. Крупные сделки от 95-го процентиля объёма
        при выборке от 20 сделок. Личность и намерения участников неизвестны.
      </p>
      <button disabled={message === "Загрузка…"} onClick={() => get()}>
        Получить срез {symbol}
      </button>
      <button disabled={message === "Загрузка…"} onClick={() => get(true)}>
        Новый срез и анализ через OpenRouter
      </button>
      <p role="status">{message}</p>
      {result && (
        <>
          <p>
            Запрошено {time(result.asof)} UTC · {result.warnings.join(" · ")}
          </p>
          {result.analysis && (
            <article>
              <h3>Аналитик Smart Money</h3>
              <p>{result.analysis.facts}</p>
              <p>{result.analysis.hypothesis}</p>
              <p>{result.analysis.limits}</p>
            </article>
          )}
          <details>
            <summary>Уровни стакана</summary>
            <Grid
              rows={result.depth?.map((r) => ({
                ...r,
                side: r.side === "bids" ? "Покупка" : "Продажа",
              }))}
              cols={{ side: "Сторона", price: "Цена", lots: "Лотов" }}
            />
          </details>
          <div className="labgrid health">
            {[
              ["Покупка, лотов", result.buy],
              ["Продажа, лотов", result.sell],
              ["Дисбаланс, %", result.imbalance],
              ["Сделок", result.trades],
              ["Порог, лотов", result.threshold],
            ].map(([k, v]) => (
              <div key={k}>
                <small>{k}</small>
                <b>{show(v)}</b>
              </div>
            ))}
          </div>
          {(result.interest!=null || /PERPA$/i.test(symbol)) && (
            <p>
              Открытый интерес {result.contract} · {show(result.interest)} · {time(result.interestTime)} МСК · изменение{" "}
              {show(result.delta)}{" "}
              {result.previous && "с " + time(result.previous) + " МСК"}
            </p>
          )}
          <Grid
            rows={result.large.map((r) => ({
              ...r,
              time: r.time.slice(11, 19),
              side: r.side.replace("TRADE_DIRECTION_", ""),
            }))}
            cols={{
              time: "Время UTC",
              price: "Цена",
              lots: "Лотов",
              side: "Сторона",
            }}
          />
          <h3>Аномалии</h3>
          <p>
            Возможное поглощение — объём от 2× среднего за 20 свечей при
            изменении до 0,15%. Расхождение — разные знаки изменения цены и
            разницы объёмов покупок и продаж за 5 баров, если данные доступны.
          </p>
          <Grid
            rows={result.signals.map((r) => ({ ...r, time: time(r.time) }))}
            cols={{
              time: "Свеча UTC",
              volume: "Объём ×",
              move: "Изменение, %",
              delta: "Δ объёма", signal: "Признаки",
            }}
          />
        </>
      )}
    </details>
  );
}

export function Studies({ api, rule, run, operator }) {
  const [archive, A] = useState(),
    [key, K] = useState(0);
  const study = archive?.[key];
  return (
    <details className="dataBlock">
      <summary
        onClick={() => {
          if (!archive) run(async () => A(await api("studies")));
        }}
      >
        Автопроверка гипотез · архив
      </summary>
      <p>
        12 вариантов LONG / SHORT с объёмом от 1, 1,5 или 2×, с Z от 2 или без
        новостей. Остальные параметры берутся из формы ниже. Минимум 24 даты
        наблюдений. Сначала 50% дат, затем два следующих окна по 1/6, последняя
        шестая часть — контроль. Открытые позиции между окнами не переносятся.
      </p>
      <button hidden={!operator}
        onClick={() =>
          run(async () => {
            A(await api("studies", rule));
            K(0);
          })
        }
      >
        Проверить 12 вариантов
      </button>
      {archive?.length > 0 && (
        <>
          <label>
            Архив
            <select value={key} onChange={(e) => K(+e.target.value)}>
              {archive.map((s, i) => (
                <option key={s.id} value={i}>
                  {time(s.created)} · {s.days} дат
                </option>
              ))}
            </select>
          </label>
          <p>
            В окнах показано среднее за сделку после расходов. Для наблюдения
            нужны положительные средние, минимум 10 контрольных сделок и
            односторонний знаковый тест с поправкой Бонферрони по 12 вариантам,
            p &lt; 0,05. Повторные запуски на тех же датах не дают независимой
            проверки. Виртуальная проверка на новых снимках начинается со
            следующего дня и обновляется при повторном запуске.
          </p>
          <Grid
            rows={study.rows}
            cols={{
              side: "Сторона",
              z: "Порог Z",
              volume: "Объём ×",
              fit: "Обучение, %",
              first: "Окно 1, %",
              second: "Окно 2, %",
              test: "Контроль, %",
              n: "N",
              adjusted: "p × 12",
              status: "Решение",
              checked: "Новых сделок",
              forward: "Итог наблюдения, %",
            }}
          />
          <details>
            <summary>Параметры первого варианта</summary>
            <pre>{JSON.stringify(study.rows[0].rule, null, 2)}</pre>
          </details>
        </>
      )}
      {archive?.length === 0 && <p>Нет сохранённых проверок.</p>}
    </details>
  );
}

export function Simulator({ api, run }) {
  const [options, O] = useState([]),
    [symbol, S] = useState(""),
    [bars, B] = useState([]),
    [result, R] = useState();
  const instrument = options.find((r) => r.symbol === symbol);
  async function load() {
    const u = await api("universe");
    if (u.warning) throw Error(u.warning);
    O(
      u.rows.filter(
        (r) =>
          r.group === "Неоакции" &&
          r.currency === "rub" &&
          r.cost > 0 &&
          r.step > 0,
      ),
    );
  }
  async function choose(s) {
    S(s);
    B([]);
    R(null);
    if (s) B((await api("chart/" + s)).bars);
  }
  function calculate(e) {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget));
    const a = bars[+form.a],
      b = bars[+form.b];
    if (!a || !b || a.day >= b.day) {
      R("Выход должен быть позже входа");
      return;
    }
    const ticks = Math.round((b.close - a.open) / instrument.step);
    const gross =
      ticks *
      Number(form.cost) *
      Number(form.qty) *
      (form.side === "LONG" ? 1 : -1);
    const net = gross - Number(form.fees) + Number(form.funding);
    R(
      "Вход " +
        show(a.open) +
        " → выход " +
        show(b.close) +
        " · " +
        ticks +
        " шагов · до расходов " +
        show(gross) +
        " ₽ · результат " +
        show(net) +
        " ₽",
    );
  }
  return (
    <details className="dataBlock">
      <summary
        onClick={() => {
          if (!options.length) run(load);
        }}
      >
        Симулятор неоакций · SPBDMFUT
      </summary>
      <p>
        Вход на открытии, выход на закрытии выбранных сессий. Укажите рублёвую
        стоимость шага на дату расчёта и суммарные расходы для всей позиции. По
        умолчанию используется текущая спецификация. Историческую переоценку,
        маржинальные требования и принудительное закрытие модель автоматически
        не учитывает.
      </p>
      <label>
        Контракт
        <select
          value={symbol}
          onChange={(e) => run(() => choose(e.target.value))}
        >
          <option value="">Выберите неоакцию</option>
          {options.map((x) => (
            <option key={x.symbol} value={x.symbol}>
              {x.symbol} · {x.name}
            </option>
          ))}
        </select>
      </label>
      {instrument && bars.length > 1 && (
        <form key={symbol} onSubmit={calculate} onChange={() => R(null)}>
          <p>
            Шаг цены · {show(instrument.step)} п. · текущая стоимость{" "}
            {show(instrument.cost)} ₽
          </p>
          <div className="labgrid">
            <label>
              Сторона
              <select name="side">
                <option>LONG</option>
                <option>SHORT</option>
              </select>
            </label>
            {["a", "b"].map((k, i) => (
              <label key={k}>
                {i ? "Выход" : "Вход"}
                <select
                  name={k}
                  defaultValue={
                    i ? bars.length - 1 : Math.max(0, bars.length - 8)
                  }
                >
                  {bars.map((b, j) => (
                    <option key={b.day} value={j}>
                      {b.day}
                    </option>
                  ))}
                </select>
              </label>
            ))}
            {Object.entries({
              qty: ["Контрактов", 1],
              cost: ["Стоимость шага, ₽", instrument.cost],
              fees: ["Комиссии, ₽", 0],
              funding: ["Фандинг и поправки, ₽ со знаком", 0],
            }).map(([key, [title, value]]) => (
              <label key={key}>
                {title}
                <input
                  type="number"
                  required
                  name={key}
                  min={
                    key === "funding"
                      ? undefined
                      : key === "qty"
                        ? 1
                        : key === "cost"
                          ? 0.000000001
                          : 0
                  }
                  step={key === "qty" ? 1 : "any"}
                  defaultValue={value}
                />
              </label>
            ))}
          </div>
          <button>Рассчитать</button>
          <p role="status">{result}</p>
        </form>
      )}
      {instrument && bars.length < 2 && (
        <p>Недостаточно завершённых сессий для расчёта.</p>
      )}
    </details>
  );
}
