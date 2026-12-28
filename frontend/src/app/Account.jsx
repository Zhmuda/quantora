/** @jsx ui */
import { ui } from "../i18n.js";
import React, { useState } from "react";
import { ArrowRight, ChartNoAxesCombined, LockKeyhole, Newspaper, Scale, Sparkles, X } from "lucide-react";
import demo from "../sample-report.json";

const referrer = document.referrer && new URL(document.referrer).hostname;
const campaign = new URLSearchParams(location.search).get("utm_source")?.toLowerCase();
const origin = campaign || (referrer === location.hostname ? "" : referrer);
export const source = !origin ? "direct"
  : /^(telegram|tg|t\.me|telegram\.me)$/.test(origin) ? "telegram"
  : /(^|\.)(google|yandex|ya|bing)(\.|$)/.test(origin) ? "search"
  : /(^|\.)(vk|ok|youtube)(\.|$)/.test(origin) ? "social" : "other";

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

export function Account({ api, user, mode, close }) {
  const [register, switchMode] = useState(mode === "register");
  const dialog = React.useRef(null);
  React.useEffect(() => { dialog.current?.showModal(); }, []);
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const guest = !user.login;
  async function submit(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    wait(true);
    try {
      await api("auth/" + (guest ? register ? "register?source=" + source : "login" : "logout"), body);
      sessionStorage.removeItem("trade.job");
      localStorage.removeItem("trade.models");
      location.reload();
    } catch (err) {
      warn(err.message);
      wait(false);
    }
  }
  const form = (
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
      </form>
  );
  if (guest) return <dialog ref={dialog} onClose={close} aria-labelledby="auth-title" className="workspace account authBox">
    <button className="dismiss" onClick={close} aria-label="Закрыть"><X size={20}/></button>
    <h2 id="auth-title">{register ? "Бесплатный аккаунт" : "Вход в аккаунт"}</h2>
    {register && <p>Тариф Free активируется сразу. Карта не нужна.</p>}
    {form}
  </dialog>;
  return <main className="workspace account">
    <section className="panel">
      <h1>Настройки</h1>
      <p><b>{user.login}</b> · {user.plan.toUpperCase()}</p>
      <Language/>
      {form}
    </section>
    <Plans/>
  </main>;
}

function Plans() {
  return <section className="plans">
    <div><h3>Free</h3><p>3 анализа в день, личная история и до двух раундов обсуждения.</p></div>
    <div><h3><LockKeyhole size={18}/> Pro <small>Скоро</small></h3><p>Расширенный выбор моделей, глубокий анализ и сравнение нескольких акций.</p></div>
  </section>;
}

const prices = [108.86,109.6,108.4,109,110.7,110.2,112.5,112.1,111.8,113.5,111.9,110.4,111.7,111,113,114.9,114.3,115,116.7,115,114.8,115.7,114.1,113.8,115.1,116.6,115.8,117,118.7,118];
const topics = [
  [ChartNoAxesCombined, "Цена", "Цена выше средней за 50 дней", "Сейчас акция стоит 118 $, а средняя цена за 50 дней — 110 $. Рост заметен, но он может замедлиться."],
  [Newspaper, "Новости", "Компания снизила прогноз маржи", "С каждого доллара выручки может остаться меньше прибыли. Масштаб изменений пока неизвестен."],
  [Scale, "Финансы", "Акция дороже компаний своего сектора", "За доллар прибыли инвесторы платят 34 $ против 21 $ в среднем по сектору. Рост выручки на 9% ещё не гарантирует роста прибыли."]
];

function Preview({ show }) {
  const [tab, select] = useState(0);
  const [day, inspect] = useState(prices.length - 1);
  const x = i => 10 + i * 460 / (prices.length - 1);
  const y = value => 140 - (value - 108) * 11;
  const line = prices.map((price,i) => x(i) + "," + y(price)).join(" ");
  const pct = 100 * (prices[day] / prices[0] - 1);
  const fmt = (n, digits) => n.toLocaleString(document.documentElement.lang, {minimumFractionDigits:digits,maximumFractionDigits:digits});
  return <section className="preview" aria-label="Пример анализа">
    <div className="demoTop"><span>DEMO · Учебные данные</span><strong>HOLD · Держать</strong></div>
    <div className="demoPrice"><b>{fmt(prices[day], 2)} $</b>
      <span className={pct < 0 ? "loss" : ""}>{pct >= 0 ? "+" : ""}{fmt(pct,1)}%</span>
      <small>День {day+1} / 30</small>
    </div>
    <svg viewBox="0 0 480 154" className="demoPlot" role="img" aria-label="Динамика цены за месяц"
      onPointerMove={e => {
        const box = e.currentTarget.getBoundingClientRect();
        inspect(Math.max(0, Math.min(29, Math.round(((e.clientX-box.left)*480/box.width-10)*29/460))));
      }}>
      <defs><linearGradient id="demoWash" x2="0" y2="1"><stop stopColor="currentColor" stopOpacity=".26"/><stop offset="1" stopColor="currentColor" stopOpacity="0"/></linearGradient></defs>
      {[20,60,100,140].map(h => <path key={h} d={"M10 "+h+"h460"} stroke="var(--line)" strokeDasharray="4 5"/>)}
      <polygon points={"10,154 "+line+" 470,154"} fill="url(#demoWash)"/>
      <polyline points={line} stroke="currentColor" strokeWidth="3" strokeLinejoin="round" fill="none"/>
      <path d={"M"+x(day)+" 8V150"} stroke="currentColor" strokeDasharray="3 4"/>
      <circle cx={x(day)} cy={y(prices[day])} r="9" fill="currentColor" opacity=".2"/>
      <circle cx={x(day)} cy={y(prices[day])} r="5" fill="currentColor"/>
    </svg>
    <input type="range" min="1" max="30" value={day+1} aria-label="День на графике" onChange={e=>inspect(+e.target.value-1)}/>
    <div className="topicList">{topics.map(([Icon,name],i)=>
      <button key={name} aria-pressed={tab===i} onClick={()=>select(i)}><Icon size={17}/>{name}</button>)}</div>
    <div className="demoText" aria-live="polite"><b>{topics[tab][2]}</b><p>{topics[tab][3]}</p></div>
    <button className="readDemo" onClick={()=>show(demo)}>Открыть весь разбор <ArrowRight size={18}/></button>
  </section>;
}

export function Landing({ show, openAuth }) {
  return <main className="landing">
    <section className="intro">
      <div>
        <span className="introLabel"><Sparkles size={17}/> ИИ для частного инвестора</span>
        <h1>Что стоит за <span>ценой акции?</span></h1>
        <p>Узнайте, как новости, прибыль компании и движение цены влияют на прогноз. Посмотрите, в чём аналитики согласны и где видят риск.</p>
        <div className="introActions">
          <button className="join" onClick={()=>openAuth("register")}>Начать бесплатно <ArrowRight size={18}/></button>
          <button className="readDemo" onClick={()=>show(demo)}>Посмотреть демо</button>
        </div>
        <small>Демо открыто всем. После регистрации — 3 бесплатных анализа в день.</small>
      </div>
      <Preview show={show}/>
    </section>
    <Plans/>
    <div className="workspace languageRow"><Language/></div>
  </main>;
}
