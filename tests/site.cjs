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
const event=(title,date,person)=>({title,kind:"Хакатон",source:"Канал",url:"https://vk.ru/abc",summary:"встреча",topics:["Deep Learning"],people:person?[person]:[],registration_end:date,verified:true})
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
select("#topic").value="ML"
select("#topic").oninput()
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
assert.equal(cards().length,5)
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
assert.equal(cards().length,5)
harness(undefined)
assert.equal(cards()[0].className,"empty")
console.log("Passed DOM simulation for sources, links, archived events, date sorting, deadline jump, people, search, topic filters, demo and missing data.")
