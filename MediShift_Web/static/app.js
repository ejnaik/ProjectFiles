"use strict";
const $=(q,root=document)=>root.querySelector(q);
const $$=(q,root=document)=>[...root.querySelectorAll(q)];
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num=v=>Number(v).toLocaleString();
let roles,shifts;
const weekdays=["None","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"];
const localDate=(d=new Date())=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");
const addDay=(s,n)=>{let d=new Date(s+"T12:00:00");d.setDate(d.getDate()+n);return localDate(d)};
const fmt=s=>s?new Date(s+"T12:00:00").toLocaleDateString(undefined,{month:"short",day:"numeric"}):"—";
let user,config,page="overview",week=localDate(),currentRoster=null,toastTimer,requestId=0;
const can=(...r)=>user.role==="Admin"||r.includes(user.role);
async function api(path,method="GET",body){
 const options={method,headers:{Accept:"application/json"}};
 if(method!=="GET"&&method!=="DELETE"){options.headers["Content-Type"]="application/json";options.body=JSON.stringify(body??{});}
 const res=await fetch("/api"+path,options);let data;
 try{data=await res.json()}catch{throw Error("Unexpected server response.")}
 if(!res.ok){if(res.status===401&&path!=="/login")showLogin();throw Error(typeof data.detail==="string"?data.detail:Array.isArray(data.detail)?data.detail.map(x=>x.loc.slice(1).join(".")+": "+x.msg).join("; "):"Request failed.")}
 return data;
}
function toast(msg,error=false){let el=$("#toast");el.textContent=msg;el.classList.toggle("error-toast",error);el.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.hidden=true,4500)}
function busy(fn){return async e=>{if(e)e.preventDefault();const btn=e?.submitter||e?.currentTarget; if(btn?.tagName==="BUTTON")btn.disabled=true;try{await fn(e)}catch(err){toast(err.message,true)}finally{if(btn?.tagName==="BUTTON")btn.disabled=false}}}
function bind(id,fn){const el=$(id);if(el)el.addEventListener(el.tagName==="FORM"?"submit":"click",busy(fn))}
function fd(e){return Object.fromEntries(new FormData(e.currentTarget).entries())}
function heading(title,desc,actions=""){return '<div class="heading"><div><h1>'+esc(title)+'</h1><p>'+esc(desc)+'</p></div><div class="actions">'+actions+'</div></div>'}
function button(id,label,primary=false){return '<button id="'+id+'" class="'+(primary?"primary":"secondary")+'">'+esc(label)+'</button>'}
function card(title,subtitle,content){return '<section class="card"><h2>'+esc(title)+'</h2>'+(subtitle?'<p>'+esc(subtitle)+'</p>':"")+content+'</section>'}
function stat(label,value,sub){return '<div class="stat"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong><small>'+esc(sub)+'</small></div>'}
function table(headers,rows){return rows.length?'<div class="table-wrap"><table><thead><tr>'+headers.map(x=>'<th>'+esc(x)+'</th>').join("")+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>':'<div class="empty">No records yet.</div>'}
function input(name,label,value="",type="text",attrs=""){return '<label>'+esc(label)+'<input name="'+name+'" type="'+type+'" value="'+esc(value)+'" '+attrs+' required></label>'}
function select(name,label,options,value=""){return '<label>'+esc(label)+'<select name="'+name+'" required>'+options.map(o=>{let v=Array.isArray(o)?o[0]:o,l=Array.isArray(o)?o[1]:o;return '<option value="'+esc(v)+'" '+(String(v)===String(value)?"selected":"")+'>'+esc(l)+'</option>'}).join("")+'</select></label>'}
function form(id,fields,label="Save"){return '<form id="'+id+'"><div class="form-grid">'+fields+'</div><div class="form-actions"><button class="primary">'+esc(label)+'</button></div></form>'}
function notice(txt,good=false){return '<div class="notice '+(good?"success":"")+'">'+esc(txt)+'</div>'}
function badge(v){return '<span class="badge-status">'+esc(v)+'</span>'}
function action(label,cls="secondary",data=""){return '<button class="'+cls+'" '+data+'>'+esc(label)+'</button>'}
// Only two scalar fields are accepted, not arbitrary CSV text. Supports our quoted export.
function parseHistoryCSV(text){
 const lines=text.trim().replace(/^\uFEFF/,"").split(/\r?\n/).filter(l=>l.trim());
 const unquote=value=>value.trim().replace(/^"([^"]*)"$/,"$1");
 if(lines.shift()?.split(",").map(unquote).join(",")!=="day,patient_count")throw Error("CSV header must be day,patient_count.");
 if(!lines.length)throw Error("CSV contains no observations.");
 return lines.map((line,i)=>{
  const parts=line.split(",").map(unquote);
  if(parts.length!==2||!/^\d{4}-\d{2}-\d{2}$/.test(parts[0])||!/^\d+$/.test(parts[1]))throw Error("Invalid CSV line "+(i+2));
  return {day:parts[0],patient_count:Number(parts[1])};
 });
}
function download(name,headers,rows){const csv=[headers,...rows].map(r=>r.map(x=>'"'+String(x??"").replace(/"/g,'""').replace(/^[=+@-]/,"'$&")+'"').join(",")).join("\n");let a=document.createElement("a"),url=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
function chart(canvas,hist,forecast=[]){
 if(!canvas)return;const ctx=canvas.getContext("2d"),w=canvas.clientWidth||700,h=canvas.clientHeight||260,dpr=window.devicePixelRatio||1;canvas.width=w*dpr;canvas.height=h*dpr;ctx.scale(dpr,dpr);
 const points=[...hist.map(x=>({day:x.day,value:x.patient_count})),...forecast.map(x=>({day:x.day,value:x.prediction}))];if(!points.length){ctx.fillStyle="#667c78";ctx.fillText("No historical data",20,30);return}
 const max=Math.max(10,...points.map(x=>x.value),...forecast.map(x=>x.upper||0));const yMax=Math.ceil(max/20)*20;const x=i=>43+i*(w-59)/Math.max(1,points.length-1),y=v=>h-30-v*(h-48)/yMax;
 ctx.font="11px system-ui";ctx.fillStyle="#667c78";ctx.strokeStyle="#e3eae7";ctx.lineWidth=1;
 for(let j=0;j<=4;j++){let v=yMax*j/4;ctx.beginPath();ctx.moveTo(42,y(v));ctx.lineTo(w-12,y(v));ctx.stroke();ctx.fillText(Math.round(v),4,y(v)+4)}
 const start=hist.length; if(forecast.length){ctx.fillStyle="#087d7014";ctx.beginPath();forecast.forEach((p,i)=>i?ctx.lineTo(x(start+i),y(p.upper)):ctx.moveTo(x(start+i),y(p.upper)));[...forecast].reverse().forEach((p,i)=>ctx.lineTo(x(start+forecast.length-1-i),y(p.lower)));ctx.closePath();ctx.fill()}
 for(let i=0;i<points.length;i++){if(i%Math.max(1,Math.ceil(points.length/6))===0||i===points.length-1){ctx.fillStyle="#667c78";ctx.fillText(fmt(points[i].day),Math.max(0,Math.min(w-40,x(i)-15)),h-9)}}
 function line(from,to,color,dash){if(to<from)return;ctx.strokeStyle=color;ctx.lineWidth=2.4;ctx.setLineDash(dash);ctx.beginPath();for(let i=from;i<=to;i++)i===from?ctx.moveTo(x(i),y(points[i].value)):ctx.lineTo(x(i),y(points[i].value));ctx.stroke();ctx.setLineDash([])}
 line(0,hist.length-1,"#91a5a0",[]);if(forecast.length)line(Math.max(0,start-1),points.length-1,"#087d70",[5,4]);
}
const isClinical=()=>user?.role==="Staff"&&!!user.staff_id;
const isCare=()=>isClinical()&&["Doctor","Nurse"].includes(user.staff_role);
const portalTitles={
 admin:"Administration",operations:"Operations manager",reception:"Reception desk",doctor:"Doctor portal",
 nurse:"Nurse portal",pharmacist:"Pharmacy portal",lab:"Laboratory portal",hr:"People & recruitment",finance:"Finance & capacity",staff:"Clinical staff"
};
const pages=[
 ["WORKSPACE","portal","⌂","My workspace",u=>!["Admin","Operations Manager"].includes(u.role)],
 ["OPERATIONS","overview","▦","Overview",["Operations Manager"]],["OPERATIONS","forecast","⌁","Demand forecast",["Operations Manager"]],
 ["OPERATIONS","requirements","▤","Shift requirements",["Operations Manager"]],["OPERATIONS","roster","▦","Roster planner",["Operations Manager"]],
 ["OPERATIONS","workforce","◎","Workforce planning",["Operations Manager","Finance"]],
 ["MY WORK","mySchedule","▦","My schedule",()=>isClinical()],["MY WORK","myAppointments","▣","My appointments",()=>isCare()],
 ["MY WORK","preferences","☷","My preferences",()=>isClinical()],
 ["PATIENT SERVICES","appointments","▣","Appointment desk",["Operations Manager","Reception"]],
 ["PATIENT SERVICES","providers","♙","Care team directory",u=>u.role==="Reception"],
 ["PEOPLE & SERVICE","staff","♙","Staff directory",["Operations Manager","HR"]],["PEOPLE & SERVICE","candidates","◈","Recruitment & finance",["HR","Finance"]],
 ["ACCOUNT","messages","✉","Messages",null],["ACCOUNT","security","●","Account security",null],["ADMINISTRATION","accounts","⚙","Accounts",[]],["ADMINISTRATION","audit","≡","Audit log",[]]
];
const views={portal:portalHome,overview,forecast:forecastView,requirements,roster,workforce,staff,appointments,providers,mySchedule,myAppointments,candidates,preferences,messages,accounts,audit,security};
function allowed(p){return p[4]===null|| (typeof p[4]==="function"?p[4](user):can(...p[4]))}
function drawNav(){let group="";$("#nav").innerHTML=pages.filter(allowed).map(p=>{let label=group!==p[0]?'<div class="nav-label">'+p[0]+'</div>':"";group=p[0];return label+'<button class="nav-btn '+(page===p[1]?"active":"")+'" data-page="'+p[1]+'"><span class="nav-icon" aria-hidden="true">'+p[2]+'</span>'+p[3]+'</button>'}).join("");$$("#nav [data-page]").forEach(b=>b.onclick=()=>navigate(b.dataset.page))}
function showLogin(){$("#loginForm input[name=password]").value="";$("#workspace").hidden=true;$("#login").hidden=false;$("#demo").hidden=!config?.demo;user=null;currentRoster=null;requestId++;$("#main").innerHTML="";$("#nav").innerHTML="";$("#workspace").removeAttribute("data-portal")}
function showApp(u){user=u;week=config.today||localDate();currentRoster=null;$("#login").hidden=true;$("#workspace").dataset.portal=u.portal||"staff";$("#workspace").hidden=false;$("#userName").textContent=u.name;$("#userRole").textContent=u.staff_role||u.role;$("#portalBrand").textContent=portalTitles[u.portal]||"WORKSPACE";$("#avatar").textContent=u.name[0]?.toUpperCase();$("#environment").textContent=config.demo?"Synthetic demo":"Connected workspace";$("#today").textContent=new Date((config.today||localDate())+"T12:00:00").toLocaleDateString(undefined,{month:"short",day:"numeric",year:"numeric"});navigate(can("Operations Manager")?"overview":"portal")}
async function navigate(p){if(!pages.some(x=>x[1]===p&&allowed(x)))return;page=p;drawNav();$(".sidebar").classList.remove("open");$("#crumb").textContent=pages.find(x=>x[1]===p)[3];let ticket=++requestId;$("#main").innerHTML='<div class="empty">Loading workspace…</div>';try{let render=await views[p]();if(ticket===requestId&&user){$("#main").innerHTML=render.html;render.init?.()}}catch(err){if(ticket===requestId)$("#main").innerHTML=notice(err.message)}}
function refresh(){return navigate(page)}
async function overview(){
 const d=await api("/dashboard"),f=d.forecast,r=d.roster,total=d.staff.reduce((s,x)=>s+Number(x.count),0);
 return {html:heading(user.role==="Admin"?"Administration overview":"Operations overview",user.role==="Admin"?"Manage hospital operations, accounts and system governance.":"Monitor demand, workforce capacity and roster readiness.",button("quickForecast","Train forecast",true)+button("quickRoster","Open roster"))+
 (config.demo?notice("Synthetic demo data. Forecasts and schedules are for demonstration, not clinical decisions."):"")+
 '<div class="stats">'+stat("Active staff",num(total),"Across four clinical roles")+stat("Next 7-day demand",f?num(f.weekly_total):"—",f?(f.stale?"History/model version changed; retrain":(f.selected_model||"Legacy ensemble")+" · "+fmt(f.history_end)+" cutoff"):"Train a model to forecast")+stat("Roster coverage",r?r.coverage_pct+"%":"—",r?r.status+" · "+r.filled+"/"+r.total_required+" filled":"No roster generated")+stat("Scheduled visits",num(d.appointments),"Appointment records")+'</div>'+
 '<div class="split">'+card("Patient demand","Daily observed counts and seven-day forecast",'<div class="legend"><span><i class="dot gray"></i>Historical</span><span><i class="dot"></i>Forecast</span></div><canvas id="trend" class="chart" aria-label="Historical and forecast patient counts"></canvas>')+
 card("Workforce mix","Active staff by role",roles.map(role=>{let n=d.staff.find(x=>x.role===role)?.count||0;return '<div class="barrow"><span>'+role+'</span><div class="bartrack"><div class="barfill" data-width="'+(total?100*n/total:0)+'"></div></div><strong>'+n+'</strong></div>'}).join(""))+'</div>'+
 (user.role==="Admin"?card("Workspace administration","Control access and review administrative activity.",'<div class="actions">'+button("quickAccounts","Manage accounts",true)+button("quickAudit","Review audit log")+'</div>'):"")+card("Roster readiness",r?fmt(r.start_day)+" – "+fmt(r.end_day):"Create a draft using shift requirements and staff availability.",r?'<div class="actions">'+badge(r.status)+'<span>'+esc(r.gaps.length?"Demand or seniority shortfalls require review":"No modeled coverage shortfall")+'</span>'+button("inspectRoster","Review roster")+'</div>':button("inspectRoster","Plan a roster")),
 init(){chart($("#trend"),d.history,f&&!f.stale?f.points:[]);$$("[data-width]").forEach(x=>x.style.width=x.dataset.width+"%");bind("#quickForecast",async()=>{toast("Training forecasting models…");await api("/forecasts","POST");await refresh();toast("Forecast trained and saved.")});bind("#quickRoster",()=>navigate("roster"));bind("#quickAccounts",()=>navigate("accounts"));bind("#quickAudit",()=>navigate("audit"));bind("#inspectRoster",()=>{currentRoster=r?.id;return navigate("roster")})}}
}
const shiftTimes={Morning:"06:00–14:00",Evening:"14:00–22:00",Night:"22:00–06:00 (+1 day)"};
const countStatus=(rows,status)=>rows.filter(r=>r.status===status).length;
const pipelineCount=(rows,status)=>Number(rows.find(r=>r.status===status)?.count||0);
function portalHero(label,title,description,actions=""){
 return '<section class="portal-hero"><div><span class="portal-kicker">'+esc(label)+'</span><h1>'+esc(title)+'</h1><p>'+esc(description)+'</p></div><div class="hero-actions">'+actions+'</div></section>'
}
function timeline(rows,kind){
 if(!rows.length)return '<div class="empty portal-empty">No '+(kind==="shift"?"published shifts":"appointments")+' in this period.</div>';
 return '<div class="timeline">'+rows.map(a=>'<div class="timeline-row"><div class="timeline-date"><strong>'+esc(fmt(a.day))+'</strong><span>'+esc(kind==="shift"?shiftTimes[a.shift]:a.time_slot)+'</span></div><div><strong>'+esc(kind==="shift"?a.shift+" shift":a.patient_ref)+'</strong><small>'+esc(kind==="shift"?"Published assignment":a.type+(a.doctor_name?" · "+a.doctor_name:""))+'</small></div>'+badge(kind==="shift"?"Published":a.status)+'</div>').join("")+'</div>'
}
function apptTable(rows,manage=false){
 return table(["Visit","Date","Time","Doctor","Nurse","Visit type","Status",...(manage?["Actions"]:[])],rows.map(a=>{
  const actions=a.status==="Scheduled"?action("Edit","secondary",'data-edit-appt="'+esc(a.id)+'"')+" "+action("Check in","secondary",'data-appt="'+esc(a.id)+'" data-status="Checked in"')+" "+action("Complete","secondary",'data-appt="'+esc(a.id)+'" data-status="Completed"')+" "+action("Cancel","danger",'data-appt="'+esc(a.id)+'" data-status="Cancelled"'):a.status==="Checked in"?action("Complete","secondary",'data-appt="'+esc(a.id)+'" data-status="Completed"')+" "+action("Cancel","danger",'data-appt="'+esc(a.id)+'" data-status="Cancelled"'):"—";
  return [esc(a.patient_ref),esc(a.day),esc(a.time_slot),esc(a.doctor_name),esc(a.nurse_name||"Not assigned"),esc(a.type),badge(a.status),...(manage?[actions]:[])]
 }))
}
async function portalHome(){
 const d=await api("/portal"),first=user.name.split(" ")[0],unread=d.unread,kind=user.portal;
 const common=button("portalMessages","Messages ("+unread+")");
 let html="",init=()=>{bind("#portalMessages",()=>navigate("messages"));bind("#portalSchedule",()=>navigate("mySchedule"));bind("#portalVisits",()=>navigate("myAppointments"));bind("#portalDesk",()=>navigate("appointments"));bind("#portalProviders",()=>navigate("providers"));bind("#portalPeople",()=>navigate("staff"));bind("#portalCandidates",()=>navigate("candidates"));bind("#portalPlanning",()=>navigate("workforce"));bind("#portalPreferences",()=>navigate("preferences"))};
 if(kind==="reception"){
   const visits=d.visits||[],queue=visits.filter(a=>["Scheduled","Checked in"].includes(a.status));
   html=portalHero("FRONT DESK","Reception workspace","Welcome, "+first+". Coordinate bookings, care-team assignments and patient arrivals.",button("portalDesk","Book / manage visits",true)+common)+
   '<div class="stats">'+stat("Today's bookings",visits.length,"All care providers")+stat("Awaiting arrival",countStatus(visits,"Scheduled"),"Scheduled")+stat("Checked in",countStatus(visits,"Checked in"),"Ready for care")+stat("Upcoming bookings",d.upcoming,"After today")+'</div>'+
   '<div class="split">'+card("Today's visit queue","Manage arrivals in the appointment desk.",apptTable(queue))+card("Care team","Active doctors and nurses available for assignment.",(d.providers||[]).map(p=>'<div class="metric-row"><span>'+esc(p.role)+'</span><strong>'+esc(p.count)+'</strong></div>').join("")+'<div class="form-actions">'+button("portalProviders","View care team")+'</div>')+'</div>'+
   card("Completed and cancelled","Today's closed bookings.",apptTable(visits.filter(a=>["Completed","Cancelled"].includes(a.status))));
 }else if(isClinical()){
   const shifts=d.shifts||[],visits=d.appointments||[],today=d.today,upcoming=visits.filter(a=>["Scheduled","Checked in"].includes(a.status)),todayVisits=upcoming.filter(a=>a.day===today),next=shifts[0],care=isCare();
   const label=portalTitles[kind]||"Staff portal";
   const clinicalDescription={doctor:"Review your assigned consultations before each shift.",nurse:"Prepare for your published shifts and nurse-assigned visits.",pharmacist:"Review your pharmacy shifts and work preferences.",lab:"Review your laboratory shifts and work preferences."}[kind]||"Review your assigned work.";
   html=portalHero(label.toUpperCase(),"Welcome, "+first,clinicalDescription,button("portalSchedule","My schedule",true)+common)+
   '<div class="stats">'+stat("Next published shift",next?next.shift:"—",next?fmt(next.day)+" · "+shiftTimes[next.shift]:"Awaiting roster publication")+stat("Shifts · next 14 days",shifts.length,"Published only")+(care?stat("Today's assigned visits",todayVisits.length,"Scheduled or checked in"):stat("Preferred pattern",d.profile?.shift_preference||"None","Planner-reviewed"))+stat("Unread messages",unread,"Internal workspace")+'</div>';
   const scheduleCard=card(kind==="nurse"?"My upcoming duty shifts":"My published shifts","Only your own assignments appear.",timeline(shifts.slice(0,7),"shift")+'<div class="form-actions">'+button("portalPreferences","Update preferences")+'</div>');
   const visitCard=care?card(kind==="doctor"?"My consultation list":"My assigned patient visits","Bookings made by reception. Only visits assigned to you are shown.",timeline(upcoming.slice(0,8),"appointment")+'<div class="form-actions">'+button("portalVisits","View my appointments")+'</div>'):card("My profile","Linked clinical staff profile.",'<div class="metric-row"><span>Employee ID</span><strong>'+esc(d.profile?.employee_id)+'</strong></div><div class="metric-row"><span>Seniority</span><strong>'+esc(d.profile?.skill_level)+'</strong></div><div class="metric-row"><span>Preferred day off</span><strong>'+esc(d.profile?.day_off)+'</strong></div>');
   html+='<div class="split equal">'+(kind==="doctor"?visitCard+scheduleCard:scheduleCard+visitCard)+'</div>';
 }else if(kind==="hr"){
   const pipeline=d.pipeline||[],staff=d.staff||[];
   html=portalHero("PEOPLE OPERATIONS","HR workspace","Welcome, "+first+". Coordinate hiring and staff profiles.",button("portalCandidates","Review recruitment",true)+common)+
   '<div class="stats">'+stat("Active employees",staff.reduce((k,v)=>k+Number(v.count),0),"Clinical profiles")+stat("New applications",pipelineCount(pipeline,"Applied"),"Awaiting HR review")+stat("Shortlisted",pipelineCount(pipeline,"Shortlisted"),"Awaiting finance")+stat("Approved compensation",pipelineCount(pipeline,"Compensation approved"),"Ready for decision")+'</div>'+
   '<div class="split equal">'+card("Hiring pipeline","Track candidates through recruitment.",(pipeline||[]).map(x=>'<div class="metric-row"><span>'+esc(x.status)+'</span><strong>'+esc(x.count)+'</strong></div>').join(""))+
   card("Workforce directory","Manage staff eligibility and availability.",staff.map(x=>'<div class="metric-row"><span>'+esc(x.role)+'</span><strong>'+esc(x.count)+'</strong></div>').join("")+'<div class="form-actions">'+button("portalPeople","Open staff directory")+'</div>')+'</div>';
 }else if(kind==="finance"){
   const plan=d.plan,pipeline=d.pipeline||[];
   html=portalHero("FINANCE & CAPACITY","Finance workspace","Welcome, "+first+". Review compensation approvals and bounded workforce budgets.",button("portalPlanning","Plan workforce",true)+common)+
   '<div class="stats">'+stat("Pending compensation",pipelineCount(pipeline,"Shortlisted"),"Shortlisted candidates")+stat("Approved compensation",pipelineCount(pipeline,"Compensation approved"),"Ready for HR")+stat("Work-hour budget",plan?.inputs?num(plan.inputs.budget):"—","Latest scenario")+stat("Allocated hours",plan?.knapsack?.total_hours==null?"—":num(plan.knapsack.total_hours),"Bounded allocation")+'</div>'+
   '<div class="split equal">'+card("Compensation approvals","Review shortlisted candidates and approve compensation.",button("portalCandidates","Open compensation queue",true))+
   card("Capacity planning",plan?.knapsack?.status||"No scenario saved yet.",plan?'<div class="metric-row"><span>Demand scenario</span><strong>'+num(plan.inputs?.patients||0)+'</strong></div><div class="metric-row"><span>Working hours selected</span><strong>'+num(plan.hours)+'</strong></div>':"")+'</div>';
 }
 return {html,init}
}
async function mySchedule(){
 const d=await api("/my-schedule?start="+week),assignments=d.assignments,days=Array.from({length:7},(_,i)=>addDay(d.start_day,i));
 return {html:heading("My schedule","Your own published assignments, with no draft or colleague schedules.",button("prevWeek","Previous week")+button("nextWeek","Next week"))+
 card("Published work week",fmt(d.start_day)+" – "+fmt(d.end_day),weekForm()+
 '<div class="personal-week">'+days.map(day=>{let a=assignments.find(x=>x.day===day);return '<div class="personal-day '+(a?"assigned":"")+'"><span>'+esc(new Date(day+"T12:00:00").toLocaleDateString(undefined,{weekday:"short"}))+'</span><strong>'+esc(fmt(day))+'</strong><div>'+esc(a?a.shift:"No shift")+'</div><small>'+esc(a?shiftTimes[a.shift]:"Not assigned")+'</small></div>'}).join("")+'</div>')+
 card("My assignments","Published schedule records.",timeline(assignments,"shift")),
 init(){bindWeek();bind("#prevWeek",()=>{week=addDay(week,-7);return refresh()});bind("#nextWeek",()=>{week=addDay(week,7);return refresh()})}}
}
async function myAppointments(){
 const rows=await api("/appointments"),today=config.today||localDate(),upcoming=rows.filter(a=>a.day>=today&&["Scheduled","Checked in"].includes(a.status)).sort((a,b)=>(a.day+a.time_slot).localeCompare(b.day+b.time_slot));
 return {html:heading(user.staff_role==="Doctor"?"My consultations":"My assigned appointments","Only visits linked to your own staff profile. Reception manages booking and status.")+
 '<div class="stats">'+stat("Today",upcoming.filter(a=>a.day===today).length,"Upcoming assigned visits")+stat("Upcoming",upcoming.length,"Scheduled or checked in")+stat("Completed",countStatus(rows,"Completed"),"My visit history")+'</div>'+
 card("Upcoming visits","Your assigned visits in chronological order.",apptTable(upcoming))+
 card("Visit history","Previously completed, cancelled or past visits.",apptTable(rows.filter(a=>!upcoming.includes(a))))}
}
async function providers(){
 const rows=await api("/appointment-providers");
 return {html:heading("Care team directory","Active doctors and nurses for appointment assignment. No employee preferences or sensitive HR records.")+
 card("Doctors","Available for booking.",table(["Name","Clinical role"],rows.filter(x=>x.role==="Doctor").map(x=>[esc(x.name),esc(x.role)])))+
 card("Nurses","Available for assignment.",table(["Name","Clinical role"],rows.filter(x=>x.role==="Nurse").map(x=>[esc(x.name),esc(x.role)])))}
}
async function forecastView(){
 const [hist,f,shiftData]=await Promise.all([api("/history"),api("/forecasts"),api("/shift-history")]);
 const selected=f?.metrics.find(x=>x.selected)||f?.metrics.at(-1);
 let display=f?'<div class="stats">'+stat("7-day forecast",num(f.weekly_total),"Patients across forecast horizon")+stat("Daily average",num(f.daily_average),"Predicted patients per day")+stat("Selected model",f.selected_model||"Legacy ensemble",selected?"Selection MAE: "+selected.mae:"Retrain for comparison")+stat("Training data",f.history_count+" days",f.source)+'</div>':'';
 return {html:heading("Patient demand forecast","Benchmark XGBoost, LightGBM, SARIMA, and baseline models on historical daily inflow.",button("train","Train & forecast",true)+button("exportHistory","Export history"))+
 (f?.stale?notice("Forecast is outdated because history or the forecasting version changed. Retrain before using it."): "")+display+
 (f?.imputed_days?notice(num(f.imputed_days)+" simulated missing days are included in the final fit, never in validation or holdout. Model comparison ends "+f.validation_history_end+". All supplied portfolio data are synthetic."): "")+
 card("Demand trend",f?"Forecast begins after "+f.history_end+". "+f.band_note:"Add at least 56 consecutive daily observations to train.",'<canvas id="trend" class="chart" aria-label="Demand forecast chart"></canvas>')+
 card("Demand sensitivity scenario","Apply a planner-entered adjustment to the model baseline; scenario values are not learned or clinically validated.",form("scenarioForm",select("reason","Event type",["Holiday","Extreme weather","Local event","Other"])+input("adjustment_pct","Adjustment (%)",0,"number",'min="-80" max="200" step="0.1"'),"Run scenario")+(f?.scenario?notice(f.scenario.reason+" · "+f.scenario.adjustment_pct+"% adjustment · "+num(f.scenario.weekly_total)+" scenario patients vs "+num(f.weekly_total)+" model baseline. "+f.scenario.note):""))+
 (f?'<div class="split equal">'+card("Seven-day outlook","Daily forecast and illustrative error range",table(["Date","Forecast","Lower","Upper"],f.points.map(x=>[esc(x.day),num(x.prediction),num(x.lower),num(x.upper)])))+
 card("Model leaderboard",f.forecast_version?"Ranked by 21-day selection MAE; final week reserved for independent holdout.":"Legacy forecast: retrain for the new benchmark.",table(["Rank","Model","MAE","RMSE"],f.metrics.map(x=>[esc(x.rank??"—"),esc(x.model)+(x.selected?" "+badge("Selected"):"")+(x.failure?'<p>'+esc(x.failure)+'</p>':""),x.mae==null?"—":num(x.mae),x.rmse==null?"—":num(x.rmse)]))+'<p>'+esc(f.method)+'</p>')+'</div>':"")+
 (f?.holdout?card("Independent holdout evaluation",f.holdout.model+" · "+f.holdout.start_day+" to "+f.holdout.end_day+" · MAE "+f.holdout.mae+" · RMSE "+f.holdout.rmse,table(["Date","Observed","Predicted"],f.holdout.points.map(x=>[esc(x.day),num(x.actual),num(x.prediction)]))+'<p>These seven observations were excluded from candidate selection; the selected model was subsequently refit for future forecasting.</p>'):"")+
 (f?.full_fit_failures&&Object.keys(f.full_fit_failures).length?card("Final fit warnings","Unavailable candidates were not substituted.",'<ul>'+Object.entries(f.full_fit_failures).map(([name,message])=>'<li>'+esc(name)+': '+esc(message)+'</li>').join("")+'</ul>'):"")+
 '<div class="split equal">'+card("Add a daily observation","Use aggregate counts only, never patient identities.",form("historyForm",input("day","Date",localDate(),"date")+input("patient_count","Patient count",120,"number",'min="0" max="1000000"'),"Save count"))+
 card("Import CSV","Format: day,patient_count (YYYY-MM-DD, integer). Replace demo data before evaluating real demand.",'<form id="csvForm"><label>CSV file<input name="file" type="file" accept=".csv,text/csv" required></label><label class="check"><input name="replace" type="checkbox"> Replace all historical rows</label><div class="form-actions"><button class="primary">Import observations</button></div></form>')+'</div>'+
 card("History",num(hist.length)+" daily observations",table(["Date","Patients","Source"],hist.slice(-35).reverse().map(x=>[esc(x.day),num(x.patient_count),esc(x.source)])))+
 (shiftData.length?card("Shift-level source records",num(shiftData.length)+" uploaded or simulated shift observations. Simulated weather, events and holidays are illustrative.",'<div class="actions">'+button("exportShifts","Export all shift data")+'</div>'+table(["Date","Shift","Patients","Weather","Holiday","Local event","Source"],shiftData.slice(-21).reverse().map(x=>[esc(x.day),esc(x.shift),num(x.patient_count),esc(x.weather),x.is_holiday?"Yes":"No",x.is_local_event?"Yes":"No",esc(x.source)]))):""),
 init(){chart($("#trend"),hist.slice(-35),f&&!f.stale?f.points:[]);bind("#exportShifts",()=>download("shift_history.csv",["day","shift","patient_count","weather","is_holiday","is_local_event","source"],shiftData.map(x=>[x.day,x.shift,x.patient_count,x.weather,x.is_holiday,x.is_local_event,x.source])));bind("#train",async()=>{toast("Training and benchmarking six models and two ensembles…");await api("/forecasts","POST");await refresh();toast("Forecast saved.")});bind("#scenarioForm",async e=>{let v=fd(e);toast("Training baseline and applying scenario…");await api("/forecasts","POST",{reason:v.reason,adjustment_pct:+v.adjustment_pct});await refresh();toast("Scenario saved.")});bind("#historyForm",async e=>{let v=fd(e);await api("/history","POST",{rows:[{...v,patient_count:+v.patient_count}]});await refresh();toast("Observation saved.")});bind("#csvForm",async e=>{const csvForm=e.currentTarget;const file=csvForm.elements.file.files[0];if(file.size>500000)throw Error("CSV must be smaller than 500 KB.");const rows=parseHistoryCSV(await file.text());await api("/history","POST",{rows,replace:csvForm.elements.replace.checked});await refresh();toast("Imported "+rows.length+" rows.")});bind("#exportHistory",()=>download("historical_inflow.csv",["day","patient_count"],hist.map(x=>[x.day,x.patient_count]))) }}
}
function weekForm(){return '<form id="weekForm" class="actions">'+input("start","Seven-day window begins",week,"date")+'<button class="secondary">Load week</button></form>'}
function bindWeek(){bind("#weekForm",async e=>{week=fd(e).start;currentRoster=null;await refresh()})}
async function requirements(){
 const r=await api("/requirements?start="+week),days=Array.from({length:7},(_,i)=>addDay(week,i));
 let rows=days.flatMap(d=>shifts.map(h=>[esc(d),esc(h),...roles.map(role=>{let v=r.find(x=>x.day===d&&x.shift===h&&x.role===role);return '<input type="number" min="0" max="50" aria-label="'+esc(d+" "+h+" "+role+" total")+'" data-req="'+esc(d+"|"+h+"|"+role)+'" value="'+(v?.needed||0)+'" required> / <input type="number" min="0" max="50" aria-label="'+esc(d+" "+h+" "+role+" senior")+'" data-senior value="'+(v?.senior_needed||0)+'" required>'})]));
 return {html:heading("Shift requirements","Set the required staff count and senior minimum for each role and shift.")+notice("Demand targets are entered by an authorized planner. They are not determined by clinical staffing recommendations.")+
 card("Planning window","Morning 06:00–14:00 · Evening 14:00–22:00 · Night 22:00–06:00",weekForm())+
 card("Role coverage matrix","Each cell: total needed / minimum seniors. Zero means no assignment requested.",'<form id="reqForm" class="requirements">'+table(["Date","Shift",...roles],rows)+'<div class="form-actions"><button class="primary">Save requirements</button>'+action("Open roster planner","secondary",'id="toRoster" type="button"')+'</div></form>'),
 init(){bindWeek();bind("#reqForm",async()=>{const rows=$$("[data-req]").map(el=>{let [day,shift,role]=el.dataset.req.split("|");return{day,shift,role,needed:+el.value,senior_needed:+el.nextElementSibling.value}});await api("/requirements","POST",{rows});toast("Requirements saved.")});bind("#toRoster",()=>navigate("roster"))}}
}
let rosterSolver="cp_sat";
function solverGap(v){return v==null?"—":(100*v).toFixed(3)+"%"}
function solverTime(v){return v==null?"—":Number(v).toFixed(3)+" s"}
function rosterBenchmark(r){
 const b=r?.comparison;if(!b)return "";
 const value=v=>v==null?"—":esc(v);
 const rows=b.metrics.map(m=>[
   esc(m.solver_name)+(b.recommended_solver===m.solver?" "+badge("Recommended"):""),
   solverTime(m.runtime_seconds),m.coverage_pct==null?"—":esc(m.coverage_pct)+"%",
   value(m.unfilled),value(m.senior_shortfall),value(m.day_off_violations),value(m.shift_preference_violations),
   value(m.fairness_mean_absolute_deviation),value(m.objective_value),solverGap(m.optimality_gap),
   esc(m.solver_status),b.draft_ids[m.solver]?action("Review draft","secondary",'data-roster-draft="'+esc(b.draft_ids[m.solver])+'"'):"—"
 ]);
 return card("Solver benchmark","Identical mathematical model and data; one worker, "+b.time_limit_seconds+" s limit per solver.",
   table(["Solver","Wall time","Coverage","Unfilled","Senior gap","Day-off","Shift pref.","Fairness MAD","Objective","Gap","Status","Draft"],rows)+
   "<p>"+esc(b.selection_rule)+"</p><p>"+esc(b.runtime_note)+"</p><p>Lower fairness MAD means closer to each role's target workload. Objective trades off shortfalls, preference penalties and fairness; lower is better.</p>");
}
async function roster(){
 const runs=await api("/rosters");const isOps=can("Operations Manager");
 if(currentRoster&&!runs.some(x=>x.id===currentRoster))currentRoster=null;
 const selected=currentRoster||runs[0]?.id;let r=selected?await api("/rosters/"+selected):null;
 let grid="";if(r){let dates=Array.from({length:7},(_,i)=>addDay(r.start_day,i));grid='<div class="scroll"><div class="roster-grid"><div class="rh">Shift</div>'+dates.map(d=>'<div class="rh">'+esc(fmt(d))+'</div>').join("")+shifts.map(h=>'<div class="rh">'+h+'</div>'+dates.map(d=>'<div>'+r.assignments.filter(a=>a.day===d&&a.shift===h).map(a=>'<div class="person-chip">'+esc(a.name)+'<br>'+esc(a.role)+'</div>').join("")+'</div>').join("")).join("")+'</div></div>'}
 return {html:heading(isOps?"Roster planner":"My published roster",isOps?"Compare SciPy MILP and OR-Tools CP-SAT with identical staffing constraints.":"Review your assigned shifts.")+
 (isOps?card("Generate a draft","Uses saved requirements for the chosen window and active staff.",weekForm()+'<label>Solver<select id="rosterSolver">'+[["cp_sat","OR-Tools CP-SAT"],["milp","SciPy MILP (HiGHS)"],["compare","Benchmark both solvers"]].map(([v,l])=>'<option value="'+v+'" '+(rosterSolver===v?"selected":"")+'>'+l+'</option>').join("")+'</select></label><div class="form-actions">'+button("generateRoster","Optimize roster",true)+button("changeReq","Edit requirements")+'</div>'):"")+
 (runs.length?card("Schedule versions","Select a schedule to inspect.",'<label>Roster<select id="rosterSelect">'+runs.map(x=>'<option value="'+esc(x.id)+'" '+(x.id===selected?"selected":"")+'>'+esc(x.start_day+" – "+x.end_day+" · "+x.status+" · "+(x.solver_name||"Legacy MILP")+" · "+x.created_at.slice(0,16).replace("T"," "))+'</option>').join("")+'</select></label>'):"")+
 (r?(r.stale?notice("Draft input data changed. Regenerate before publishing."):"")+(isOps?'<div class="stats">'+stat("Demand coverage",r.coverage_pct+"%",r.filled+" of "+r.total_required+" posts filled")+stat("Shortfall slots",r.gaps.length,"Includes senior minimum gaps")+stat("Day-off conflicts",r.day_off_violations,"Soft preference")+stat("Shift preference conflicts",r.shift_preference_violations,"Soft preference")+'</div>':"")+
 card("Weekly schedule",r.start_day+" through "+r.end_day+" · "+r.status,grid+'<div class="form-actions">'+button("exportRoster","Export CSV")+(isOps&&r.status==="Draft"&&!r.stale&&r.publishable?button("publishRoster","Publish roster",true):"")+(isOps&&r.status!=="Archived"?button("archiveRoster","Archive"):"")+'</div>')+
 (isOps?card("Solver review",(r.solver_name||"Legacy SciPy MILP")+" · "+r.solver_status,(r.gaps.length?notice("Unfilled demand exists. Publication is blocked.")+table(["Date","Shift","Role","Unfilled","Senior deficit"],r.gaps.map(g=>[g.day,g.shift,g.role,g.unfilled,g.senior_shortfall].map(esc))):notice("All configured coverage requirements met. Review before publishing.",true))+'<p>'+esc(r.hard_constraints)+'</p><p>Relative optimality gap: '+solverGap(r.optimality_gap??r.mip_gap)+(r.runtime_seconds==null?"":" · Wall time: "+solverTime(r.runtime_seconds))+'</p>'+(r.objective_value==null?"":'<p>Shared objective: '+esc(r.objective_value)+' · Fairness MAD: '+esc(r.fairness_mean_absolute_deviation)+' shifts</p>')+(r.workload_by_role?table(["Role","Staff","Min shifts","Mean shifts","Max shifts"],Object.entries(r.workload_by_role).map(([role,w])=>[esc(role),esc(w.staff),esc(w.min),esc(w.mean),esc(w.max)])):""))+rosterBenchmark(r):"") :card("No roster available","","<div class='empty'>"+(isOps?"Generate a draft to begin.":"Published assignments will appear here.")+"</div>")),
 init(){if(isOps){bindWeek();bind("#generateRoster",async()=>{rosterSolver=$("#rosterSolver").value;toast(rosterSolver==="compare"?"Benchmarking both roster solvers…":"Optimizing roster…");let x=await api("/rosters","POST",{start:week,solver:rosterSolver});currentRoster=x.id;await refresh();toast(x.comparison?"Benchmark drafts saved. Compare and review before publishing.":"Draft saved. Review coverage before publishing.")});bind("#changeReq",()=>navigate("requirements"));bind("#publishRoster",async()=>{if(confirm("Publish this reviewed roster?")){await api("/rosters/"+r.id+"/publish","POST");await refresh();toast("Roster published.")}});bind("#archiveRoster",async()=>{if(confirm("Archive this roster? Staff will no longer see it as published.")){await api("/rosters/"+r.id+"/archive","POST");await refresh();toast("Roster archived.")}})}$$("[data-roster-draft]").forEach(b=>b.addEventListener("click",busy(()=>{currentRoster=b.dataset.rosterDraft;return refresh()})));let sel=$("#rosterSelect");if(sel)sel.onchange=()=>{currentRoster=sel.value;refresh()};bind("#exportRoster",()=>download("medishift_roster.csv",["day","shift","name","role"],r.assignments.map(x=>[x.day,x.shift,x.name,x.role])))}}
}
async function workforce(){
 const old=await api("/workforce"),f=can("Operations Manager")?await api("/forecasts"):null;
 let p=old?.inputs||{patients:f&&!f.stale?f.weekly_total:800,capacities:[160,100,300,250],hours:[40,36,40,38],minimum:[1,2,1,1],weights:[100,70,50,40],budget:700};
 let fields=table(["Role","Weekly capacity / person","Hours / person","Min. staff","Utility weight"],roles.map((r,i)=>[r,...["capacities","hours","minimum","weights"].map(k=>'<input aria-label="'+esc(r+" "+k)+'" name="'+k+i+'" type="number" min="'+(k==="minimum"?0:0.01)+'" step="'+(k==="minimum"?1:0.01)+'" value="'+p[k][i]+'" required>')]));
 return{html:heading("Workforce scenario planning","Estimate staffing needs and optimize a bounded weekly work-hour allocation.")+notice("Capacity, hours and utility values are editable illustrative assumptions. They are not approved clinical limits. Validate with a qualified operations lead.")+
 card("Scenario inputs",f&&!f.stale?"Latest forecast: "+num(f.weekly_total)+" patients per seven days.":"Enter a weekly demand scenario.",'<form id="planForm"><div class="form-grid">'+input("patients","Weekly patient demand",p.patients,"number",'min="0"')+input("budget","Total work-hour cap",p.budget,"number",'min="0" step="0.01"')+'</div>'+fields+'<div class="form-actions"><button class="primary">Solve workforce models</button></div></form>')+
 (old?'<div class="split equal">'+card("Minimum-hours staffing",old.minimum_hours_feasible?"Configured capacity met within available supply.":"Capacity deficit in the configured scenario.",table(["Role","Required","Available","Selected","Gap"],roles.map(r=>[r,old.required[r],old.available[r],old.selected[r],old.shortage[r]].map(esc)))+'<p>Selected working hours: '+num(old.hours)+'</p>')+
 card("Bounded integer knapsack",old.knapsack.status,old.knapsack.counts?table(["Role","Allocated"],roles.map(r=>[r,num(old.knapsack.counts[r])]))+'<p>Hours: '+num(old.knapsack.total_hours)+' · Utility: '+num(old.knapsack.utility)+'</p>':notice(old.knapsack.status))+'</div>':""),
 init(){bind("#planForm",async e=>{let v=fd(e),data={patients:+v.patients,budget:+v.budget};for(let k of ["capacities","hours","minimum","weights"])data[k]=roles.map((_,i)=>+v[k+i]);await api("/workforce","POST",data);await refresh();toast("Workforce scenario solved.")})}}
}
async function staff(){
 const rows=await api("/staff");
 const fields=s=>input("name","Full name",s?.name||"")+input("employee_id","Employee ID",s?.employee_id||"")+select("role","Role",roles,s?.role||"Doctor")+select("skill_level","Seniority",["Junior","Senior"],s?.skill_level||"Junior")+select("day_off","Preferred day off",weekdays,s?.day_off||"None")+select("shift_preference","Preferred shift",["None",...shifts],s?.shift_preference||"None")+input("max_shifts","Maximum shifts / planning week",s?.max_shifts||5,"number",'min="1" max="7"')+select("active","Status",[["1","Active"],["0","Inactive"]],String(s?.active??1));
 let editing=null;
 function attach(s){editing=s;$("#staffFormWrap").innerHTML=form("staffForm",fields(s),s?"Update profile":"Add staff member");$("#staffTitle").textContent=s?"Edit "+s.name:"Add staff";bind("#staffForm",async e=>{let x=fd(e);x.max_shifts=+x.max_shifts;x.active=x.active==="1";await api(editing?"/staff/"+editing.id:"/staff",editing?"PUT":"POST",x);await refresh();toast("Staff profile saved.")})}
 return{html:heading("Staff directory","Manage roles, qualifications, availability and work preferences.",button("exportStaff","Export CSV"))+card("Staff profiles",rows.length+" records · inactive profiles are excluded from new schedules.",table(["Employee","Name","Role","Seniority","Day off","Shift preference","Max shifts","Status","Action"],rows.map(s=>[esc(s.employee_id),esc(s.name),esc(s.role),esc(s.skill_level),esc(s.day_off),esc(s.shift_preference),s.max_shifts,badge(s.active?"Active":"Inactive"),action("Edit","secondary",'data-edit="'+esc(s.id)+'"')])))+
 (user.role==="Admin"?card("Onboard employee with login","Leave the employee ID and temporary password blank to generate them automatically.",form("onboardForm",input("name","Full name")+select("role","Clinical role",roles)+select("skill_level","Seniority",["Junior","Senior"])+'<label>Employee ID (optional)<input name="employee_id" maxlength="40" placeholder="Auto-generated"></label><label>Temporary password (optional)<input type="password" name="password" minlength="8" maxlength="15" autocomplete="new-password" placeholder="Auto-generated"></label>',"Create employee and login")+'<div id="onboardResult" aria-live="polite"></div>'):"")+
 '<section class="card"><h2 id="staffTitle">Add staff</h2><p>Use synthetic records unless authorized to work with real employee information.</p><div id="staffFormWrap"></div><div class="form-actions">'+button("cancelEdit","New profile")+'</div></section>',
 init(){attach(null);bind("#onboardForm",async e=>{let d=fd(e);d.employee_id=d.employee_id.trim()||null;d.password=d.password||null;let created=await api("/employees","POST",d);await refresh();let result=$("#onboardResult");if(result)result.innerHTML='<div class="notice success"><strong>Employee created. Copy these credentials now; the password will not be shown again.</strong><p>Employee ID: '+esc(created.employee_id)+'</p><p>Email: '+esc(created.email)+'</p><p>Temporary password: '+esc(created.temporary_password)+'</p></div>';toast("Employee and login created.")});$$("[data-edit]").forEach(b=>b.onclick=()=>{attach(rows.find(s=>s.id===b.dataset.edit));$("#staffTitle").scrollIntoView({behavior:"smooth"})});bind("#cancelEdit",()=>attach(null));bind("#exportStaff",()=>download("staff_directory.csv",["employee_id","name","role","skill_level","day_off","shift_preference","max_shifts","active"],rows.map(s=>[s.employee_id,s.name,s.role,s.skill_level,s.day_off,s.shift_preference,s.max_shifts,s.active]))) }}
}
async function appointments(){
 const [rows,staff]=await Promise.all([api("/appointments"),api("/appointment-providers")]);
 const doctors=staff.filter(s=>s.role==="Doctor"),nurses=staff.filter(s=>s.role==="Nurse"),today=config.today||localDate();
 let editing=null;
 const fields=a=>input("patient_ref","Visit reference",a?.patient_ref||"VISIT-")+input("day","Date",a?.day||today,"date")+input("time_slot","Time",a?.time_slot||"09:00","time")+select("doctor_id","Doctor",doctors.map(s=>[s.id,s.name]),a?.doctor_id||"")+select("nurse_id","Assigned nurse",[["","Unassigned"],...nurses.map(s=>[s.id,s.name])],a?.nurse_id||"")+input("type","Visit type",a?.type||"Consultation");
 const attach=a=>{editing=a;$("#apptTitle").textContent=a?"Reschedule / reassign "+a.patient_ref:"Book appointment";$("#apptFormWrap").innerHTML=form("apptForm",fields(a),a?"Save appointment changes":"Schedule visit");$("#apptForm select[name=nurse_id]").required=false;bind("#apptForm",async e=>{let d=fd(e);d.nurse_id=d.nurse_id||null;await api(editing?"/appointments/"+editing.id:"/appointments",editing?"PUT":"POST",d);await refresh();toast(editing?"Appointment updated.":"Appointment booked.")})};
 const ordered=[...rows].sort((a,b)=>(b.day.localeCompare(a.day))||a.time_slot.localeCompare(b.time_slot));
 return{html:heading("Appointment desk","Book visits, assign doctors and nurses, check patients in, reschedule and manage visit status.")+notice("Use non-identifying visit references; this prototype is not an electronic medical record.")+
 '<div class="stats">'+stat("Today",rows.filter(a=>a.day===today).length,"All today's visits")+stat("Scheduled",countStatus(rows,"Scheduled"),"Awaiting arrival")+stat("Checked in",countStatus(rows,"Checked in"),"Ready for clinical team")+stat("Completed",countStatus(rows,"Completed"),"Recorded visits")+'</div>'+
 '<section class="card"><h2 id="apptTitle">Book appointment</h2><p>Each doctor and assigned nurse must have a unique date/start time.</p><div id="apptFormWrap"></div><div class="form-actions">'+button("newAppointment","New appointment")+'</div></section>'+
 card("Visit register",rows.length+" bookings",'<label>Filter visits<select id="appointmentFilter"><option value="all">All visits</option><option value="today">Today</option><option value="Scheduled">Scheduled</option><option value="Checked in">Checked in</option><option value="Completed">Completed</option><option value="Cancelled">Cancelled</option></select></label><div id="appointmentTable">'+apptTable(ordered,true)+'</div>'),
 init(){
   attach(null);bind("#newAppointment",()=>attach(null));
   const bindRows=()=>{$$("[data-edit-appt]").forEach(b=>b.onclick=()=>{attach(rows.find(a=>a.id===b.dataset.editAppt));$("#apptTitle").scrollIntoView({behavior:"smooth"})});$$("[data-appt]").forEach(b=>b.onclick=busy(async()=>{if(confirm(b.dataset.status+" this visit?")){await api("/appointments/"+b.dataset.appt,"PATCH",{status:b.dataset.status});await refresh();toast("Appointment updated.")}}))};
   bindRows();$("#appointmentFilter").onchange=e=>{let v=e.target.value;$("#appointmentTable").innerHTML=apptTable(ordered.filter(a=>v==="all"||(v==="today"?a.day===today:a.status===v)),true);bindRows()}
 }}
}
async function candidates(){
 const [rows,comp]=await Promise.all([api("/candidates"),api("/staff-compensation")]);let hr=can("HR"),finance=can("Finance");
 return{html:heading(user.role==="HR"?"Recruitment":user.role==="Finance"?"Compensation approvals":"Recruitment & finance","Track candidate review, compensation approvals and onboarding.")+
 (hr?card("Add candidate","Candidate records are internal to authorized HR and Finance users.",form("candidateForm",input("name","Candidate name")+input("email","Email","","email")+select("role","Role",roles)+select("seniority","Seniority",["Junior","Senior"]),"Add application")):"")+
 card("Candidate pipeline","Salary and allowances use the organization's configured currency; demo assumes INR/month.",table(["Name","Email","Role","Level","Status","Salary","Allowances","Actions"],rows.map(c=>{let a=[];if(hr&&c.status==="Applied")a.push("Shortlisted","Rejected");if(hr&&c.status==="Shortlisted")a.push("Rejected");if(hr&&c.status==="Compensation approved")a.push("Hired","Rejected");let buttons=a.map(v=>action(v==="Hired"?"Hire":v,v==="Rejected"?"danger":"secondary",'data-cand="'+esc(c.email)+'" data-next="'+v+'"')).join(" ");if(finance&&["Shortlisted","Compensation approved"].includes(c.status))buttons+=" "+action("Compensation","secondary",'data-pay="'+esc(c.email)+'"');return [esc(c.name),esc(c.email),esc(c.role),esc(c.seniority),badge(c.status),num(c.salary),num(c.allowances),buttons||"—"]})))+
 (comp.length?card("Synthetic employee compensation register",num(comp.length)+" supplied staff records; compensation values retained as provided.",'<div class="actions">'+button("exportComp","Export staff compensation")+'</div>'+table(["ID","Name","Email","Role","Seniority","Status","Salary","Allowances"],comp.map(c=>[esc(c.source_id),esc(c.name),esc(c.email),esc(c.original_role),esc(c.seniority),esc(c.status),num(c.salary),num(c.allowances)]))):"")+
 '<section class="card" id="payCard" hidden><h2>Approve compensation</h2><div id="payFormWrap"></div></section>',
 init(){bind("#exportComp",()=>download("staff_compensation.csv",["id","name","email","role","seniority","status","salary","allowances"],comp.map(c=>[c.source_id,c.name,c.email,c.original_role,c.seniority,c.status,c.salary,c.allowances])));bind("#candidateForm",async e=>{await api("/candidates","POST",fd(e));await refresh();toast("Candidate added.")});$$("[data-cand]").forEach(b=>b.onclick=busy(async()=>{if(confirm("Set candidate status to "+b.dataset.next+"?")){await api("/candidates/"+encodeURIComponent(b.dataset.cand)+"/status","PATCH",{status:b.dataset.next});await refresh();toast("Candidate updated.")}}));$$("[data-pay]").forEach(b=>b.onclick=()=>{let c=rows.find(x=>x.email===b.dataset.pay);$("#payCard").hidden=false;$("#payFormWrap").innerHTML=form("payForm",input("salary","Monthly base salary",c.salary||35000,"number",'min="1" step="0.01"')+input("allowances","Monthly allowances",c.allowances,"number",'min="0" step="0.01"'),"Approve compensation");bind("#payForm",async e=>{let v=fd(e);await api("/candidates/"+encodeURIComponent(c.email)+"/compensation","PATCH",{salary:+v.salary,allowances:+v.allowances});await refresh();toast("Compensation approved.")});$("#payCard").scrollIntoView({behavior:"smooth"})})}}
}
async function preferences(){
 const p=await api("/preferences");
 return{html:heading("My preferences","Preferences are soft constraints and may be overridden to cover demand.")+card("Request preferred work pattern","",form("prefForm",select("day_off","Day off",weekdays,p.day_off)+select("shift_preference","Shift",["None",...shifts],p.shift_preference),"Save preferences")),init(){bind("#prefForm",async e=>{await api("/preferences","PUT",fd(e));toast("Preferences saved.")})}}
}
async function accounts(){
 const [rows,staff]=await Promise.all([api("/users"),api("/staff")]);
 return{html:heading("Workspace accounts","Provision role-scoped user accounts. Passwords are salted and hashed.")+card("Create an account","Use a password of 8–15 characters. Staff accounts must link to a unique active staff profile.",form("accountForm",input("name","Name")+input("email","Email","","email")+input("password","Temporary password","","password",'minlength="8" maxlength="15" autocomplete="new-password"')+select("role","Access role",["Operations Manager","HR","Finance","Reception","Staff","Admin"])+select("staff_id","Linked staff profile",[["","Not linked"],...staff.filter(s=>s.active&&!rows.some(u=>u.staff_id===s.id)).map(s=>[s.id,s.name+" · "+s.employee_id])]),"Create account"))+
 card("Users","Accounts stored in SQL",table(["Name","Email","Access role","Linked profile","Status","Action"],rows.map(u=>[esc(u.name),esc(u.email),esc(u.role),esc(staff.find(s=>s.id===u.staff_id)?.name||"—"),badge(u.active?"Active":"Inactive"),u.email===user.email?"—":action(u.active?"Deactivate":"Reactivate","secondary",'data-account="'+esc(u.email)+'" data-active="'+(u.active?"0":"1")+'"')]))),
 init(){let el=$('#accountForm select[name="staff_id"]'),roleEl=$('#accountForm select[name="role"]');const syncLink=()=>{el.disabled=roleEl.value!=="Staff";el.required=!el.disabled;if(el.disabled)el.value=""};roleEl.onchange=syncLink;syncLink();bind("#accountForm",async e=>{let data=fd(e);data.staff_id=data.staff_id||null;await api("/users","POST",data);await refresh();toast("Account created.")});$$("[data-account]").forEach(b=>b.onclick=busy(async()=>{if(!confirm("Change this account status? Deactivation immediately revokes sessions."))return;await api("/users/"+encodeURIComponent(b.dataset.account)+"/status","PATCH",{active:b.dataset.active==="1"});await refresh();toast("Account status updated.")}))}}
}
async function security(){
 return {html:heading("Account security","Update your password. Other sessions will be revoked.")+
 card("Change password","Use a unique password containing 8–15 characters.",
 form("passwordForm",input("current_password","Current password","","password",'autocomplete="current-password"')+
 input("new_password","New password","","password",'minlength="8" maxlength="15" autocomplete="new-password"')+
 input("confirm_password","Confirm new password","","password",'minlength="8" maxlength="15" autocomplete="new-password"'),"Change password")),
 init(){bind("#passwordForm",async e=>{let d=fd(e);if(d.new_password!==d.confirm_password)throw Error("Passwords do not match.");await api("/account/password","POST",{current_password:d.current_password,new_password:d.new_password});showLogin();toast("Password changed. Sign in again.")})}}
}
async function messages(){
 const [rows,users]=await Promise.all([api("/messages"),api("/users")]);let inbox=rows.filter(m=>m.receiver_email===user.email),sent=rows.filter(m=>m.sender_email===user.email);
 const list=(m,received)=>'<article class="card"><div class="actions"><strong>'+esc(m.subject)+'</strong>'+badge(received?(m.is_read?"Read":"Unread"):"Sent")+'</div><p>'+esc((received?"From: "+m.sender_email:"To: "+m.receiver_email)+" · "+m.created_at)+'</p><div class="message-body">'+esc(m.body)+'</div>'+(received&&!m.is_read?'<div class="form-actions">'+action("Mark read","secondary",'data-read="'+esc(m.id)+'"')+"</div>":"")+'</article>';
 return{html:heading("Internal messages","Send operational notes to registered workspace users. No external email is sent.")+
 card("Compose","Do not include patient identities or sensitive clinical information.",'<form id="messageForm"><div class="form-grid">'+select("receiver_email","Recipient",users.filter(x=>x.active!==0).map(x=>[x.email,x.name+" · "+x.role]))+input("subject","Subject")+'<label class="wide">Message<textarea name="body" maxlength="4000" required></textarea></label></div><div class="form-actions"><button class="primary">Send message</button></div></form>')+
 '<div class="split equal"><section><h2>Inbox ('+inbox.filter(x=>!x.is_read).length+' unread)</h2>'+(inbox.map(x=>list(x,true)).join("")||'<p class="muted">No received messages.</p>')+'</section><section><h2>Sent</h2>'+(sent.map(x=>list(x,false)).join("")||'<p class="muted">No sent messages.</p>')+'</section></div>',
 init(){bind("#messageForm",async e=>{await api("/messages","POST",fd(e));await refresh();toast("Message sent.")});$$("[data-read]").forEach(b=>b.onclick=busy(async()=>{await api("/messages/"+b.dataset.read+"/read","POST");await refresh()}))}}
}
async function audit(){
 const rows=await api("/audit");return{html:heading("Audit log","Latest 100 recorded workspace actions.")+card("Activity","Administrative operations are recorded with actor and UTC timestamp.",table(["Time (UTC)","Actor","Action","Entity"],rows.map(a=>[esc(a.created_at),esc(a.actor),esc(a.action),esc(a.entity)])))}
}
async function start(){
 try{config=await api("/config");roles=config.roles;shifts=config.shifts;week=config.today||localDate()}catch(e){$("#login").hidden=false;$("#loginError").textContent=e.message;return}
 bind("#loginForm",async e=>{try{$("#loginError").textContent="";showApp(await api("/login","POST",fd(e)));$("#loginForm input[name=password]").value=""}catch(err){$("#loginError").textContent=err.message}});
 if(config.demo){$("#demoRole").innerHTML=(config.demo_accounts||[{email:"admin@medishift.demo",label:"Administrator"}]).map(a=>'<option value="'+esc(a.email)+'">'+esc(a.label)+'</option>').join("");$("#demoFill").onclick=()=>{$('#loginForm input[name="email"]').value=$("#demoRole").value;$('#loginForm input[name="password"]').value="DemoShift!2026"};}
 $("#logout").onclick=busy(async()=>{await api("/logout","POST");showLogin()});
 $("#menuToggle").onclick=()=>$(".sidebar").classList.toggle("open");
 try{showApp(await api("/me"))}catch{showLogin()}
}
start();
