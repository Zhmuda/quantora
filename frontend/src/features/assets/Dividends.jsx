/** @jsx ui */
import React, { useState } from "react";
import { ui } from "../../i18n.js";
import { Block } from "../news/Economy";

const policies = {
  SBER: [
    "Сбер ориентируется на распределение 50% чистой прибыли. При принятии решения важна достаточность капитала банка.",
    "https://www.sberbank.com/ru/news-and-media/press-releases/article?blockID=7&lang=ru&newsID=87a71f56-bb98-4dd1-95ba-c7bf79ac82e7&regionID=77&type=NEWS",
  ],
  ROSN: [
    "Ориентир Роснефти — 50% прибыли по МСФО, приходящейся на акционеров компании. Возможны промежуточные выплаты.",
    "https://www.rosneft.ru/press/releases/item/225093/",
  ],
  LKOH: [
    "Лукойл ориентируется как минимум на весь скорректированный свободный денежный поток. Обычный денежный поток в таблице может отличаться от базы расчёта.",
    "https://lukoil.ru/PressCenter/Pressreleases/Pressrelease/sovet-direktorov-pao-lukoil-utverdil-novye",
  ],
  GAZP: [
    "Газпром корректирует прибыль по МСФО на неденежные статьи. При отношении чистого долга к EBITDA выше 2,5 совет директоров может снизить выплату.",
    "https://www.interfax.ru/quote/GAZP/Dividends",
  ],
  MOEX: [
    "Московская биржа ориентируется на свободный денежный поток для акционеров и минимум 50% чистой прибыли по МСФО. Требования к капиталу имеют приоритет.",
    "https://www.moex.com/ru/about/investoram-i-aktsioneram/informatsiya-ob-aktsiyah/dividendy-i-aktsii",
  ],
  YDEX: [
    "10 декабря 2026 года Яндекс сообщил об ориентире от 110 ₽ на акцию по итогам 2026 года. Это ожидание на конкретный период. Итоговое решение принимают акционеры.",
    "https://ir.yandex.ru/press-releases?id=10-12-2026-01&year=2026",
  ],
};

const fmt = n => n.toLocaleString(document.documentElement.lang, {maximumFractionDigits: 6});

export default function Dividends({ api, data }) {
  const { symbol, estimate } = data;
  const policy = policies[symbol];
  const [shares, setShares] = useState("1");
  const valid = /^[1-9][0-9]{0,7}$/.test(shares);
  return (
    <>
      {policy && <section className="panel payout">
        <h2>Дивидендный ориентир</h2>
        <p>{policy[0]}</p>
        <a href={policy[1]} target="_blank" rel="noreferrer">{new URL(policy[1]).hostname} ↗</a>
        {estimate ? <>
          <div className="payoutCalc">
            <div>
              <small>Годовой сценарий на акцию</small>
              <b>{fmt(estimate.amount)} ₽</b>
            </div>
            <label>Количество акций
              <input type="text" inputMode="numeric" maxLength={8} value={shares}
                aria-invalid={!valid} onChange={e => setShares(e.target.value)}/>
            </label>
            <div aria-live="polite">
              <small>До налогов</small>
              <b>{valid ? fmt(estimate.amount * Number(shares)) + " ₽" : "—"}</b>
            </div>
          </div>
          {!valid && <p role="alert">Введите целое число акций от 1 до 99 999 999.</p>}
          {estimate.method === "eps" ? <>
            <p>Прибыль на акцию за 12 месяцев × 50%</p>
            <b>{fmt(estimate.eps)} ₽ × 50% · {new Date(estimate.date + "T00:00:00").toLocaleDateString(document.documentElement.lang)}</b>
            <p>Прибыль на акцию даёт приближённую оценку. База компании может отличаться.</p>
          </> : <>
            <p>Сценарий на {estimate.year} год по медиане трёх годовых выплат</p>
            <b>{estimate.history.map(r => r.year + " · " + fmt(r.amount) + " ₽").join("  /  ")}</b>
            <p>Берём среднее по величине значение из трёх. Формула не учитывает изменения прибыли и дивидендной политики.</p>
          </>}
          <small>Выплата не гарантирована. Годовой сценарий включает возможные промежуточные выплаты. Не складывайте его с суммами из календаря.</small>
          <p><a href={data.source} target="_blank" rel="noreferrer">SMART-LAB · МСФО ↗</a></p>
        </> : symbol !== "YDEX" && <p>Для расчёта не хватает актуальных сопоставимых данных.</p>}
      </section>}
      <Block api={api} kind="dividends" symbol={symbol} title="Ближайшие даты закрытия реестра"/>
      <Block api={api} kind="events" symbol={symbol} title="Корпоративные события"/>
    </>
  );
}
