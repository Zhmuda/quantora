/** @jsx ui */
import { ui } from "../../i18n.js";
import React from "react";

export function context(d) {
  const r = d?.report;
  if (!r) return "";
  return [
    "SMART-LAB · МСФО · " + d.report_url + " · получено " + d.fetched,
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
export function Research({ data, values, edit }) {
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
          <p>{context(data).split(data.fetched + ". ")[1]}</p>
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
