// Ответы API используют единый формат ошибок, включая ошибки валидации.
export async function api(path, { method = "GET", data, signal } = {}) {
  const headers = {};
  if (method !== "GET") headers["X-Builder-Request"] = "1";
  if (data !== undefined) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(`/api${path}`, {
      method, headers, signal, body: data === undefined ? undefined : JSON.stringify(data),
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error("Сервер недоступен. Проверьте подключение и повторите попытку.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const error = new Error(body.detail || "Не удалось выполнить запрос.");
    error.status = response.status;
    throw error;
  }
  if (response.status === 204) return null;
  return response.json();
}
