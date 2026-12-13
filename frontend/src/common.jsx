import { useEffect, useState } from "react";
import { api } from "./api.js";

export function Notice({ children, success = false }) {
  if (!children) return null;
  return <div className={`notice ${success ? "success" : "error"}`} role={success ? "status" : "alert"}>{children}</div>;
}

export function Status({ bot }) {
  const label = { running: "Работает", stopped: "Остановлен", error: "Ошибка запуска" };
  return <span className={`status ${bot.status}`}>{label[bot.status]}</span>;
}

export function Empty({ title, children }) {
  return <div className="empty panel"><h2>{title}</h2><p>{children}</p></div>;
}

export function Mark() {
  return <span className="mark" aria-hidden="true"><span /></span>;
}

export function useQuery(path) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState({ path: null });
  useEffect(() => {
    const controller = new AbortController();
    api(path, { signal: controller.signal }).then(
      (data) => {
        if (!controller.signal.aborted) setResult({ path, data });
      },
      (error) => {
        if (!controller.signal.aborted) {
          setResult((current) => ({
            path, data: current.path === path ? current.data : undefined, error: error.message,
          }));
        }
      },
    );
    return () => controller.abort();
  }, [path, revision]);
  return {
    ...(result.path === path ? result : {}),
    reload: () => setRevision((value) => value + 1),
  };
}
