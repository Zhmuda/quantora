/** @jsx ui */
import { ui } from "../../i18n.js";
import { Instruments, Stories, Flow } from "./DataDesk";
import React, { useEffect, useState } from "react";
const date = (x) => x?.slice(0, 16).replace("T", " ");
const money = (x) =>
  x.toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"), { maximumFractionDigits: 2 }) + " ₽";
export default function Desk({ api, tab, operator }) {
  const [data, D] = useState(),
    [cfg, C] = useState(),
    [input, I] = useState(""),
    [symbol, S] = useState(""),
    [days, Y] = useState(14),
    [filter, F] = useState(""),
    [macro, M] = useState(false),
    [busy, B] = useState(false),
    [msg, A] = useState(""),
    [strategies, R] = useState(),
    [books, P] = useState();
  const symbols = [
    ...new Set(
      input
        .toUpperCase()
        .split(/[\s,;]+/)
        .filter(Boolean),
    ),
  ];
  const ticker = symbols.includes(symbol) ? symbol : symbols[0];
  async function run(fn) {
    B(true);
    A("");
    try {
      await fn();
    } catch (e) {
      A(e.message);
    } finally {
      B(false);
    }
  }
  async function load(s = ticker, d = days) {
    const r = await api(
      "events?symbol=" + encodeURIComponent(s) + "&days=" + d,
    );
    D(r);
    S(s);
    F("");
  }
  useEffect(() => {
    run(async () => {
      let r = await api("events");
      C(r.settings);
      I(r.settings.symbols.join(", "));
      await load(r.settings.symbols[0]);
    });
  }, []);
  const articles = (macro ? data?.macro : data?.articles) || [];
  const invalid =
    !symbols.length ||
    symbols.length > 32 ||
    symbols.some((s) => !/^[-A-Z0-9_]{1,20}$/.test(s));
  return (
    <section className="panel desk">
      <div role="status">{busy ? "Получаем данные…" : msg}</div>
      {cfg && (
        <fieldset disabled={busy}>
          {tab !== 2 && (
            <Instruments
              {...{ api, run, symbols }}
              change={(list) => {
                I(list.join(", "));
                R(null);
              }}
            />
          )}
          {tab !== 2 && (
            <div className="line">
              <label>
                До 32 тикеров{" "}
                <input
                  value={input}
                  onChange={(e) => {
                    I(e.target.value);
                    R(null);
                  }}
                />
              </label>
              {invalid ? (
                "Проверьте список"
              ) : tab === 0 ? (
                <>
                  <button hidden={!operator}
                    className="primary"
                    onClick={() =>
                      run(async () => {
                        await api("events/sync", { symbols });
                        await load();
                      })
                    }
                  >
                    Собрать новости
                  </button>
                  <button onClick={() => run(() => load())}>
                    Открыть архив
                  </button>
                </>
              ) : (
                <button
                  className="primary"
                  onClick={() =>
                    run(async () => R(await api("strategies", { symbols })))
                  }
                >
                  Сравнить акции
                </button>
              )}
            </div>
          )}
          {tab === 0 && data && (
            <>
              {symbol && (
                <>
                  <Stories
                    key={symbol + data.articles?.[0]?.id}
                    {...{ api, run, symbol }}
                  />
                  <Flow key={symbol} {...{ api, symbol }} />
                </>
              )}
              <details hidden={!operator}>
                <summary>
                  Мониторинг · {data.settings.enabled ? "включён" : "выключен"}{" "}
                  · {data.settings.symbols.join(", ")}
                </summary>
                <p>
                  Работает при запущенном сервере независимо от паузы
                  эксперимента. Разовый сбор не запускает дебаты или рассылку.
                </p>
                <div className="line">
                  <select
                    aria-label="Интервал"
                    value={cfg.interval}
                    onChange={(e) => C({ ...cfg, interval: +e.target.value })}
                  >
                    {[30, 60, 120, 360].map((n) => (
                      <option value={n} key={n}>
                        {n} мин
                      </option>
                    ))}
                  </select>
                  {Object.entries({
                    enabled: "Автосбор",
                    debates: "Дебаты в OpenRouter",
                    notify: "Сводка в Telegram",
                  }).map(([k, v]) => (
                    <label key={k}>
                      <input
                        type="checkbox"
                        disabled={k === "notify" && !data.notify && !cfg.notify}
                        checked={cfg[k]}
                        onChange={(e) => C({ ...cfg, [k]: e.target.checked })}
                      />
                      {v}
                    </label>
                  ))}
                  <button
                    disabled={invalid}
                    onClick={() =>
                      run(async () => {
                        C(await api("events/settings", { ...cfg, symbols }));
                        await load();
                        A("Настройки сохранены");
                      })
                    }
                  >
                    Сохранить список и настройки
                  </button>
                </div>
                <p>
                  Для новых сообщений о дивидендах, отчётности и корпоративных
                  событиях за 2 часа. При наличии сигнала и свежей цены возможен
                  один запуск в день на 7 дней с двумя раундами. Для уведомлений
                  нужны токен и чат в .env.
                </p>
              </details>
              <p>
                SMART-LAB · NewsAPI {data.newsapi ? "с ключом" : "без ключа"} ·{" "}
                {data.channels.map((x) => "@" + x).join(", ")}
              </p>
              {data.latest && (
                <p>
                  Последний сбор · {date(data.latest.time)} МСК · новых событий
                  для мониторинга {data.latest.events} {data.latest.action}
                  <br />
                  {data.latest.warnings.join(" · ")}
                </p>
              )}
              <div className="line">
                <select
                  aria-label="Тикер"
                  value={macro ? "MACRO" : symbol}
                  onChange={(e) => {
                    const s = e.target.value;
                    M(s === "MACRO");
                    F("");
                    if (s !== "MACRO") run(() => load(s));
                  }}
                >
                  {[...new Set([symbol, ...symbols, "MACRO"])].map((s) => (
                    <option key={s} value={s}>
                      {s === "MACRO" ? "Макроэкономика" : s}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Период"
                  value={days}
                  onChange={(e) => {
                    Y(+e.target.value);
                    run(() => load(symbol, +e.target.value));
                  }}
                >
                  {[3, 14, 90, 365].map((n) => (
                    <option key={n} value={n}>
                      {n} дн.
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Категория"
                  value={filter}
                  onChange={(e) => F(e.target.value)}
                >
                  <option value="">Все категории</option>
                  {[...new Set(articles.map((a) => a.category))].map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
                {!macro && (
                  <button
                    hidden={!operator} disabled={!data.gemini}
                    onClick={() =>
                      run(async () => {
                        await api("events/gemini/" + symbol, {});
                        await load(symbol);
                      })
                    }
                  >
                    Оценить в Gemini · возможна плата
                  </button>
                )}
              </div>
              {!macro && (
                <p>
                  Gemini · до 12 заголовков за 3 дня ·{" "}
                  {data.opinion
                    ? data.opinion.score +
                      " из диапазона −1…+1 · " +
                      date(data.opinion.created) +
                      " · " +
                      data.opinion.reasoning
                    : data.gemini
                      ? "оценки пока нет"
                      : "нет ключа"}
                </p>
              )}
              {!articles.length && (
                <p>
                  В архиве пока пусто. Проверьте тикеры и нажмите «Собрать
                  новости».
                </p>
              )}
              {articles
                .filter((a) => !filter || a.category === filter)
                .map((a) => (
                  <article key={a.id}>
                    <small>
                      {a.category} · {a.source} · {date(a.date)} МСК · получено{" "}
                      {date(a.seen)}
                    </small>
                    <br />
                    <a href={a.url} target="_blank" rel="noreferrer">
                      {a.title}
                    </a>
                  </article>
                ))}
            </>
          )}
          {tab === 1 && (
            <>
              <p>
                Сортировка по изменению цены за месяц. LONG — рост, SHORT —
                снижение, WAIT — нет сигнала. Индикаторы используют завершённые
                свечи.
              </p>
              {strategies && (
                <>
                  <h3>
                    IMOEX за 20 сессий ·{" "}
                    {strategies.index?.direction || "нет данных"}{" "}
                    {strategies.index?.day}
                  </h3>
                  {strategies.rows.map((r) => (
                    <article key={r.symbol}>
                      <b>
                        {r.symbol} · {r.change.toFixed(2)}% ·{" "}
                        {date(r.date)?.slice(0, 10)}
                      </b>
                      <p>
                        {Object.entries(r.votes).map(([k, v]) => (
                          <span key={k} data-side={v}>
                            {k} · {v}
                          </span>
                        ))}{" "}
                        Gemini · {r.sentiment ?? "—"}
                      </p>
                    </article>
                  ))}
                  {strategies.missing.length > 0 && (
                    <p>Недоступны {strategies.missing.join(", ")}</p>
                  )}
                  <p>
                    Отклонение логарифма отношения цен от среднего за 60 общих
                    сессий, в стандартных отклонениях. Положительное значение
                    означает, что первая акция относительно второй выше
                    обычного.
                  </p>
                  {strategies.pairs.map((p) => (
                    <b key={p.pair}>
                      {p.pair} · {p.z} σ · {p.day}{" "}
                    </b>
                  ))}
                </>
              )}
            </>
          )}
          {tab === 2 && (
            <>
              <p>
                По 100 000 ₽ на портфель, 10 000 ₽ на сделку. Используем решения
                экспериментов и свечи со следующей сессии. Баланс учитывает
                только закрытые позиции.
              </p>
              <button
                className="primary"
                onClick={() => run(async () => P(await api("books")))}
              >
                Пересчитать по истории
              </button>
              {books && (
                <>
                  <p>
                    Решений {books.decisions} · по {books.end} · IMOEX{" "}
                    {books.index
                      ? books.index.net.toFixed(2) +
                        "% с " +
                        books.index.start +
                        " по " +
                        books.index.end
                      : "нет сравнения"}
                  </p>
                  {books.missing.length > 0 && (
                    <p>Нет свечей для {books.missing.join(", ")}</p>
                  )}
                  {books.books.map((b) => (
                    <details key={b.name}>
                      <summary>
                        {b.name} · {money(b.balance)} · сделок {b.trades.length}
                      </summary>
                      <p>
                        Занято {money(b.reserved)} · пропущено из-за нехватки
                        средств {b.skipped}
                      </p>
                      {b.trades.map((t, i) => (
                        <p key={i}>
                          {t.opened} · {t.symbol} {t.side} · вход {t.entry} ·{" "}
                          {t.profit == null
                            ? "открыта"
                            : t.closed + " · " + money(t.profit)}
                        </p>
                      ))}
                    </details>
                  ))}
                </>
              )}
            </>
          )}
        </fieldset>
      )}
    </section>
  );
}
