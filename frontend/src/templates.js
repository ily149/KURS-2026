export const stepKinds = {
  message: "Сообщение",
  question: "Текстовый вопрос",
  buttons: "Кнопки",
  end: "Завершение",
};

export function newStep(kind = "message") {
  return {
    id: crypto.randomUUID(), kind, text: "", next_step_id: null,
    options: kind === "buttons" ? [newOption(), newOption()] : [],
  };
}

export function newOption() {
  return { label: "", next_step_id: "" };
}

export function blankScenario() {
  const end = newStep("end");
  return { name: "", start_step_id: end.id, steps: [end] };
}

export function conferenceScenario() {
  return {
    name: "Регистрация на мероприятие",
    start_step_id: "welcome",
    steps: [
      { id: "welcome", kind: "message", text: "Здравствуйте! Добро пожаловать на регистрацию.",
        next_step_id: "name", options: [] },
      { id: "name", kind: "question", text: "Как вас зовут?", next_step_id: "format", options: [] },
      { id: "format", kind: "buttons", text: "В каком формате вы планируете участвовать?",
        next_step_id: null, options: [
          { label: "Очно", next_step_id: "finish" },
          { label: "Онлайн", next_step_id: "finish" },
        ] },
      { id: "finish", kind: "end", text: "Спасибо! Ваша регистрация завершена.",
        next_step_id: null, options: [] },
    ],
  };
}

export function stepTitle(step, index) {
  const text = step.text.trim().replace(/\s+/g, " ");
  return `${index + 1}. ${text ? text.slice(0, 52) + (text.length > 52 ? "…" : "") : stepKinds[step.kind]}`;
}
