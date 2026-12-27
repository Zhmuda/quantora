/** @jsx ui */
import { ui } from "../../i18n.js";
import React, { useState } from "react";
import { Grid } from "../news/DataDesk";

export function context(d) {
  const r = d?.report;
  if (!r) return "";
  return [
    "SMART-LAB · МСФО · " + d.report_url + " · получено " + (r.checked || d.fetched),
    "Год " +
      r.year +
      " к " +
      (r.year - 1) +
      " · отчёт " +
      (r.annual_date || "без даты"),
    r.income != null &&
      (r.bank ? "Чистый операционный доход" : "Выручка") +
        " за " +
        r.year +
        " год " +
        r.income +
        " млрд " +
        r.annual_currency,
    "Последние 12 месяцев (LTM) · отчёт " + (r.ltm_date || "без даты"),
    r.profit != null &&
      "Чистая прибыль LTM " + r.profit + " млрд " + r.currency,
    r.peers &&
      "P/E сектора — медиана положительных P/E LTM по МСФО без эмитента (" +
        r.peers +
        " компаний)",
    d.values.debt_to_equity != null &&
      "Долг к капиталу рассчитан как долг / чистые активы LTM",
  ]
    .filter(Boolean)
    .join(". ");
}
export function headline(n) {
  return (
    (n.source || "SMART-LAB") + " · " + n.date + " · " + n.title + " · " + n.url
  );
}
function AnnualReports({ api, symbol, bank }) {
  const [history, setHistory] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  async function load() {
    setLoading(true);
    setError(false);
    try {
      setHistory(await api("issuers/" + encodeURIComponent(symbol)));
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }
  if (!history) return (
    <>
      <button type="button" disabled={loading} onClick={load}>Показать историю МСФО</button>
      {error && <p role="alert">Не удалось загрузить историю</p>}
    </>
  );
  const latest = history.reports.filter((row, i, all) => row.year !== all[i - 1]?.year);
  return (
    <details open>
      <summary>{history.name} · <span>Годовые показатели</span></summary>
      <small>Денежные суммы в миллиардах единиц валюты отчёта</small>
      <Grid
        rows={latest.map(({ year, metrics }) => ({ year: String(year), ...metrics }))}
        cols={{
          year: "Год", currency: "Валюта",
          ...(bank ? { net_operating_income: "Чистый операционный доход", capital: "Капитал" }
            : { revenue: "Выручка", ebitda: "EBITDA", net_debt: "Чистый долг", fcf: "FCF" }),
          net_income: "Чистая прибыль", roe: "ROE, %", p_e: "P/E",
        }}
      />
    </details>
  );
}

export function Research({ api, data, values, edit }) {
  if (!data) return null;
  const r = data.report;
  const lines = (values.news_items || "").split("\n");
  return (
    <section className="research">
      <div className="line">
        <b>
          {/PERPA$/i.test(data.symbol)
            ? "Новости базового актива"
            : "Новости и МСФО"}{" "}
          · {data.symbol.replace(/PERPA$/i, "perpA")}
        </b>
        <small>{data.fetched}</small>
      </div>
      {data.warnings.map((w) => (
        <p key={w}>{w}</p>
      ))}
      {r && (
        <>
          <div className="metrics">
            <span>
              P/E за 12 мес.<b>{data.values.pe ?? "—"}</b>
            </span>
            <span>
              Медиана сектора<b>{data.values.sector_pe ?? "—"}</b>
            </span>
            <span>
              {r.bank ? "Рост опер. дохода" : "Рост выручки"}
              <b>
                {data.values.operating_income_growth_pct ??
                  data.values.revenue_growth_pct ??
                  "—"}{" "}
                %
              </b>
            </span>
          </div>
          <p>{context(data).split((r.checked || data.fetched) + ". ")[1]}</p>
          {r.checked && (
            <>
              <small>МСФО получено · {new Date(r.checked).toLocaleString(document.documentElement.lang)}</small>
              <AnnualReports key={data.symbol + r.checked} api={api} symbol={data.symbol} bank={r.bank} />
            </>
          )}
          <div className="line">
            <a href={data.report_url} target="_blank" rel="noreferrer">
              Таблица МСФО ↗
            </a>
            {r.sector_path && (
              <a
                target="_blank"
                rel="noreferrer"
                href={"https://smart-lab.ru" + r.sector_path}
              >
                Сравнение по сектору ↗
              </a>
            )}
          </div>
        </>
      )}
      {data.news.length > 0 && (
        <>
          <div className="line">
            <b>Заголовки за 14 дней</b>
            {data.news_url && (
              <a target="_blank" rel="noreferrer" href={data.news_url}>
                Лента ↗
              </a>
            )}
          </div>
          <p>
            Снимите отметку с нерелевантных публикаций. Агент получит выбранные
            заголовки и ссылки, без текста статей.
          </p>
          {data.news.map((n) => (
            <div className="headline" key={n.url}>
              <input
                aria-label={n.title}
                type="checkbox"
                checked={lines.includes(headline(n))}
                onChange={(e) =>
                  edit(
                    "news_items",
                    (e.target.checked
                      ? [...lines, headline(n)]
                      : lines.filter((l) => l !== headline(n))
                    )
                      .filter(Boolean)
                      .join("\n"),
                  )
                }
              />
              <a href={n.url} target="_blank" rel="noreferrer">
                <small>{n.date}</small>
                {n.title}
              </a>
            </div>
          ))}
        </>
      )}
    </section>
  );
}
