import { useState } from "react";
import { Empty, Notice, useQuery } from "./common.jsx";

const PAGE_SIZE = 25;
const time = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" });

export default function Results({ bot }) {
  const [page, setPage] = useState(0);
  const root = `/bots/${bot.id}/results`;
  const result = useQuery(`${root}?limit=${PAGE_SIZE}&offset=${page * PAGE_SIZE}`);

  return (
    <div className="stack">
      <div className="section-heading results-heading">
        <h2>Статистика анкет</h2>
        <div className="actions">
          <button type="button" className="button secondary" onClick={result.reload}>Обновить</button>
          <a className="button primary" href={`/api${root}.csv`}>Скачать CSV</a>
        </div>
      </div>
      <Notice>{result.error}</Notice>
      {!result.data && !result.error && <p role="status">Загрузка результатов…</p>}
      {result.data && <>
        <dl className="metrics">
          {[
            ["Запуски", "starts"], ["Завершены", "completed"], ["В процессе", "active"],
            ["Прерваны", "interrupted"], ["Пользователи", "participants"],
          ].map(([label, key]) => (
            <div className="panel" key={key}><dt>{label}</dt><dd>{result.data.statistics[key]}</dd></div>
          ))}
        </dl>
        {result.data.total_answers === 0 && <Empty title="Ответов пока нет">Они появятся, когда пользователи ответят на вопросы бота.</Empty>}
        {result.data.total_answers > 0 && <section className="panel answers">
          <h2>Ответы <span>{result.data.total_answers}</span></h2>
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Таблица ответов">
            <table>
              <thead><tr><th>Сессия</th><th>Telegram ID</th><th>Вопрос</th><th>Ответ</th><th>Дата и время</th></tr></thead>
              <tbody>
                {result.data.answers.map((answer) => <tr key={answer.id}>
                  <td>{answer.session_id}</td><td>{answer.telegram_user_id}</td>
                  <td>{answer.question}</td><td>{answer.value}</td>
                  <td>{time.format(new Date(answer.created_at))}</td>
                </tr>)}
              </tbody>
            </table>
          </div>
        </section>}
      </>}
      {(page > 0 || result.data?.total_answers > PAGE_SIZE) && <div className="actions pagination">
        <button type="button" className="button secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Назад</button>
        <span>Страница {page + 1}</span>
        <button type="button" className="button secondary"
          disabled={!result.data || (page + 1) * PAGE_SIZE >= result.data.total_answers}
          onClick={() => setPage(page + 1)}>Далее</button>
      </div>}
    </div>
  );
}
