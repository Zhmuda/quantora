/** @jsx ui */
import { ui } from "../../i18n.js";
import React, { useState } from "react";
import { Play } from "lucide-react";

const reasons = {
  target: "Цель",
  stop: "Стоп",
  time: "Срок",
  end: "Конец данных",
};
const pct = (x) => (x == null ? "—" : x.toFixed(2).replace(".", ",") + "%");
const past = (n) =>
  new Date(Date.now() - n * 86400000).toISOString().slice(0, 10);
const tone = (x) => (x > 0 ? "positive" : x < 0 ? "negative" : "");
function Curve({ trades }) {
  const values = [100, ...trades.map((t) => t.equity)];
  const low = Math.floor(Math.min(...values)) - 1,
    high = Math.ceil(Math.max(...values)) + 1;
  const y = (x) => 15 + (150 * (high - x)) / (high - low);
  const points = values
    .map((x, i) => [50 + (740 * i) / trades.length, y(x)].join(","))
    .join(" ");
  return (
    <svg
      viewBox="0 0 805 196"
      role="img"
      aria-label="Капитал после каждой сделки, начальное значение 100"
    >
      {[high, 100, low].map((v) => (
        <g key={v}>
          <text x={0} y={y(v) + 4}>
            {v}
          </text>
          <line
            x1="47"
            x2="790"
            y1={y(v)}
            y2={y(v)}
            stroke={v === 100 ? "#9691bd" : "#e4e7f2"}
            strokeDasharray="5 4"
          />
        </g>
      ))}
      <polyline
        points={points}
        fill="none"
        stroke="#604de5"
        strokeLinejoin="round"
        strokeWidth="3"
      />
      <text x="50" y="191">
        Старт
      </text>
      <text x="790" textAnchor="end" y="191">
        Сделок · {trades.length}
      </text>
    </svg>
  );
}
function Results({ data }) {
  const [side, filter] = useState("ALL"),
    [horizon, choose] = useState(30);
  const rows = data.results.filter((r) => r.side === side);
  const selected = rows.find((r) => r.horizon === horizon);
  const [page, turn] = useState(0);
  return (
    <section className="panel">
      <div className="line">
        <h3>
          Результаты · {data.start} — {data.end}
        </h3>
      </div>
      <p>
        {data.symbols.join(" · ")}
        <br />
        Комиссия {data.fee}% и проскальзывание {data.slippage}% за сторону. Заём{" "}
        {data.borrow}% годовых.
      </p>
      {data.excluded.length > 0 && (
        <div role="alert">
          Без достаточной истории или ошибка загрузки —{" "}
          {data.excluded.join(", ")}
        </div>
      )}
      {data.stale.length > 0 && (
        <div role="alert">
          Котировки закончились более чем за 10 дней до конца периода —{" "}
          {data.stale.join(", ")}
        </div>
      )}
      <div className="tabs">
        {["ALL", "LONG", "SHORT"].map((s) => (
          <button
            key={s}
            aria-pressed={side === s}
            onClick={() => {
              filter(s);
              turn(0);
            }}
          >
            {s === "ALL" ? "Оба" : s}
          </button>
        ))}
      </div>
      <p>
        Каждая строка — отдельный прогон. Выберите срок для просмотра сделок.
      </p>
      <div className="bt-scroll">
        <table>
          <thead>
            <tr>
              {[
                "Срок",
                "Сделки",
                "В плюсе",
                "Доходность",
                "Просадка",
                "Цель",
                "Стоп",
                "Срок истёк",
                "Конец данных",
              ].map((t) => (
                <th key={t}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr
                key={r.horizon}
                className={horizon === r.horizon ? "selected" : ""}
                onClick={() => {
                  choose(r.horizon);
                  turn(0);
                }}
              >
                <td>
                  <button>{r.horizon} дн.</button>
                </td>
                <td>{r.count}</td>
                <td>{pct(r.win)}</td>
                <td className={tone(r.net)}>{pct(r.net)}</td>
                <td>{pct(r.drawdown)}</td>
                <td>{r.target}</td>
                <td>{r.stop}</td>
                <td>{r.time}</td>
                <td>{r.end}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>
        Капитал · {horizon} дн. · {side === "ALL" ? "LONG и SHORT" : side}
      </h3>
      <p>
        По закрытым сделкам, старт со 100 единиц. Пропущено входов из-за гэпов
        или отсутствия свечи — {selected.skipped}.
      </p>
      {selected.count > 0 ? (
        <>
          <Curve trades={selected.trades} />
          <div className="bt-scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Тикер",
                    "Сигнал",
                    "Вход",
                    "Выход",
                    "Цена входа",
                    "Цель",
                    "Стоп",
                    "Цена выхода",
                    "Причина",
                    "Итог",
                  ].map((t) => (
                    <th key={t}>{t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {selected.trades.slice(page * 12, page * 12 + 12).map((t) => (
                  <tr key={t.signal}>
                    <td>
                      {t.symbol} · {t.side}
                    </td>
                    <td>{t.signal}</td>
                    <td>{t.opened}</td>
                    <td>{t.closed}</td>
                    {[t.entry, t.target, t.stop, t.exit].map((v, i) => (
                      <td key={i}>{Number(v.toPrecision(7))}</td>
                    ))}
                    <td>{reasons[t.reason]}</td>
                    <td className={tone(t.net)}>{pct(t.net)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="line">
            <button disabled={!page} onClick={() => turn(page - 1)}>
              ← Назад
            </button>
            {page + 1} / {Math.ceil(selected.count / 12)}
            <button
              disabled={(page + 1) * 12 >= selected.count}
              onClick={() => turn(page + 1)}
            >
              Далее →
            </button>
          </div>
        </>
      ) : (
        <p>Нет сделок за выбранный период.</p>
      )}
    </section>
  );
}
export default function Backtest({ api, config }) {
  const [data, set] = useState(null),
    [busy, wait] = useState(false),
    [error, warn] = useState("");
  async function run(e) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.currentTarget));
    const symbols = [
      ...new Set(
        d.symbols
          .toUpperCase()
          .split(/[\s,;]+/)
          .filter(Boolean),
      ),
    ];
    if (!symbols.length || symbols.length > 20) {
      warn("Нужно от 1 до 20 тикеров");
      return;
    }
    wait(true);
    warn("");
    set(null);
    try {
      set(await api("backtest", { ...d, symbols }));
    } catch (e) {
      warn(e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="bt">
      <section className="panel">
        <h3>Как отбор работал в прошлом</h3>
        <p>
          Сравнение пяти горизонтов на дневных свечах T-Invest. Новости, дебаты
          и журнал прогнозов не используются.
        </p>
        <form onSubmit={run}>
          <fieldset disabled={busy}>
            <label>
              Фиксированный список TQBR · до 20 тикеров
              <input
                required
                name="symbols"
                defaultValue="SBER GAZP LKOH YDEX NVTK ROSN T MTSS"
              />
            </label>
            <div className="formgrid">
              <label>
                Начало
                <input
                  name="start"
                  type="date"
                  required
                  defaultValue={past(365)}
                  max={past(2)}
                />
              </label>
              <label>
                Конец · до трёх лет
                <input
                  name="end"
                  type="date"
                  required
                  defaultValue={past(1)}
                  max={past(1)}
                />
              </label>
            </div>
            <div className="formgrid numbers">
              {[
                ["fee", "Комиссия за сторону, %", 0.05],
                ["slippage", "Проскальзывание за сторону, %", 0.05],
                ["borrow", "Заём для SHORT, % годовых", 20],
              ].map(([k, t, v]) => (
                <label key={k}>
                  {t}
                  <input
                    name={k}
                    type="number"
                    min="0"
                    max={k === "borrow" ? 300 : 5}
                    required
                    step="any"
                    defaultValue={v}
                  />
                </label>
              ))}
            </div>
            <p>
              Расходы заданы для примера. Подставьте свои тарифы. Список бумаг
              не воспроизводит состав рынка в прошлом.
            </p>
            <button className="primary" disabled={!config.tinvest}>
              <Play size={16} />
              {busy ? "Считаем 15 вариантов…" : "Запустить бэктест"}
            </button>
          </fieldset>
        </form>
        <details>
          <summary>Как моделируются сделки</summary>
          <p>
            Одна позиция на весь капитал без плеча. Сигнал лидера по закрытию,
            вход на открытии следующей сессии. Если открытие уже за стопом или
            целью, вход пропускается. Повторный сигнал возможен на закрытии дня
            выхода.
          </p>
          <p>
            Если обе границы задеты за день, первым считаем стоп. При гэпе
            действующей позиции выход по открытию. Остальные позиции закрываются
            в конце срока от дня сигнала или на последней свече. В расчёте есть
            реинвестирование. Просадка измеряется между закрытиями сделок.
          </p>
          <p>
            Заём рассчитывается по календарным дням на сумму входа. Дивиденды,
            налоги, лотность, корпоративные действия и фактическая доступность
            шорта отдельно не моделируются.
          </p>
        </details>
        {error && <div role="alert">{error}</div>}
      </section>
      {data && <Results data={data} />}
    </div>
  );
}
