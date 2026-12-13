import { useState } from "react";
import { api } from "./api.js";
import { Mark, Notice } from "./common.jsx";

export default function Auth({ onLogin }) {
  const [register, setRegister] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError("");
    try {
      onLogin(await api(register ? "/auth/register" : "/auth/login", { method: "POST", data }));
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-layout">
      <section className="auth-brand">
        <div className="brand"><Mark /><span>Телесценарий</span></div>
        <div className="auth-intro">
          <h1>Конструктор<br />Telegram-ботов</h1>
          <p>Настраивайте диалоги, запускайте ботов и собирайте ответы в одном кабинете.</p>
          <div className="chat-sample" aria-hidden="true">
            <span>Как вы планируете участвовать?</span>
            <div><span>Очно</span><span>Онлайн</span></div>
          </div>
        </div>
      </section>
      <section className="auth-form">
        <form className="form" onSubmit={submit}>
          <div>
            <h2>{register ? "Создать аккаунт" : "Войти в кабинет"}</h2>
            <p className="muted">{register ? "Укажите электронную почту и пароль." : "Введите данные своего аккаунта."}</p>
          </div>
          <Notice>{error}</Notice>
          <label>Электронная почта
            <input name="email" type="email" autoComplete="email" maxLength={254} required />
          </label>
          <label>Пароль
            <input name="password" type="password" minLength={8} maxLength={128}
              autoComplete={register ? "new-password" : "current-password"} required />
            {register && <small>От 8 до 128 символов</small>}
          </label>
          <button type="submit" className="button primary full" disabled={busy}>
            {register ? "Зарегистрироваться" : "Войти"}
          </button>
          <div className="auth-switch">
            {register ? "Уже есть аккаунт?" : "Ещё нет аккаунта?"}{" "}
            <button type="button" className="text-button" disabled={busy} onClick={() => {
              setError("");
              setRegister((value) => !value);
            }}>
              {register ? "Войти" : "Зарегистрироваться"}
            </button>
          </div>
        </form>
      </section>
    </main>
  );
}
