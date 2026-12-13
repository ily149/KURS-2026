import { useEffect, useState } from "react";
import { api } from "./api.js";
import { Notice, useQuery } from "./common.jsx";
import { blankScenario, conferenceScenario, newOption, newStep, stepKinds, stepTitle } from "./templates.js";

function Destination({ label, steps, value, onChange }) {
  return (
    <label>{label}
      <select value={value || ""} onChange={(event) => onChange(event.target.value)} required>
        <option value="">Выберите шаг</option>
        {steps.map((step, index) => <option key={step.id} value={step.id}>{stepTitle(step, index)}</option>)}
      </select>
    </label>
  );
}

function StepFields({ step, steps, change }) {
  function typeChanged(event) {
    const kind = event.target.value;
    change({
      kind,
      options: kind === "buttons" ? [newOption(), newOption()] : [],
      next_step_id: null,
    });
  }

  function editOption(index, fields) {
    change({ options: step.options.map((option, i) => i === index ? { ...option, ...fields } : option) });
  }

  const withNext = step.kind === "message" || step.kind === "question";
  return (
    <div className="form">
      <label>Тип шага
        <select value={step.kind} onChange={typeChanged}>
          {Object.entries(stepKinds).map(([key, title]) => <option value={key} key={key}>{title}</option>)}
        </select>
      </label>
      <label>Текст сообщения
        <textarea value={step.text} onChange={(event) => change({ text: event.target.value })}
          maxLength={4000} rows={4} required />
      </label>
      {withNext && <Destination label="Следующий шаг" steps={steps} value={step.next_step_id}
        onChange={(value) => change({ next_step_id: value || null })} />}
      {step.kind === "buttons" && <div className="option-list">
        {step.options.map((option, index) => (
          <div className="option-row" key={index}>
            <label>{`Кнопка ${index + 1}`}
              <input value={option.label} onChange={(event) => editOption(index, { label: event.target.value })}
                maxLength={80} required />
            </label>
            <Destination label={`Переход для кнопки ${index + 1}`} steps={steps} value={option.next_step_id}
              onChange={(value) => editOption(index, { next_step_id: value })} />
            <button type="button" className="button secondary icon-button"
              aria-label={`Удалить кнопку ${index + 1}`} title={`Удалить кнопку ${index + 1}`}
              disabled={step.options.length <= 2}
              onClick={() => change({ options: step.options.filter((_, i) => i !== index) })}>×</button>
          </div>
        ))}
        <button type="button" className="button secondary" disabled={step.options.length >= 8}
          onClick={() => change({ options: [...step.options, newOption()] })}>＋ Добавить кнопку</button>
      </div>}
      {step.kind === "end" && <p className="muted">После сообщения анкета будет считаться завершённой.</p>}
    </div>
  );
}

function missingFields(step) {
  if (!step.text.trim()) return "введите текст сообщения";
  if (step.kind === "buttons" && step.options.some((option) => !option.label.trim() || !option.next_step_id)) {
    return "задайте подписи и переходы всех кнопок";
  }
  if (["message", "question"].includes(step.kind) && !step.next_step_id) return "укажите следующий шаг";
  return "";
}

function ScenarioForm({ initial, bot, onSave }) {
  const [persisted, setPersisted] = useState(initial);
  const [draft, setDraft] = useState(() => initial || blankScenario());
  const [selected, setSelected] = useState(draft.start_step_id);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState({});
  const dirty = persisted ? JSON.stringify(persisted) !== JSON.stringify(draft) : Boolean(draft.name || draft.steps.some((step) => step.text));
  const active = draft.steps.find((step) => step.id === selected);
  const locked = bot.enabled || busy;

  useEffect(() => {
    if (!dirty) return;
    function warn(event) {
      event.preventDefault();
      event.returnValue = "";
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  function update(fields) {
    setNotice({});
    setDraft((current) => ({ ...current, ...fields }));
  }

  function changeStep(fields) {
    update({ steps: draft.steps.map((step) => step.id === selected ? { ...step, ...fields } : step) });
  }

  function removeStep() {
    // При удалении сбрасываем все входящие ссылки, чтобы редактор показал пустые поля.
    const steps = draft.steps.filter((step) => step.id !== selected).map((step) => ({
      ...step,
      next_step_id: step.next_step_id === selected ? null : step.next_step_id,
      options: step.options.map((option) => ({
        ...option, next_step_id: option.next_step_id === selected ? "" : option.next_step_id,
      })),
    }));
    const first = draft.start_step_id === selected ? steps[0].id : draft.start_step_id;
    update({ steps, start_step_id: first });
    setSelected(first);
  }

  async function save(event) {
    event.preventDefault();
    if (!draft.name.trim()) {
      setNotice({ error: "Введите название сценария." });
      return;
    }
    for (const [index, step] of draft.steps.entries()) {
      const problem = missingFields(step);
      if (problem) {
        setSelected(step.id);
        setNotice({ error: `Шаг ${index + 1}: ${problem}.` });
        return;
      }
    }
    setBusy(true);
    setNotice({});
    try {
      const saved = await api(`/bots/${bot.id}/scenario`, { method: "PUT", data: draft });
      setPersisted(saved);
      setDraft(saved);
      setNotice({ success: "Сценарий сохранён." });
      onSave();
    } catch (failure) {
      setNotice({ error: failure.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={save} noValidate>
      <Notice>{notice.error}</Notice>
      <Notice success>{notice.success}</Notice>
      {bot.enabled && <Notice>Остановите бота, чтобы изменить сценарий.</Notice>}
      <div className="stack">
        <fieldset className="panel scenario-header" disabled={locked}>
          <div className="section-heading">
            <h2>Параметры сценария</h2>
            {!persisted && !dirty && <button className="button secondary" type="button" onClick={() => {
              const template = conferenceScenario();
              update(template);
              setSelected(template.start_step_id);
            }}>Загрузить пример</button>}
          </div>
          <div className="two-fields">
            <label>Название сценария
              <input value={draft.name} onChange={(event) => update({ name: event.target.value })}
                placeholder="Регистрация на мероприятие" maxLength={80} required />
            </label>
            <Destination label="Начальный шаг" steps={draft.steps} value={draft.start_step_id}
              onChange={(value) => update({ start_step_id: value })} />
          </div>
        </fieldset>
        <div className="editor-grid">
          <section className="panel step-list">
            <h2>Шаги</h2>
            <ol>
              {draft.steps.map((step, index) => (
                <li key={step.id}>
                  <button type="button" className={selected === step.id ? "current-step" : ""}
                    aria-pressed={selected === step.id} onClick={() => setSelected(step.id)}>
                    <span>{stepTitle(step, index)}</span><small>{stepKinds[step.kind]}</small>
                  </button>
                </li>
              ))}
            </ol>
            <button type="button" className="button secondary full" disabled={locked || draft.steps.length >= 100}
              onClick={() => {
                const step = newStep();
                update({ steps: [...draft.steps, step] });
                setSelected(step.id);
              }}>＋ Добавить шаг</button>
          </section>
          <fieldset className="panel step-detail" disabled={locked}>
            <div className="section-heading">
              <h2>Шаг {draft.steps.indexOf(active) + 1}</h2>
              <button type="button" className="text-button delete-step"
                disabled={draft.steps.length <= 1} onClick={removeStep}>Удалить шаг</button>
            </div>
            <StepFields step={active} steps={draft.steps} change={changeStep} />
          </fieldset>
        </div>
        <div className="actions save-bar">
          <button type="submit" className="button primary" disabled={locked}>{busy ? "Сохранение…" : "Сохранить сценарий"}</button>
          {dirty && <span className="muted">Есть несохранённые изменения</span>}
        </div>
      </div>
    </form>
  );
}

export default function ScenarioEditor({ bot, onSave }) {
  const result = useQuery(`/bots/${bot.id}/scenario`);
  if (result.error) return <Notice>{result.error}</Notice>;
  if (result.data === undefined) return <p role="status">Загрузка сценария…</p>;
  return <ScenarioForm initial={result.data} bot={bot} onSave={onSave} />;
}
