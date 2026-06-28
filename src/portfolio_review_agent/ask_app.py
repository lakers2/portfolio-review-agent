from __future__ import annotations


def render_ask_app() -> str:
    return """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Ask · Portfolio Review Agent</title>
  <style>
    :root{--ink:#17201c;--muted:#68736f;--line:#d9dfdd;--panel:#fff;--soft:#f6f8f7;--brand:#0f4c43;--brand2:#1d6f62;--warn:#a46217;--bad:#b2382f;--focus:#dbeafe}
    *{box-sizing:border-box}body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;background:var(--soft);color:var(--ink);font-size:14px}
    .shell{display:grid;grid-template-columns:240px minmax(0,1fr) 320px;min-height:100vh}.rail,.context{background:#fff;border-right:1px solid var(--line);padding:18px}.context{border-right:0;border-left:1px solid var(--line);overflow:auto}.brand{border-bottom:1px solid var(--line);padding-bottom:14px;margin-bottom:14px}.brand a{color:var(--brand);font-weight:750;text-decoration:none}.brand h1{font-size:21px;margin:10px 0 4px}.brand p,.muted{color:var(--muted);font-size:12px;line-height:1.4}.new{width:100%;background:var(--brand);color:white;border-color:var(--brand)}
    button,input,select,textarea{font:inherit;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink);padding:8px 10px}button{cursor:pointer;font-weight:650}button:focus,input:focus,select:focus,textarea:focus{outline:3px solid var(--focus);outline-offset:1px}.main{display:grid;grid-template-rows:auto minmax(0,1fr) auto;max-height:100vh}.top{position:sticky;top:0;background:rgba(246,248,247,.95);border-bottom:1px solid var(--line);padding:16px 22px;display:flex;align-items:center;justify-content:space-between;gap:14px}.top h2{margin:0;font-size:22px}.controls{display:flex;gap:8px;flex-wrap:wrap}.messages{overflow:auto;padding:22px;display:grid;align-content:start;gap:12px}.msg{border:1px solid var(--line);border-radius:8px;background:#fff;padding:14px;box-shadow:0 1px 2px rgba(16,24,40,.04);max-width:900px}.msg.user{justify-self:end;background:var(--brand);color:#fff}.msg.tool{border-style:dashed;background:#fbfdfc}.msg.approval{border-color:#edc98f;background:#fffaf0}.msg h3{margin:10px 0 6px}.msg p{line-height:1.55;margin:6px 0}.composer{border-top:1px solid var(--line);background:#fff;padding:16px 22px}.composer textarea{width:100%;min-height:86px;resize:vertical}.actions{display:flex;justify-content:flex-end;gap:8px;margin-top:8px}.primary{background:var(--brand);border-color:var(--brand);color:#fff}.sessions,.facts,.sources,.audit{display:grid;gap:8px}.card{border:1px solid var(--line);border-radius:8px;background:#fff;padding:10px;overflow-wrap:anywhere}.session{width:100%;text-align:left}.session strong,.session span{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.session span{color:var(--muted);font-size:12px}.pill{display:inline-flex;border:1px solid #b9d1ca;background:#e8f3ef;color:#164c41;border-radius:999px;padding:3px 8px;font-size:12px;font-weight:650}.warn{color:var(--warn)}pre{white-space:pre-wrap;max-height:260px;overflow:auto;background:#101418;color:#f2f5f3;border-radius:8px;padding:10px}
    @media(max-width:1000px){.shell{grid-template-columns:220px minmax(0,1fr)}.context{display:none}}@media(max-width:720px){.shell{grid-template-columns:1fr}.rail{display:none}.top{align-items:flex-start;flex-direction:column}}
  </style>
</head>
<body>
  <div class="shell">
    <aside class="rail">
      <div class="brand"><a href="/review">← Review Dashboard</a><h1>Ask Agent</h1><p>Use portfolio reviews, memory, thesis, risk policy, and local evidence.</p></div>
      <button class="new" id="new-session">New chat</button>
      <p class="muted">Sessions</p><div class="sessions" id="sessions"></div>
    </aside>
    <main class="main">
      <header class="top"><div><h2>Portfolio Ask</h2><div class="muted">Research answers only. Live trading is forbidden.</div></div><div class="controls"><select id="mode"><option value="agent" selected>Agent</option><option value="qa">问答</option></select><select id="permission"><option value="yolo" selected>YOLO</option><option value="confirm">Confirm</option></select></div></header>
      <section class="messages" id="messages"></section>
      <form class="composer" id="form"><textarea id="input" placeholder="比如：我现在组合最大风险是什么？NVDA 如果加仓需要满足哪些条件？请生成交易计划和风险审查。"></textarea><div class="actions"><button class="primary" type="submit">发送</button></div></form>
    </main>
    <aside class="context"><p class="muted">Context</p><div class="facts" id="facts"></div><p class="muted">Sources</p><div class="sources" id="sources"></div><p class="muted">Audit</p><div class="audit" id="audit"></div></aside>
  </div>
<script>
let sessionId=null;
const $=id=>document.getElementById(id);
init();
async function init(){bind();await refreshSide();addAssistant('你好，我会基于当前 Portfolio Review Agent 的 runs、memory、thesis 和 risk policy 回答。', false)}
function bind(){$('form').addEventListener('submit',e=>{e.preventDefault();send()});$('new-session').addEventListener('click',()=>{sessionId=null;$('messages').innerHTML='';addAssistant('新会话已开始。', false)})}
async function send(){const text=$('input').value.trim();if(!text)return;$('input').value='';addUser(text);const res=await fetch('/v1/portfolio-review/ask/chat',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({message:text,mode:$('mode').value,permission_mode:$('permission').value,session_id:sessionId})});const payload=await res.json();if(!res.ok){addAssistant('请求失败：'+JSON.stringify(payload),false);return}sessionId=payload.session_id;(payload.tool_results||[]).forEach(t=>addTool(t.tool,t.output));(payload.approvals||[]).forEach(addApproval);addAssistant(payload.answer,true,payload.provider);renderSources(payload.sources||[]);await refreshSide()}
function addUser(text){const el=msg('user');el.innerHTML='<p>'+esc(text)+'</p>';append(el)}
function addAssistant(md,save=true,provider='assistant'){const el=msg('assistant');el.innerHTML='<div class="muted">'+esc(provider)+'</div>'+render(md)+(save?'<div class="actions"><button data-save>保存为 memory</button></div>':'');const btn=el.querySelector('[data-save]');if(btn)btn.onclick=async()=>{btn.disabled=true;await fetch('/v1/portfolio-review/user-memory',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({category:'focus_area',text:md,source_type:'ask_agent',source_ref:sessionId,confidence:'medium'})});addTool('write_memory',{saved:true})};append(el)}
function addTool(tool,out){const el=msg('tool');el.innerHTML='<div class="muted">'+esc(tool)+'</div><pre>'+esc(JSON.stringify(out,null,2))+'</pre>';append(el)}
function addApproval(a){const el=msg('approval');el.innerHTML='<div class="muted">Approval required</div><p><strong>'+esc(a.tool)+'</strong>: '+esc(a.reason)+'</p><pre>'+esc(JSON.stringify(a.input,null,2))+'</pre><span class="pill warn">pending</span>';append(el)}
function msg(kind){const el=document.createElement('article');el.className='msg '+kind;return el}
function append(el){$('messages').appendChild(el);$('messages').scrollTop=$('messages').scrollHeight}
async function refreshSide(){const [sessions,audit,summary]=await Promise.all([fetch('/v1/portfolio-review/ask/sessions').then(r=>r.json()),fetch('/v1/portfolio-review/ask/audit').then(r=>r.json()),fetch('/v1/portfolio-review/reviews/summary').then(r=>r.json())]);$('sessions').innerHTML=(sessions.sessions||[]).map(s=>'<button class="card session" data-id="'+esc(s.session_id)+'"><strong>'+esc(s.created_at)+'</strong><span>'+esc(s.preview||s.session_id)+'</span></button>').join('');document.querySelectorAll('[data-id]').forEach(b=>b.onclick=()=>loadSession(b.dataset.id));$('audit').innerHTML=(audit.audit||[]).slice(0,8).map(a=>'<div class="card"><strong>'+esc(a.tool)+'</strong><br><span class="muted">'+esc(a.timestamp)+'</span></div>').join('');$('facts').innerHTML='<div class="card"><strong>Reviews</strong><br>'+esc(summary.reviews||0)+'</div><div class="card"><strong>Latest</strong><br>'+esc((summary.latest||{}).review_id||'none')+'</div>'}
async function loadSession(id){const payload=await fetch('/v1/portfolio-review/ask/sessions/'+encodeURIComponent(id)).then(r=>r.json());sessionId=id;$('messages').innerHTML='';(payload.events||[]).forEach(e=>{if(e.role==='user')addUser(e.message||'');if(e.role==='assistant')addAssistant(e.text||'',true,e.provider||'assistant')})}
function renderSources(sources){$('sources').innerHTML=sources.map(s=>'<div class="card">'+esc(s)+'</div>').join('')}
function render(md){return esc(md).replace(/^## (.*)$/gm,'<h3>$1</h3>').replace(/^- (.*)$/gm,'<p>• $1</p>').replace(/\\n\\n/g,'<br>').replace(/\\n/g,'<br>')}
function esc(v){return String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll(\"'\",'&#039;')}
</script>
</body></html>"""
