/** @jsx ui */
import React, { useState } from "react";
import { ui, translate } from "../../i18n.js";

export function Evidence({ rows, onRemove, onEdit }) {
  return rows.map(row => (
    <div className="evidenceRow" key={JSON.stringify(row)}>
      <strong>{row.year}</strong>{" · "}
      <a href={row.source} target="_blank" rel="noreferrer">
        {row.page ? <>{new URL(row.source).hostname} · <span>стр.</span> {row.page}</> : "SMART-LAB · МСФО"} ↗
      </a>
      <p>{row.body}</p>
      {onEdit && <div className="line">
        <button type="button" onClick={() => onEdit(row)}>Изменить</button>
        <button type="button" onClick={() => {
          if (window.confirm(translate("Удалить выдержку из поиска?"))) onRemove(row);
        }}>Удалить</button>
      </div>}
    </div>
  ));
}

export function EvidenceSearch({ api, symbol }) {
  const [rows, setRows] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  async function search(e) {
    e.preventDefault();
    const q = e.currentTarget.elements.query.value.trim();
    setBusy(true);
    fail("");
    setRows(null);
    try {
      setRows(await api("issuers/" + encodeURIComponent(symbol) + "/evidence?q=" + encodeURIComponent(q)));
    } catch (err) {
      fail(err.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel">
      <h2>Поиск по отчётам</h2>
      <p>Ищем в годовых сводках и добавленных выдержках. Оставьте поле пустым, чтобы увидеть последние записи.</p>
      <form onSubmit={search}>
        <input name="query" type="search" maxLength={120} disabled={busy}
          aria-label="Показатель или год" placeholder="Например, прибыль 2025" />
        <button className="primary" disabled={busy}>Найти</button>
      </form>
      {busy && <p role="status">Поиск…</p>}
      {error && <p role="alert">{error}</p>}
      {rows && <div aria-live="polite">
        {rows.length ? <Evidence rows={rows}/> : <p>Совпадений нет. Попробуйте другой год или показатель.</p>}
      </div>}
    </section>
  );
}

const empty = { year: new Date().getFullYear() - 1, page: 1, source: "", body: "" };

export function ExcerptAdmin({ api, password, run }) {
  const [symbol, setSymbol] = useState("");
  const [rows, setRows] = useState(null);
  const [draft, setDraft] = useState(empty);
  const [notice, setNotice] = useState("");
  const update = e => setDraft({ ...draft, [e.target.name]: e.target.value });
  function submit(item = null) {
    run(async () => {
      setNotice("");
      const saved = await api("admin/excerpts/" + encodeURIComponent(symbol),
        item && { ...item, symbol }, password);
      setRows(saved);
      setDraft(empty);
      if (item) setNotice(item.remove ? "Выдержка удалена" : "Выдержка сохранена");
    });
  }
  return (
    <>
      <h3>Выдержки из отчётов</h3>
      <p>Добавляйте только публичные сведения. Их увидят пользователи и внешние модели. Ссылка нужна для проверки, файл не загружается.</p>
      <form className="line" onSubmit={e => { e.preventDefault(); submit(); }}>
        <label>Тикер<input value={symbol} required pattern="[A-Z0-9_\-]{1,20}" placeholder="SBER"
          onChange={e => { setSymbol(e.target.value.toUpperCase()); setRows(null); setNotice(""); }} /></label>
        <button className="secondary">Открыть</button>
      </form>
      {rows && <>
        <form onSubmit={e => { e.preventDefault(); submit(draft); }}>
          <div className="labgrid">
            <label>Отчётный год<input required type="number" min="2000" max={new Date().getFullYear()}
              name="year" value={draft.year} onChange={update}/></label>
            <label>Страница<input required type="number" min="1" max="10000"
              name="page" value={draft.page} onChange={update}/></label>
          </div>
          <label>Ссылка на отчёт<input required type="url" pattern="https://.+" maxLength={400}
            name="source" value={draft.source} onChange={update}/></label>
          <label>Текст выдержки<textarea required rows="4" maxLength={600}
            name="body" value={draft.body} onChange={update}/></label>
          <p>Для каждого года, документа и страницы хранится одна выдержка. Повторное сохранение заменит её текст.</p>
          <button className="primary">Сохранить выдержку</button>
        </form>
        <p role="status">{notice}</p>
        <Evidence rows={rows} onEdit={setDraft} onRemove={row => submit({...row, remove:true})}/>
      </>}
    </>
  );
}
