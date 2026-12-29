const assert = require("node:assert/strict")
const fs = require("fs")
const vm = require("node:vm")
const script = fs.readFileSync("web/app.js", "utf8")
const html = fs.readFileSync("web/index.html", "utf8")
class Element {
  constructor(tag) {
    this.tag=tag; this.children=[]; this.value=""; this.textContent="";
  }
  setAttribute(k,v) {this[k]=String(v)}
  append(...nodes) {this.children.push(...nodes)}
  replaceChildren(...nodes) {this.children=nodes}
  get childElementCount(){return this.children.length}
  focus() {this.focused=true}
  scrollIntoView() {this.scrolled=true}
  showModal() {this.modal=true}
}
const tabs = ["feed","people","archive"].map(view=>Object.assign(new Element("button"),{dataset:{view}}));
const dom = Object.fromEntries([...html.matchAll(/id="([a-z-]+)"/g)].map(([,id])=>["#"+id,new Element("div")]));
dom.dialog = new Element("dialog")
dom.h1 = new Element("h1")
dom["#order"].value = "recent"
dom["#uncertain"].checked = true
dom["#phase"].value = "all"
const select = id => id.startsWith("#event-") ? dom["#events"].children[Number(id.slice(7))] : dom[id];
const document = {querySelector:select,querySelectorAll:()=>tabs,createElement:t=>new Element(t)}
const harness = (data, hash="") => vm.runInNewContext(script,{document,window:{EVENT_DATA:data,location:{hash}},Option:Element,URL,matchMedia:()=>({matches:false})})
const dates = n => new Date(Date.now()+n*86400000+3*3600000).toISOString().slice(0,10)
const event=(title,date,person)=>({title,kind:"Хакатон",source:"Канал",url:"https://vk.ru/abc",summary:"встреча",people:person?[person]:[],registration_end:date,verified:true})
const data = {demo:true, updated_at:new Date().toISOString(),sources:[{name:"x",url:"javascript:alert(1)",status:"<img>",count:5}],events:[
  ...Array.from({length:22},(_,i)=>event("Хакатон "+i,null)),
  event("Первый",dates(0),"Дмитрий Ватолин"),
  event("Второй",dates(4),"Антон Конушин"),
  event("Архив",dates(-2),"Иван Оселедец")
]}
harness(data)
const cards=()=>select("#events").children
assert.equal(select("#demo").hidden,false)
assert.equal(select("#source-list").children[0].children[0].href,undefined)
assert.equal(select("#source-list").children[0].children[1].textContent,"<img>")
assert.equal(cards().length,20)
assert.equal(select("#more").hidden,false)
assert.equal(select("#upcoming").children.length,2)
assert.equal(select("#upcoming").children[0].children[0].textContent,"Сегодня")
select("#upcoming").children[1].onclick()
assert.ok(cards()[23].focused && cards()[23].scrolled)
select("#order").value="registration_end"
select("#order").oninput()
assert.equal(cards()[0].children[1].children[0].textContent,"Первый")
select("#query").value="вТОРОй"
select("#query").oninput()
assert.equal(cards().length,1)
select("#kind").value="Запись"
select("#kind").oninput()
assert.equal(cards()[0].className,"empty")
select("#reset").onclick()
assert.equal(cards().length,20)
tabs[1].onclick()
assert.equal(cards().length,3)
select("#people").children[3].onclick()
assert.equal(cards().length,1)
assert.equal(cards()[0].children[1].children[0].textContent,"Архив")
tabs[2].onclick()
assert.equal(cards().length,1)
assert.equal(select("#people").hidden,true)
select("#sources").onclick()
assert.equal(dom.dialog.modal,true)
assert.equal(select("#current-filter").hidden,true)
tabs[0].onclick()
assert.equal(select("#current-filter").hidden,false)
data.events = [
  {...event("Уже идёт", dates(-1)), event_start: dates(-2), event_end: dates(3)},
  {...event("Истекло", dates(-2)), event_start: dates(-1), event_end: dates(-1)},
  {...event("Впереди", dates(1)), registration_start: dates(1)},
  {...event("Скоро", dates(2)), first_seen: new Date(Date.now() - 30000).toISOString()},
  {...event("Давно", dates(3)), first_seen: new Date(Date.now() - 86400000).toISOString()},
  event("Без сроков", null)
]
harness(data)
assert.equal(cards().length,6)
assert.equal(select("#upcoming").children.length,2)
assert.equal(select("#upcoming").children[0].children[0].textContent,"Послезавтра")
select("#current").checked=true
select("#current").oninput()
assert.equal(cards().length,2)
const badges = card=>card.children[0].children.map(badge=>badge.textContent)
assert.deepEqual(badges(cards()[0]),["Хакатон","Старт неизвестен","Новое","Дедлайн послезавтра"])
assert.deepEqual(badges(cards()[1]),["Хакатон","Старт неизвестен"])
select("#reset").onclick()
assert.equal(select("#current").checked,false)
assert.equal(cards().length,6)
const review = {mode:"active", checked:11, pending:7, failed:2, verified:22}
const validation = {accepted:40, rejected:0, duplicates:3, fallback:1}
const action = "Подготовьте резюме <img>"
const site = "https://example.org/details?event=5"
const telegram = "https://t.me/abc/123"
const other_sources = [{name:"Новая лента",url:site},{name:"Небезопасный",url:"javascript:alert(1)"}]
select("#order").value = "recent"
harness({review,validation,events:[
  {...event("Стажировка",null), url:telegram, action, other_sources},
  {...event("Сайт",null), kind:"Новость", url:site, verified:false},
  {...event("VK",null), kind:"Запись", url:"https://vk.ru/wall-1_2"},
  {...event("Опасная ссылка",null), kind:"Публикация", url:"javascript:alert(1)"}
]})
const child = (node,tag) => node.children.find(item=>item.tag===tag)
const direct = card => child(card,"footer").children[1]
const first=cards()[0]
assert.equal(child(first,"h2").children[0].href,telegram)
assert.equal(first.children.find(node=>node.className==="action").children[1].textContent,action)
assert.equal(direct(first).href,telegram)
assert.equal(direct(first).textContent,"Открыть пост ↗")
assert.equal(direct(first).rel,"noopener noreferrer")
assert.equal(direct(cards()[1]).textContent,"Открыть оригинал ↗")
assert.equal(direct(cards()[2]).textContent,"Открыть пост ↗")
assert.equal(direct(cards()[3]).href,undefined)
assert.ok(cards().every(card=>!child(card,"dl")))
const other = first.children.find(node=>node.className==="also").children[1]
assert.equal(other.children.length,1)
assert.equal(other.children[0].href,site)
assert.equal(select("#review").hidden,false)
assert.equal(select("#review").children[0].textContent,"Проверка Mistral")
const analysis = card => child(card,"footer").children[0].children[1].textContent
assert.equal(analysis(first),"Разбор Mistral")
assert.equal(analysis(cards()[1]),"Локальный разбор")
assert.deepEqual(child(select("#review"),"dl").children.map(node=>node.children[1].textContent),["11","7","2","22"])
assert.equal(select("#validation").hidden,false)
assert.equal(select("#validation").children[0].textContent,"Проверка данных")
assert.deepEqual(child(select("#validation"),"dl").children.map(node=>node.children[1].textContent),["40","0","3","1"])
select("#query").value="резюме"
select("#query").oninput()
assert.equal(cards().length,1)
select("#reset").onclick()
harness({review:{...review,provider:"OpenAI"},events:[
  {...event("Новая карточка",null),provider:"OpenAI"},
  {...event("Прошлая карточка",null),provider:"Mistral"},
  {...event("Неизвестный источник",null),provider:"<img>"},
  {...event("Без проверки",null),provider:"OpenAI",verified:false}
]})
assert.equal(select("#review").children[0].textContent,"Проверка OpenAI")
assert.equal(child(select("#review"),"dl").children[3].children[0].textContent,"Карточек от ИИ")
assert.deepEqual(cards().map(analysis),["Разбор OpenAI","Разбор Mistral","Разбор ИИ","Локальный разбор"])
harness({review:{...review,mode:"local",provider:null},events:[]})
assert.equal(select("#review").children[0].textContent,"Локальный разбор")
harness(undefined)
assert.equal(cards()[0].className,"empty")
const choose = (field,value) => {
  select(field).value=value
  select(field).oninput()
}
const check = (field,value) => {
  select(field).checked=value
  select(field).oninput()
}
const titles = () => cards().map(card=>child(card,"h2").children[0].textContent)
const schedule = { events:[
  {...event("Идёт",dates(2)), event_start:dates(-2),event_end:dates(3)},
  {...event("Позже",null), kind:"Кейс-чемпионат", event_start:dates(5),event_end:dates(6)},
  {...event("Сегодня",null), kind:"Олимпиада", event_start:dates(0),event_end:dates(0)},
  {...event("Последний день",null), event_start:dates(-2),event_end:dates(0)},
  {...event("Завтра",dates(0)), kind:"Соревнование",event_start:dates(1),event_end:dates(7)},
  {...event("Старт был",null), event_start:dates(-2)},
  {...event("Известен конец",dates(1)), event_end:dates(4)},
  {...event("Дедлайн прошёл",dates(-1)),event_start:dates(2)},
  {...event("Итоги",dates(1)),event_end:dates(-1)},
  {...event("Запись закрыта",null),event_start:dates(4),registration_closed:true},
  {...event("Завершено",null),event_status:"finished"},
  {...event("Отмена",dates(0)),event_start:dates(1),event_status:"cancelled"},
  {...event("Новость",null),kind:"Новость"},
  {...event("Нет дат",null),kind:"Конкурс"},
  {...event("Лекция",null),kind:"Лекция",event_start:dates(3)}
]}
assert.match(html, /id="order"[^>]*>\s*<option value="next"/)
assert.match(html, /id="uncertain" checked/)
harness(schedule)
assert.equal(cards().length,schedule.events.length)
assert.deepEqual(titles().slice(0,3),["Завтра","Лекция","Позже"])
assert.ok(badges(cards()[0]).includes("Старт завтра"))
assert.ok(!badges(cards()[titles().indexOf("Новость")]).includes("Старт неизвестен"))
assert.equal(select("#upcoming").children.length,3)
select("#contest-filter").onclick()
assert.equal(select("#kind").value,"contests")
assert.equal(select("#phase").value,"signup")
assert.equal(select("#uncertain-filter").hidden,false)
assert.deepEqual(titles(),["Завтра","Позже","Известен конец","Нет дат"])
assert.match(select("#phase-hint").textContent,/2 из 4/)
choose("#order","event_end")
assert.deepEqual(titles(),["Известен конец","Позже","Завтра","Нет дат"])
choose("#order","event_start")
assert.deepEqual(titles(),["Завтра","Позже","Известен конец","Нет дат"])
check("#uncertain",false)
assert.deepEqual(titles(),["Завтра","Позже"])
check("#current",true)
assert.deepEqual(titles(),["Завтра"])
check("#current",false)
choose("#phase","upcoming")
assert.deepEqual(titles(),["Завтра","Дедлайн прошёл","Запись закрыта","Позже"])
choose("#order","next")
choose("#phase","running")
assert.deepEqual(titles(),["Сегодня","Последний день","Идёт"])
assert.ok(badges(cards()[0]).includes("Старт сегодня"))
assert.ok(badges(cards()[1]).includes("Идёт сейчас"))
check("#uncertain",true)
assert.deepEqual(titles().slice(3),["Известен конец","Старт был","Нет дат"])
choose("#phase","unknown")
assert.equal(select("#uncertain-filter").hidden,true)
assert.deepEqual(titles(),["Известен конец","Старт был","Нет дат"])
choose("#phase","finished")
assert.deepEqual(titles(),["Итоги","Завершено"])
tabs[2].onclick()
assert.deepEqual(titles(),["Итоги","Завершено","Отмена"])
assert.equal(select("#phase").hidden,true)
tabs[0].onclick()
assert.equal(select("#phase").hidden,false)
harness(schedule, "#contests")
assert.deepEqual(titles(),["Завтра","Позже","Известен конец","Нет дат"])
choose("#kind","Хакатон")
assert.deepEqual(titles(),["Известен конец"])
select("#reset").onclick()
assert.equal(select("#phase").value,"all")
assert.equal(select("#uncertain").checked,true)
assert.equal(select("#order").value,"next")
assert.equal(cards().length,schedule.events.length)
harness({ events:[
  {...event("Через восемь дней",null),event_start:dates(8)},
  event("Уточняется",null),
  {...event("Через неделю",null),event_start:dates(7)},
  {...event("Сегодня",null),event_start:dates(0)},
  {...event("Завтра",null),event_start:dates(1)}
]})
choose("#phase","week")
assert.deepEqual(titles(),["Завтра","Через неделю","Уточняется"])
check("#uncertain",false)
assert.deepEqual(titles(),["Завтра","Через неделю"])
select("#reset").onclick()
harness({ events:[
  {...event("Уже идёт",null),event_status:"running",stage_start:dates(1),event_end:dates(8)},
  {...event("Завершено",null),event_status:"running",stage_start:dates(-3),event_end:dates(-1)}
]})
assert.ok(badges(cards()[0]).includes("Идёт сейчас"))
assert.ok(badges(cards()[1]).includes("Завершилось"))
assert.equal(child(cards()[0],"dl").children[0].children[0].textContent,"Начало этапа")
select("#contest-filter").onclick()
assert.equal(cards()[0].className,"empty")
select("#reset").onclick()
console.log("Passed DOM simulation for sources, links, action, review, archive, date sorting, deadlines, people, search, type filters, demo and missing data.")

if (process.argv[2]) {
  const payload = fs.readFileSync(process.argv[2],"utf8").replace(/^window\.EVENT_DATA\s*=\s*/, "").replace(/;\s*$/, "")
  const live = JSON.parse(payload)
  harness(live)
  while (!select("#more").hidden) select("#more").onclick()
  assert.equal(cards().length, live.events.length)
  for (const card of cards()) {
    assert.ok(direct(card).href.startsWith("https://"))
    assert.equal(child(card,"h2").children[0].href,direct(card).href)
    assert.ok(card.children.find(node=>node.className==="action").children[1].textContent)
  }
  if (live.validation) {
    const raw = live.validation
    const values = child(select("#validation"),"dl").children.map(node=>Number(node.children[1].textContent))
    assert.deepEqual(values,[raw.accepted,raw.rejected,raw.duplicates,raw.fallback])
  }
  console.log("Checked published links and actions on", cards().length, "cards")
  select("#contest-filter").onclick()
  while (!select("#more").hidden) select("#more").onclick()
  const contests = cards().filter(card=>card.tag==="article")
  let undated = false
  for (const card of contests) {
    const labels = badges(card)
    assert.ok(["Хакатон","Кейс-чемпионат","Соревнование","Конкурс","Олимпиада"].includes(labels[0]))
    assert.ok(!labels.includes("Регистрация закрыта"))
    if (labels.includes("Старт неизвестен")) undated = true
    else {
      assert.equal(undated,false)
      assert.ok(labels[1].startsWith("Старт ") && labels[1]!=="Старт сегодня")
    }
  }
  const unknown = contests.filter(card=>badges(card).includes("Старт неизвестен")).length
  console.log("Competition shortlist:",contests.length-unknown,"upcoming,",unknown,"without known start")
}
