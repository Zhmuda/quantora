/** @jsx ui */
import React, { useEffect, useState } from "react";
import { ArrowLeft, ArrowUpRight, Building2, Search } from "lucide-react";
import { ui } from "../../i18n.js";
import Dividends from "./Dividends";
import { EvidenceSearch } from "./Evidence";
import { Grid } from "../news/DataDesk";
import "./companies.css";

const examples = {
  SBER: "Сбербанк", GAZP: "Газпром", LKOH: "Лукойл",
  YDEX: "Яндекс", ROSN: "Роснефть", MOEX: "Московская биржа",
};
const indicators = {
  net_income: ["Чистая прибыль", "Сколько осталось после расходов и налогов. Отрицательное значение означает убыток."],
  revenue: ["Выручка", "Сколько компания заработала на продажах до вычета расходов."],
  net_operating_income: ["Операционный доход", "Доход банка от основной деятельности до вычета операционных расходов."],
  net_debt: ["Чистый долг", "Долг за вычетом денежных средств. Отрицательное значение означает, что денег больше, чем долга."],
  capital: ["Капитал банка", "Собственные средства банка, которые помогают покрывать убытки."],
  div_yield: ["Дивидендная доходность", "Дивиденды относительно цены акции за указанный год. Будущие выплаты могут отличаться."],
};
const fmt = n => n == null ? "—" : n.toLocaleString(document.documentElement.lang, {maximumFractionDigits: 3});

function Card({ api, data, pick, back }) {
  const [key, select] = useState("net_income");
  const rows = data.reports.filter((row, i, all) => row.year !== all[i-1]?.year);
  const keys = ["net_income", ...(data.bank ? ["net_operating_income", "capital"] : ["revenue", "net_debt"]), "div_yield"];
  const percent = key === "div_yield";
  const currencies = new Set(rows.map(r => r.metrics.currency));
  const comparable = percent || (currencies.size === 1 && !!rows[0]?.metrics.currency);
  const signed = rows.some(r => r.metrics[key] < 0);
  const scale = Math.max(...rows.map(r => Math.abs(r.metrics[key] ?? 0))) || 1;
  return (
    <>
      <button className="secondary" onClick={back}><ArrowLeft size={18}/>Все компании</button>
      <div className="assetHead">
        <h1>{data.name} <span className="badge">{data.symbol}</span></h1>
        <button className="primary" onClick={() => pick(data.symbol)}>К форме анализа<ArrowUpRight size={18}/></button>
      </div>
      {data.stale && <p role="status">Источник недоступен. Показаны сохранённые данные.</p>}
      <section className="panel">
        <h2>Показатели по годам</h2>
        <div className="issuerChoices">
          {keys.map(k => (
            <button key={k} aria-pressed={key === k} onClick={() => select(k)}>
              <span>{indicators[k][0]}</span>
              <b>{fmt(rows[0]?.metrics[k])}{k === "div_yield" && rows[0]?.metrics[k] != null ? " %" : ""}</b>
              <small>{rows[0]?.year} {k !== "div_yield" && <>· <span>млрд</span> {rows[0]?.metrics.currency || "—"}</>}</small>
            </button>
          ))}
        </div>
        <p aria-live="polite">{indicators[key][1]}</p>
        {comparable ? (
          <figure className={signed ? "" : "positive"} aria-label={indicators[key][0]}>
            <figcaption>{indicators[key][0]} · {percent ? "%" : <><span>млрд</span> {rows[0].metrics.currency}</>}</figcaption>
            {rows.slice().reverse().map(({year, metrics}) => {
              const value = metrics[key];
              return (
                <div className="issuerYear" key={year}>
                  <span>{year}</span>
                  <div aria-hidden="true"><span style={{width: Math.abs(value ?? 0) / scale * (signed ? 50 : 100) + "%"}}
                    className={value < 0 ? "negative" : ""}/></div>
                  <b>{fmt(value)}</b>
                </div>
              );
            })}
          </figure>
        ) : <p>Для сравнения нужна одна валюта отчётности.</p>}
        <small>Прочерк означает, что данных нет.</small>
      </section>
      <Dividends api={api} data={data}/>
      <EvidenceSearch api={api} symbol={data.symbol}/>
      <section className="panel">
        <h2>Отчётность МСФО</h2>
        <p>Денежные суммы в миллиардах единиц валюты отчёта</p>
        <Grid rows={rows.map(r => ({ year: String(r.year), ...r.metrics }))} cols={{
          year: "Год", currency: "Валюта", [keys[1]]: indicators[keys[1]][0],
          net_income: "Чистая прибыль", [keys[2]]: indicators[keys[2]][0],
          div_yield: "Див. доходность, %", roe: "ROE, %", p_e: "P/E",
        }}/>
        <p>ROE показывает прибыль относительно собственного капитала. P/E показывает отношение цены акции к прибыли на акцию.</p>
        <a href={data.source} target="_blank" rel="noreferrer">SMART-LAB ↗</a>
        <small> · <span>МСФО получено ·</span> {new Date(data.checked).toLocaleString(document.documentElement.lang)}</small>
      </section>
    </>
  );
}

export default function Companies({ api, pick }) {
  const [query, search] = useState("");
  const [list, setList] = useState(examples);
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  useEffect(() => {
    api("issuers").then(rows => setList(prev => ({ ...prev, ...Object.fromEntries(rows.map(r => [r.symbol, r.name])) })))
      .catch(() => fail("Не удалось загрузить список. Введите тикер."));
  }, [api]);
  async function open(symbol) {
    if (!symbol || busy) return;
    setBusy(true);
    fail("");
    try {
      const card = await api("issuers/" + encodeURIComponent(symbol), {});
      setList(prev => ({...prev, [symbol]: card.name}));
      setData(card);
      window.scrollTo(0, 0);
    } catch (e) {
      fail(e.message);
    } finally {
      setBusy(false);
    }
  }
  const q = query.trim().toUpperCase();
  const matches = Object.entries(list).filter(([symbol, name]) => (symbol + " " + name).toUpperCase().includes(q));
  const target = /^[A-Z0-9_-]{1,20}$/.test(q) && (!matches.length || list[q]) ? q : matches.length === 1 ? matches[0][0] : null;
  return (
    <div className="issuers">
      {data ? <Card api={api} data={data} pick={pick} back={() => setData(null)}/> : (
        <>
          <section className="panel">
            <h1><Building2/>Компании</h1>
            <p>Посмотрите, как менялись прибыль, долг и дивиденды. Просмотр не расходует лимит анализов.</p>
            <form onSubmit={e => {e.preventDefault(); open(target);}}>
              <input type="search" aria-label="Название или тикер" placeholder="Название или тикер" value={query}
                onChange={e => { search(e.target.value); fail(""); }} disabled={busy}/>
              <button className="primary" disabled={!target || busy}><Search size={18}/>Открыть</button>
            </form>
            <small>Если компании нет в списке, введите её точный тикер.</small>
          </section>
          {error && <p role="alert">{error}</p>}
          {busy && <p role="status">Загружаем отчётность…</p>}
          <div className="issuerList">
            {matches.map(([symbol, name]) => (
              <button key={symbol} disabled={busy} onClick={() => open(symbol)}>
                <span className="badge">{symbol}</span><b>{name}</b><ArrowUpRight size={18}/>
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
