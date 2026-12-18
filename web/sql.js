"use strict";

(() => {
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => Array.from(root.querySelectorAll(s));
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const clone = v => JSON.parse(JSON.stringify(v));
  const para = v => (Array.isArray(v) ? v : String(v ?? "").split(/\n\n+/)).map(s => `<p>${esc(typeof s === "object" ? s.text || s.body || JSON.stringify(s) : s).replace(/\n/g,"<br>")}</p>`).join("");
  const editableKeys = ["sql","snapshot_id","threshold","prediction","explanation"];
  const evidenceNames = {step_check:"本步查询检查",existing_query_robustness:"已有查询经变化验证",new_query_construction:"新需求自行组织查询"};
  const statusNames = {draft:"还在编写",ran:"运行过，尚未检查通过",passed:"本次检查通过",needs_recheck:"内容改过，需重新检查",incomplete:"检查尚未完成",failed:"本次尚未通过",not_started:"尚未开始"};
  let state, lesson = {}, snapshots = {}, environment = {}, token = "", version = "";
  let queue = Promise.resolve(), saving = false, running = false, transitioning = false, saveTimer, toastTimer;
  let metaDirty = false, metaSerial = 0, cacheKey = "", conflict = null, diagnosticIndex = 0;
  let selectedOrder = null, selectedItems = new Set(), helpByTask = {}, cursorByTask = {}, recoveryPending = null;
  const pending = new Map(), edits = new Map(), helpPending = new Set();
  let queryActive = false;
  const runtime = CareerGym.createRuntime({course:"sql",bootstrap:"/api/sql/bootstrap",validateState:validateCourseState,onConflict:e=>{validateCourseState(e.details.state);if(!state||e.details.state.revision>=state.revision){conflict=e.details.state;showConflict();}}});
  const task = () => state?.tasks?.[state.active_task];
  const def = t => (lesson.steps || []).find(s => s.id === (t?.lesson_id || t?.id)) || (t?.kind === "construction" ? (lesson.steps || []).find(s => s.id === "build-B") : null) || {};
  const dirty = () => metaDirty || pending.size > 0;
  if(typeof CareerGymFeedback!=="undefined")CareerGymFeedback.attach(runtime,()=>({course:"sql",label:task()?.title||({welcome:"学习起点",data:"查看三张表",diagnostic:"起点小检查",history:"查询记录"})[state?.stage]||"SQL工作台",context:{stage:state?.stage||"loading",...(task()?{task_id:task().id,draft_version:task().revision}:{}),...(Number.isInteger(state?.revision)?{revision:state.revision}:{}),...(task()?.last_result?.id?{attempt_id:task().last_result.id}:{})}}));
  const usesParameter=t=>t?.kind==="construction"||["parameter","having"].includes(t?.lesson_id||t?.id);

  const readableTime = value => {const d = new Date(value);return Number.isNaN(d.valueOf()) ? String(value || "") : d.toLocaleString("zh-CN",{month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit"});};

  function toast(text) {clearTimeout(toastTimer);$("#toast").textContent = text;$("#toast").hidden = false;toastTimer = setTimeout(() => $("#toast").hidden = true,5000);}
  function notice(text) {
    const box = $("#notice");box.hidden = !text;
    box.innerHTML = text ? `<strong>${esc(text)}</strong><div class="actions"><button class="text-button" id="retry-save">重新保存草稿</button><button class="text-button" id="reconnect">重新连接，保留草稿</button><button class="text-button" id="download-local">下载当前草稿副本</button></div>` : "";
    $("#retry-save")?.addEventListener("click",() => saveNow().catch(showError));
    $("#reconnect")?.addEventListener("click",reconnect);
    $("#download-local")?.addEventListener("click",downloadLocal);
  }
  function showError(e) {notice(e.message || "操作没有完成。当前草稿已保留，请重试。");}
  function validateCourseState(value,currentRevision){
    CareerGym.validateState(value,currentRevision);
    const records=value.tasks;if(!records||typeof records!=="object"||Array.isArray(records))throw new Error("返回状态缺少当前课程的完整工作区，草稿没有确认保存。");
    for(const [id,record]of Object.entries(records))if(!record||typeof record!=="object"||record.id!==id||editableKeys.some(key=>!(key in record)))throw new Error("返回状态缺少完整的任务文件或字段，草稿没有确认保存。");
    for(const record of Object.values(records))if(["sql","snapshot_id","prediction","explanation"].some(key=>typeof record[key]!=="string")||!Number.isInteger(record.threshold))throw new Error("返回任务的文本或参数类型不完整，没有清除草稿。");
    if(value.active_task&&!records[value.active_task])throw new Error("返回状态的当前任务不存在，没有确认保存。");
    if(state&&Object.keys(state.tasks||{}).some(id=>!records[id]))throw new Error("返回状态缺少本页已有任务，当前草稿没有被清除。请重新连接并核对版本。");
    return value;
  }
  const api = (path,body) => path === "/api/sql/bootstrap" && body === undefined ? runtime.bootstrap().then(r=>{validateCourseState(r.state);return r;}) : runtime.request(path,body);
  const enqueue = CareerGym.serialQueue();
  function currentMeta() {return {stage:state.stage,active_task:state.active_task,diagnostic:clone(state.diagnostic || {})};}
  function draftSnapshot() {
    return {meta:currentMeta(),patches:Object.fromEntries(Array.from(pending,([id,p])=>[id,clone(p)])),tasks:Object.fromEntries(Object.values(state.tasks || {}).map(t=>[t.id,Object.fromEntries(editableKeys.map(k=>[k,t[k]]))]))};
  }
  function cacheDraft() {
    if (!cacheKey || !state || recoveryPending) return;
    try {runtime.storage.write("draft",{dirty:dirty(),at:new Date().toISOString(),revision:state.revision,...draftSnapshot()});}
    catch (_) {notice("浏览器备用草稿无法保存。请保存到本机，或下载草稿副本。");}
  }
  function mergeState(next) {
    validateCourseState(next);runtime.confirmState(next);
    if (state && next.revision < state.revision) return;
    const localMeta = state ? currentMeta() : null;
    state = next;
    if (metaDirty && localMeta) Object.assign(state,localMeta);
    for (const [id,patch] of pending) if (state.tasks[id]) {
      Object.assign(state.tasks[id],patch);
      if (["prediction","snapshot_id","threshold"].some(k=>k in patch) && patch.prediction_submitted !== true) state.tasks[id].prediction_submitted = false;
      if (Object.keys(patch).some(k=>editableKeys.includes(k)||k==="prediction_submitted") && state.tasks[id].last_result) state.tasks[id].status = "needs_recheck";
    }
    updateStatus();cacheDraft();
  }
  function changeTask(id, patch, schedule = true) {
    const t = state.tasks[id];if (!t) return;
    const material = Object.keys(patch).some(k=>(editableKeys.includes(k)||k==="prediction_submitted") && patch[k] !== t[k]);
    Object.assign(t,patch);
    if (material && t.last_result) t.status = "needs_recheck";
    if (["prediction","snapshot_id","threshold"].some(k=>k in patch) && patch.prediction_submitted !== true) t.prediction_submitted = false;
    const nextPatch={...(pending.get(id) || {}),...patch};
    if (["prediction","snapshot_id","threshold"].some(k=>k in patch) && patch.prediction_submitted !== true) delete nextPatch.prediction_submitted;
    pending.set(id,nextPatch);edits.set(id,(edits.get(id) || 0)+1);
    updateStatus();cacheDraft();
    if ($("#task-result")) renderResult();
    if (schedule && !running) {clearTimeout(saveTimer);saveTimer = setTimeout(() => saveNow().catch(showError),700);}
  }
  function changeMeta(patch) {Object.assign(state,patch);metaDirty = true;metaSerial++;cacheDraft();updateStatus();if(!running){clearTimeout(saveTimer);saveTimer = setTimeout(() => saveNow().catch(showError),700);}}
  async function saveOne() {
    if (!dirty()) return;
    if(queryActive)throw new Error("查询仍在执行；新的输入保留在本页，结束后再保存。");
    if (conflict) throw new Error("请先处理两个版本。未同步草稿不会自动覆盖本机的新版本。");
    const id = pending.has(state.active_task) ? state.active_task : pending.keys().next().value;
    const patch = id ? clone(pending.get(id)) : null;
    const editSerial = edits.get(id), sentMeta = metaSerial;
    const body = {expected_revision:state.revision,...currentMeta()};
    if (id) body.task = {id,...patch};
    saving = true;updateStatus();
    try {
      const result = await api("/api/sql/save",body);
      validateCourseState(result.state,state.revision);if(result.state.revision<=body.expected_revision)throw new Error("保存响应没有产生新版本，当前草稿尚未确认保存。");
      if (id && edits.get(id) === editSerial) pending.delete(id);
      else if (id && pending.has(id)) {
        // Remove only fields acknowledged by this exact save. Newer edits stay
        // queued; a submitted prediction is never replayed by later autosaves.
        const rest=CareerGym.acknowledgePatch(pending.get(id),patch);
        if(Object.keys(rest).length)pending.set(id,rest);else pending.delete(id);
      }
      if (metaSerial === sentMeta) metaDirty = false;
      mergeState(result.state);
      if (!dirty()) notice("");
    } finally {saving = false;updateStatus();cacheDraft();}
  }
  function saveNow() {
    clearTimeout(saveTimer);
    return enqueue(async () => {for(let n=0;dirty() && n<20;n++) await saveOne();if(dirty()) throw new Error("保存期间还有新输入。内容已保留，请稍停输入再保存或切换。");});
  }
  function taskStatus(t) {const isEdited = t && pending.has(t.id) && [...editableKeys,"prediction_submitted"].some(k=>k in pending.get(t.id));const value = isEdited && t.last_result ? "needs_recheck" : t?.status || "draft";return `<span class="pill ${value==="needs_recheck"||value==="incomplete"?"warn":value==="failed"?"failed":""}">${esc(statusNames[value] || value)}</span>`;}
  function helpText(t) {const parts=[];if(t?.help_level) parts.push(`提示${t.help_level}级`);if(t?.answer_viewed) parts.push("看过参考答案");if(t?.feedback_help) parts.push("看过定位反馈");return parts.join(" · ") || "本次未请求帮助";}
  function updateStatus() {
    if (!state) return;
    const el = $("#save-status");el.className = "save-indicator"+(conflict?" failed":dirty()?" unsaved":"");
    el.innerHTML = `<span class="dot"></span>${conflict?"版本冲突，草稿已保留":saving?"正在保存到本机…":dirty()?"有改动，等待保存":"已保存到本机"}`;
    if ($("#task-state")) $("#task-state").innerHTML = taskStatus(task());
    if ($("#save-line")) $("#save-line").textContent = pending.has(task()?.id) ? "当前修改尚未全部保存；运行前会先保存。" : `已保存 · 草稿版本 ${task()?.revision ?? 0} · ${readableTime(state.saved_at)}`;
    if ($("#help-status")) $("#help-status").textContent = helpText(task());
    if ($("#prediction-status")) {
      const context=`快照 ${task()?.snapshot_id}${usesParameter(task())?`，门槛 ${task().threshold} 分`:""}`;
      $("#prediction-status").textContent = task()?.prediction_submitted ? `这份预测已提交：${context}。提交只保存你的判断，不代表预测正确。` : `${context}的预测尚未提交。先写具体编号、行数或金额；${usesParameter(task())?"数据或门槛改变后":"数据改变后"}重新判断，旧预测记录仍保留。`;
      $("#prediction-status").className = "prediction-saved"+(task()?.prediction_submitted?"":" prediction-unsaved");
    }
    $$('[data-run]').forEach(b=>b.disabled=running);
  }
  function openDialog(title,html) {$("#dialog-title").textContent = title;$("#dialog-content").innerHTML = html;const d=$("#detail-dialog");if(!d.open)d.showModal();}
  function downloadObject(value,name) {CareerGym.download(value,name);}
  function downloadLocal() {downloadObject({saved_at:new Date().toISOString(),...draftSnapshot()},"CareerGym_SQL_未同步草稿.json");}
  function keepBackup(label,value) {try{runtime.storage.backup(label,value);return true;}catch(e){showError(e);return false;}}
  function recoveryLock(locked) {$("#main").inert=locked;$("#navigation").inert=locked;$(".course-links").inert=locked;}
  function showConflict() {
    const box=$("#recovery");box.hidden=false;
    box.innerHTML='<strong>本机已有更新，请先保住两个版本。</strong><p>可能有另一个标签页在编辑。本页草稿仍在，尚未覆盖本机版本。</p><div class="actions"><button class="secondary" id="compare-conflict">对照两个版本</button><button class="primary" id="keep-local">保留本页修改并保存</button><button class="quiet" id="use-server">加载本机版本</button></div>';
    $("#compare-conflict").onclick=()=>{
      const local=task(),remote=conflict?.tasks?.[state.active_task];
      const labels={sql:"SQL查询",snapshot_id:"数据快照",threshold:"金额门槛",prediction:"结果预测",explanation:"结果解释"};
      const different=editableKeys.filter(k=>local?.[k]!==remote?.[k]).map(k=>labels[k]);
      const textOrEmpty=v=>esc(typeof v==="string"&&v.trim()?v:"尚未填写");
      const column=(t,title)=>`<div><h3>${title}</h3><p class="subtle">任务：${esc(t?.title||state.active_task)} · 草稿版本 ${esc(t?.revision??"—")}</p><h4>SQL查询</h4><pre>${textOrEmpty(t?.sql)}</pre><p class="sql-dialog-small"><strong>预测：</strong>${textOrEmpty(t?.prediction)}</p><p class="sql-dialog-small"><strong>解释：</strong>${textOrEmpty(t?.explanation)}</p><p>数据快照：${esc(t?.snapshot_id??"未选择")}<br>threshold门槛：${esc(t?.threshold??"未填写")} 分<br>当前预测：${t?.prediction_submitted?"已提交":"尚未提交"}</p></div>`;
      openDialog("两个版本都保留着",`<p>${different.length?`本任务有差异的内容：${esc(different.join("、"))}。`:"本任务的五项内容一致；版本更新可能来自其他步骤、帮助或运行记录。"}</p><div class="conflict-grid">${column(local,"本页草稿")}${column(remote,"本机版本")}</div><button class="secondary" id="conflict-backup">下载本页草稿副本</button>`);$("#conflict-backup").onclick=downloadLocal;
    };
    $("#keep-local").onclick=async()=>{if(running||transitioning){toast("当前操作结束后再选择保存版本。");return;}try{const r=await api("/api/sql/bootstrap");token=r.token;snapshots=r.snapshots;const localMeta=currentMeta();state=r.state;for(const [id,p] of pending)if(state.tasks[id]){Object.assign(state.tasks[id],p);if(["prediction","snapshot_id","threshold"].some(k=>k in p)&&p.prediction_submitted!==true)state.tasks[id].prediction_submitted=false;}Object.assign(state,localMeta);metaDirty=true;metaSerial++;conflict=null;box.hidden=true;render();await saveNow();render();toast("本页修改已明确保存为当前版本。");}catch(e){showError(e);}};
    $("#use-server").onclick=()=>{if(!conflict)return;if(running||transitioning){toast("当前操作结束后再选择保存版本。");return;}if(conflict.revision<state.revision){notice("已知版本又有更新，请重新连接后比较。");return;}if(!keepBackup(cacheKey+":before-conflict",draftSnapshot()))return;CareerGym.validateState(conflict,state.revision);state=conflict;conflict=null;pending.clear();metaDirty=false;metaSerial++;box.hidden=true;cacheDraft();notice("");render();toast("已加载本机版本；原稿另存为浏览器备用副本。");};
    updateStatus();
  }
  async function reconnect() {
    try {const r=await api("/api/sql/bootstrap");token=r.token;snapshots=r.snapshots;environment=r.environment;
      if(dirty()){conflict=r.state;showConflict();notice("已重新连接。请对照两份内容，再决定保存本页修改还是加载本机版本。");}
      else{mergeState(r.state);render();notice("");toast("重新连接成功，已读取最新历史。");}
    }catch(e){showError(e);}
  }
  function offerRecovery(saved) {
    recoveryPending=saved;recoveryLock(true);
    const box=$("#recovery");box.hidden=false;
    box.innerHTML=`<strong>找到尚未同步的SQL草稿。</strong><p>${esc(readableTime(saved.at))}。可恢复到编辑器后保存，也可继续使用本机版本。</p><div class="actions"><button class="primary" id="restore-draft">恢复未同步草稿</button><button class="secondary" id="leave-draft">继续使用本机版本</button><button class="quiet" id="download-recovery">下载这份备用草稿</button></div>`;
    $("#download-recovery").onclick=()=>downloadObject(saved,"CareerGym_SQL_恢复副本.json");
    $("#restore-draft").onclick=()=>{
      const entries=Object.entries(saved.patches||{}),missing=entries.filter(([id])=>!state.tasks[id]);
      if(missing.length){notice("备用稿含当前不存在的任务。请先下载保留；不会把它套到另一题。");return;}
      if(!keepBackup("before-recovery",saved))return;
      for(const [id,p]of entries){pending.set(id,p);edits.set(id,(edits.get(id)||0)+1);Object.assign(state.tasks[id],p);if(["prediction","snapshot_id","threshold"].some(k=>k in p)&&p.prediction_submitted!==true)state.tasks[id].prediction_submitted=false;}
      if(saved.meta){const meta=clone(saved.meta);if(meta.active_task&&!state.tasks[meta.active_task])delete meta.active_task;Object.assign(state,meta);metaDirty=true;metaSerial++;}
      recoveryPending=null;recoveryLock(false);box.hidden=true;cacheDraft();runtime.storage.consume("draft",saved);render();toast("已恢复到编辑器；保存后才写入本机，恢复副本仍保留。");
    };
    $("#leave-draft").onclick=()=>{if(!keepBackup("before-recovery",saved))return;runtime.storage.consume("draft",saved);recoveryPending=null;recoveryLock(false);box.hidden=true;cacheDraft();toast("继续使用本机版本；备用草稿另行保留。");};
  }

  function rememberCursor(){const e=$("#sql-editor");if(e&&task())cursorByTask[task().id]={start:e.selectionStart,end:e.selectionEnd,scroll:e.scrollTop};}
  function restoreCursor(){const e=$("#sql-editor"),c=cursorByTask[task()?.id];if(e){e.focus({preventScroll:true});if(c){e.setSelectionRange(c.start,c.end);e.scrollTop=c.scroll;}}}
  async function go(stage,id) {
    if(recoveryPending){toast("请先决定如何处理上次未同步的草稿。");return;}
    if(running||transitioning){toast("当前操作完成后可切换。你仍可在编辑器中修改下一版。");return;}
    transitioning=true;
    try{rememberCursor();await saveNow();changeMeta({stage,...(id?{active_task:id}:{})});selectedOrder=null;selectedItems.clear();render();await saveNow();window.scrollTo({top:0,behavior:"instant"});$("#main").focus({preventScroll:true});}catch(e){showError(e);}finally{transitioning=false;}
  }
  function navRender() {
    let html=`<button class="nav-step ${state.stage==="welcome"?"active":""}" data-stage="welcome"><span class="nav-number">○</span><span>开始这份报表</span></button><button class="nav-step ${state.stage==="data"||state.stage==="diagnostic"?"active":""}" data-stage="data"><span class="nav-number">↗</span><span>看数据，找起点</span></button>`;
    let group="";
    for(const [i,d]of (lesson.steps||[]).entries()){
      if(d.group!==group){group=d.group;html+=`<div class="sql-nav-group">${esc(group)}</div>`;}
      const active=state.stage==="workbench"&&(task()?.id===d.id||(task()?.kind==="construction"&&d.id==="build-B"));
      html+=`<button class="nav-step ${active?"active":""}" data-task="${esc(d.id)}" ${active?'aria-current="step"':''}><span class="nav-number">${i+1}</span><span>${esc(d.title)}</span></button>`;
    }
    html+=`<button class="nav-step ${state.stage==="history"?"active":""}" data-stage="history"><span class="nav-number">✓</span><span>我的查询与证据</span></button>`;
    $("#navigation").innerHTML=html;
    $("#stage-name").textContent=({welcome:"开始这份报表",data:"看数据，找起点",diagnostic:"看数据，找起点",history:"我的查询与证据"})[state.stage]||task()?.title||"学习工作台";
  }
  const heading=(small,title,lead)=>`<div class="page-heading"><div class="eyebrow">${esc(small)}</div><h1>${esc(title)}</h1><p class="lead">${esc(lead)}</p></div>`;
  function renderWelcome(){
    $("#main").innerHTML=`<section class="sql-intro"><div><div class="eyebrow">第二种工作方式 · SQL-P01</div><h1>客户、订单、明细。<br>先连对，再算对。</h1><p class="lead">店长想看每位客户已支付了几单、共多少钱。<strong>还没支付或从未下单的客户，也要出现。</strong></p><p class="subtle">你会从一张表开始，亲自观察连接后发生的变化，最后用新数据完成新需求。</p><div class="actions"><button class="primary" data-stage="data">先看看数据 →</button></div><div class="hero-meta"><span>约两次45–60分钟，可随时暂停</span><span>不要求先会Python</span></div></div><div class="relation-demo" aria-label="三张表分别记录客户、订单和订单明细"><div class="relation-card"><strong>customers · 谁在购买</strong><p>客户编号、姓名、城市</p></div><div class="relation-line">一位客户，可以有多张订单</div><div class="relation-card"><strong>orders · 哪一次购买</strong><p>订单编号、所属客户、支付状态</p></div><div class="relation-line">一张订单，可以有多条明细</div><div class="relation-card"><strong>order_items · 买了什么</strong><p>商品、数量、单价（分）</p></div></div></section><section class="section-rule"><div class="eyebrow">本课始终围绕三件事</div><div class="sql-contract"><div><h3>先看行代表什么</h3><p>客户、订单、明细是不同的记录。连接增加了行，不代表多出了订单。</p></div><div><h3>用数据库真正运行</h3><p>自己写SQL，观察列、行、数值与NULL。报错保留原文，运行与提交分开。</p></div><div><h3>两类证据分开记录</h3><p>旧查询经新数据验证，与从空白写出新需求，是两项不同的工作。</p></div></div></section><div class="inline-note">金额均为整数“分”，只计算已支付订单。未知城市是NULL；没有符合条件的金额按本题口径显示0。不会把SQLite通过写成PostgreSQL已经验证。</div>`;
  }
  function valueHTML(value) {if(value===null)return '<span class="null-value" title="SQL空值，不等于0或空字符串">NULL</span>';if(value==="")return '<span class="empty-string">空字符串</span>';return esc(typeof value==="object"?JSON.stringify(value):value);}
  function rowsAsArrays(table){return (table?.rows||[]).map(row=>Array.isArray(row)?row:(table.columns||[]).map(c=>row[c]));}
  function snapshotFor(t){return snapshots[t?.snapshot_id] || snapshots.base || Object.values(snapshots)[0];}
  function snapshotBanner(s){return `<div class="snapshot-bar"><strong>${esc(s?.title||s?.id||"数据库快照")}</strong><span>快照 ${esc(s?.id)}</span><span class="version">版本 ${esc(s?.version)}</span><span class="engine-tag">SQLite ${esc(environment.sqlite_version||environment.sqlite||"")} · 实际数据库</span></div>`;}
  function tablesHTML(s,groupMode=false){
    const names={customers:"客户",orders:"订单",order_items:"订单明细"};
    return `<div class="sql-tables">${["customers","orders","order_items"].map(name=>{const table=s?.tables?.[name]||{columns:[],rows:[]},rows=rowsAsArrays(table);return `<section class="table-card" data-table="${name}"><div class="table-title"><strong>${name}</strong><span>${names[name]} · ${rows.length}行</span></div><div class="sql-table-scroll"><table class="sql-data-table"><thead><tr>${groupMode&&name==="order_items"?'<th>圈一组</th>':""}${table.columns.map(c=>`<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows.map(row=>`<tr data-row-id="${esc(row[0])}" ${name==="orders"?`data-customer="${esc(row[table.columns.indexOf("customer_id")])}"`:""} ${name==="order_items"?`data-order="${esc(row[table.columns.indexOf("order_id")])}"`:""}>${groupMode&&name==="order_items"?`<td><input type="checkbox" data-group-item="${esc(row[0])}" aria-label="把明细${esc(row[0])}圈入这一组" ${selectedItems.has(String(row[0]))?"checked":""}></td>`:""}${row.map((v,i)=>`<td>${name==="orders"&&i===0?`<button class="row-pick" data-order-pick="${esc(v)}" aria-label="查看订单${esc(v)}的客户和明细">${valueHTML(v)}</button>`:valueHTML(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div></section>`;}).join("")}</div><div class="order-relation-label" id="relation-label">点击订单编号，会同时标出它的客户和明细；不会自动算出报表答案。</div>${groupMode?'<div class="group-actions"><span id="group-label">先勾选属于同一订单的明细。</span><button class="text-button" id="record-group">把这一组记到预测里</button><button class="text-button" id="clear-group">清空圈选</button></div>':""}<details class="field-notes"><summary>看看字段是什么意思，以及本课的数据约定</summary><div class="field-grid">${Object.entries(lesson.field_notes||{}).map(([k,v])=>`<div><h3>${esc(k)}</h3>${para(v)}</div>`).join("")}</div><p>金额单位是分；数量乘单价得到一条明细金额。姓名不保证唯一，客户身份依据customer_id。每张订单都有合法明细，价格非空；未知城市NULL不等于空字符串或0。</p></details>`;
  }
  function bindTables(){
    $$('[data-order-pick]').forEach(b=>b.onclick=()=>{selectedOrder=String(b.dataset.orderPick);updateRelations();});
    $$('[data-group-item]').forEach(input=>input.onchange=()=>{input.checked?selectedItems.add(input.dataset.groupItem):selectedItems.delete(input.dataset.groupItem);updateGroups();});
    $("#clear-group")?.addEventListener("click",()=>{selectedItems.clear();$$('[data-group-item]').forEach(i=>i.checked=false);updateGroups();});
    $("#record-group")?.addEventListener("click",()=>{if(!selectedItems.size){toast("先圈出几条明细，再记录这一组。");return;}const ids=Array.from(selectedItems).join("、"),text=`我把明细${ids}圈成一组。`;const t=task();changeTask(t.id,{prediction:(t.prediction? t.prediction+"\n":"")+text});if($("#prediction"))$("#prediction").value=task().prediction;toast("圈选已写入预测；你还可以补上共同订单号和手算金额。");});
    updateRelations();updateGroups();
  }
  function updateRelations(){let customer=null;$$('[data-table="orders"] tbody tr').forEach(row=>{const hit=row.dataset.rowId===selectedOrder;row.classList.toggle("selected-order",hit);if(hit)customer=row.dataset.customer;});$$('[data-table="customers"] tbody tr').forEach(row=>row.classList.toggle("related",customer!==null&&row.dataset.rowId===customer));$$('[data-table="order_items"] tbody tr').forEach(row=>row.classList.toggle("related",selectedOrder!==null&&row.dataset.order===selectedOrder));if($("#relation-label"))$("#relation-label").textContent=selectedOrder?`正在看订单${selectedOrder}：绿色行是对应客户与订单明细。先观察一张订单有几条明细。`:"点击订单编号，会同时标出它的客户和明细；不会自动算出报表答案。";}
  function updateGroups(){$$('[data-group-item]').forEach(i=>i.closest("tr").classList.toggle("group-selected",selectedItems.has(i.dataset.groupItem)));if($("#group-label"))$("#group-label").textContent=selectedItems.size?`已圈明细：${Array.from(selectedItems).join("、")}`:"先勾选属于同一订单的明细。";}
  function renderData(){
    const s=snapshots.base||Object.values(snapshots)[0];
    $("#main").innerHTML=heading("先认识数据，不急着写三表查询","一张订单，连接着谁和什么？","这里一共17条记录。先点几个订单编号，看看它们属于哪位客户，以及各有几条明细。")+snapshotBanner(s)+`<section class="panel">${tablesHTML(s)}</section><section class="panel sql-diagnostic" id="diagnostic-area"></section><div class="actions"><button class="primary" data-task="select_paid">从筛选已支付订单开始 →</button></div><p class="diagnostic-note">起点检查只帮助定位要补的内容。真正执行查询与完成报表，会单独记录。</p>`;
    bindTables();renderDiagnostic();
  }
  function recordFor(q){return state.diagnostic?.answers?.[q.id] || {};}
  function renderDiagnostic(){
    const qs=lesson.diagnostics||[],area=$("#diagnostic-area");if(!qs.length){area.innerHTML="<h2>先看一看数据</h2>";return;}
    diagnosticIndex=Math.max(0,Math.min(diagnosticIndex,qs.length-1));const q=qs[diagnosticIndex],r=recordFor(q),correct=r.choice===q.answer,answered=typeof r.choice==="number",retry=q.retry||q.remediation?.retry||{},recovered=r.retry_choice===retry.answer&&typeof r.retry_choice==="number";
    const options=q.options||q.choices||[],retryOptions=retry.options||retry.choices||[];
    const remediation=typeof q.remediation==="object"?q.remediation.body||q.remediation.text:q.remediation;
    area.innerHTML=`<div class="question-step"><span>起点小检查 ${diagnosticIndex+1}/${qs.length}</span><span>答错就补，不计报表通过</span></div><h2>${esc(q.prompt)}</h2><div class="choices">${options.map((o,i)=>`<button class="choice ${r.choice===i?"selected":""}" data-diagnostic-choice="${i}"><span class="choice-marker">${String.fromCharCode(65+i)}</span><span>${esc(o)}</span></button>`).join("")}</div>${answered?`<div class="feedback ${correct?"":"bad"}">${correct?"这道例子的选择正确；后面还要用真实查询继续核对。":`<strong>先补一个具体例子。</strong>${para(remediation)}`}</div>`:""}${answered&&!correct?`<div class="remediation"><h3>${esc(retry.prompt||"再试一个新例子")}</h3><div class="choices">${retryOptions.map((o,i)=>`<button class="choice ${r.retry_choice===i?"selected":""}" data-retry-choice="${i}">${esc(o)}</button>`).join("")}</div>${typeof r.retry_choice==="number"?`<p class="feedback ${recovered?"":"bad"}">${recovered?"新例子答对了。":"再对照上面的例子。当前回答会保留，不会算作已经补齐。"}</p>`:""}</div>`:""}<div class="actions">${diagnosticIndex>0?'<button class="secondary" id="diagnostic-prev">上一项</button>':""}${diagnosticIndex<qs.length-1?'<button class="primary" id="diagnostic-next">下一项 →</button>':'<button class="primary" data-task="select_paid">开始写第一条查询 →</button>'}</div>`;
    $$('[data-diagnostic-choice]',area).forEach(b=>b.onclick=()=>answerDiagnostic(Number(b.dataset.diagnosticChoice),false));
    $$('[data-retry-choice]',area).forEach(b=>b.onclick=()=>answerDiagnostic(Number(b.dataset.retryChoice),true));
    $("#diagnostic-prev")?.addEventListener("click",()=>{diagnosticIndex--;renderDiagnostic();});$("#diagnostic-next")?.addEventListener("click",()=>{diagnosticIndex++;renderDiagnostic();});
    bindNavigation(area);
  }
  function answerDiagnostic(choice,retry){const qs=lesson.diagnostics,q=qs[diagnosticIndex],d=clone(state.diagnostic||{});d.answers=d.answers||{};d.answers[q.id]={...(d.answers[q.id]||{}),[retry?"retry_choice":"choice"]:choice};d.completed=qs.every(x=>{const r=d.answers[x.id]||{};return r.choice===x.answer||r.retry_choice===(x.retry||x.remediation?.retry||{}).answer&&typeof r.retry_choice==="number";});changeMeta({diagnostic:d});renderDiagnostic();}

  function variantHTML(t){const ids=t.allowed_snapshot_ids||Object.values(snapshots).filter(s=>s.kind==="variant"||s.id==="base").map(s=>s.id);return `<section class="panel"><h2>同一份查询，换一份数据</h2><p class="subtle">每个变化都从原快照单独构造。先预测，再运行已有查询；这里记录的是变化验证。</p><div class="variant-grid">${ids.map(id=>{const s=snapshots[id];return s?`<button class="variant-card ${t.snapshot_id===id?"active":""}" data-variant="${esc(id)}"><strong>${esc(s.title||id)}</strong><span>${esc(s.description||"")}</span></button>`:"";}).join("")}</div><div class="actions"><button class="secondary" id="copy-report">取用我在上一阶段写的报表查询</button><span class="subtle">只有点击后才复制你自己的草稿。</span></div></section>`;}
  function constructionSwitch(t){const choices=Object.values(state.tasks).filter(x=>x.kind==="construction");return `<div class="task-switch"><label for="task-select">当前新需求实例</label><select class="select" id="task-select">${choices.map(x=>`<option value="${esc(x.id)}" ${x.id===t.id?"selected":""}>${esc(x.title||x.id)}</option>`).join("")}</select><button class="secondary" id="new-task">另开空白新任务 →</button></div>`;}
  function actionLead(t,d){return `<div class="inline-note"><strong>${esc(d.learning_mode||"当前学习步骤")} · ${esc(d.row_unit||"")}</strong><p>${esc(d.first_action||"")}</p><div class="actions"><button class="text-button" data-focus="prediction">先写我的预测 ↓</button><button class="text-button" data-focus="sql-editor">去编辑查询 ↓</button><button class="text-button" data-focus="task-result">看实际运行结果 ↓</button></div><p class="subtle">先手算并提交预测 → 点击运行，核对实际输出 → 写差异原因 → 检查本步要求。预测可以错；按钮不会自动执行下一步。</p></div>`;}
  function teachingHTML(d){
    const source=d.carry_from?state.tasks[d.carry_from]:null;
    return `<section class="panel"><div class="teaching-copy">${para(d.explanation)}</div>${(d.actions||[]).length?`<ol class="step-list">${d.actions.map(a=>`<li>${esc(a)}</li>`).join("")}</ol>`:""}<div class="actions">${d.carry_from?`<button class="secondary" id="carry-previous">取用我在“${esc(source?.title||d.carry_from)}”的SQL</button>`:""}${d.lookback?'<button class="secondary" id="lookback-result">查看上一份真实结果并对照</button>':""}</div>${d.carry_from?'<p class="subtle">只在你点击确认后取用自己的SQL文本。原稿先保留副本，不复制通过状态；使用旧稿也不等于从空白完成。</p>':""}${d.counting_guide?`<details><summary>先数展开行，再认识这些计数与求和写法</summary>${para(d.counting_guide)}</details>`:""}${(d.probes||[]).map((probe,index)=>`<details><summary>${esc(probe.title)}</summary><p>${esc(probe.question)}</p><pre class="code-block">${esc(probe.sql)}</pre><button class="secondary" data-probe="${index}">保留原稿，再把这条对照放入编辑器</button><p class="subtle">导入不会执行。随后点击“运行这条查询”；本步验收要求仍保持原样。</p></details>`).join("")}${d.demo_sql?'<details><summary>需要回到本步最初的教学示范？</summary><p>先保留现在的草稿，再由你明确替换；不会自动运行或清掉任何历史。</p><button class="secondary" id="restore-step-demo">保留现稿，恢复本步示范</button></details>':""}<p class="subtle">运行后下一件事：${esc(d.after_run||"对照预测与实际，再决定是否修改并重新检查。")}</p></section>`;
  }
  function focusArea(id){const target=document.getElementById(id);if(target){target.scrollIntoView({behavior:"smooth",block:"center"});target.focus({preventScroll:true});}}
  function offerSQLReplacement(sql,title){
    const id=task()?.id;if(!id||typeof sql!=="string"||!sql.trim())return;
    openDialog(title,`<p>只替换当前任务的SQL文本，不执行、不改变验收要求。确认时先把当前完整草稿存为浏览器备用稿；旧步骤的查询、结果与帮助历史继续保留。</p><pre>${esc(sql)}</pre><div class="actions"><button class="secondary" id="download-before-replace">先下载当前完整草稿</button><button class="primary" id="confirm-sql-replace">保留原稿并替换编辑器内容</button></div>`);
    $("#download-before-replace").onclick=downloadLocal;
    $("#confirm-sql-replace").onclick=()=>{if(task()?.id!==id){toast("当前任务已变化，请在目标任务重新打开这个操作。");return;}try{runtime.storage.backup(title,draftSnapshot());setSQL(sql);$("#detail-dialog").close();toast("原稿已保留在浏览器备用稿；这里只替换了编辑器，请明确点击运行观察。");}catch(e){showError(e);}};
  }
  async function showPreviousResult(sourceId){
    const source=state.tasks[sourceId],current=task();if(!source)return;
    try{let attempt=source.last_result;const row=(state.history||[]).filter(h=>h.task_id===sourceId).slice(-1)[0];if(row&&row.id!==attempt?.id){const r=await api("/api/sql/attempt?id="+encodeURIComponent(row.id));attempt=r.attempt;}
      const provenance=a=>`快照 ${esc(a.snapshot?.snapshot_id||"未知")} · 数据版本 ${esc(a.snapshot?.snapshot_version||"未知")} · 草稿版本 ${esc(a.snapshot?.revision??"未知")} · ${esc(readableTime(a.created_at))}`;
      const output=(a,title)=>`<section><h3>${esc(title)}</h3><p class="subtle">${provenance(a)}</p><p>${esc(a.summary||"请核对这次实际返回")}</p>${(a.stale||pending.has(a.task_id)||state.tasks[a.task_id]&&state.tasks[a.task_id].revision!==a.snapshot?.revision)?'<p class="stale-message">这是当时版本的记录；该任务已有修改，不能当作现在的结果。</p>':""}${a.error?`<pre>${esc(a.error.message||"数据库未成功返回")}</pre>`:""}${resultTable(a.actual)}<details><summary>这次实际运行的SQL</summary><pre>${esc(a.snapshot?.sql||"")}</pre></details></section>`;
      if(!attempt){openDialog("还没有上一份真实结果",`<p>“${esc(source.title)}”尚未留下可展示的运行记录。页面不会生成示范输出代替它。</p><button class="primary" id="go-previous-step">回到这一学习步骤，自己运行</button>`);}else{const latest=current?.last_result;const different=latest&&(latest.snapshot?.snapshot_id!==attempt.snapshot?.snapshot_id||latest.snapshot?.snapshot_version!==attempt.snapshot?.snapshot_version);openDialog("并排查看实际输出",`<p>这里是已经运行的记录，不会替你重跑。先核对SQL与数据快照，再逐行找差异。</p>${different?'<p class="stale-message">两次使用的数据不同，不能把所有差异都归因于ON、WHERE或查询写法。</p>':""}<div class="results-grid">${output(attempt,source.title)}${latest?output(latest,current.title):'<section><h3>当前步骤</h3><p>还没有运行记录。关闭这个对话框，先写预测，再明确运行当前查询。</p></section>'}</div><button class="secondary" id="go-previous-step">回到上一份记录所属的学习步骤</button>`);}
      $("#go-previous-step").onclick=()=>{$("#detail-dialog").close();go("workbench",sourceId);};
    }catch(e){showError(e);}
  }
  function renderWorkbench(){
    const t=task();if(!t){$("#main").innerHTML='<p>找不到这一步，请返回学习起点。</p>';return;}const d=def(t),s=snapshotFor(t),parameter=t.kind==="construction"||["parameter","having"].includes(t.lesson_id||t.id),isNew=t.kind==="construction";
    const next=(lesson.steps||[])[(lesson.steps||[]).findIndex(x=>x.id===(t.lesson_id||t.id))+1];
    $("#main").innerHTML=`<div class="task-header">${heading(d.group||"SQL练习",t.title||d.title,d.goal||"")}<div id="task-state">${taskStatus(t)}</div></div>${t.kind==="construction"?constructionSwitch(t):""}${t.kind==="robustness"?variantHTML(t):""}${snapshotBanner(s)}${actionLead(t,d)}<section class="panel"><div class="panel-header"><h2>1. 先看这次的真实数据</h2><span class="pill">${esc(s?.id)}</span></div>${tablesHTML(s,(t.lesson_id||t.id)==="order_totals")}</section>${teachingHTML(d)}<div class="sql-task-layout"><section class="panel"><div class="panel-header"><h2>2. 先预测，再运行当前查询</h2><span class="pill">${isNew?"从空白草稿开始":"当前学习步骤"}</span></div><div class="output-columns">本步输出列：${(d.columns||[]).map(c=>`<code>${esc(c)}</code>`).join("")}</div>${parameter?`<div class="sql-param"><label for="threshold">threshold · ${esc(d.parameter_label||"至少多少分？")}</label><input id="threshold" type="number" min="0" max="100000" step="1" value="${esc(t.threshold)}"><span>包含相等；数值通过参数绑定传入。</span></div>`:""}<label class="sql-editor-label" for="sql-editor"><span>我的SQL草稿</span><span>一次执行一条SELECT或WITH查询</span></label><textarea class="sql-editor" id="sql-editor" aria-label="SQL查询编辑器" spellcheck="false" autocomplete="off" autocapitalize="off" placeholder="${isNew?"这里是空白编辑区。根据三张表和新要求，自己组织查询。":"在这里编写这一步的SQL。"}">${esc(t.sql||"")}</textarea><div class="editor-toolbar"><span class="small">Tab插入两个空格 · Ctrl / ⌘ + S保存</span><button class="text-button" id="download-sql">下载当前SQL</button></div><div class="run-controls"><button class="primary" data-run="run">运行这条查询 ▷</button><button class="secondary" data-run="submit">${t.kind==="robustness"?"检查全部数据变化":isNew?"提交这次新需求":"检查这一步"} ✓</button><button class="text-button" id="save-draft">保存草稿</button></div><p class="save-line" id="save-line"></p><p class="subtle">运行只执行当前快照，也会标出与本步目标的差异；观察示范或故意试错可能与目标不同。检查才执行多输入验收，保存草稿和提交预测都不会代替检查。</p></section><section class="panel prediction-panel"><h2>运行前手算，运行后对照</h2><div><label class="field-label" for="prediction">我预测会得到什么？</label><p class="subtle">${esc(d.prediction_prompt||"写下你预测会出现的编号、行数或金额。")}</p><textarea class="sql-input" id="prediction" aria-label="我的SQL结果预测" placeholder="${esc(d.prediction_format||"可以先写编号、行数或自己手算的结果。")}">${esc(t.prediction||"")}</textarea>${(t.lesson_id||t.id)==="report"?'<label class="field-label" for="count-object" style="margin-top:12px">这里应该数什么？</label><select class="select" id="count-object"><option value="">先选一个对象</option><option>客户</option><option>订单</option><option>明细</option></select>':""}<div class="actions"><button class="secondary" id="submit-prediction">提交我的预测</button></div><p id="prediction-status" class="prediction-saved"></p>${isNew?'<p class="subtle">必须先提交预测才可运行。预测不要求答对，修改前后的记录都会保留。</p>':""}</div><div><label class="field-label" for="explanation">运行后，我发现了什么？</label><p class="subtle">${esc(d.reflection_prompt||"预测和实际哪里不同？只写一句具体原因即可。")}</p><textarea class="sql-input small-input" id="explanation" aria-label="我的查询结果解释" placeholder="例如：连接之后，一张订单出现多行，因为……">${esc(t.explanation||"")}</textarea><p class="subtle">${isNew?"提交新需求前请填写一句解释。系统保存这句话，不把非空文本自动认定为理解正确。":"这一句随本次尝试保存，帮助你下次回看。"}</p></div></section></div><section class="help-panel sql-help"><h3>卡住时，逐步打开帮助</h3><div class="hint-buttons"><button class="hint-button" data-help="1">提示1 · 看哪里</button><button class="hint-button" data-help="2">提示2 · 怎样组织</button><button class="hint-button" data-help="3">提示3 · 完整参考</button></div><div id="help-content"></div><p id="help-status" class="help-note"></p><p class="help-note">帮助会记在本任务。参考不会替换你的SQL；关掉帮助也不会清除记录。</p></section><div id="task-result" class="result-panel sql-result"></div><div class="sql-next"><p>可以继续下一步；当前是否通过、使用哪些帮助，会各自保留。</p><div class="actions">${next?`<button class="primary" data-task="${esc(next.id)}">下一步：${esc(next.title)} →</button>`:isNew?'<button class="primary" id="next-new-task">保留本题，另开空白任务 →</button>':""}<button class="secondary" data-stage="history">查看我的查询记录</button></div></div>`;
    bindTables();bindEditor(t.id);renderHelp();renderResult();updateStatus();
    $("#task-select")?.addEventListener("change",e=>{const id=e.target.value;e.target.value=task().id;go("workbench",id);});
    $("#new-task")?.addEventListener("click",newTask);$("#next-new-task")?.addEventListener("click",newTask);
    $$('[data-variant]').forEach(b=>b.onclick=()=>switchVariant(b.dataset.variant));
    $("#copy-report")?.addEventListener("click",()=>{const previous=state.tasks.report?.sql||"";if(!previous.trim()){toast("上一阶段还没有报表草稿。先完成客户报表，或在这里自行编写。");return;}offerSQLReplacement(previous,"取用我上一阶段的报表查询");});
    $("#carry-previous")?.addEventListener("click",()=>{const previous=state.tasks[d.carry_from]?.sql||"";if(!previous.trim()){toast("上一学习步骤还没有SQL草稿；可返回完成，也可以在本步自行编写。");return;}offerSQLReplacement(previous,"取用自己的上一份SQL");});
    $("#lookback-result")?.addEventListener("click",()=>showPreviousResult(d.lookback));
    $("#restore-step-demo")?.addEventListener("click",()=>offerSQLReplacement(d.demo_sql,"恢复本步最初的教学示范"));
    $$('[data-probe]').forEach(b=>b.onclick=()=>{const probe=d.probes?.[Number(b.dataset.probe)];if(probe)offerSQLReplacement(probe.sql,probe.title);});
    $$('[data-focus]').forEach(b=>b.onclick=()=>focusArea(b.dataset.focus));
  }
  function setSQL(sql){const t=task();changeTask(t.id,{sql});const e=$("#sql-editor");if(e){e.value=sql;e.focus();}}
  function bindEditor(id){
    const editor=$("#sql-editor");editor.oninput=()=>changeTask(id,{sql:editor.value});
    editor.addEventListener("keydown",e=>{if(e.key==="Tab"){e.preventDefault();const a=editor.selectionStart,b=editor.selectionEnd;editor.setRangeText("  ",a,b,"end");changeTask(id,{sql:editor.value});}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="s"){e.preventDefault();saveNow().then(()=>toast("SQL草稿已保存。")).catch(showError);}});
    $("#prediction").oninput=e=>changeTask(id,{prediction:e.target.value});
    $("#explanation").oninput=e=>changeTask(id,{explanation:e.target.value});
    $("#threshold")?.addEventListener("input",e=>{const raw=e.target.value;if(raw===""||!Number.isInteger(Number(raw))){e.target.setCustomValidity("请输入0至100000的整数分。");return;}e.target.setCustomValidity("");changeTask(id,{threshold:Number(raw)});});
    $("#count-object")?.addEventListener("change",e=>{if(!e.target.value)return;const t=state.tasks[id],line=`我准备数的对象是：${e.target.value}。`;const next=t.prediction?`${t.prediction}\n${line}`:line;changeTask(id,{prediction:next});$("#prediction").value=next;});
    $("#submit-prediction").onclick=async()=>{if(!state.tasks[id].prediction?.trim()){toast("先写下一个预测。可以算错，但不要留空。");$("#prediction").focus();return;}try{await saveNow();changeTask(id,{prediction_submitted:true},false);await saveNow();updateStatus();toast("预测已提交；之后改动仍会保留这次记录。");}catch(e){showError(e);}};
    $("#save-draft").onclick=()=>saveNow().then(()=>toast("SQL草稿已保存到本机。")).catch(showError);
    $$('[data-run]').forEach(b=>b.onclick=()=>runQuery(b.dataset.run));
    $$('[data-help]').forEach(b=>b.onclick=()=>requestHelp(Number(b.dataset.help)));
    $("#download-sql").onclick=()=>{const url=URL.createObjectURL(new Blob([state.tasks[id].sql],{type:"text/plain;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download=`${id}.sql`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
  }
  async function switchVariant(id){if(running||transitioning){toast("等待当前操作结束后再切换数据。");return;}transitioning=true;try{rememberCursor();await saveNow();changeTask(task().id,{snapshot_id:id},false);selectedOrder=null;selectedItems.clear();render();await saveNow();toast("已换成独立的数据快照；原SQL保留，请重新判断当前预测。");}catch(e){showError(e);}finally{transitioning=false;}}
  async function runQuery(mode){
    if(running||transitioning||recoveryPending||conflict)return;
    const t=task(),id=t.id;
    if($("#threshold")&&!$("#threshold").checkValidity()){$("#threshold").reportValidity();return;}
    if(!t.sql?.trim()){toast("先编写SQL，再让数据库运行。");$("#sql-editor")?.focus();return;}
    if(t.kind==="construction"&&!t.prediction_submitted){toast("先提交自己的预测；预测不要求正确。");$("#prediction")?.focus();return;}
    if(t.kind==="construction"&&mode==="submit"&&!t.explanation?.trim()){toast("请先写一句解释：阈值比较什么，为什么不能先筛掉小金额明细？");$("#explanation")?.focus();return;}
    let received=false;
    running=true;updateStatus();
    try{await saveNow();$("#task-result").innerHTML=`<div class="result-empty" role="status">${mode==="submit"?"正在用真实数据库快照检查这条查询…":"正在让SQLite执行当前查询…"}<p>可以继续编辑；新改动会保留为下一次草稿。</p></div>`;
      queryActive=true;const r=await api("/api/sql/run",{task_id:id,mode});if(!r.state||!r.attempt)throw new Error("没有收到完整执行记录，请重新连接后核对历史。草稿仍保留。");mergeState(r.state);received=true;navRender();bindNavigation($("#navigation"));
    }catch(e){showError(e);if($("#task-result"))$("#task-result").innerHTML=`<div class="result-empty">${e.status?"本次操作未取得可用结果，请根据上方原因重试。":"未收到完整结果，请重新连接后查看历史。"}当前草稿仍在，不能据此认定运行成功。</div>`;}
    finally{queryActive=false;running=false;if(received)renderResult();updateStatus();cacheDraft();if(dirty()&&!conflict)saveNow().catch(showError);}
  }
  async function requestHelp(level){
    const id=task()?.id;if(!id||recoveryPending)return;if(helpPending.has(id)){toast("正在读取这份提示。");return;}helpPending.add(id);
    try{rememberCursor();const r=await api("/api/sql/help",{task_id:id,level});validateCourseState(r.state);helpByTask[id]=r.content;mergeState(r.state);if(task()?.id===id)renderHelp();updateStatus();}catch(e){showError(e);}finally{helpPending.delete(id);}
  }
  function renderHelp(){const root=$("#help-content");if(!root)return;const h=helpByTask[task()?.id];root.innerHTML=h?`<div class="help-content"><h3>${esc(h.title||"本步帮助")}</h3>${para(h.text)}${h.sql?`<pre>${esc(h.sql)}</pre>`:""}<div class="actions"><button class="text-button" id="return-editor">回到我的SQL原位置</button><button class="text-button" id="hide-help">收起帮助</button></div></div>`:"";$("#return-editor")?.addEventListener("click",restoreCursor);$("#hide-help")?.addEventListener("click",()=>{delete helpByTask[task().id];renderHelp();restoreCursor();});}
  function resultTable(result){if(!result||!Array.isArray(result.columns))return '<p class="subtle">没有返回结果表。</p>';const columns=result.columns,rows=rowsAsArrays(result);return `<div class="result-table-wrap"><table class="result-table"><thead><tr><th aria-label="行号">#</th>${columns.map(c=>`<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows.length?rows.map((row,i)=>`<tr><td class="row-index">${i+1}</td>${row.map(v=>`<td>${valueHTML(v)}</td>`).join("")}</tr>`).join(""):`<tr class="result-empty-row"><td colspan="${columns.length+1}">0行 · 列名仍保留</td></tr>`}</tbody></table></div><div class="result-rows-count">${rows.length}行 · ${columns.length}列</div>`;}
  function resultHTML(a,historical=false){
    if(!a)return '<div class="result-empty"><strong>先预测，再让数据库执行。</strong><p>这里会显示真实列名、行数、数值或数据库错误。不会预先展示新需求答案。</p></div>';
    const t=state.tasks[a.task_id],localEdited=!historical&&pending.has(a.task_id)&&[...editableKeys,"prediction_submitted"].some(k=>k in pending.get(a.task_id));
    const stale=!historical&&(a.stale||localEdited||t&&a.snapshot?.revision!==t.revision);
    const passed=a.status==="passed",submitted=a.mode==="submit",incomplete=a.status==="incomplete";
    const observed=!submitted&&!incomplete&&!a.error;
    const title=stale?"这是上一版本的执行结果。":incomplete?"这次检查没有完成。":a.error?"数据库返回了执行错误。":!submitted?(passed?"当前快照结果符合本步目标。":"查询已执行；结果与本步目标不同。"):passed?"这次提交通过了检查。":"这次提交尚未符合本步要求。";
    const assisted=a.snapshot?.help_level||a.snapshot?.answer_viewed||a.snapshot?.feedback_help;
    return `<section class="result-card ${passed&&!stale?"success":observed?"":"failure"}"><div class="evidence-label">${esc(evidenceNames[a.evidence_kind]||"本步查询")} · ${submitted?"提交检查":"当前快照运行"}</div><div class="result-head"><h2>${title}</h2><span class="pill ${incomplete?"warn":""}">${assisted?"本次有帮助记录":"本次未请求帮助"}</span></div>${stale?'<div class="stale-message">这是上一版本的结果。当前SQL、数据或参数已改动，请重新运行和检查。</div>':""}${observed&&!passed?'<div class="inline-note">这条SQL成功返回了下面的结果。若你正在运行NULL、左连接或WHERE的对照，差异正是需要观察的现象；它尚未满足本步目标，也没有记作通过。先说明差异，再恢复目标查询进行检查。</div>':""}<p>${esc(a.summary)}</p><div class="result-meta"><span>${esc(readableTime(a.created_at))}</span><span>快照 ${esc(a.snapshot?.snapshot_id)}</span><span>草稿版本 ${esc(a.snapshot?.revision)}</span><span>耗时 ${esc(a.elapsed_ms??"—")} ms</span><span>SQLite ${esc(a.engine_version||a.sqlite_version||environment.sqlite_version||"")}</span></div>${a.error?`<div class="sql-error"><strong>${esc(a.error.type||"数据库错误")}</strong>\n${esc(a.error.message)}<p>保留的是实际执行错误；先对照SQL和表字段，不把它自动归为逻辑错误。</p></div>`:""}<div class="results-grid"><div><h3>实际返回</h3>${resultTable(a.actual)}</div>${a.expected?`<div><h3>本步目标结果（对照查询可能故意不同）</h3>${resultTable(a.expected)}</div>`:""}</div>${a.snapshot?.prediction?`<div class="inline-note"><strong>我当时的预测</strong>${para(a.snapshot.prediction)}</div>`:'<p class="subtle">这次没有提交完整预测，不能据此认定预测活动已完成。</p>'}${(a.feedback||[]).length?`<ul class="sql-feedback">${a.feedback.map(v=>`<li>${esc(v)}</li>`).join("")}</ul>`:""}${predictionActivityHTML(a)}<details ${!passed?"open":""}><summary>查看 ${a.checks?.length||0} 项真实检查</summary>${checksHTML(a.checks||[],usesParameter(t))}</details><details><summary>查看当时的SQL、参数与解释</summary><pre>${esc(a.snapshot?.sql)}</pre><p>数据库快照：${esc(a.snapshot?.snapshot_id)} · ${esc(a.snapshot?.snapshot_version)}</p>${usesParameter(t)?`<p>threshold：${esc(a.snapshot?.threshold)} 分</p>`:""}<p>我当时的解释：${esc(a.snapshot?.explanation||"未填写")}</p></details><p class="sql-history-help">${observed?"这是当前快照的一次实际观察。先对照预测写原因；观察查询不能代替目标查询，多输入检查也尚未自动完成。":incomplete?"本次检查未完成，先查看原因后重试；不能据此判断统计逻辑错误。":!passed?"本次尚未通过，修改后可以重新运行。":!submitted?"这只是当前快照的运行结果。检查这一步后，才记录提交通过。":a.evidence_kind==="existing_query_robustness"?"这证明现有查询经数据变化检查；从空白组织新需求另行记录。":a.evidence_kind==="new_query_construction"?"这记录本次多输入检查和帮助使用。解释文本仍需人工理解核对，不等于已认证掌握全部SQL。":"这只记录本步查询检查，不代表整课或整个SQL领域已掌握。"}</p></section>`;
  }
  function checksHTML(checks,parameter=false){return `<div class="sql-check-list">${checks.map(c=>`<details class="sql-check" ${c.status!=="passed"?"open":""}><summary><span>${esc(c.name)}</span><strong class="${c.status==="passed"?"check-pass":"check-fail"}">${c.status==="passed"?"通过":c.status==="incomplete"?"未完成":"未通过"}</strong></summary><p class="subtle">快照 ${esc(c.snapshot_id||"")}${parameter?` · threshold ${esc(c.threshold??"—")} 分`:""}</p><p>${esc(c.message||"")}</p><div class="results-grid"><div><h3>这个检查实际返回</h3>${resultTable(c.actual)}</div><div><h3>这个检查要求的结果</h3>${resultTable(c.expected)}</div></div></details>`).join("")}</div>`;}
  function predictionActivityHTML(a){
    if(a.evidence_kind!=="existing_query_robustness")return "";
    const activity=a.prediction_activity||{},history=activity.history||[],done=new Set(activity.submitted_snapshot_ids||[]);
    const variants=Object.values(snapshots).filter(s=>s.kind==="variant");
    const count=variants.filter(s=>done.has(s.id)).length;
    return `<div class="inline-note"><strong>查询检查与手算活动分别记录。</strong><p>这次证据中，${count}/${variants.length||6}个数据变体有已提交预测。整组查询通过，也不自动代表每个变体的预测、解释都已完成或正确。</p><details><summary>查看已提交预测及当时数据</summary>${history.length?history.map(h=>`<div class="prediction-history-entry"><strong>${esc(snapshots[h.snapshot_id]?.title||h.snapshot_id)}</strong><small> · threshold ${esc(h.threshold)} 分 · ${esc(readableTime(h.created_at))}</small>${para(h.prediction)}</div>`).join(""):'<p>当时尚无已提交预测记录。</p>'}</details></div>`;
  }
  function renderResult(){if($("#task-result")&&!running)$("#task-result").innerHTML=resultHTML(task()?.last_result);}
  async function newTask(){if(running||transitioning){toast("当前操作完成后可另开任务。");return;}transitioning=true;try{rememberCursor();await saveNow();const r=await enqueue(()=>api("/api/sql/new-task",{}));if(r.snapshots)snapshots={...snapshots,...r.snapshots};mergeState(r.state);changeMeta({stage:"workbench",active_task:r.task_id});selectedOrder=null;selectedItems.clear();render();await saveNow();window.scrollTo({top:0,behavior:"instant"});toast("新实例从空白开始，旧查询和帮助记录仍保留。");}catch(e){showError(e);}finally{transitioning=false;}}
  function historyRow(h){return `<button class="history-item" data-attempt="${esc(h.id)}"><span class="history-icon">${h.status==="passed"?"✓":h.status==="incomplete"?"…":"↻"}</span><span class="history-main"><strong>${esc(h.title||state.tasks[h.task_id]?.title||h.task_id)}</strong><p>${h.mode==="submit"?"提交检查":"当前快照运行"} · ${esc(h.summary)}</p></span><time>${esc(readableTime(h.created_at))}</time></button>`;}
  function renderHistory(){
    const ts=Object.values(state.tasks||{}),history=state.history||[];
    $("#main").innerHTML=heading("每次查询有自己的版本","别让一个绿勾，替代两种能力。","旧查询在新数据下仍然正确，与根据新需求从空白组织查询，分别保留证据。修改后的内容需要重新检查。")+`<section class="panel"><div class="panel-header"><h2>我的当前草稿</h2><span class="pill">${ts.length}个任务</span></div><div class="history-list">${ts.map(t=>`<button class="history-item" data-task="${esc(t.id)}"><span class="history-main"><strong>${esc(t.title||t.id)}</strong><p>${esc(t.kind==="robustness"?"已有查询变化验证":t.kind==="construction"?"新需求空白组织":"逐步学习")} · ${esc(helpText(t))}</p></span>${taskStatus(t)}</button>`).join("")}</div></section>${[["step","逐步学习：看见查询怎样改变结果"],["robustness","已有查询经变化验证"],["construction","新需求自行组织查询"]].map(([kind,title])=>{const hs=history.filter(h=>state.tasks[h.task_id]?.kind===kind);return `<h2 class="history-category">${title}</h2><div class="history-list">${hs.length?hs.slice().reverse().map(historyRow).join(""):'<p class="subtle">这里还没有实际运行记录。</p>'}</div>`;}).join("")}<div class="actions"><button class="primary" id="history-new">另开空白新需求任务 →</button><button class="secondary" data-task="select_paid">回到第一条查询</button></div><section class="learning-boundary"><h3>本课证明到哪里</h3>${para(lesson.boundaries||["本课在SQLite实际运行三表查询，不等于已完成PostgreSQL迁移或生产数据库工作。"])}<div class="sql-source-links">${(lesson.sources||[]).map(s=>`<a href="${esc(s.url)}" target="_blank" rel="noreferrer">${esc(s.title)} ↗</a>`).join("")}</div></section>`;
    $("#history-new").onclick=newTask;$$('[data-attempt]').forEach(b=>b.onclick=()=>showAttempt(b.dataset.attempt));
  }
  async function showAttempt(id){try{const r=await api("/api/sql/attempt?id="+encodeURIComponent(id));openDialog("这次查询实际做了什么",`<div class="sql-result">${resultHTML(r.attempt,true)}</div>`);}catch(e){showError(e);}}
  function bindNavigation(root=document){$$('[data-stage]',root).forEach(b=>b.onclick=()=>go(b.dataset.stage));$$('[data-task]',root).forEach(b=>b.onclick=()=>go("workbench",b.dataset.task));}
  function render(){if(!state)return;navRender();if(state.stage==="welcome")renderWelcome();else if(["data","diagnostic"].includes(state.stage))renderData();else if(state.stage==="history")renderHistory();else renderWorkbench();bindNavigation();updateStatus();}
  function showEnvironment(){openDialog("这次使用的真实数据库",`<dl class="sql-environment">${Object.entries(environment).map(([k,v])=>`<dt>${esc(({sqlite_version:"SQLite引擎版本",python:"Python版本",platform:"运行系统",database_path:"数据库文件",workspace:"学习工作区"})[k]||k)}</dt><dd>${esc(typeof v==="object"?JSON.stringify(v,null,2):v)}</dd>`).join("")}</dl><p>程序版本 ${esc(version)}。本课只执行只读查询；所有结果来自SQLite，不表示已经在PostgreSQL验证。</p>`);}
  async function boot(){
    try{const r=await api("/api/sql/bootstrap");state=r.state;lesson=r.lesson||{};snapshots=r.snapshots||{};environment=r.environment||{};token=r.token;version=r.version||"";
      if(!state.stage)state.stage="welcome";if(!state.active_task)state.active_task=Object.keys(state.tasks||{})[0];
      cacheKey=runtime.storage.key("draft");
      const cached=runtime.storage.read("draft");
      render();if(cached?.dirty)offerRecovery(cached);else cacheDraft();
    }catch(e){$("#main").innerHTML=heading("暂时打不开数据库","先保留页面和草稿。",e.message)+`<button class="primary" id="retry-boot">重新连接</button>`;$("#retry-boot").onclick=boot;$("#save-status").textContent="尚未连接";}
  }
  $("#close-dialog").onclick=()=>$("#detail-dialog").close();$("#detail-dialog").addEventListener("click",e=>{if(e.target===$("#detail-dialog"))$("#detail-dialog").close();});
  $("#environment-button").onclick=showEnvironment;
  $(".brand").onclick=e=>{e.preventDefault();go("welcome");};
  runtime.bindBackupBrowser();
  runtime.bindNavigation({save:saveNow,isBlocked:()=>running||transitioning||recoveryPending||conflict,isDirty:dirty,onError:showError,onBlocked:()=>toast("先完成当前操作或处理草稿，再切换课程。")});
  $("#export-state").onclick=async()=>{try{await saveNow();const data=await api("/api/sql/export");downloadObject(data,"CareerGym_SQL_学习备份.json");}catch(e){showError(e);}};
  window.addEventListener("beforeunload",e=>{if(dirty()){cacheDraft();e.preventDefault();e.returnValue="";}});
  document.addEventListener("visibilitychange",()=>{if(document.hidden&&dirty())cacheDraft();});
  boot();
})();
