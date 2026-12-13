import { useEffect, useState } from "react";
import { Link, NavLink, useNavigate, useParams } from "react-router-dom";
import { api } from "./api.js";
import { Empty, Notice, Status, useQuery } from "./common.jsx";
import ScenarioEditor from "./Scenario.jsx";
import Results from "./Results.jsx";

function TokenField({ edit = false }) {
  return (
    <label>{edit ? "Новый токен" : "Токен Telegram"}
      <input name="token" type="password" autoComplete="off" minLength={10} maxLength={256} required={!edit} />
      <small>{edit ? "Оставьте поле пустым, чтобы сохранить текущий токен." : <>Получите токен в <a href="https://t.me/BotFather" target="_blank" rel="noreferrer">@BotFather</a>.</>}</small>
    </label>
  );
}

export function Dashboard() {
  const list = useQuery("/bots");
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  async function create(event) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError("");
    try {
      const bot = await api("/bots", { method: "POST", data });
      navigate(`/bots/${bot.id}/scenario`);
    } catch (failure) {
      setError(failure.message);
      setBusy(false);
    }
  }

  return (
    <>
      <header className="page-heading">
        <div><h1>Мои боты</h1><p>Управляйте ботами, сценариями и ответами пользователей.</p></div>
        <button className="button primary" type="button" aria-expanded={adding}
          disabled={busy} onClick={() => { setError(""); setAdding((value) => !value); }}>
          {adding ? "Отмена" : "＋ Добавить бота"}
        </button>
      </header>
      {adding && <section className="panel compact">
        <h2>Подключение бота</h2>
        <form className="form" onSubmit={create}>
          <Notice>{error}</Notice>
          <label>Название бота<input name="name" maxLength={80} required placeholder="Регистрация на конференцию" /></label>
          <TokenField />
          <div><button className="button primary" disabled={busy}>Подключить</button></div>
        </form>
      </section>}
      <Notice>{list.error}</Notice>
      {!list.data && !list.error && <p role="status">Загрузка ботов…</p>}
      {list.data?.length === 0 && <Empty title="Здесь появятся ваши боты">Добавьте первого бота с токеном из BotFather.</Empty>}
      {list.data?.length > 0 && <div className="bot-grid">
        {list.data.map((bot) => (
          <article className="panel bot-card" key={bot.id}>
            <div className="bot-card-top"><span className="bot-icon" aria-hidden="true">{bot.name[0].toUpperCase()}</span><Status bot={bot} /></div>
            <h2>{bot.name}</h2>
            <a className="bot-handle" href={`https://t.me/${bot.username}`} target="_blank" rel="noreferrer">@{bot.username}</a>
            <dl className="card-facts">
              <div><dt>Пользователи</dt><dd>{bot.participants}</dd></div>
              <div><dt>Сценарий</dt><dd>{bot.has_scenario ? "Настроен" : "Не настроен"}</dd></div>
            </dl>
            <Notice>{bot.error}</Notice>
            <Link className="button secondary full" to={`/bots/${bot.id}/scenario`}>Открыть бота <span aria-hidden="true">→</span></Link>
          </article>
        ))}
      </div>}
    </>
  );
}

function Settings({ bot, refresh }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [confirm, setConfirm] = useState(false);
  const navigate = useNavigate();

  async function change(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    if (!data.token) delete data.token;
    setBusy(true);
    setError("");
    setSaved("");
    try {
      await api(`/bots/${bot.id}`, { method: "PATCH", data });
      if (form.elements.token) form.elements.token.value = "";
      setSaved("Настройки сохранены.");
      refresh();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setError("");
    try {
      await api(`/bots/${bot.id}`, { method: "DELETE" });
      navigate("/", { replace: true });
    } catch (failure) {
      setError(failure.message);
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <Notice success>{saved}</Notice>
      <Notice>{error}</Notice>
      <section className="panel compact">
        <h2>Настройки бота</h2>
        <form className="form" onSubmit={change}>
          <label>Название бота<input name="name" defaultValue={bot.name} maxLength={80} required /></label>
          {!bot.enabled && <TokenField edit />}
          {bot.enabled && <p className="muted">Остановите бота, чтобы обновить токен.</p>}
          <div><button className="button primary" disabled={busy}>Сохранить настройки</button></div>
        </form>
      </section>
      {!bot.enabled && <section className="panel compact">
        <h2>Удаление бота</h2>
        <p>При удалении бота исчезнут его сценарий, диалоги и ответы.</p>
        <div className="actions">
          <button className="button danger" type="button" disabled={busy} onClick={() => confirm ? remove() : setConfirm(true)}>
            {confirm ? "Подтвердить удаление" : "Удалить бота"}
          </button>
          {confirm && <button className="button secondary" type="button" disabled={busy} onClick={() => setConfirm(false)}>Отмена</button>}
        </div>
      </section>}
    </div>
  );
}

export function BotPage() {
  const { botId, section = "scenario" } = useParams();
  const route = `/bots/${botId}`;
  const query = useQuery(route);
  const bot = query.data;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const timer = window.setInterval(query.reload, 5000);
    return () => window.clearInterval(timer);
  }, [botId]);

  async function control(action) {
    setBusy(true);
    setError("");
    try {
      await api(`${route}/${action}`, { method: "POST" });
      query.reload();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  const tabs = [["scenario", "Сценарий"], ["results", "Ответы и статистика"], ["settings", "Настройки"]];
  return (
    <>
      <Link to="/" className="back">← Мои боты</Link>
      <Notice>{query.error}</Notice>
      {!bot && !query.error && <p role="status">Загрузка бота…</p>}
      {bot && <>
        <header className="page-heading detail-heading">
          <div>
            <h1>{bot.name}</h1>
            <div className="bot-subtitle">
              <a href={`https://t.me/${bot.username}`} target="_blank" rel="noreferrer">@{bot.username} ↗</a>
              <Status bot={bot} />
            </div>
          </div>
          <div className="actions">
            {bot.enabled && <button className="button secondary" disabled={busy} onClick={() => control("stop")}>Остановить</button>}
            {bot.status !== "running" && <button className="button primary" disabled={busy || !bot.has_scenario} onClick={() => control("start")}>Запустить бота</button>}
          </div>
        </header>
        <Notice>{error || bot.error}</Notice>
        <nav className="tabs" aria-label="Разделы бота">
          {tabs.map(([key, title]) => <NavLink key={key} className={section === key ? "selected" : ""} to={`${route}/${key}`}>{title}</NavLink>)}
        </nav>
        {section === "scenario" && <ScenarioEditor key={botId} bot={bot} onSave={query.reload} />}
        {section === "results" && <Results key={botId} bot={bot} />}
        {section === "settings" && <Settings key={botId} bot={bot} refresh={query.reload} />}
        {tabs.every(([key]) => key !== section) && <Empty title="Раздел не найден">Выберите раздел в меню бота.</Empty>}
      </>}
    </>
  );
}
