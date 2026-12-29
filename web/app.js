"use strict";

const $ = selector => document.querySelector(selector);
const data = window.EVENT_DATA || {};
const events = data.events || [];
const sources = data.sources || [];
const people = ["Дмитрий Ватолин", "Антон Конушин", "Иван Оселедец"];
const contestKinds = new Set(["Хакатон", "Кейс-чемпионат", "Соревнование", "Конкурс", "Олимпиада"]);
const publicationKinds = new Set(["Материалы", "Новость", "Запись", "Публикация", "Упоминание", "Обновление сайта", "Медиа"]);
const moscow = { timeZone: "Europe/Moscow" };
const moscowDay = () => new Date().toLocaleDateString("sv-SE", moscow);
let today = moscowDay();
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

function originalLink(event) {
  const link = sourceLink("", event.url);
  if (!link.href) return el("span", "Оригинал недоступен");
  const host = new URL(link.href).hostname;
  const isPost = /(^|\.)(t\.me|telegram\.me|vk\.ru|vk\.com)$/.test(host);
  link.textContent = isPost ? "Открыть пост ↗" : "Открыть оригинал ↗";
  link.setAttribute("aria-label", link.textContent.slice(0, -2) + " «" + event.title + "»");
  return link;
}

function nextStep(event) {
  if (event.event_status === "cancelled") return "Проверьте у организатора, объявили ли новые даты.";
  if (registrationClosed(event)) {
    return "Приём заявок завершён. Проверьте в оригинале, доступна ли запись или повторный набор.";
  }
  if (archived(event)) return "Проверьте, опубликовал ли организатор запись или материалы.";
  return event.action || "Прочитайте публикацию в источнике.";
}

function formatDay(value) {
  return value && Number.isFinite(Date.parse(value)) ? calendarDay.format(new Date(value)) : "Нет даты";
}

// Source dates have day precision. Both days of a range are inclusive.
function phaseOf(event) {
  const { event_start: start, event_end: end } = event;
  if (event.event_status === "cancelled" || event.event_status === "finished") return event.event_status;
  if (end && end < today) return "finished";
  if (event.event_status === "running" && end) return "running";
  if (start > today) return "upcoming";
  if (start === today || (start && end)) return "running";
  if (!start && !end && !event.registration_start && !event.registration_end && publicationKinds.has(event.kind)) {
    return "publication";
  }
  return "unknown";
}

function phaseLabel(event, phase) {
  switch (phase) {
    case "upcoming":
      return "Старт " + (relativeDay(event.event_start)?.toLowerCase() || formatDay(event.event_start));
    case "running": return event.event_start === today ? "Старт сегодня" : "Идёт сейчас";
    case "finished": return "Завершилось";
    case "cancelled": return "Отменено";
    case "unknown": return event.event_start ? "Окончание неизвестно" : "Старт неизвестен";
  }
}

function registrationClosed(event) {
  if (event.registration_closed && !(event.registration_start > today)) return true;
  return Boolean(event.registration_end && event.registration_end < today);
}

function archived(event) {
  return ["finished", "cancelled"].includes(phaseOf(event)) ||
    (!event.event_start && !event.event_end && registrationClosed(event));
}

function currentDeadline(event) {
  return !archived(event) && !registrationClosed(event) && event.registration_end >= today && !(event.registration_start > today);
}

function matchesPhase(event, filter, uncertain) {
  if (filter === "all") return true;
  const phase = phaseOf(event);
  if (filter === "signup" && registrationClosed(event)) return false;
  if (filter === "signup" || filter === "upcoming" || filter === "week") {
    // A past start without an end is uncertain, but cannot be a future start.
    if (phase === "unknown") return uncertain && !event.event_start;
    return phase === "upcoming" && (filter !== "week" || daysUntil(event.event_start) <= 7);
  }
  if (filter === "running" && uncertain && phase === "unknown") return true;
  return phase === filter;
}

function daysUntil(day) {
  return (Date.parse(day) - Date.parse(today)) / 86400000;
}

function relativeDay(day) {
  return ["Сегодня", "Завтра", "Послезавтра"][daysUntil(day)];
}

// Earlier verified cards used Mistral and did not store the provider.
function providerName(provider = "Mistral") {
  return ["OpenAI", "Mistral"].includes(provider) ? provider : "ИИ";
}

function renderEvent(event, index) {
  const card = el("article");
  card.id = "event-" + index;
  card.tabIndex = -1;
  const meta = el("div", "", "meta");
  meta.append(el("span", event.kind || (event.people.length ? "Упоминание" : "Публикация"), "kind"));
  const phase = phaseOf(event);
  if (phase !== "publication") meta.append(el("span", phaseLabel(event, phase), "phase " + phase));
  const age = Date.now() - Date.parse(event.first_seen);
  if (age >= 0 && age < 86400000 && !archived(event)) {
    const badge = el("span", "Новое", "new");
    badge.title = "Впервые найдено за последние 24 часа";
    meta.append(badge);
  }
  if (event.published_at) meta.append(el("span", formatDay(event.published_at)));
  if (registrationClosed(event)) {
    meta.append(el("span", "Регистрация закрыта", "expired"));
  } else if (currentDeadline(event) && relativeDay(event.registration_end)) {
    meta.append(el("span", "Дедлайн " + relativeDay(event.registration_end).toLowerCase(), "soon"));
  }
  const heading = el("h2");
  heading.append(sourceLink(event.title, event.url));
  card.append(meta, heading);
  if (event.summary && event.summary !== event.title) card.append(el("p", event.summary));

  const action = el("div", "", "action");
  action.append(el("strong", "Что сделать"), el("p", nextStep(event)));
  card.append(action);

  if (event.people.length) {
    const tags = el("div", "", "tags");
    for (const name of event.people) tags.append(el("span", name));
    card.append(tags);
  }

  const dates = el("dl");
  for (const [field, label] of [
    ["registration_start", "Приём заявок с"],
    ["registration_end", "Приём заявок до"],
    ["event_start", "Начало события"],
    ["stage_start", "Начало этапа"],
    ["event_end", "Окончание события"]
  ]) {
    const date = event[field];
    if (!date) continue;
    const item = el("div");
    item.append(el("dt", label), el("dd", formatDay(date)));
    dates.append(item);
  }
  if (dates.childElementCount) card.append(dates);
  const footer = el("footer");
  const origin = el("div", "", "origin");
  const mixed = event.reviewed_fields && event.reviewed_fields.length < 3;
  const analysis = event.verified ? "Разбор " + providerName(event.provider) + (mixed ? " + локально" : "") : "Локальный разбор";
  origin.append(el("strong", event.source || "Источник"), el("span", analysis));
  footer.append(origin, originalLink(event));
  card.append(footer);
  if (event.other_sources?.length) {
    const extra = el("div", "", "extra-sources");
    for (const source of event.other_sources) {
      const link = sourceLink(source.name + " ↗", source.url);
      if (link.href) extra.append(link);
    }
    if (extra.childElementCount) {
      const row = el("div", "", "also");
      row.append(el("span", "Также в"), extra);
      card.append(row);
    }
  }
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
const byDate = field => (a, b) => {
  const first = a[field], second = b[field];
  if (!first || !second) return Number(!first) - Number(!second);
  if ((first < today) !== (second < today)) return first < today ? 1 : -1;
  return first < today ? second.localeCompare(first) : first.localeCompare(second);
};

function priority(event) {
  const phase = phaseOf(event);
  if (archived(event)) return 5;
  if (phase === "upcoming") return registrationClosed(event) ? 3 : 0;
  if (phase === "running") return 2;
  if (!registrationClosed(event) && event.registration_end >= today) return 1;
  return 4;
}

const nextOrder = [byDate("event_start"), byDate("registration_end"), byDate("event_end"), byDate("event_start")];
function byNext(a, b) {
  const first = priority(a), second = priority(b);
  return first - second || nextOrder[first]?.(a, b) || 0;
}

function render() {
  today = moscowDay();
  const query = normalize($("#query").value.trim());
  const kind = $("#kind").value;
  const order = $("#order").value;
  const phase = $("#phase").value || "all";
  const uncertain = $("#uncertain").checked;
  const allowUnknown = ["signup", "upcoming", "week", "running"].includes(phase);
  const current = $("#current").checked;
  const items = events.filter(event => {
    if (view === "people") {
      if (!event.people.length || (person && !event.people.includes(person))) return false;
    } else if (view === "archive" && !archived(event)) return false;
    if (current && !currentDeadline(event)) return false;
    if (kind === "contests" ? !contestKinds.has(event.kind) : kind && kind !== event.kind) return false;
    if (!matchesPhase(event, phase, uncertain)) return false;
    if (!query) return true;
    const text = [event.title, event.summary, nextStep(event), event.kind, event.source, ...event.people,
                  ...(event.other_sources || []).map(source => source.name)];
    return normalize(text.join(" ")).includes(query);
  });
  items.sort((a, b) => (Date.parse(b.published_at) || 0) - (Date.parse(a.published_at) || 0));
  if (order === "next") items.sort(byNext);
  else if (order !== "recent") items.sort(byDate(order));
  if (allowUnknown && uncertain && order === "next") {
    items.sort((a, b) => Number(phaseOf(a) === "unknown") - Number(phaseOf(b) === "unknown"));
  }
  $("#uncertain-filter").hidden = !allowUnknown;
  const unknown = items.filter(event => phaseOf(event) === "unknown").length;
  const hints = [];
  if (phase === "signup") hints.push("Скрыты уже начавшиеся события и закрытые наборы. Условия подачи проверьте у организатора.");
  if (allowUnknown && uncertain && unknown) hints.push("У " + unknown + " из " + items.length + " статус по датам неясен.");
  $("#phase-hint").hidden = !hints.length;
  $("#phase-hint").textContent = hints.join(" ");
  $("#count").textContent = "Найдено " + items.length;
  $("#reset").hidden = !(query || kind || person || current || phase !== "all" || order !== defaultOrder());
  $("#more").hidden = items.length <= limit;
  $("#events").replaceChildren(...items.slice(0, limit).map(renderEvent));
  if (!items.length) {
    const empty = el("div", "", "empty");
    const noData = !data.updated_at && !events.length;
    empty.append(el("h2", noData ? "Пока нет данных" : "Здесь пока пусто"));
    const help = $("#reset").hidden ? "Проверьте источники или выберите другой раздел." : "Попробуйте сбросить фильтры.";
    empty.append(el("p", noData ? "Лента появится после первого сбора публикаций." : help));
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

function defaultOrder() {
  return view === "archive" ? "recent" : "next";
}

function resetFilters(contests = false) {
  if (window.history && window.location.protocol !== "file:" && (contests || window.location.hash === "#contests")) {
    window.history.replaceState(null, "", contests ? "#contests" : window.location.pathname + window.location.search);
  }
  $("#query").value = "";
  $("#kind").value = contests ? "contests" : "";
  $("#phase").value = contests ? "signup" : "all";
  $("#order").value = defaultOrder();
  $("#uncertain").checked = true;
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
    $("h1").textContent = { feed: "Все публикации", people: "Персоны", archive: "Архив событий" }[view];
    $("#people").hidden = view !== "people";
    $("#current-filter").hidden = view === "archive";
    $("#phase").hidden = view === "archive";
    $("#contest-filter").hidden = view !== "feed";
    $("#description").hidden = view === "feed";
    $("#description").textContent = view === "people" ? "Все упоминания, включая архивные публикации."
      : "Завершённые и отменённые события, а также закрытые наборы без дат проведения.";
    resetFilters();
  };
}
for (const value of [...new Set(events.map(e => e.kind).filter(Boolean))].sort((a, b) => a.localeCompare(b, "ru"))) {
  $("#kind").append(new Option(value, value));
}
for (const field of ["#query", "#kind", "#phase", "#uncertain", "#order", "#current"]) {
  $(field).oninput = () => { limit = pageSize; render(); };
}
$("#reset").onclick = () => resetFilters();
$("#contest-filter").onclick = () => resetFilters(true);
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
function showStats(box, heading, counts) {
  box.hidden = false;
  const stats = el("dl");
  for (const [label, value] of counts) {
    const pair = el("div");
    pair.append(el("dt", label), el("dd", String(value ?? 0)));
    stats.append(pair);
  }
  box.replaceChildren(el("strong", heading), stats);
}
const { review, validation } = data;
if (review) {
  const provider = providerName(review.provider);
  const labels = {
    active: "Проверка " + provider,
    error: "Ошибка проверки " + provider,
    paused: "Проверка " + provider + " приостановлена",
    local: "Локальный разбор"
  };
  showStats($("#review"), labels[review.mode] || "Обработка публикаций", [
    ["Проверено за запуск", review.checked],
    ["Ждут проверки", review.pending],
    ["Ошибок за запуск", review.failed],
    ["Карточек от ИИ", review.verified]
  ]);
}
if (validation) {
  showStats($("#validation"), "Проверка данных", [
    ["Прошли проверку источника", validation.accepted],
    ["Отклонено публикаций", validation.rejected],
    ["Повторов", validation.duplicates],
    ["Отклонено ответов ИИ", validation.fallback]
  ]);
}
for (const source of sources) {
  const row = el("div");
  row.append(sourceLink(source.name + " ↗", source.url));
  row.append(source.status === "ok" ? el("span", "Получено " + source.count) : el("span", source.status, "warning"));
  $("#source-list").append(row);
}
if (!sources.length) $("#source-list").append(el("p", "Статус появится после первого сбора."));
$("#deadlines").open = !matchMedia("(max-width: 860px)").matches;
if (window.location?.hash === "#contests") resetFilters(true);
else render();
document.addEventListener?.("visibilitychange", () => {
  if (!document.hidden && today !== moscowDay()) render();
});
