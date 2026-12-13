const $ = (id) => document.getElementById(id);
let report, timer, opened;
function element(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}
function duration(seconds) {
  return Math.floor(seconds / 60) + " мин " + (seconds % 60) + " с";
}
function error(message) {
  $("error").hidden = !message;
  $("error").textContent = message;
}
function loggedIn(ok) {
  $("report").hidden = $("logout").hidden = !ok;
  $("login").hidden = ok;
  if (!ok) {
    clearTimeout(timer);
    $("detail").close();
    report = undefined;
    $("password").focus();
  }
}
async function post(path, body) {
  const res = await fetch("/api/admin/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Quest": "1" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error((await res.json()).detail);
}
$("login").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await post("login", { password: $("password").value });
    $("password").value = "";
    await refresh();
  } catch (e) {
    error(e.message);
  }
};
$("logout").onclick = async () => {
  try {
    await post("logout", {});
    location.replace("/admin");
  } catch {
    error("Не удалось выйти. Проверьте подключение.");
  }
};

function bar(title, count, total) {
  const line = element("div");
  line.className = "bar";
  const meter = element("progress");
  meter.max = total || 1;
  meter.value = count;
  meter.setAttribute("aria-label", title);
  line.append(element("span", title), meter, element("b", count));
  return line;
}

function summary() {
  const { heroes, questions } = report;
  const runs = report.runs.filter((r) => !r.excluded);
  const finished = runs.filter((r) => r.hero);
  const n = finished.length;
  const avg = n ? Math.round(finished.reduce((s, r) => s + r.updated - r.started, 0) / n) : 0;
  const metrics = [
    ["Начали", runs.length],
    ["Завершили", n + " · " + Math.round((100 * n) / (runs.length || 1)) + "%"],
    ["Не завершили", runs.length - n],
    ["Среднее время", n ? duration(avg) : "—"],
    ["Скачали диплом", runs.filter((r) => r.pdf || r.png).length],
  ];
  $("metrics").replaceChildren(
    ...metrics.map(([title, value]) => {
      const card = element("div");
      card.className = "metric";
      card.append(element("span", title), element("b", value));
      return card;
    }),
  );
  if ($("filter").options.length === 4) {
    for (const [id, [title]] of Object.entries(heroes)) $("filter").add(new Option(title, id));
  }
  $("heroes").replaceChildren(
    ...Object.entries(heroes).map(([id, [title]]) =>
      bar(title, finished.filter((r) => r.hero === id).length, n),
    ),
  );
  $("steps").replaceChildren(
    ...questions.map((_, i) =>
      bar("Вопрос " + (i + 1), runs.filter((r) => r.answers.length === i).length, runs.length - n),
    ),
  );
  $("answers").replaceChildren();
  questions.forEach((q, i) => {
    const votes = runs.filter((r) => r.answers.length > i).map((r) => r.answers[i]);
    $("answers").append(element("h3", i + 1 + ". " + q.text));
    q.options.forEach((o, j) =>
      $("answers").append(bar(o.text, votes.filter((v) => v === j).length, votes.length)),
    );
  });
}

function historyOf(run) {
  opened = run.id;
  $("exclude").textContent = run.excluded
    ? "Вернуть в статистику и CSV"
    : "Исключить из статистики и CSV";
  $("exclude").onclick = async () => {
    try {
      await post("runs/" + run.id, { excluded: !run.excluded });
      $("detail").close();
      await refresh();
    } catch {
      $("detail").close();
      error("Не удалось изменить прохождение.");
    }
  };
  $("participant").textContent = run.name + " · № " + run.id;
  $("history").replaceChildren(
    ...report.questions.map((q, i) => {
      const li = element("li", q.text);
      li.append(element("p", q.options[run.answers[i]]?.text || "Нет ответа"));
      return li;
    }),
  );
  if (!$("detail").open) $("detail").showModal();
}
$("close").onclick = () => $("detail").close();

function journal() {
  const query = $("search").value.trim().toLowerCase();
  const filter = $("filter").value;
  const rows = report.runs.filter((run) => {
    if (!run.name.toLowerCase().includes(query)) return false;
    if (filter === "excluded") return run.excluded;
    if (run.excluded) return false;
    if (filter === "done") return !!run.hero;
    if (filter === "pending") return !run.hero;
    return !filter || run.hero === filter;
  });
  $("empty").hidden = rows.length !== 0;
  $("rows").replaceChildren(
    ...rows.map((run) => {
      const tr = element("tr");
      const name = element("button", run.name);
      name.onclick = () => historyOf(run);
      const cell = element("td");
      cell.append(name);
      const downloads = [run.png && "PNG", run.pdf && "PDF"].filter(Boolean).join(", ");
      tr.append(
        element("td", run.id),
        cell,
        element("td", new Date(run.started * 1000).toLocaleString("ru-RU")),
        element("td", duration(run.updated - run.started)),
        element("td", run.answers.length + " / " + report.questions.length),
        element("td", report.heroes[run.hero]?.[0] || "Вопрос " + (run.answers.length + 1)),
        element("td", downloads || "—"),
      );
      return tr;
    }),
  );
}
$("search").oninput = $("filter").onchange = journal;
async function refresh() {
  clearTimeout(timer);
  try {
    const res = await fetch("/api/admin/stats");
    if (res.status === 401) return loggedIn(false);
    if (!res.ok) throw new Error();
    report = await res.json();
    error("");
    loggedIn(true);
    summary();
    journal();
    if ($("detail").open) historyOf(report.runs.find((r) => r.id === opened));
    $("sync").textContent =
      "Обновлено в " + new Date().toLocaleTimeString("ru-RU") + " · Автообновление каждые 10 секунд";
  } catch {
    error("Не удалось загрузить данные. Повторим через 10 секунд.");
  }
  timer = setTimeout(refresh, 10000);
}
refresh();
