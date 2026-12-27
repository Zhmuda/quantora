/** @jsx ui */
import { ui } from "../i18n.js";
import React, { useState } from "react";
import demo from "../sample-report.json";

export function Language() {
  return <label>Язык интерфейса
    <select value={document.documentElement.lang} onChange={e => {
      localStorage.setItem("quantora.lang", e.target.value);
      location.reload();
    }}>
      <option value="ru">Русский</option><option value="en">English</option>
    </select>
  </label>;
}

function Trial({ user, api, show }) {
  const [id, track] = useState(user.trial_id);
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const [progress, update] = useState("");
  const [until, limit] = useState(user.trial_until);
  const used = until * 1000 > Date.now();

  React.useEffect(() => {
    if (!id || used) return;
    let cancelled = false, timer;
    async function poll() {
      try {
        const job = await api("jobs/" + id);
        if (cancelled) return;
        if (job.state === "running") {
          update(job.events.filter(e => e.state === "done").length + " / " + job.total);
          timer = setTimeout(poll, 1500);
        } else if (job.state === "done") {
          show(job.report);
        } else {
          track(null);
          warn(job.message);
        }
      } catch (e) {
        if (!cancelled) {
          track(null);
          warn(e.message);
        }
      }
    }
    poll();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [id, used]);

  async function submit(e) {
    e.preventDefault();
    wait(true);
    warn("");
    try {
      if (used && id) {
        show((await api("jobs/" + id)).report);
      } else {
        const result = await api("trial", {symbol: e.currentTarget.elements.symbol.value.trim().toUpperCase()});
        track(result.id);
      }
    } catch (err) {
      warn(err.message);
      const fresh = await api("config").catch(() => null);
      if (fresh) limit(fresh.user.trial_until);
    } finally {
      wait(false);
    }
  }
  return <form onSubmit={submit}>
    <b>Один гостевой анализ каждые 14 дней</b>
    {used ? <>
      <small>Следующий анализ доступен с{" "}{new Date(until * 1000).toLocaleString(document.documentElement.lang)}</small>
      {id && <button disabled={busy} className="primary">Открыть отчёт</button>}
    </> : id ? <p role="status">Анализ выполняется{" "}{progress}</p> : <>
      <label>Тикер<input name="symbol" placeholder="Например, SBER" required pattern="[a-zA-Z0-9_\-]{1,20}"/></label>
      <small>30 дней · 2 раунда · средний риск. В журнал не сохраняется.</small>
      <button disabled={busy} className="primary">Попробовать бесплатно</button>
    </>}
    <small>Лимит действует для браузера и IP-адреса.</small>
    {error && <p role="alert">{error}</p>}
  </form>;
}

export function Account({ api, user, show }) {
  const [register, switchMode] = useState(false);
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const guest = !user.login;
  async function submit(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    wait(true);
    try {
      await api("auth/" + (guest ? register ? "register" : "login" : "logout"), body);
      sessionStorage.removeItem("trade.job");
      localStorage.removeItem("trade.models");
      location.reload();
    } catch (err) {
      warn(err.message);
      wait(false);
    }
  }
  return <main className="workspace account">
    <section className="panel">
      <h1>{guest ? "Quantora" : "Настройки"}</h1>
      {guest ? <p>Разбирайте акции вместе с командой ИИ. Войдите, чтобы сохранять прогнозы.</p> :
        <p><b>{user.login}</b> · {user.plan.toUpperCase()}</p>}
      {guest && <Trial {...{ user, api, show }}/>}
      <form onSubmit={submit}>
        {guest && <>
          <div className="tabs">
            <button type="button" aria-pressed={!register} onClick={() => switchMode(false)}>Вход в аккаунт</button>
            <button type="button" aria-pressed={register} onClick={() => switchMode(true)}>Регистрация</button>
          </div>
          <label>Имя пользователя
            <input name="login" required pattern="[A-Za-z0-9_.\-]{3,40}" autoComplete="username"/>
            <small>3–40 символов · латинские буквы, цифры, точка, дефис или подчёркивание</small>
          </label>
          <label>Пароль
            <input name="password" required type="password" minLength={12} maxLength={128}
              autoComplete={register ? "new-password" : "current-password"}/>
            <small>От 12 до 128 символов</small>
          </label>
        </>}
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{guest ? register ? "Создать аккаунт" : "Войти" : "Выйти"}</button>
        {guest && <button type="button" onClick={() => show(demo)}>Посмотреть пример без регистрации →</button>}
      </form>
      <Language/>
    </section>
    <section className="panel">
      <h3>Free</h3><p>Личная история, базовые модели и до двух раундов обсуждения.</p>
      <h3>Pro</h3><p>Расширенный выбор моделей, три раунда и анализ нескольких активов. Доступ назначает администратор.</p>
    </section>
  </main>;
}
