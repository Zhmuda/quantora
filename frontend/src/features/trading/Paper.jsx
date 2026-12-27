/** @jsx ui */
import { ui } from "../../i18n.js";
import Manual from "./Manual";
import React, { useState, useEffect } from "react";
import { Pause, Play, ArrowRight, Radio } from "lucide-react";

const price = (n) =>
  Number(n.toPrecision(6)).toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"), {
    maximumSignificantDigits: 6,
  });
const steps = {
  technical: "Технический анализ",
  news: "Анализ новостей",
  fundamental: "Анализ отчётности",
  critic: "Критик",
  bull: "Аргументы за рост",
  bear: "Аргументы за снижение",
  risk: "Оценка риска",
  coordinator: "Координатор",
};
function status(message) {
  const [role, attempt, state] = message.split(" · ");
  return steps[role]
    ? [
        steps[role],
        attempt,
        { done: "готово", retry: "повтор", running: "ожидание ответа" }[state],
      ].join(" · ")
    : message;
}
const pct = (v) =>
  v == null ? "—" : (v > 0 ? "+" : "") + v.toFixed(2).replace(".", ",") + "%";
const states = {
  scan: "Отбор",
  debate: "Анализ",
  error: "Ошибка",
  empty: "Без идеи",
  unavailable: "Нет данных",
  paused: "Пауза",
  pending: "Ожидаем свечу",
  open: "Открыта",
  gap: "Пропущен вход",
  closed: "Закрыта",
};
const reasons = { time: "Срок", target: "Цель", stop: "Стоп" };
const strategies = {
  trend: "Тренд",
  reversion: "Возврат к среднему",
  breakout: "Пробой",
};
function Study({ api }) {
  const [d, set] = useState(),
    [error, warn] = useState("");
  useEffect(() => {
    api("walkforward")
      .then(set)
      .catch((e) => warn(e.message));
  }, []);
  if (!d) return <p>{error || "Загрузка исследования…"}</p>;
  return (
    <section className="panel">
      <h3>Проверка на следующих периодах</h3>
      <p>
        {d.start} — {d.end} · {d.symbols.join(" · ")}
      </p>
      <p>
        На предыдущих 365 днях сравниваем {d.variants} комбинаций стратегии,
        направления IMOEX, объёма и ширины уровней. Из вариантов с 10 сделками и
        более выбираем максимальную доходность за вычетом просадки. Проверяем
        выбранный вариант на следующем отрезке в 91 день или на остатке периода.
        Горизонт — 7 дней.
      </p>
      <div className="metrics">
        <span>
          Выбранные правила<b>{pct(d.net)}</b>
        </span>
        <span>
          Базовый тренд<b>{pct(d.baseline)}</b>
        </span>
        <span>
          Сделок вне подбора
          <b>{d.folds.reduce((s, f) => s + f.test.count, 0)}</b>
        </span>
      </div>
      <p>
        Это моделирование на истории с реинвестированием. Состав бумаг
        фиксирован. Текущий эксперимент с агентами не подстраивается под эти
        результаты.
      </p>
      <div className="bt-scroll">
        <table>
          <thead>
            <tr>
              {[
                "Проверка",
                "Правило",
                "Фильтры",
                "Уровни",
                "Сделки",
                "Результат",
                "База",
              ].map((x) => (
                <th key={x}>{x}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {d.folds.map((f) => (
              <tr key={f.start}>
                <td>
                  {f.start} — {f.end}
                </td>
                <td>{strategies[f.rule[0]]}</td>
                <td>
                  {[f.rule[1] && "IMOEX", f.rule[2] && "Объём"]
                    .filter(Boolean)
                    .join(" + ") || "—"}
                </td>
                <td>×{f.rule[3]}</td>
                <td>{f.test.count}</td>
                <td className={f.test.net > 0 ? "positive" : "negative"}>
                  {pct(f.test.net)}
                </td>
                <td>{pct(f.base.net)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
export default function Paper({ api, show, config }) {
  const [data, set] = useState(),
    [error, warn] = useState(""),
    [busy, wait] = useState(false),
    [study, view] = useState(config?.user.plan === "admin" ? "manual" : "auto");
  useEffect(() => {
    let active = true;
    async function poll() {
      try {
        const result = await api("paper");
        if (active) {
          set(result);
          warn("");
        }
      } catch (e) {
        if (active) warn(e.message);
      }
    }
    poll();
    const timer = setInterval(poll, 15000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);
  async function change() {
    wait(true);
    try {
      set(await api("paper", { enabled: !data.plan?.enabled }));
    } catch (e) {
      warn(e.message);
    } finally {
      wait(false);
    }
  }
  const plan = data?.plan,
    finished = plan && data.today >= plan.until;
  return (
    <div className="bt paper">
      <div className="tabs">
        <button hidden={config?.user.plan !== "admin"}
          aria-pressed={study === "manual"}
          onClick={() => view("manual")}
        >
          Мои эксперименты
        </button>
        <button aria-pressed={study === "auto"} onClick={() => view("auto")}>
          Наблюдение
        </button>
        <button aria-pressed={study === "study"} onClick={() => view("study")}>
          Исследование на истории
        </button>
      </div>
      {error && <div role="alert">{error}</div>}
      {study === "manual" ? (
        config && <Manual {...{ api, show, states, status, config }} />
      ) : study === "study" ? (
        <Study api={api} />
      ) : !data ? (
        <p>Загрузка…</p>
      ) : (
        <>
          <section className="panel">
            <div className="line">
              <h3>
                <Radio size={22} />
                Бумажный эксперимент
              </h3>
              <button hidden={config?.user.plan !== "admin"} disabled={busy} onClick={change}>
                {plan?.enabled ? (
                  <>
                    <Pause size={16} />
                    Пауза
                  </>
                ) : (
                  <>
                    <Play size={16} />
                    {plan ? "Продолжить" : "Начать на полгода"}
                  </>
                )}
              </button>
            </div>
            <b>
              {!plan
                ? "Ещё не запущен"
                : !plan.enabled
                  ? "На паузе"
                  : finished
                    ? "Приём идей завершён"
                    : "Наблюдение включено"}
            </b>
            {plan && (
              <p>
                С {plan.start} до {plan.until} · проверка сервера{" "}
                {plan.checked
                  ? new Date(plan.checked).toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"))
                  : "ожидается"}
              </p>
            )}
            <p>
              Ежедневно с 14:00 до 19:00 МСК при работающем сервере. Одна идея
              из лидеров TQBR, два раунда дебатов и 7 дней наблюдения. Реальных
              ордеров нет. Пауза останавливает новые запуски и проверку
              результатов, но не прерывает текущие запросы.
            </p>
            <div className="metrics">
              <span>
                Завершённых пар<b>{data.pairs}</b>
              </span>
              <span>
                Скринер · среднее<b>{pct(data.baseline)}</b>
              </span>
              <span>
                С фильтром агентов<b>{pct(data.agents)}</b>
              </span>
              <span>
                Разница
                <b>
                  {data.pairs
                    ? (data.agents - data.baseline).toFixed(2) + " п. п."
                    : "—"}
                </b>
              </span>
            </div>
            <details>
              <summary>Как сравниваются идеи</summary>
              <p>
                Скринер входит по открытию следующей доступной сессии. Агенты
                принимают ту же сделку при совпадении BUY с LONG или SELL с
                SHORT. Иначе в этом варианте результат равен нулю. Сбои и
                открытие за пределами уровней не попадают в среднее. Позиции
                могут пересекаться. Это среднее на идею, а не доходность счёта.
              </p>
              <p>
                Выход по цели, стопу или закрытию по сроку. При спорной свече
                приоритет у стопа. Комиссия и проскальзывание по 0,05% за
                сторону, заём 20% годовых. Дивиденды и доступность займа не
                учтены. Свечи проверяются после окончания дня. Данные и
                заголовки уходят в OpenRouter. Модели по умолчанию, без платных
                запросов.
              </p>
            </details>
          </section>
          <section className="panel">
            <div className="line">
              <h3>Журнал наблюдений</h3>
            </div>
            <p>
              Решений {data.items.filter((i) => i.signal).length} · одобрено{" "}
              {data.accepted} · без данных или со сбоем{" "}
              {
                data.items.filter((i) =>
                  ["error", "unavailable"].includes(i.state),
                ).length
              }
            </p>
            {!data.items.length && (
              <p>
                Пока нет записей. Первый отбор начнётся в ближайшее окно работы.
              </p>
            )}
            {data.items.map((i) => (
              <div className="paper-row" key={i.day}>
                <div className="line">
                  <b>
                    {i.day} · {i.candidate?.symbol} {i.candidate?.side}
                  </b>
                  <span>{states[i.state]}</span>
                </div>
                {i.candidate && (
                  <p>
                    Скринер · цена {price(i.candidate.price)} · цель{" "}
                    {price(i.candidate.target)} · стоп {price(i.candidate.stop)}{" "}
                    · риск / прибыль 1 : {i.candidate.ratio}
                  </p>
                )}
                {i.message && <p>{status(i.message)}</p>}
                {i.decided && (
                  <p>
                    Решение зафиксировано{" "}
                    {new Date(i.decided).toLocaleString((document.documentElement.lang === "en" ? "en-US" : "ru-RU"))}
                  </p>
                )}
                {i.outcome && (
                  <p>
                    {i.outcome.opened}{" "}
                    {i.outcome.entry != null && price(i.outcome.entry)}{" "}
                    {i.outcome.closed &&
                      " → " +
                        i.outcome.closed +
                        " · " +
                        reasons[i.outcome.reason] +
                        " · " +
                        "скринер " +
                        pct(i.outcome.net) +
                        " · с агентами " +
                        pct(i.confirmed ? i.outcome.net : 0)}
                  </p>
                )}
                {i.signal && (
                  <button
                    onClick={() =>
                      api("paper/" + i.day)
                        .then((d) => show(d.report))
                        .catch((e) => warn(e.message))
                    }
                  >
                    Агенты · {i.signal} · {i.confirmed ? "вход" : "пропуск"}{" "}
                    <ArrowRight size={16} />
                  </button>
                )}
              </div>
            ))}
          </section>
        </>
      )}
    </div>
  );
}
