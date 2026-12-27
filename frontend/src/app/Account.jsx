/** @jsx ui */
import { ui } from "../i18n.js";
import React, { useState } from "react";
import demo from "../demo.json";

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
      {guest ? <p>Разбирайте акции вместе с командой ИИ. Войдите, чтобы запустить анализ и сохранить прогноз.</p> :
        <p><b>{user.login}</b> · {user.plan.toUpperCase()}</p>}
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
