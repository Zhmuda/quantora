/** @jsx ui */
import { ui } from "../../i18n.js";
import React, { useState, useEffect } from "react";
import { Play, Plus, X, Copy, ArrowRight } from "lucide-react";
import { Horizon } from "./Ideas";

const storage = "trade.experiment.draft";
const empty = { name: "", horizon: 7, rounds: 2, picks: [], use_history: true };
function draft() {
  try {
    const d = JSON.parse(localStorage.getItem(storage));
    if (Array.isArray(d?.picks)) return { ...empty, ...d };
  } catch {}
  return empty;
}
const active = (i) => ["queued", "scan", "debate"].includes(i.state);
const price = (v) =>
  Number(v.toPrecision(6)).toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"), {
    maximumSignificantDigits: 6,
  });
export default function Manual({ api, show, states, status, config }) {
  const [form, set] = useState(draft),
    [text, type] = useState(""),
    [choices, list] = useState([]),
    [runs, load] = useState([]),
    [error, warn] = useState(""),
    [network, alert] = useState(""),
    [busy, wait] = useState(false),
    [version, refresh] = useState(0);
  useEffect(() => {
    api("experiments/symbols")
      .then(list)
      .catch(() => list([]));
  }, []);
  useEffect(() => {
    let stop = false,
      timer;
    async function poll() {
      let delay = 12000;
      try {
        const data = await api("experiments");
        if (!stop) {
          load(data);
          alert("");
          if (data.some((r) => r.items.some(active))) delay = 3000;
        }
      } catch (e) {
        if (!stop) alert(e.message);
      }
      if (!stop) timer = setTimeout(poll, delay);
    }
    poll();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [version]);
  const running = runs.some((r) => r.items.some(active));
  function edit(changes) {
    const next = { ...form, ...changes };
    set(next);
    warn("");
    try {
      localStorage.setItem(storage, JSON.stringify(next));
    } catch {}
  }
  const query = text.trim().toUpperCase();
  const matches = choices
    .filter(
      (x) =>
        query &&
        (x.symbol.includes(query) || x.name.toUpperCase().includes(query)),
    )
    .slice(0, 6);
  function add(value) {
    const symbols = [
      ...new Set(
        value
          .trim()
          .toUpperCase()
          .split(/[\s,;]+/)
          .filter(Boolean),
      ),
    ];
    if (!symbols.length || symbols.some((s) => !/^[A-Z0-9_-]{1,20}$/.test(s)))
      return warn("Введите тикеры или выберите компанию из подсказок.");
    const fresh = symbols.filter(
      (s) => !form.picks.some((p) => p.symbol === s),
    );
    if (!fresh.length) return warn("Эти акции уже добавлены.");
    if (form.picks.length + fresh.length > 10)
      return warn("В одном запуске можно проверить до 10 акций.");
    edit({
      picks: [
        ...form.picks,
        ...fresh.map((symbol) => ({ symbol, side: "AUTO" })),
      ],
    });
    type("");
  }
  async function launch() {
    if (query)
      return warn(
        "Сначала добавьте введённые акции или очистите строку поиска.",
      );
    wait(true);
    warn("");
    try {
      let models = config.defaults;
      try {
        models = JSON.parse(localStorage.getItem("trade.models")) || models;
      } catch {}
      await api("experiments", { ...form, models });
      refresh((v) => v + 1);
      load(await api("experiments"));
    } catch (e) {
      warn(e.message);
    } finally {
      wait(false);
    }
  }
  function repeat(r) {
    edit({
      name: r.name,
      horizon: r.horizon,
      rounds: r.rounds,
      picks: r.items.map((i) => ({ symbol: i.symbol, side: i.requested })),
    });
    type("");
    window.scrollTo(0, 0);
  }
  return (
    <div className="manual">
      <section className="panel">
        <h3>Новая виртуальная сделка</h3>
        <p>
          Разовый запуск по выбранным акциям. Автоматическое наблюдение остаётся
          в прежнем режиме. Заявки брокеру не отправляются.
        </p>
        <fieldset disabled={busy}>
          <div className="formgrid numbers">
            <label>
              Название
              <input
                maxLength={80}
                value={form.name}
                placeholder="Например, банки"
                onChange={(e) => edit({ name: e.target.value })}
              />
            </label>
            <Horizon
              value={form.horizon}
              onChange={(horizon) => edit({ horizon })}
            />
            <label>
              Раунды дебатов
              <select
                value={form.rounds}
                onChange={(e) => edit({ rounds: +e.target.value })}
              >
                {[1, 2, 3].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
          </div>
          <form
            className="add-stock"
            onSubmit={(e) => {
              e.preventDefault();
              add(text);
            }}
          >
            <label>
              Акции Мосбиржи · {form.picks.length} из 10
              <input
                value={text}
                onChange={(e) => {
                  type(e.target.value);
                  warn("");
                }}
                placeholder="Название или тикеры SBER, GAZP, LKOH"
              />
            </label>
            <button className="primary" disabled={!query}>
              <Plus size={17} />
              Добавить
            </button>
          </form>
          <div className="suggestions">
            {matches.map((x) => (
              <button key={x.symbol} onClick={() => add(x.symbol)}>
                {x.symbol} · {x.name}
              </button>
            ))}
          </div>
          {form.picks.map((p) => (
            <div className="pick" key={p.symbol}>
              <b>{p.symbol}</b>
              <small>{choices.find((c) => c.symbol === p.symbol)?.name}</small>
              <select
                aria-label={"Направление " + p.symbol}
                value={p.side}
                onChange={(e) =>
                  edit({
                    picks: form.picks.map((v) =>
                      v === p ? { ...v, side: e.target.value } : v,
                    ),
                  })
                }
              >
                <option value="AUTO">Авто</option>
                <option>LONG</option>
                <option>SHORT</option>
              </select>
              <button
                aria-label={"Удалить " + p.symbol}
                onClick={() =>
                  edit({ picks: form.picks.filter((v) => v !== p) })
                }
              >
                <X size={18} />
              </button>
            </div>
          ))}
          <p>
            В режиме «Авто» скринер пропустит акцию без сигнала. Выберите LONG
            или SHORT, чтобы проверить своё направление. Каждый тикер проходит
            анализ отдельно, по очереди.
          </p>
          <label className="history-choice">
            <input
              type="checkbox"
              checked={form.use_history}
              onChange={(e) => edit({ use_history: e.target.checked })}
            />
            Учитывать статистику ошибок агентов
          </label>
          <p>
            Снимки, заголовки и показатели МСФО передаются в OpenRouter.
            Используются модели из «Нового анализа». Этапов до повторов —{" "}
            {form.picks.length * (6 + 2 * form.rounds)}.
          </p>
          {(!config.ready || !config.tinvest) && (
            <p>Для запуска нужны ключи T-Invest и OpenRouter.</p>
          )}
          {(error || network) && <div role="alert">{error || network}</div>}
          <button
            className="primary"
            disabled={
              running || !form.picks.length || !config.ready || !config.tinvest
            }
            onClick={launch}
          >
            <Play size={16} />
            {running
              ? "Эксперимент выполняется"
              : busy
                ? "Запуск…"
                : "Запустить эксперимент"}
          </button>
        </fieldset>
      </section>
      <h3>Мои эксперименты</h3>
      {!runs.length && (
        <section className="panel">
          Здесь появятся ваши запуски и результаты по каждой акции.
        </section>
      )}
      {runs.map((r) => (
        <section className="panel" key={r.id}>
          <div className="line">
            <h3>
              №{r.id} · {r.name || r.items.map((i) => i.symbol).join(", ")}
            </h3>
            <button onClick={() => repeat(r)}>
              <Copy size={16} />
              Взять за основу
            </button>
          </div>
          <p>
            {new Date(r.created).toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"))} · {r.horizon} дн. ·
            раундов {r.rounds} · обработано{" "}
            {r.items.filter((i) => !active(i)).length} из {r.items.length}
          </p>
          {r.items.map((i) => (
            <div key={i.id} className="paper-row">
              <div className="line">
                <b>
                  {i.symbol} · {i.candidate?.side || i.requested}
                </b>
                <span>
                  {i.state === "queued" ? "В очереди" : states[i.state]}
                </span>
              </div>
              {i.candidate && (
                <p>
                  Цена {price(i.candidate.price)} · цель{" "}
                  {price(i.candidate.target)} · стоп {price(i.candidate.stop)} ·
                  котировка{" "}
                  {new Date(i.candidate.quote_time).toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"))}
                </p>
              )}
              {i.message && <p>{status(i.message)}</p>}
              {i.signal && (
                <button
                  onClick={() =>
                    api("experiments/items/" + i.id)
                      .then(show)
                      .catch((e) => warn(e.message))
                  }
                >
                  {i.signal} · {i.confirmed ? "Подтверждено" : "Пропуск"} ·
                  Отчёт <ArrowRight size={16} />
                </button>
              )}
              {i.outcome?.entry != null && (
                <p>
                  Вход {i.outcome.opened} · {price(i.outcome.entry)}
                </p>
              )}
              {i.outcome?.net != null && (
                <p>
                  Закрытие {i.outcome.closed} · гипотеза{" "}
                  {i.outcome.net.toFixed(2)}% · с агентами{" "}
                  {i.confirmed ? i.outcome.net.toFixed(2) : 0}%
                </p>
              )}
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
