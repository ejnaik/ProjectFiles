'use strict';
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => { const node = document.createElement(tag); if (text !== undefined) node.textContent = text; if (cls) node.className = cls; return node; };
const put = (id, text) => { $(id).textContent = text; };
let datasets = [], history = [], files = [], token = '', selected = new Set(), lastResult = null;
let active = false, uploading = false, calculating = false, initialized = false, controller = null, workspacePromise = null;
const prompts = {
  multi: [['↔','Compare companies','Compare the latest available annual profitability and leverage of AAPL and MSFT.'],['↗','Interest-rate research','Estimate the association between liabilities/assets and ROA for AAPL, MSFT, GOOGL and META across low- and high-Fed-funds-rate regimes over eight years.'],['◈','Market risk','Compare one-year historical returns and volatility of AAPL and RELIANCE.NS.'],['□','Research my files','Summarize the selected uploaded PDFs and tables with page or worksheet citations. Identify key financial metrics and missing data.']],
  dataset: [['↗','Explain the forecast','Explain the selected model and its next-session forecast.'],['↔','Compare models','Compare the model with its simple baseline on the held-out fold.'],['◈','Assess market risk','Which observable risks and uncertainty indicators are available?'],['□','Investigate evidence','What financial news evidence is available and how reliable is it?']]
};
function setPrompts() {
  const box = $('suggestions'); box.replaceChildren();
  for (const [icon,title,prompt] of prompts[$('mode').value]) {
    const b = el('button'); b.type = 'button'; b.append(el('span',icon,'suggestion-icon'),document.createTextNode(title));
    b.addEventListener('click', () => {
      if (title === 'Research my files' && !selected.size) { $('attach').click(); return; }
      $('message').value = prompt; resizeMessage(); $('message').focus();
    }); box.append(b);
  }
}
function context() {
  const s = datasets[+$('asset').value];
  put('scope', s ? `${s.ticker} · ${s.dataset} · ${s.first_date} to ${s.last_date}${s.dataset === 'synthetic' ? ' · simulation' : ' · local historical'}` : 'No local forecast dataset.');
  $('external-settings').hidden = $('mode').value !== 'multi'; setPrompts(); updateControls();
}
function updateControls() {
  const locked = active || uploading || calculating;
  for (const id of ['reset','mode','asset','cutoff','upload','attach','allow-upload','external','open-settings','open-files','add-more','run-table']) $(id).disabled = locked;
  $('message').disabled = active; $('send').disabled = locked || !$('message').value.trim() || ($('mode').value === 'dataset' && !datasets.length);
  $('stop').hidden = !active; $('export').disabled = active || !lastResult;
  for (const node of document.querySelectorAll('#file-list button,#file-list input,#attachments button,#suggestions button')) node.disabled = locked;
}
function notifyUpload(text = '', error = false) { put('upload-status',text); $('upload-status').hidden = !text; $('upload-status').classList.toggle('error',error); }
function clearContext() {
  const hadContext = history.length > 0; history = []; lastResult = null;
  if (hadContext) { put('scope-notice','Research scope changed; earlier messages are no longer sent as context.'); $('scope-notice').hidden = false; }
  updateControls();
}
function newChat() {
  if (active || uploading || calculating) return;
  history = []; lastResult = null; selected.clear(); $('allow-upload').checked = false;
  $('messages').querySelectorAll('.message').forEach(n => n.remove()); $('welcome').hidden = false;
  $('message').value = ''; resizeMessage(); notifyUpload(); $('scope-notice').hidden = true; put('tool-state','Ready');
  renderFiles(); updateControls(); $('message').focus();
}
function resizeMessage() { const m = $('message'); m.style.height = 'auto'; m.style.height = Math.min(m.scrollHeight,150) + 'px'; updateControls(); }
function scroll() { $('messages').scrollTop = $('messages').scrollHeight; }
function bubble(role, content) {
  $('welcome').hidden = true;
  const row = el('article',undefined,'message '+role), a = el('span','FI','avatar'), b = el('div',undefined,'bubble'); a.setAttribute('aria-hidden','true');
  const meta = el('div',role === 'user' ? 'You' : 'FinIntel AI','meta'), text = el('div',content,'message-text');
  b.append(meta,text); row.append(a,b); $('messages').append(row); scroll(); return {row,b,text,meta};
}
function headers() { return {'X-Research-Workspace':token}; }
async function response(r) {
  if (!r.ok) { let d; try { d = await r.json(); } catch {} throw Error(typeof d?.detail === 'string' ? d.detail : 'Request failed ('+r.status+').'); }
  return r.json();
}
async function workspace() {
  if (token) return;
  if (workspacePromise) return workspacePromise;
  workspacePromise = (async () => {
    try { token = sessionStorage.getItem('finintel_workspace_v4') || ''; } catch {}
    if (!/^[0-9a-f]{48}$/.test(token)) {
      token = (await response(await fetch('/research/workspaces',{method:'POST'}))).token;
      try { sessionStorage.setItem('finintel_workspace_v4',token); } catch {}
    }
  })();
  try { await workspacePromise; } finally { workspacePromise = null; }
}
async function refreshFiles() {
  await workspace();
  try { files = await response(await fetch('/research/files',{headers:headers()})); }
  catch (e) {
    if (files.length || selected.size) throw e;
    token = ''; try { sessionStorage.removeItem('finintel_workspace_v4'); } catch {}
    await workspace(); files = await response(await fetch('/research/files',{headers:headers()}));
  }
  for (const id of [...selected]) if (!files.some(f => f.id === id)) { selected.delete(id); $('allow-upload').checked = false; clearContext(); }
  renderFiles();
}
function changeSelection(id, checked) {
  if (active || uploading || calculating) return;
  checked ? selected.add(id) : selected.delete(id);
  if (checked && $('mode').value !== 'multi') { $('mode').value = 'multi'; context(); }
  // Consent is scoped to the current file set, not future attachments.
  $('allow-upload').checked = false; clearContext(); renderFiles();
}
function renderAttachments() {
  const box = $('attachments'); box.replaceChildren();
  for (const f of files.filter(f => selected.has(f.id))) {
    const chip = el('div',undefined,'attachment'), name = el('span',f.name,'attachment-name'); name.title = f.name;
    const kind = el('span',f.name.split('.').pop().toUpperCase(),'attachment-type');
    const remove = el('button','×'); remove.type = 'button'; remove.setAttribute('aria-label','Detach '+f.name); remove.title = 'Detach from chat'; remove.addEventListener('click',()=>changeSelection(f.id,false));
    chip.append(kind,name,remove); box.append(chip);
  }
  const enabled = selected.size > 0 && $('mode').value === 'multi';
  box.hidden = !enabled; $('file-consent').hidden = !enabled; $('open-files').hidden = !files.length;
  put('file-count',String(files.length)); if (!enabled) $('allow-upload').checked = false;
}
function renderFiles() {
  const box = $('file-list'); box.replaceChildren();
  if (!files.length) box.append(el('p','No uploaded files.','muted'));
  for (const f of files) {
    const row = el('div',undefined,'file-row'), check = el('input'); check.type = 'checkbox'; check.checked = selected.has(f.id); check.setAttribute('aria-label','Select '+f.name);
    check.addEventListener('change',()=>changeSelection(f.id,check.checked));
    const info = el('div',undefined,'file-info'); info.append(el('strong',f.name),el('small',f.pages ? `${f.pages} pages · ${f.chunks} excerpts` : `${f.rows} rows · ${f.sheets} table(s)`));
    const remove = el('button','Delete','file-remove'); remove.type = 'button'; remove.setAttribute('aria-label','Delete '+f.name);
    remove.addEventListener('click',async()=>{
      if (active || uploading || calculating || !confirm('Delete '+f.name+' and its parsed data from this workspace?')) return;
      uploading = true; updateControls();
      try { await response(await fetch('/research/files/'+encodeURIComponent(f.id),{method:'DELETE',headers:headers()})); if (selected.delete(f.id)) { $('allow-upload').checked = false; clearContext(); } await refreshFiles(); notifyUpload('File deleted.'); }
      catch (e) { notifyUpload(e.message,true); }
      finally { uploading = false; updateControls(); }
    }); row.append(check,info,remove); box.append(row);
  }
  renderAttachments(); renderTables(); updateControls();
}
function renderTables() {
  const t = $('table-id'); t.replaceChildren();
  for (const f of files.filter(f=>selected.has(f.id))) for (const s of f.tables || []) { const o = el('option',f.name+' · '+s.sheet); o.value = s.id; t.append(o); }
  $('table-tools').hidden = !t.options.length; $('table-result').hidden = true; renderColumns();
}
function renderColumns() {
  const table = files.flatMap(f=>f.tables || []).find(t=>t.id === $('table-id').value);
  for (const id of ['column','group-by','other']) {
    const select = $(id); select.replaceChildren(); const blank = el('option',id === 'column' ? 'All rows (count only)' : 'None'); blank.value = ''; select.append(blank);
    for (const c of table?.columns || []) { const opt = el('option',c); opt.value = c; select.append(opt); }
  }
  $('column-controls').hidden = ['profile','preview'].includes($('operation').value);
}
async function addFiles(items) {
  if (active || uploading || calculating || !items.length) return;
  uploading = true; updateControls(); const failures = []; let added = 0;
  try {
    await workspace();
    for (const f of items) {
      if (!/\.(pdf|xlsx|xls|csv)$/i.test(f.name)) { failures.push(f.name+': unsupported format'); continue; }
      if (f.size > 15*1024*1024) { failures.push(f.name+': exceeds 15 MB'); continue; }
      notifyUpload('Uploading '+f.name+'…');
      try { const body = new FormData(); body.append('file',f); const result = await response(await fetch('/research/files',{method:'POST',headers:headers(),body})); selected.add(result.id); added++; }
      catch (e) { failures.push(f.name+': '+e.message); }
    }
    if (added) { $('mode').value = 'multi'; $('allow-upload').checked = false; clearContext(); context(); }
    await refreshFiles(); notifyUpload(failures.join(' · '),!!failures.length);
  } catch (e) { notifyUpload(e.message,true); }
  finally { uploading = false; $('upload').value = ''; updateControls(); if (!$('research-files').open) $('message').focus(); }
}
// Render text with DOM nodes rather than HTML, including untrusted model/source output.
function inline(parent,str) {
  const parts = str.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/g);
  for (const part of parts) {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) parent.append(el('strong',part.slice(2,-2)));
    else if (part.startsWith('`') && part.endsWith('`') && part.length > 2) parent.append(el('code',part.slice(1,-1)));
    else parent.append(document.createTextNode(part));
  }
}
function renderMarkdown(parent, content) {
  parent.replaceChildren(); parent.classList.add('markdown'); let list = null, paragraph = null, code = null;
  for (const line of content.split('\n')) {
    if (/^\s*```/.test(line)) { if (code) code = null; else { code = el('pre',''); parent.append(code); } list = paragraph = null; continue; }
    if (code) { code.textContent += line+'\n'; continue; }
    if (!line.trim()) { list = paragraph = null; continue; }
    const heading = line.match(/^#{1,6}\s+(.+)$/), bullet = line.match(/^\s*([-*]|\d+\.)\s+(.+)$/);
    if (heading) { list = paragraph = null; const h = el('h3'); inline(h,heading[1]); parent.append(h); }
    else if (bullet) { paragraph = null; const tag = /\d/.test(bullet[1]) ? 'OL' : 'UL'; if (!list || list.tagName !== tag) { list = el(tag.toLowerCase()); parent.append(list); } const li = el('li'); inline(li,bullet[2]); list.append(li); }
    else { list = null; if (!paragraph) { paragraph = el('p'); parent.append(paragraph); } else paragraph.append(document.createTextNode(' ')); inline(paragraph,line); }
  }
}
function renderEvidence(b,items) {
  if (!items?.length) return;
  const box = el('details',undefined,'citations'); box.append(el('summary','Sources · '+items.length));
  for (const item of items) {
    const detail = el('details',undefined,'citation'); detail.append(el('summary','['+item.citation+'] '+item.title),el('p',(item.published_at||'')+' · '+item.source),el('pre',item.text,'evidence-text'));
    if (item.topic) detail.append(el('p',item.topic+' · sentiment '+item.sentiment));
    try { const url = new URL(item.url); if (['http:','https:'].includes(url.protocol)) { const link = el('a','Open source'); link.href = url.href; link.target = '_blank'; link.rel = 'noopener noreferrer'; detail.append(link); } } catch {}
    box.append(detail);
  } b.append(box);
}
function addCopy(b,text) {
  if (!navigator.clipboard?.writeText) return;
  const box = el('div',undefined,'message-tools'), button = el('button','Copy','text-button'); button.type = 'button';
  button.addEventListener('click',async()=>{ try { await navigator.clipboard.writeText(text); button.textContent = 'Copied'; } catch { button.textContent = 'Copy failed'; } }); box.append(button); b.append(box);
}
async function send(message) {
  if (active || uploading || calculating) return;
  message = message.trim(); const s = datasets[+$('asset').value]; if (!message || (!s && $('mode').value === 'dataset')) return;
  const useFiles = $('mode').value === 'multi' ? [...selected] : [];
  const consent = $('allow-upload').checked && useFiles.length > 0;
  const prior = history.slice(-8); bubble('user',message); const answer = bubble('assistant',''); let result = null;
  active = true; controller = new AbortController(); $('message').value = ''; resizeMessage(); $('scope-notice').hidden = true; put('tool-state','Researching…');
  const body = {ticker:s?.ticker||'AAPL',dataset:s?.dataset||null,message,history:prior,research_mode:$('mode').value,external_enabled:$('external').checked,workspace_token:token||null,upload_ids:useFiles,allow_upload_llm:consent};
  if ($('cutoff').value) body.as_of = $('cutoff').value+':00Z';
  try {
    const r = await fetch('/chat/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal:controller.signal});
    if (!r.ok || !r.body) throw Error('Chat request failed ('+r.status+').');
    const reader = r.body.getReader(), decoder = new TextDecoder(); let buf = '';
    function handle(line) {
      if (!line.trim()) return; const e = JSON.parse(line);
      if (e.type === 'status') { put('tool-state',e.text); if (!answer.text.textContent) answer.meta.textContent = e.text; }
      else if (e.type === 'delta') { answer.meta.textContent = 'FinIntel AI'; answer.text.textContent += e.text; scroll(); }
      else if (e.type === 'final') { result = e; renderMarkdown(answer.text,e.text); answer.meta.textContent = 'FinIntel AI'; renderEvidence(answer.b,e.evidence); addCopy(answer.b,e.text); scroll(); }
      else if (e.type === 'error') throw Error(e.text);
    }
    while (true) { const {done,value} = await reader.read(); if (done) break; buf += decoder.decode(value,{stream:true}); const lines = buf.split('\n'); buf = lines.pop(); for (const line of lines) handle(line); }
    buf += decoder.decode(); if (buf.trim()) handle(buf); if (!result) throw Error('No completed response received.');
    // Local-only private file responses must never enter future remote chat history.
    if (!useFiles.length || consent) { history.push({role:'user',content:message},{role:'assistant',content:result.text.slice(0,3000)}); history = history.slice(-8); }
    lastResult = {question:message,...result}; put('tool-state','Ready');
  } catch (e) { answer.meta.textContent = 'FinIntel AI'; answer.text.textContent = e.name === 'AbortError' ? 'Response stopped.' : 'Unable to complete response: '+e.message; put('tool-state',e.name === 'AbortError' ? 'Stopped' : 'Try again'); }
  finally { active = false; controller = null; updateControls(); $('message').focus(); scroll(); }
}
function bindDialog(id,open,close,done) {
  $(open).addEventListener('click',()=>$(id).showModal()); $(close).addEventListener('click',()=>$(id).close()); $(done).addEventListener('click',()=>$(id).close());
  $(id).addEventListener('click',e=>{ if (e.target === $(id)) { const rect = $(id).getBoundingClientRect(); if (e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom) $(id).close(); } });
}
bindDialog('research-settings','open-settings','close-settings','done-settings'); bindDialog('research-files','open-files','close-files','done-files');
$('chat-form').addEventListener('submit',e=>{e.preventDefault();send($('message').value);});
$('message').addEventListener('input',resizeMessage);
$('message').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();send($('message').value);}});
for (const id of ['mode','asset','cutoff','external']) $(id).addEventListener('change',()=>{if($('mode').value==='dataset'){selected.clear();$('allow-upload').checked=false;}clearContext();context();renderFiles();});
$('allow-upload').addEventListener('change',clearContext); $('reset').addEventListener('click',newChat); $('stop').addEventListener('click',()=>controller?.abort());
$('attach').addEventListener('click',()=>$('upload').click()); $('add-more').addEventListener('click',()=>{$('research-files').close();$('upload').click();});
$('upload').addEventListener('change',()=>addFiles([...$('upload').files]));
const drop = $('chat-form'); for (const event of ['dragenter','dragover']) drop.addEventListener(event,e=>{e.preventDefault();drop.classList.add('drag');});
for (const event of ['dragleave','drop']) drop.addEventListener(event,e=>{e.preventDefault();drop.classList.remove('drag');});
drop.addEventListener('drop',e=>addFiles([...e.dataTransfer.files]));
$('table-id').addEventListener('change',renderColumns); $('operation').addEventListener('change',renderColumns);
$('run-table').addEventListener('click',async()=>{
  if (active||uploading||calculating) return; const out = $('table-result'); out.hidden = false; out.textContent = 'Calculating…'; calculating = true; updateControls();
  try { const result = await response(await fetch('/research/table',{method:'POST',headers:{...headers(),'Content-Type':'application/json'},body:JSON.stringify({upload_ids:[...selected],table_id:$('table-id').value,operation:$('operation').value,column:$('column').value,group_by:$('group-by').value,other:$('other').value})})); out.textContent = JSON.stringify(result,null,2); }
  catch(e){out.textContent=e.message;} finally{calculating=false;updateControls();}
});
$('export').addEventListener('click',()=>{
  if(!lastResult)return;const r=lastResult;
  const md='# FinIntel AI research brief\n\nGenerated: '+new Date().toISOString()+'\n\nQuestion: '+r.question+'\n\n'+r.text+'\n\n## Evidence\n'+(r.evidence||[]).map(e=>'\n- ['+e.citation+'] '+e.title+' — '+e.source+' ('+e.published_at+')'+(e.url?' · '+e.url:'')).join('\n')+'\n\nResearch only; verify original data. May contain private uploaded information.';
  const url=URL.createObjectURL(new Blob([md],{type:'text/markdown;charset=utf-8'}));const a=el('a');a.href=url;a.download='FinIntel_research_brief.md';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});
$('classifier-form').addEventListener('submit',async e=>{
  e.preventDefault(); const text = $('headline').value.trim();if(!text||$('classify').disabled)return;
  $('classify').disabled=true;const out=$('class-result');out.hidden=false;out.textContent='Analyzing…';
  try {
    const d=await response(await fetch('/nlp/classify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})})); out.replaceChildren();
    const sentiment=String(d.sentiment||'unknown').toLowerCase(), v=el('strong',sentiment,'sentiment-value'); if(['bullish','bearish','neutral'].includes(sentiment))v.classList.add(sentiment);
    const method=String(d.sentiment_method||'');out.append(el('div','Sentiment','result-label'),v,el('div',method.startsWith('trained')?'Trained sentiment model':method.includes('heuristic')?'Keyword heuristic (not trained)':method||'Method unavailable','result-method'),el('div','Financial topic','result-label'),el('div',d.topic||'Unknown','topic-value'),el('div',String(d.topic_method||'').startsWith('trained')?'Trained NLP model':'Topic heuristic','result-method'));
  } catch(e){out.textContent=e.message;} finally{$('classify').disabled=false;}
});
async function init() {
  if (initialized) return; initialized = true; context();
  const tasks = [
    fetch('/health').then(response).then(h=>{put('connection',h.llm_configured?'● AI online':'● Local mode');$('connection').classList.toggle('online',!!h.llm_configured);}).catch(()=>put('connection','Backend unavailable')),
    fetch('/symbols').then(response).then(data=>{datasets=data;for(const [i,s] of datasets.entries()){const o=el('option',s.ticker+' · '+s.dataset);o.value=i;$('asset').append(o);}context();}).catch(()=>{put('scope','Local datasets unavailable.');}),
    fetch('/nlp/metrics').then(response).then(m=>{if(Number.isFinite(m.weighted_f1)){put('f1',(m.weighted_f1*100).toFixed(2)+'%');put('nlp-status','Trained');put('nlp-metrics',Number(m.validation_unique_after_cross_split_exclusion).toLocaleString()+' held-out samples · topic F1');}else{put('nlp-status','No artifact');}}).catch(()=>put('nlp-status','Unavailable')),
    fetch('/research/providers').then(response).then(providers=>{for(const [key,p] of Object.entries(providers)){const row=el('div',undefined,'provider'), names={yahoo:'Yahoo Finance',sec:'SEC EDGAR',fred:'FRED / ALFRED',news:'NewsAPI'};row.append(el('span',names[key]||p.label),el('span',p.available?'Configured':'Setup needed',p.available?'enabled':'inactive'));$('providers').append(row);}}).catch(()=>{$('providers').append(el('p','Data source status unavailable.','muted'));}),
    refreshFiles().catch(e=>notifyUpload(e.message,true))
  ]; await Promise.allSettled(tasks);updateControls();
}
resizeMessage();init();
