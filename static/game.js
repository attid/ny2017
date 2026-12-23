const $ = (id) => document.getElementById(id);
let busy = false,
  errorTimer;
const sound = $("sound");
const music = $("music");
const musicError = "Не удалось включить музыку. Попробуй ещё раз.";

function showError(message) {
  $("error").textContent = message;
  $("error").hidden = false;
  clearTimeout(errorTimer);
  errorTimer = setTimeout(() => ($("error").hidden = true), 5000);
}
function setMusicEnabled(enabled) {
  sound.setAttribute("aria-pressed", String(enabled));
  sound.title = enabled ? "Выключить музыку" : "Включить музыку";
  if (!enabled) music.pause();
}

function resumeMusic(event) {
  if (sound.contains(event.target) || sound.getAttribute("aria-pressed") !== "true") return;
  if (music.paused) playMusic();
}

async function playMusic(automatic = false) {
  try {
    await music.play();
    if ($("error").textContent === musicError) $("error").hidden = true;
  } catch (error) {
    if (error.name === "AbortError") return;
    if (automatic && error.name === "NotAllowedError") {
      document.addEventListener("click", resumeMusic);
      document.addEventListener("keydown", resumeMusic);
      return;
    }
    setMusicEnabled(false);
    showError(musicError);
  }
}

sound.onclick = () => {
  const enabled = sound.getAttribute("aria-pressed") !== "true";
  setMusicEnabled(enabled);
  if (enabled) {
    if (music.error) music.load();
    playMusic();
  }
};
window.addEventListener("pageshow", () => {
  if (sound.getAttribute("aria-pressed") === "true") playMusic(true);
});
window.addEventListener("pagehide", () => music.pause());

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
  const page = !run ? "welcome" : run.result ? "finish" : "quiz";
  document.body.className = page;
  for (const el of document.querySelectorAll("section")) el.hidden = el.id !== page;
  if (!run) {
    $("start").reset();
    $("preview").removeAttribute("src");
    $("winner").textContent = "";
  } else if (run.result) {
    const [hero, power, story] = run.result;
    $("winner").textContent = run.name + ", ты — " + hero + "!";
    $("power").textContent = "Твоя суперсила — " + power + "!";
    $("story").textContent = story;
    const base = "/api/diploma/" + run.id + "/";
    $("preview").src = base + "preview";
    for (const format of ["png", "pdf"]) $(format).href = base + format;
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
        const mark = document.createElement("span");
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
$("again").onclick = () => update("reset", {});
window.addEventListener("pageshow", () => update("game"));
