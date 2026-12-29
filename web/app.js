"use strict";

const $ = selector => document.querySelector(selector);
const data = window.EVENT_DATA || {};
const events = data.events || [];
const sources = data.sources || [];
const people = ["Дмитрий Ватолин", "Антон Конушин", "Иван Оселедец"];
const moscow = { timeZone: "Europe/Moscow" };
const today = new Date().toLocaleDateString("sv-SE", moscow);
const calendarDay = new Intl.DateTimeFormat("ru", { ...moscow, day: "numeric", month: "short", year: "numeric" });
const pageSize = 20;
let view = "feed";
let person = "";
let limit = pageSize;

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function sourceLink(text, url) {
  const link = el("a", text);
  let target;
  try { target = new URL(url); } catch { return link; }
  if (["https:", "http:"].includes(target.protocol) && !target.username && !target.password) {
    link.href = target.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
  }
  return link;
}

function formatDay(value) {
  return value && Number.isFinite(Date.parse(value)) ? calendarDay.format(new Date(value)) : "Нет даты";
}

function archived(event) {
  const known = [event.event_end, event.event_start, event.registration_end].filter(Boolean);
  return known.length > 0 && known.every(date => date < today);
}

function currentDeadline(event) {
  return event.registration_end >= today && !(event.registration_start > today);
}

function relativeDay(day) {
  const days = (Date.parse(day) - Date.parse(today)) / 86400000;
  return ["Сегодня", "Завтра", "Послезавтра"][days];
}

function renderEvent(event, index) {
  const card = el("article");
  card.id = "event-" + index;
  card.tabIndex = -1;
  const meta = el("div", "", "meta");
  meta.append(el("span", event.kind || "Упоминание", "kind"));
  const age = Date.now() - Date.parse(event.first_seen);
  if (age >= 0 && age < 86400000 && !archived(event)) {
    const badge = el("span", "Новое", "new");
    badge.title = "Впервые найдено за последние 24 часа";
    meta.append(badge);
  }
  if (event.published_at) meta.append(el("span", formatDay(event.published_at)));
  if (event.registration_end && event.registration_end < today) {
    meta.append(el("span", "Срок регистрации прошёл", "expired"));
  } else if (currentDeadline(event) && relativeDay(event.registration_end)) {
    meta.append(el("span", "Дедлайн " + relativeDay(event.registration_end).toLowerCase(), "soon"));
  }
  const heading = el("h2");
  heading.append(sourceLink(event.title, event.url));
  card.append(meta, heading);
  if (event.summary && event.summary !== event.title) card.append(el("p", event.summary));

  const tags = el("div", "", "tags");
  for (const name of event.people) tags.append(el("span", name, "name"));
  for (const topic of event.topics) tags.append(el("span", topic));
  if (tags.childElementCount) card.append(tags);

  const dates = el("dl");
  for (const [field, label] of [
    ["registration_start", "Приём заявок с"],
    ["registration_end", "Приём заявок до"],
    ["event_start", "Начало события"],
    ["event_end", "Окончание события"]
  ]) {
    if (field === "event_end" && !event[field]) continue;
    const date = event[field];
    const item = el("div");
    item.append(el("dt", label), el("dd", date ? formatDay(date) : "Не указано", date ? "" : "unknown"));
    dates.append(item);
  }
  if (event.kind || event.registration_start || event.registration_end || event.event_start || event.event_end) card.append(dates);
  const footer = el("footer");
  footer.append(el("span", event.verified ? "Разбор Mistral" : "По ключевым словам"));
  footer.append(sourceLink((event.source || "Источник") + " ↗", event.url));
  card.append(footer);
  return card;
}

function deadlines(items) {
  const upcoming = $("#upcoming");
  upcoming.replaceChildren();
  const nearest = items.filter(currentDeadline)
    .sort(byDate("registration_end")).slice(0, 5);
  for (const event of nearest) {
    const day = event.registration_end;
    const label = relativeDay(day);
    const button = el("button");
    button.append(el("strong", label || formatDay(day), label ? "urgent" : ""), el("span", event.title));
    button.onclick = () => {
      const index = items.indexOf(event);
      if (index >= limit) {
        limit = index + pageSize;
        render();
      }
      const card = $("#event-" + index);
      card.focus({ preventScroll: true });
      card.scrollIntoView({ block: "center" });
    };
    upcoming.append(button);
  }
  if (!nearest.length) upcoming.append(el("p", "В этой подборке нет предстоящих сроков регистрации."));
}

const normalize = text => text.toLowerCase().replaceAll("ё", "е");
const byDate = field => (a, b) => (a[field] || "9999-12-31").localeCompare(b[field] || "9999-12-31");

function render() {
  const query = normalize($("#query").value.trim());
  const kind = $("#kind").value;
  const topic = $("#topic").value;
  const order = $("#order").value;
  const current = $("#current").checked;
  const items = events.filter(event => {
    if (view === "people") {
      if (!event.people.length || (person && !event.people.includes(person))) return false;
    } else if (archived(event) !== (view === "archive")) return false;
    if (current && !currentDeadline(event)) return false;
    if (kind && kind !== event.kind) return false;
    if (topic && !event.topics.includes(topic)) return false;
    const text = [event.title, event.summary, event.kind, event.source, ...event.topics, ...event.people];
    return !query || normalize(text.join(" ")).includes(query);
  });
  items.sort((a, b) => (Date.parse(b.published_at) || 0) - (Date.parse(a.published_at) || 0));
  if (order !== "recent") items.sort(byDate(order));
  $("#count").textContent = "Найдено " + items.length;
  $("#reset").hidden = !(query || kind || topic || person || current);
  $("#more").hidden = items.length <= limit;
  $("#events").replaceChildren(...items.slice(0, limit).map(renderEvent));
  if (!items.length) {
    const empty = el("div", "", "empty");
    const noData = !data.updated_at && !events.length;
    empty.append(el("h2", noData ? "Пока нет данных" : "Здесь пока пусто"));
    const help = $("#reset").hidden ? "Проверьте источники или выберите другой раздел." : "Попробуйте сбросить фильтры.";
    empty.append(el("p", noData ? "Лента появится после первого сбора событий." : help));
    $("#events").append(empty);
  }
  deadlines(items);
}

function selectPerson(name) {
  person = name;
  for (const button of $("#people").children) button.setAttribute("aria-pressed", button.value === person);
  limit = pageSize;
  render();
}

function resetFilters() {
  $("#query").value = $("#kind").value = $("#topic").value = "";
  $("#current").checked = false;
  selectPerson("");
}

for (const name of ["", ...people]) {
  const button = el("button", name || "Все персоны");
  button.value = name;
  button.onclick = () => selectPerson(name);
  $("#people").append(button);
}
for (const button of document.querySelectorAll("nav button")) {
  button.onclick = () => {
    view = button.dataset.view;
    for (const tab of document.querySelectorAll("nav button")) tab.setAttribute("aria-pressed", tab === button);
    $("h1").textContent = { feed: "События в IT", people: "Персоны", archive: "Архив событий" }[view];
    $("#people").hidden = view !== "people";
    $("#current-filter").hidden = view === "archive";
    $("#description").hidden = view === "feed";
    $("#description").textContent = view === "people" ? "Все упоминания, включая архивные публикации."
      : "Прошли все известные сроки регистрации и проведения.";
    resetFilters();
  };
}
for (const [id, values] of [["#kind", events.map(e => e.kind)], ["#topic", events.flatMap(e => e.topics)]]) {
  for (const value of [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b, "ru"))) {
    $(id).append(new Option(value, value));
  }
}
for (const field of ["#query", "#topic", "#kind", "#order", "#current"]) {
  $(field).oninput = () => { limit = pageSize; render(); };
}
$("#reset").onclick = resetFilters;
$("#more").onclick = () => { limit += pageSize; render(); };
$("#demo").hidden = !data.demo;
if (data.updated_at) {
  const date = new Date(data.updated_at);
  const time = date.toLocaleTimeString("ru", { ...moscow, hour: "2-digit", minute: "2-digit" });
  $("#updated").textContent = "Обновлено " + formatDay(data.updated_at) + " в " + time + " мск";
}
const successful = sources.filter(source => source.status === "ok").length;
$("#health").hidden = !sources.length;
$("#health").textContent = successful + "/" + sources.length;
if (successful < sources.length) $("#health").className = "warning";
$("#sources").onclick = () => $("dialog").showModal();
for (const source of sources) {
  const row = el("div");
  row.append(sourceLink(source.name + " ↗", source.url));
  row.append(source.status === "ok" ? el("span", "Получено " + source.count) : el("span", source.status, "warning"));
  $("#source-list").append(row);
}
if (!sources.length) $("#source-list").append(el("p", "Статус появится после первого сбора."));
$("#deadlines").open = !matchMedia("(max-width: 860px)").matches;
render();
