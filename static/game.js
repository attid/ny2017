const $ = (id) => document.getElementById(id);
let busy = false,
  narration,
  errorTimer;
const sound = $("sound");
sound.hidden = !window.speechSynthesis;

function showError(message) {
  $("error").textContent = message;
  $("error").hidden = false;
  clearTimeout(errorTimer);
  errorTimer = setTimeout(() => ($("error").hidden = true), 5000);
}
function silence() {
  window.speechSynthesis?.cancel();
  sound.classList.remove("active");
}
sound.onclick = () => {
  if (sound.classList.contains("active")) return silence();
  const voice = new SpeechSynthesisUtterance(narration);
  voice.lang = "ru-RU";
  voice.rate = 0.9;
  voice.onend = () => sound.classList.remove("active");
  voice.onerror = (e) => {
    if (!["canceled", "interrupted"].includes(e.error))
      showError("Не удалось включить озвучку на этом устройстве.");
    sound.classList.remove("active");
  };
  sound.classList.add("active");
  window.speechSynthesis.speak(voice);
};
window.addEventListener("pagehide", silence);

function celebrate() {
  const layer = document.createElement("div");
  layer.className = "confetti";
  for (let i = 0; i < 68; i++) {
    const piece = document.createElement("i");
    piece.style.left = 100 * Math.random() + "%";
    piece.style.animationDelay = 1.4 * Math.random() + "s";
    layer.append(piece);
  }
  document.body.append(layer);
  setTimeout(() => layer.remove(), 4300);
}

function display(run, finished) {
  silence();
  const page = !run ? "welcome" : run.result ? "finish" : "quiz";
  document.body.className = page;
  for (const el of document.querySelectorAll("section")) el.hidden = el.id !== page;
  if (!run) {
    $("start").reset();
    $("preview").removeAttribute("src");
    $("winner").textContent = "";
    narration =
      "Какой ты супергерой? Ответь на десять вопросов и узнай свою суперсилу! Напиши своё имя и нажми «Начать квест».";
  } else if (run.result) {
    const [hero, power, story] = run.result;
    $("winner").textContent = run.name + ", ты — " + hero + "!";
    $("power").textContent = "Твоя суперсила — " + power + "!";
    $("story").textContent = story;
    const base = "/api/diploma/" + run.id + "/";
    $("preview").src = base + "preview";
    for (const format of ["png", "pdf"]) $(format).href = base + format;
    narration = ["Ты — " + hero + "!", $("power").textContent, story].join(" ");
    $("winner").focus({ preventScroll: true });
    if (finished) celebrate();
  } else {
    $("progress").textContent = "Вопрос " + (run.step + 1) + " из " + run.total;
    $("meter").replaceChildren(
      ...Array.from({ length: run.total }, (_, i) => {
        const span = document.createElement("span");
        span.className = i < run.step ? "done" : i === run.step ? "now" : "";
        return span;
      }),
    );
    $("question").textContent = run.question;
    $("options").replaceChildren(
      ...run.options.map((text, option) => {
        const button = document.createElement("button");
        const mark = document.createElement("b");
        mark.textContent = "АБВГ"[option];
        button.append(mark, text);
        button.onclick = () => {
          if (busy) return;
          button.classList.add("picked");
          update("answer", { id: run.id, step: run.step, option }, button);
        };
        return button;
      }),
    );
    narration = [run.question, ...run.options.map((a, i) => "АБВГ"[i] + ". " + a)].join(". ");
    $("question").focus({ preventScroll: true });
  }
  window.scrollTo(0, 0);
}

async function update(action, data, button) {
  if (busy) return;
  busy = true;
  $("error").hidden = true;
  try {
    const request = data
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Quest": "1" },
          body: JSON.stringify(data),
        }
      : {};
    const response = await fetch("/api/" + action, request);
    const run = await response.json();
    if (!response.ok) {
      showError(typeof run.detail === "string" ? run.detail : "Проверь имя и попробуй ещё раз.");
      return;
    }
    if (button) await new Promise((resolve) => setTimeout(resolve, 270));
    display(run, action === "answer");
  } catch {
    showError("Нет связи. Попробуй ещё раз.");
    if (action === "game") setTimeout(() => update("game"), 3000);
  } finally {
    button?.classList.remove("picked");
    busy = false;
  }
}
$("start").onsubmit = (event) => {
  event.preventDefault();
  update("start", { name: $("name").value });
};
$("restart").onclick = () => {
  if (confirm("Начать квест с первого вопроса?")) update("reset", {});
};
$("again").onclick = () => update("reset", {});
window.addEventListener("pageshow", () => update("game"));
