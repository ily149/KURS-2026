import { useState } from "react";
import { Link, Navigate, Route, Routes, NavLink, useNavigate } from "react-router-dom";
import { api } from "./api.js";
import Auth from "./Auth.jsx";
import { Dashboard, BotPage } from "./Bots.jsx";
import { Mark, Notice, useQuery } from "./common.jsx";

function AccountLayout({ user, onLogout }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function logout() {
    setBusy(true);
    setError("");
    try {
      await api("/auth/logout", { method: "POST" });
      onLogout();
    } catch (failure) {
      setError(failure.message);
      setBusy(false);
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Link className="brand" to="/"><Mark /><span>Телесценарий</span></Link>
        <nav aria-label="Основная навигация">
          <NavLink to="/" end>Мои боты</NavLink>
          <a href="/api/docs" target="_blank" rel="noreferrer">Документация API <span aria-hidden="true">↗</span></a>
        </nav>
        <div className="account">
          <span className="avatar" aria-hidden="true">{user.email[0].toUpperCase()}</span>
          <div className="account-info"><strong>Ваш аккаунт</strong><small title={user.email}>{user.email}</small></div>
          <button className="text-button" type="button" disabled={busy} onClick={logout}>Выйти</button>
        </div>
      </aside>
      <main className="main-content">
        <Notice>{error}</Notice>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/bots/:botId/:section?" element={<BotPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}

export default function App() {
  const session = useQuery("/auth/me");
  const [override, setOverride] = useState(undefined);
  const navigate = useNavigate();
  const user = override === undefined ? session.data : override;
  if (user) {
    return <AccountLayout user={user} onLogout={() => {
      navigate("/", { replace: true });
      setOverride(null);
    }} />;
  }
  if (session.error || override === null) {
    return <Auth onLogin={(account) => setOverride(account)} />;
  }
  return <main className="boot" role="status">Загрузка кабинета…</main>;
}
