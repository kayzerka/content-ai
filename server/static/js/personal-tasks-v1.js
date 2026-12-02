(()=>{
"use strict";
const $=id=>document.getElementById("pt_"+id);
const API="/api/personal-tasks";
const statuses={planned:"Заплановано",in_progress:"В роботі",done:"Виконано"};
let tasks=[],editing=null,busy=false,loaded=false;
const today=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");};
function node(tag,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;}
function message(text,error=false){$("message").textContent=text;$("message").style.color=error?"#b91c1c":"#166534";}
async function api(path="",method="GET",body){
 const opts={method,cache:"no-store",headers:{"X-Personal-Tasks":"1","X-Mobile-Editor":"1"}};
 if(body){opts.headers["Content-Type"]="application/json";opts.body=JSON.stringify(body);}
 const response=await fetch(API+path,opts);
 const data=await response.json();
 if(!response.ok)throw Error(typeof data.detail==="string"?data.detail:"Перевірте дату, ім’я та текст задачі.");
 return data;
}
function reset(){
 editing=null;$("form").reset();$("date").value=today();$("submit").textContent="Додати задачу";$("cancel").hidden=true;
}
function setBusy(value){
 busy=value;for(const id of ["submit","refresh","cancel"])$(id).disabled=value;
 for(const n of $("rows").querySelectorAll("button,select,input"))n.disabled=value;
}
function beginEdit(task){
 editing=task.id;$("date").value=task.due_date;$("owner").value=task.owner;
 $("title").value=task.title;$("status").value=task.status;
 $("submit").textContent="Зберегти зміни";$("cancel").hidden=false;
 $("title").focus();$("form").scrollIntoView({block:"nearest",behavior:"smooth"});
}
function render(){
 const owner=$("filter_owner").value,from=$("from").value,to=$("to").value,status=$("filter_status").value;
 const visible=tasks.filter(t=>(!owner||t.owner===owner)&&(!from||t.due_date>=from)&&(!to||t.due_date<=to)&&(!status||t.status===status));
 $("count").textContent="Задач: "+visible.length+" · виконано: "+visible.filter(t=>t.status==="done").length;
 const rows=$("rows");rows.replaceChildren();
 if(!visible.length){const tr=node("tr"),td=node("td",loaded?"Немає задач за вибраними умовами.":"Завантаження…");td.colSpan=5;tr.append(td);rows.append(tr);return;}
 for(const task of visible){
   const tr=node("tr");
   if(task.status==="done")tr.classList.add("pt-done");
   const date=node("td",task.due_date.split("-").reverse().join("."));
   if(task.status!=="done"&&task.due_date<today()){date.classList.add("pt-overdue");date.append(node("small","Прострочено"));}
   const person=node("span",task.owner);person.className="pt-person "+(task.owner==="Олексій"?"pt-oleksii":"pt-daria");
   const ownerCell=node("td");ownerCell.append(person);
   const title=node("td",task.title);title.className="pt-task-text";
   const statusCell=node("td"),select=node("select");select.setAttribute("aria-label","Статус: "+task.title);
   for(const [key,label] of Object.entries(statuses)){const o=node("option",label);o.value=key;select.append(o);}
   select.value=task.status;select.disabled=busy;
   select.onchange=()=>{const next=select.value;void mutate("/"+task.id,"PUT",{due_date:task.due_date,owner:task.owner,title:task.title,status:next},"Статус оновлено.");};
   statusCell.append(select);
   const actions=node("td"),edit=node("button","Редагувати"),del=node("button","Видалити");
   for(const button of [edit,del]){button.type="button";button.className="btn";button.disabled=busy;}
   edit.onclick=()=>beginEdit(task);del.onclick=()=>{if(confirm("Видалити задачу «"+task.title+"»?"))void mutate("/"+task.id,"DELETE",undefined,"Задачу видалено.");};
   actions.append(edit,del);tr.append(date,ownerCell,title,statusCell,actions);rows.append(tr);
 }
}
async function load(){
 if(busy)return;
 setBusy(true);message("Завантаження…");
 try{tasks=(await api()).tasks;loaded=true;message("");}catch(e){message(e.message,true);}
 finally{setBusy(false);render();}
}
async function mutate(path,method,body,success,clear=false){
 if(busy)return;
 setBusy(true);
 try{
   const data=await api(path,method,body);
   if(method==="DELETE"){tasks=tasks.filter(t=>t.id!==path.slice(1));if(editing===path.slice(1))reset();}
   else {tasks=tasks.filter(t=>t.id!==data.id);tasks.push(data);}
   tasks.sort((a,b)=>a.due_date.localeCompare(b.due_date)||["Олексій","Дарія"].indexOf(a.owner)-["Олексій","Дарія"].indexOf(b.owner)||a.created_at.localeCompare(b.created_at));
   loaded=true;if(clear)reset();message(success);
 }catch(e){message(e.message,true);}
 finally{setBusy(false);render();}
}
$("form").addEventListener("submit",e=>{
 e.preventDefault();
 const body={due_date:$("date").value,owner:$("owner").value,title:$("title").value.trim(),status:$("status").value};
 if(!body.title){message("Введіть задачу.",true);return;}
 void mutate(editing?"/"+editing:"",editing?"PUT":"POST",body,editing?"Зміни збережено.":"Задачу додано.",true);
});
$("cancel").onclick=reset;$("refresh").onclick=()=>void load();
for(const id of ["filter_owner","from","to","filter_status"])$(id).addEventListener("change",render);
$("today").onclick=()=>{$("from").value=today();$("to").value=today();render();};
$("all").onclick=()=>{for(const id of ["filter_owner","from","to","filter_status"])$(id).value="";render();};
reset();window.PersonalTasks={load};
if(document.body.dataset.personalTasksPage==="mobile")void load();
})();