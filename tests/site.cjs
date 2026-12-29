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
const select = id => id.startsWith("#event-") ? dom["#events"].children[Number(id.slice(7))] : dom[id];
const document = {querySelector:select,querySelectorAll:()=>tabs,createElement:t=>new Element(t)}
const harness = data => vm.runInNewContext(script,{document,window:{EVENT_DATA:data},Option:Element,URL,matchMedia:()=>({matches:false})})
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
assert.deepEqual(badges(cards()[0]),["Хакатон","Новое","Дедлайн послезавтра"])
assert.deepEqual(badges(cards()[1]),["Хакатон"])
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
}
