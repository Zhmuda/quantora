/** @jsx ui */
import React, { useEffect, useState } from "react";
import { ui } from "../../i18n.js";
import { Grid } from "./DataDesk";
import "./economy.css";

const fmt = n => n.toLocaleString(document.documentElement.lang, {maximumFractionDigits: 6});
const day = iso => new Date(iso + "T00:00:00").toLocaleDateString(document.documentElement.lang);
const month = iso => new Date(iso + "-01T00:00:00").toLocaleDateString(document.documentElement.lang,
  {month:"long", year:"numeric"});

function YieldCurve({ rows }) {
  const low = Math.min(...rows.map(r => r.value));
  const high = Math.max(...rows.map(r => r.value));
  const points = rows.map((r,i) => [
    16 + 568 * i / Math.max(1, rows.length - 1),
    high === low ? 68 : 112 - 88 * (r.value - low) / (high - low),
  ]);
  return (
    <>
      <p>Доходность ОФЗ на разные сроки, % годовых</p>
      <div className="plot" tabIndex={0}>
        <svg viewBox="0 0 600 148" aria-hidden="true">
          <polyline points={points.join(" ")} fill="none" stroke="var(--accent)" strokeWidth="3"/>
          {points.map(([x,y],i) => (
            <g key={x} textAnchor="middle">
              <circle cx={x} cy={y} r="4" fill="var(--accent)"/>
              <text x={x} y={y-10}>{fmt(rows[i].value)}</text>
              <text x={x} y="140">{fmt(rows[i].years)}</text>
            </g>
          ))}
        </svg>
      </div>
      <small>Сроки до погашения в годах, по порядку. По вертикали показана доходность.</small>
      <details>
        <summary>Таблица доходностей</summary>
        <Grid rows={rows} cols={{years:"Срок, лет", value:"Годовых, %"}}/>
      </details>
    </>
  );
}

function Calendar({ rows, events }) {
  const [filter, setFilter] = useState("");
  const entries = rows.filter(r => r.symbol.includes(filter.trim().toUpperCase()));
  return (
    <>
      {events ? <p>Даты могут измениться. Сверяйте их с сообщениями эмитента.</p> : <p>Дата закрытия реестра определяет список получателей. Зачисление денег происходит позже. Рекомендация совета директоров ещё не гарантирует выплату.</p>}
      <input type="search" aria-label="Фильтр по тикеру" placeholder="Фильтр по тикеру"
        value={filter} onChange={e => setFilter(e.target.value)}/>
      {events ? <Grid rows={entries.map(r => ({...r, date:day(r.date)}))}
        cols={{date:"Дата",symbol:"Тикер",title:"Событие"}}/> :
      <Grid rows={entries.map(r => ({...r, record:day(r.record), amount:fmt(r.amount),
        status:r.recommended ? "Рекомендация СД" : "Предварительно"}))}
        cols={{record:"Закрытие реестра",symbol:"Тикер",period:"Период",amount:"₽ на акцию",status:"Статус"}}/>}
    </>
  );
}

export function Block({ api, kind, title, symbol }) {
  const calendar = kind === "events" || kind === "dividends";
  const [data, set] = useState();
  useEffect(() => {
    let active = true;
    api("economy/" + kind).then(d => {if (active) set(d);})
      .catch(() => {if (active) set({rows:[], stale:true});});
    return () => {active = false;};
  }, [api, kind]);
  const rows = (data?.rows || []).filter(r => !symbol || r.symbol === symbol);
  const first = rows[0];
  return (
    <section className={"panel econ-" + kind}>
      <h2>{title}</h2>
      {!data && <p role="status">Загрузка…</p>}
      {data?.stale && <p role="status">{first ? "Сбой обновления. Показаны сохранённые данные." : "Источник временно недоступен."}</p>}
      {first && <>
        {kind === "rate" && <><strong>{fmt(first.value)} %</strong><p>Ключевая ставка, % годовых</p></>}
        {kind === "inflation" && <>
          <strong>{fmt(first.value)} %</strong>
          <p>Изменение цен за год</p>
          {rows[1] && <small>{month(rows[1].date)} · {fmt(rows[1].value)} %</small>}
        </>}
        {kind === "fx" && <>
          {rows.map(r => <div className="fxRow" key={r.code}><b>{r.code}</b>{fmt(r.value)} ₽</div>)}
          <small>Официальный курс за единицу валюты</small>
        </>}
        {kind === "curve" && <YieldCurve rows={rows}/>}
        {calendar && (symbol ? rows.map((r,i) => (
          <div key={i} className="eventLine">
            <b>{day(r.date || r.record)}</b>
            {r.title || <span>{r.period} · {fmt(r.amount)} ₽ · {r.recommended ? "Рекомендация СД" : "Предварительно"}</span>}
          </div>
        )) : <Calendar rows={rows} events={kind === "events"}/>)}
      </>}
      {data && !data.stale && !first && <p>Нет предстоящих дат в источнике.</p>}
      {data?.source && <footer>
        <a href={data.source} target="_blank" rel="noreferrer">{calendar ? "SMART-LAB ↗" : "Банк России ↗"}</a>
        {!calendar && first?.date && <span>{kind === "inflation" ? month(first.date) : day(first.date)}</span>}
        {data.checked && (data.stale || calendar) &&
          <small>Получено · {new Date(data.checked).toLocaleString(document.documentElement.lang)}</small>}
      </footer>}
    </section>
  );
}

export default function Economy({ api }) {
  return (
    <div className="economy">
      <Block api={api} kind="rate" title="Ключевая ставка"/>
      <Block api={api} kind="inflation" title="Инфляция"/>
      <Block api={api} kind="fx" title="Курсы валют"/>
      <Block api={api} kind="curve" title="Кривая ОФЗ"/>
      <Block api={api} kind="events" title="Корпоративные события"/>
      <Block api={api} kind="dividends" title="Дивидендный календарь"/>
    </div>
  );
}
