const $=id=>document.getElementById(id);let records=[],last=null;
const fmt=(x,n=2)=>x==null?"—":Number(x).toFixed(n),pct=x=>fmt(x,1)+"%";
function set(id,t){$(id).textContent=t}
function node(tag,text,cls){let el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;return el}
let pending=false;
function isMarket(){return $("mode").value==="market"}
function syncControls(){
  const market=isMarket();
  for(const id of ["ticker-control","years-control","market-date-control"])$(id).hidden=!market;
  for(const id of ["symbol-control","asof-control","query-control"])$(id).hidden=market;
  $("dashboard").hidden=true;last=null;
  set("notice",market?"Choose a stock ticker and analyze completed daily sessions. Not a real-time market feed.":records.length?"Choose a benchmark dataset and analyze.":"No original datasets are available.");
}
async function init(){
  try{
    const h=await fetch("/health").then(r=>r.json());set("health","● "+h.version+" Online");
    records=await fetch("/symbols").then(r=>r.json());
    for(let i=0;i<records.length;i++){let s=records[i],o=node("option",s.ticker+" · "+s.dataset+" · "+s.last_date);o.value=i;$("symbol").append(o)}
  }catch(e){set("health","Unavailable");set("notice","Unable to connect: "+e.message)}
}
async function run(){
  if(pending)return;
  let body,endpoint;
  if(isMarket()){
    const ticker=$("market-ticker").value.trim().toUpperCase();
    if(!ticker){set("notice","Enter a stock ticker such as AAPL or RELIANCE.NS.");return}
    body={ticker,years:Number($("years").value)};
    if($("market-date").value)body.as_of=$("market-date").value+"T00:00:00Z";
    endpoint="/market/forecast";
  }else{
    const s=records[+$("symbol").value];if(!s){set("notice","No local dataset selected.");return}
    body={ticker:s.ticker,dataset:s.dataset,query:$("query").value.trim()||"earnings risk outlook"};
    if($("asof").value)body.as_of=$("asof").value+":00Z";
    endpoint="/predict";
  }
  pending=true;last=null;$("dashboard").hidden=true;
  for(const id of ["run","mode","symbol","market-ticker","market-date","years","asof","query"])$(id).disabled=true;
  set("notice",isMarket()?"Fetching completed daily bars and running chronological model validation…":"Evaluating chronological folds and retrieving available evidence…");
  try{
    const res=await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    const d=await res.json();
    if(!res.ok)throw Error(typeof d.detail==="string"?d.detail:"Invalid request or unavailable market data.");
    last={body,d};render(d)
  }catch(e){set("notice",e.message);$("dashboard").hidden=true}
  finally{pending=false;for(const id of ["run","mode","symbol","market-ticker","market-date","years","asof","query"])$(id).disabled=false}
}
function render(d){$("dashboard").hidden=false;set("notice",d.warning);set("ticker",d.ticker);const market=d.dataset==="yahoo";
set("date",market?d.first_date+" to "+d.last_date+" · "+d.sessions+" sessions · fetched "+new Date(d.fetched_at).toLocaleString():"Observed "+d.forecast.date+" • As of "+d.as_of);
set("dataset",market?"YAHOO FINANCE · RETROSPECTIVE":d.dataset.toUpperCase());
set("close-label",market?"Adjusted daily close":"Observed close");
set("close-unit",market?(d.currency||"Listing currency not supplied")+" · "+d.last_date:"Last available session");const f=d.forecast,r=d.risk;set("close",fmt(f.close));set("return",(f.return_pct>0?"+":"")+fmt(f.return_pct)+"%");$("return").className=f.return_pct>0?"up":f.return_pct<0?"down":"";set("model",f.model.replaceAll("_"," "));set("vol",pct(r.annualized_volatility_pct));set("dd",pct(r.current_drawdown_pct));set("var",pct(r.historical_5pct_return));set("maxdd",pct(r.max_drawdown_pct));set("volz",fmt(r.volume_z));$("chart").src="data:image/png;base64,"+d.chart_image;set("interval","Estimated next close "+fmt(f.projected_close)+" · range "+fmt(f.lower_close)+"–"+fmt(f.upper_close)+"; empirical calibration, no guarantee.");$("alerts").replaceChildren(...(r.alerts.length?r.alerts:["No configured threshold triggered."]).map(a=>node("li",a)));$("metrics").replaceChildren();for(const [name,m] of Object.entries(d.backtest.metrics)){let tr=node("tr","",name===f.model?"selected":"");for(let t of [name.replaceAll("_"," "),fmt(m.mae_bps,1),fmt(m.rmse_bps,1),pct(m.interval_coverage*100),m.direction_accuracy==null?"—":pct(m.direction_accuracy*100)])tr.append(node("td",t));$("metrics").append(tr)}set("folds",d.backtest.folds.map(x=>"Fold "+x.fold+": "+x.test_n+" test sessions").join(" • "));set("holdout","Selected model final-fold MAE: "+fmt(d.backtest.final_fold_metrics[f.model].mae_bps,1)+" bps (not used for selection).");set("ablation",d.backtest.news_ablation_available?"News ablation available. Synthetic results are by construction, not proof of real-world predictability.":"No sufficient time-matched news: news ablation withheld.");set("briefmethod",d.brief_method);set("brief",d.financial_brief);set("retrieval",d.retrieval_method);$("evidence").replaceChildren();if(!d.evidence.length)$("evidence").append(node("p","No relevant point-in-time evidence available.","muted"));for(const e of d.evidence){const div=node("div","","evidence");div.append(node("h4","["+e.citation+"] "+e.title),node("p",e.text),node("p",e.published_at+" · "+e.source+" · "+e.sentiment+" / "+e.topic+" · relevance "+fmt(e.relevance,3),"meta"));if(e.url){try{let u=new URL(e.url);if(["http:","https:"].includes(u.protocol)){let a=node("a","Open source");a.href=u.href;a.target="_blank";a.rel="noopener noreferrer";div.append(a)}}catch{}}$("evidence").append(div)}set("source","Data source: "+d.source+" | Educational research only. Forecasts are not investment advice.");
const link=$("source-link");link.hidden=!market;if(market)link.href=d.source_url;else link.removeAttribute("href")}
$("run").addEventListener("click",run);
$("mode").addEventListener("change",syncControls);
$("symbol").addEventListener("change",()=>{$("asof").value="";run()});
$("market-ticker").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();run()}});
for(const id of ["market-ticker","years","market-date","asof"])$(id).addEventListener("change",()=>{last=null;$("dashboard").hidden=true;set("notice","Selection changed. Analyze to refresh results.")});
$("export").addEventListener("click",async()=>{
  if(!last)return;const current=last;let rows;
  try{
    if(current.d.dataset==="yahoo")rows=current.d.predictions;
    else{const p=new URLSearchParams({dataset:current.body.dataset,as_of:current.d.as_of});
      const r=await fetch("/backtest/"+encodeURIComponent(current.body.ticker)+"?"+p);if(!r.ok)throw Error("Backtest unavailable.");rows=(await r.json()).predictions}
    const keys=["fold","date","model","actual","prediction","lower","upper"];
    const csv=keys.join(",")+"\n"+rows.map(x=>keys.map(k=>x[k]).join(",")).join("\n");
    const url=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));const a=node("a","");a.href=url;a.download=current.body.ticker+"_backtest.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(e){set("notice",e.message)}
});
syncControls();init();
