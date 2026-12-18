"use strict";
// The page computes no statistics: it puts the fields of GET /results into Russian words.
// Names are typed by users, so every value reaches the page as text, never as HTML (REQ-20).

const view = document.getElementById("view");
const integer = new Intl.NumberFormat("ru-RU");
const percentFormat = new Intl.NumberFormat("ru-RU", { style: "percent", maximumFractionDigits: 1 });
const signed = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1, signDisplay: "exceptZero" });

const percent = (share) => percentFormat.format(share).replace(/\s%/, "%");
const points = (share) => signed.format(share * 100);

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children);
  return node;
}

async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("Сервис не отвечает. Проверьте, что он запущен, и попробуйте ещё раз.");
  }
  if (response.status === 404) throw new Error("Такого эксперимента нет.");
  if (!response.ok) throw new Error(`Сервис вернул ошибку ${response.status}. Попробуйте ещё раз.`);
  return response.json();
}

function table(headers, rows) {
  // headers: [title, isNumber]; rows: arrays of text or nodes
  const cell = (tag, content, isNumber) => el(tag, { className: isNumber ? "number" : "" }, content);
  return el("div", { className: "scroll" }, el("table", {},
    el("thead", {}, el("tr", {}, ...headers.map(([title, isNumber]) => cell("th", title, isNumber)))),
    el("tbody", {}, ...rows.map((row) =>
      el("tr", {}, ...row.map((content, i) => cell("td", content, headers[i][1]))))),
  ));
}

// --- list ---------------------------------------------------------------------

async function listView() {
  const experiments = await api("/experiments");
  if (experiments.length === 0) {
    return [
      el("h1", {}, "Экспериментов пока нет"),
      el("p", {}, "Создайте первый: задайте название и варианты, которые хотите сравнить."),
      el("a", { className: "button", href: "#/new" }, "Создать эксперимент"),
    ];
  }
  return [
    el("h1", {}, "Эксперименты"),
    table([["Название"], ["Варианты"], ["Создан"], ["Пользователей", true]], experiments.map((e) => [
      el("a", { href: `#/${e.id}` }, e.name || e.id),
      e.variants.map((v) => `${v.name} ${v.weight}%`).join(", "),
      el("span", { className: "nowrap" }, new Date(e.created_at).toLocaleDateString("ru-RU")),
      integer.format(e.users),
    ])),
  ];
}

// --- results ------------------------------------------------------------------

function whyNotComparable(control, treatment) {
  const empty = [control, treatment].filter((v) => v.users === 0).map((v) => `«${v.name}»`);
  if (empty.length > 0) return `Пока никто не получил вариант: ${empty.join(", ")}.`;
  if (control.conversions === 0) {
    return `У варианта «${control.name}» ещё нет ни одной конверсии, сравнивать не с чем.`;
  }
  return `В варианте «${control.name}» конверсия уже 100%, выше быть не может.`;
}

function whatIsMissing(c) {
  if (c.status !== "underpowered") return [];
  let text = `Для надёжной оценки нужно по ${integer.format(c.required_users_per_group)} пользователей на вариант`;
  if (c.additional_users_needed) text += `, не хватает ещё ${integer.format(c.additional_users_needed)}`;
  text += c.estimated_days_needed === null
    ? ". Срок пока не оценить: мало данных о скорости набора."
    : `. При нынешнем темпе это примерно дней: ${integer.format(Math.ceil(c.estimated_days_needed))}.`;
  return [
    el("p", {}, text),
    el("p", {}, "Не останавливайте тест, как только разница стала значимой: если проверять каждый день и " +
      "остановиться в удачный момент, ложных побед будет больше обычных 5%."),
  ];
}

function verdict(c, variants) {
  const control = variants.find((v) => v.name === c.control);
  const treatment = variants.find((v) => v.name === c.variant);
  if (c.status === "insufficient_data") {
    return el("section", { className: "verdict" },
      el("strong", {}, `«${c.variant}» и «${c.control}» пока нельзя сравнить`),
      el("p", {}, whyNotComparable(control, treatment)));
  }

  const { lower, upper } = c.confidence_interval;
  const range = el("p", {},
    `Разница конверсий: ${points(treatment.conversion_rate - control.conversion_rate)} п.п., ` +
    `с учётом погрешности от ${points(lower)} до ${points(upper)} п.п.`);

  if (c.significant) {
    const better = treatment.conversion_rate > control.conversion_rate;
    const caveat = c.status === "underpowered"
      ? [el("p", {}, "Выборка ещё небольшая, поэтому настоящая разница, скорее всего, меньше.")] : [];
    return el("section", { className: `verdict ${better ? "good" : "bad"}` },
      el("strong", {}, `«${c.variant}» работает ${better ? "лучше" : "хуже"}, чем «${c.control}»`),
      el("p", {}, `Конверсия ${percent(treatment.conversion_rate)} против ${percent(control.conversion_rate)}. ` +
        "Разница статистически значима: на случайность не похоже."),
      range, ...caveat, ...whatIsMissing(c));
  }

  const noticeable = c.min_detectable_effect === null
    ? "Данных так мало, что заметить нельзя никакой прирост."
    : `На этих данных надёжно заметен только прирост конверсии от ${percent(c.min_detectable_effect)} и больше.`;
  return el("section", { className: "verdict" },
    el("strong", {}, `Значимой разницы между «${c.variant}» и «${c.control}» нет`),
    el("p", {}, noticeable), range, ...whatIsMissing(c));
}

function srmText(srm) {
  if (!srm) return "Разделение трафика (SRM): пока не проверить, пользователей слишком мало.";
  return `Разделение трафика (SRM): ${srm.detected ? "не совпадает с заданным" : "совпадает с заданным"}, ` +
    `p-value ${shortNumber(srm.p_value)}.`;
}

const shortNumber = (value) => value === null ? "нет" : value < 0.0001 ? "< 0,0001"
  : value.toLocaleString("ru-RU", { maximumFractionDigits: 4 });

// English `warnings` of the API are not repeated: the verdict above says the same in Russian.
function details(comparisons, srm) {
  return el("details", {},
    el("summary", {}, "Подробности для аналитика"),
    table([["Сравнение"], ["Метод"], ["p-value", true], ["С поправкой", true]], comparisons.map((c) => [
      `${c.variant} / ${c.control}`, c.method ?? "нет", shortNumber(c.p_value), shortNumber(c.adjusted_p_value)])),
    el("p", { className: "muted" }, srmText(srm)));
}

function howToConnect(id, open) {
  const requests = `GET ${location.origin}/experiments/${id}/variant?user_id=ID_ПОЛЬЗОВАТЕЛЯ\n\n` +
    `POST ${location.origin}/events\n` +
    `{"experiment_id": "${id}", "user_id": "ID_ПОЛЬЗОВАТЕЛЯ", "event_type": "conversion"}`;
  const copy = el("button", { type: "button", className: "secondary", onclick: async () => {
    try {
      await navigator.clipboard.writeText(requests);
      copy.textContent = "Скопировано";
    } catch {
      copy.textContent = "Не получилось, выделите текст вручную";
    }
  } }, "Скопировать");
  return el("details", { open },
    el("summary", {}, "Как подключить к продукту"),
    el("p", {}, "Передайте разработчику два запроса. Первый узнаёт вариант для пользователя, " +
      "второй сообщает, что пользователь совершил целевое действие."),
    el("pre", {}, requests),
    copy);
}

async function resultsView(id) {
  const [experiments, results] = await Promise.all([
    api("/experiments"),
    api(`/experiments/${encodeURIComponent(id)}/results?check_srm=true`),
  ]);
  const experiment = experiments.find((e) => e.id === id);
  const { variants, significance, srm } = results;
  const hasUsers = variants.some((v) => v.users > 0);

  let conclusions = [el("p", {}, "Данных пока нет: ни один пользователь ещё не получил вариант.")];
  if (hasUsers) conclusions = srm?.detected ? [] : significance.comparisons.map((c) => verdict(c, variants));

  const alerts = [];
  if (srm?.detected) {
    alerts.push(el("p", { className: "notice warn" },
      "Вывод пока не показываем: пользователи распределились по вариантам не так, как задано. " +
      "Обычно это ошибка в подключении, покажите её разработчику."));
  }
  for (const { variant } of significance.zero_conversion_warnings) {
    alerts.push(el("p", { className: "notice warn" },
      `В варианте «${variant}» нет ни одной конверсии. Либо он правда не работает, либо события не доходят до сервиса.`));
  }

  return [
    el("a", { href: "#/" }, "Все эксперименты"),
    el("h1", {}, experiment?.name || id),
    el("p", { className: "muted" }, id),
    ...alerts,
    ...conclusions,
    table([["Вариант"], ["Доля трафика", true], ["Пользователей", true], ["Конверсий", true], ["Конверсия", true]],
      variants.map((v, i) => [
        i === 0 ? `${v.name} (контроль)` : v.name,
        experiment ? `${experiment.variants[i].weight}%` : "",
        integer.format(v.users), integer.format(v.conversions),
        v.users > 0 ? percent(v.conversion_rate) : "нет данных",
      ])),
    el("div", { className: "actions" },
      el("button", { type: "button", className: "secondary", onclick: render }, "Обновить")),
    ...(hasUsers ? [details(significance.comparisons, srm)] : []),
    howToConnect(id, !hasUsers),
  ];
}

// --- creation form ------------------------------------------------------------

function formProblem(name, variants) {
  if (variants.length < 2) return "Нужно минимум два варианта: контроль и новый.";
  if (!name) return "Введите название эксперимента.";
  if (variants.some((v) => !v.name)) return "Введите название каждого варианта.";
  if (new Set(variants.map((v) => v.name)).size < variants.length) return "Названия вариантов должны отличаться.";
  if (variants.some((v) => !Number.isInteger(v.weight) || v.weight < 1)) {
    return "Доля каждого варианта — целое число от 1.";
  }
  const total = variants.reduce((sum, v) => sum + v.weight, 0);
  return total === 100 ? null : `Доли должны давать в сумме 100%, сейчас ${total}%.`;
}

function createView() {
  const name = el("input", { id: "name", required: true, maxLength: 200, autocomplete: "off" });
  const rows = el("div");
  const error = el("p", { className: "error", role: "alert" });
  const submit = el("button", { type: "submit" }, "Создать эксперимент");
  let nextId = 0;
  let weightsTyped = false; // once the owner typed a weight, it is theirs: never overwrite it

  const relabel = () => [...rows.children].forEach((row, i) => {
    row.querySelector(".name-label").textContent = i === 0 ? "Контроль (как сейчас)" : `Новый вариант ${i}`;
    row.querySelector("button").hidden = i === 0 || rows.children.length <= 2;
  });
  const splitEvenly = () => {
    if (weightsTyped) return;
    const weights = [...rows.querySelectorAll(".weight")];
    const base = Math.floor(100 / weights.length);
    weights.forEach((input, i) => { input.value = base + (i < 100 % weights.length ? 1 : 0); });
  };
  const addRow = (value) => {
    const id = nextId++;
    const row = el("div", { className: "variant" },
      el("div", {}, el("label", { className: "name-label", htmlFor: `variant-${id}` }),
        el("input", { id: `variant-${id}`, className: "variant-name", value, maxLength: 200, autocomplete: "off" })),
      el("div", {}, el("label", { htmlFor: `weight-${id}` }, "Доля, %"),
        el("input", { id: `weight-${id}`, className: "weight", type: "number", min: 1, max: 99, step: 1,
          oninput: () => { weightsTyped = true; } })),
      el("button", { type: "button", className: "secondary", onclick: () => {
        row.remove(); relabel(); splitEvenly();
      } }, "Убрать"));
    rows.append(row);
    relabel();
    splitEvenly();
  };
  addRow("control");
  addRow("treatment");

  const onsubmit = async (event) => {
    event.preventDefault();
    const variants = [...rows.children].map((row) => ({
      name: row.querySelector(".variant-name").value.trim(),
      weight: Number(row.querySelector(".weight").value),
    }));
    const problem = formProblem(name.value.trim(), variants);
    error.textContent = problem ?? "";
    if (problem) return;
    submit.disabled = true;
    try {
      const created = await api("/experiments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.value.trim(), variants }),
      });
      location.hash = `#/${created.id}`;
    } catch (failure) {
      error.textContent = failure.message;
      submit.disabled = false;
    }
  };

  return [
    el("a", { href: "#/" }, "Все эксперименты"),
    el("h1", {}, "Новый эксперимент"),
    el("form", { onsubmit, noValidate: true },
      el("p", {}, el("label", { htmlFor: "name" }, "Название"), name),
      el("h2", {}, "Варианты"),
      el("p", { className: "muted" }, "Первый вариант — контроль: с ним сравниваются все остальные."),
      rows,
      el("button", { type: "button", className: "secondary", onclick: () => addRow("") }, "Добавить вариант"),
      error,
      el("div", { className: "actions" }, submit)),
  ];
}

// --- routing ------------------------------------------------------------------

let latest = 0;

async function render() {
  const turn = ++latest; // a slow answer must not replace a page opened after it
  const route = location.hash.replace(/^#\/?/, "");
  let nodes;
  try {
    nodes = await (route === "" ? listView() : route === "new" ? createView() : resultsView(route));
  } catch (failure) {
    nodes = [
      el("h1", {}, "Не получилось открыть"),
      el("p", {}, failure.message),
      el("div", { className: "actions" }, el("button", { type: "button", onclick: render }, "Попробовать ещё раз")),
      el("a", { href: "#/" }, "Все эксперименты"),
    ];
  }
  if (turn === latest) view.replaceChildren(...nodes);
}

window.addEventListener("hashchange", render);
render();
