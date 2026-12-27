/** @jsx ui */
import { ui } from "../../i18n.js";
import React, { useState } from "react";
import { Search, ArrowRight, MessagesSquare } from "lucide-react";

export function Horizon({ value, onChange, disabled }) {
  return (
    <label>
      Горизонт прогноза
      <select
        disabled={disabled}
        value={value}
        onChange={(e) => onChange(+e.target.value)}
      >
        {[3, 7, 14, 30, 90].map((n) => (
          <option key={n} value={n}>
            {n} календ. дн.
          </option>
        ))}
      </select>
    </label>
  );
}

export default function Ideas({
  api,
  pick,
  config,
  horizon,
  changeHorizon,
  launch,
  blocked,
  rounds,
  useHistory,
}) {
  const [symbols, edit] = useState("SBER GAZP LKOH YDEX NVTK ROSN T MTSS");
  const [auto, mode] = useState(true),
    [results, set] = useState(null),
    [busy, wait] = useState(false),
    [error, warn] = useState(""),
    [filter, select] = useState("ALL"),
    [limit, choose] = useState(2);
  const rows = results?.horizon === horizon ? results.rows : null;
  async function scan(e) {
    e.preventDefault();
    const list = auto
      ? []
      : [
          ...new Set(
            symbols
              .toUpperCase()
              .split(/[\s,;]+/)
              .filter(Boolean),
          ),
        ];
    if (!auto && (!list.length || list.length > 15)) {
      warn("Введите от 1 до 15 тикеров");
      return;
    }
    wait(true);
    warn("");
    set(null);
    try {
      set({
        horizon,
        rows: await api("ideas", { symbols: list, automatic: auto, horizon }),
      });
    } catch (e) {
      warn(e.message);
    } finally {
      wait(false);
    }
  }
  const filtered = rows?.filter((r) => filter === "ALL" || filter === r.side);
  const best = filtered?.filter((r) => r.score != null).slice(0, limit) || [];
  const count = rounds || 2;
  return (
    <section className="panel scanner">
      <h3>Какие активы изучить</h3>
      <form onSubmit={scan}>
        <label>
          Список активов
          <select
            disabled={busy}
            value={String(auto)}
            onChange={(e) => {
              mode(e.target.value === "true");
              set(null);
            }}
          >
            <option value="true">Мосбиржа · топ-20 по обороту TQBR</option>
            <option value="false">Свой список · до 15 активов</option>
          </select>
        </label>
        {!auto && (
          <label>
            Тикеры
            <input
              disabled={busy}
              value={symbols}
              onChange={(e) => {
                edit(e.target.value);
                set(null);
              }}
            />
          </label>
        )}
        <Horizon value={horizon} onChange={changeHorizon} disabled={busy} />
        <button className="primary" disabled={busy || !config.tinvest}>
          <Search size={17} />
          {busy ? "Собираем котировки…" : "Найти идеи"}
        </button>
      </form>
      <p>
        {auto ? "Оборот последнего доступного среза MOEX ISS. " : ""}Дневные
        свечи и цены из песочницы T-Invest. Поиск не расходует запросы к
        моделям.
      </p>
      {!config.tinvest && <p>Для поиска нужен T_INVEST_SANDBOX_TOKEN.</p>}
      {error && <div role="alert">{error}</div>}
      <details>
        <summary>Как читать рейтинг и уровни</summary>
        <p>
          LONG — цена выше SMA50, SMA50 выше SMA200, изменение за месяц
          положительное, RSI ниже 70. SHORT — обратный тренд и RSI выше 30.
          Доступность займа не проверяется.
        </p>
        <p>
          Для выбранного срока берём примерно {Math.round((5 * horizon) / 7)}{" "}
          торговых сессий. Масштаб движения равен стандартному отклонению
          дневных доходностей за 20 сессий, умноженному на квадратный корень из
          числа сессий.
        </p>
        <p>
          До цели закладываем 1,5 масштаба, до стопа — большее из 0,75 масштаба
          и 1,2 среднего истинного диапазона за 14 сессий. Рейтинг складывается
          из движения за срок в сторону сигнала в единицах масштаба, отношения
          прибыли к риску и четверти относительного объёма, ограниченного 3.
        </p>
        <p>
          Это сценарий без комиссий, дивидендов и проскальзывания. Балл не
          является вероятностью. Стоп не гарантирует цену исполнения. Заявки не
          выставляются.
        </p>
      </details>
      {rows && (
        <>
          <div className="tabs">
            {["ALL", "LONG", "SHORT"].map((k) => (
              <button
                key={k}
                aria-pressed={filter === k}
                onClick={() => select(k)}
              >
                {k === "ALL" ? "Все" : k} ·{" "}
                {rows.filter((r) => k === "ALL" || r.side === k).length}
              </button>
            ))}
          </div>
          {!filtered.length && <p>Подходящих идей в списке нет.</p>}
          {best.length > 0 && (
            <div className="leaders">
              <div className="line">
                <label>
                  Лидеров
                  <select
                    value={limit}
                    onChange={(e) => choose(+e.target.value)}
                  >
                    {[1, 2, 3].map((n) => (
                      <option key={n}>{n}</option>
                    ))}
                  </select>
                </label>
                <b>{best.map((r) => r.symbol + " · " + r.side).join(" / ")}</b>
                <button
                  type="button"
                  className="primary"
                  disabled={!config.ready || blocked || config.user.plan === "free"} title="Pro"
                  onClick={() =>
                    launch({
                      candidates: best.map(({ symbol, side }) => ({
                        symbol,
                        side,
                      })),
                      horizon,
                      rounds: count,
                      use_history: useHistory,
                    })
                  }
                >
                  <MessagesSquare size={17} />
                  Запустить дебаты
                </button>
              </div>
              <p>
                Раундов на тикер — {count}. До{" "}
                {best.length * (6 + 2 * count) * 3} запросов с повторами. Модели
                из «Нового анализа». История ошибок{" "}
                {useHistory ? "включена" : "отключена"}. Снимки с заголовками и
                МСФО будут отправлены OpenRouter, завершённые прогнозы попадут в
                журнал.
              </p>
            </div>
          )}
          {filtered.map((r, i) => (
            <div className="entry" key={r.symbol}>
              <b>
                {r.score != null ? "#" + (i + 1) + " " : ""}
                {r.symbol}
              </b>
              <strong
                className={
                  r.side === "LONG" ? "up" : r.side === "SHORT" ? "down" : ""
                }
              >
                {{ WAIT: "Нет сигнала", ERROR: "Нет данных" }[r.side] || r.side}
                {r.score != null ? " · " + r.score : ""}
              </strong>
              {r.side !== "ERROR" && (
                <>
                  <span>
                    Цена {r.price} · RSI {r.rsi}
                    <br />
                    Месяц {r.change}% · за период {r.momentum}%<br />
                    {new Date(r.quote_time).toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"))}
                  </span>
                  {r.score != null && (
                    <span>
                      Цель {r.target} · +{r.reward_pct}%<br />
                      Стоп {r.stop} · −{r.risk_pct}%<br />
                      <b>Риск / прибыль 1 : {r.ratio}</b>
                    </span>
                  )}
                  {r.turnover != null && (
                    <span>
                      {(r.turnover / 1e6).toFixed(1)} млн ₽<br />
                      {r.asof}
                    </span>
                  )}
                  <button onClick={() => pick(r.symbol)}>
                    К анализу <ArrowRight size={16} />
                  </button>
                </>
              )}
            </div>
          ))}
        </>
      )}
    </section>
  );
}
