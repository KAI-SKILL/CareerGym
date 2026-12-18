"use strict";

(() => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const esc = value => String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
  const clone = value => JSON.parse(JSON.stringify(value));
  const stages = [
    ["welcome", "欢迎开始"], ["diagnostic", "看看从哪开始"], ["concepts", "看懂一行数据"],
    ["demo", "跟着例子运行"], ["practice", "自己完成统计"], ["challenge", "试试新的条件"], ["history", "我的学习记录"]
  ];
  let state, lesson = {}, environment = {}, version = "", dirty = false, serial = 0;
  let saveTimer, toastTimer, running = false, saving = false, operation = "";
  let conflict = null, recoveryDraft = null, traceIndex = -1, diagnosticIndex = 0;
  let needsReconnect = false, storageIssue = "", helpPending = false, activeRun = false;
  let helpByTask = {}, demoAttempt = null, csvView = "table", editorCursor = {}, booted = false;
  const dirtyTasks = new Set(), taskEdits = new Map(), uncertainRuns = new Map(), taskPatches = new Map(), displayedAttempts = new Map();
  const editableFields = ["code", "files", "selected_file", "minimum_qty", "prediction"];
  const runtime = CareerGym.createRuntime({course:"python", bootstrap:"/api/bootstrap", validateState:value=>validateState(value,null), onConflict(error) {
    validateState(error.details.state, state?.revision);
    conflict = error.details.state; showConflict();
  }});
  const enqueue = CareerGym.serialQueue();
  if(typeof CareerGymFeedback!=="undefined")CareerGymFeedback.attach(runtime,()=>({course:"python",label:stages.find(([id])=>id===state?.stage)?.[1]||"Python工作区",context:{stage:state?.stage,task_id:state?.active_task,revision:state?.revision,draft_version:state?.tasks?.[state?.active_task]?.revision,attempt_id:state?.tasks?.[state?.active_task]?.last_result?.id}}));

  const currentTask = () => state?.tasks?.[state.active_task];
  const readableTime = value => { const d = new Date(value); return Number.isNaN(d.valueOf()) ? String(value || "") : d.toLocaleString("zh-CN", {month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit"}); };
  const paragraph = value => {
    if (Array.isArray(value)) return value.map(v => `<p>${esc(typeof v === "string" ? v : v.body ?? v.text ?? JSON.stringify(v))}</p>`).join("");
    if (value && typeof value === "object") return `<p>${esc(value.body ?? value.text ?? value.description ?? JSON.stringify(value))}</p>`;
    return String(value ?? "").split(/\n\n+/).map(v => `<p>${esc(v).replace(/\n/g,"<br>")}</p>`).join("");
  };
  function toast(message) { clearTimeout(toastTimer); $("#toast").textContent = message; $("#toast").hidden = false; toastTimer = setTimeout(() => $("#toast").hidden = true, 4500); }
  function notice(message, retry = false) {
    const box = $("#notice"); box.hidden = !message;
    box.innerHTML = message ? `${esc(message)}${retry || needsReconnect ? '<div class="notice-actions"><button class="text-button" id="reconnect-service">重新连接并核对版本</button><button class="text-button" id="retry-save">重新保存</button><button class="text-button" id="local-backup">下载当前草稿</button></div>' : ''}` : "";
    $("#retry-save")?.addEventListener("click", () => saveNow().catch(showError));
    $("#reconnect-service")?.addEventListener("click", reconnect);
    $("#local-backup")?.addEventListener("click", downloadLocal);
  }
  function showError(error) {
    if (["invalid_state","stale_response","invalid_response","connection_unknown","workspace_changed"].includes(error.code) || [401,403].includes(error.status)) needsReconnect = true;
    notice(error.message || "操作没有完成，请保留当前页面并重试。", dirty || needsReconnect);
    updateStatus();
  }
  async function api(path, body) {
    try { return await runtime.request(path, body); }
    catch (error) {
      if (["invalid_state","stale_response","invalid_response","connection_unknown","workspace_changed"].includes(error.code) || [401,403].includes(error.status)) needsReconnect = true;
      throw error;
    }
  }
  function validateState(value, revision = state?.revision) {
    CareerGym.validateState(value, revision);
    const invalid = !value.tasks || typeof value.tasks !== "object" || Array.isArray(value.tasks)
      || (revision !== null && state?.tasks && Object.keys(state.tasks).some(id=>!value.tasks[id]))
      || !value.tasks[value.active_task] || !Array.isArray(value.attempts)
      || typeof value.stage !== "string" || !value.diagnostic || typeof value.diagnostic !== "object"
      || Object.entries(value.tasks).some(([id,t]) => !t || t.id !== id || !Number.isInteger(t.revision) || t.revision < 0
        || !["practice","challenge"].includes(t.kind) || !t.prediction || typeof t.prediction!=="object" || Array.isArray(t.prediction)
        || typeof t.code !== "string" || !t.files || typeof t.files !== "object" || Array.isArray(t.files)
        || typeof t.selected_file !== "string" || typeof t.files[t.selected_file] !== "string"
        || Object.values(t.files).some(content => typeof content !== "string"));
    if (invalid) { const error = new Error("没有收到完整的 Python 草稿状态，尚未确认成功；当前内容仍保留。"); error.code = "invalid_state"; throw error; }
    return value;
  }
  function validateAttempt(attempt, taskId, mode) {
    if (!attempt || typeof attempt.id !== "string" || !["passed","failed","incomplete","input_invalid"].includes(attempt.status)
      || attempt.mode !== mode || (taskId && attempt.task_id !== taskId) || !attempt.snapshot) {
      const error = new Error("没有收到与本次任务对应的完整运行记录，不能确认这次结果。"); error.code = "invalid_response"; throw error;
    }
  }
  function editableSnapshot() {
    const tasks = {};
    for (const [id,task] of Object.entries(state.tasks)) {
      tasks[id] = {};
      for (const key of editableFields) if (task[key] !== undefined) tasks[id][key] = clone(task[key]);
    }
    return {stage:state.stage,diagnostic:clone(state.diagnostic || {answers:{},completed:false}),active_task:state.active_task,tasks};
  }
  function draftRecord() {
    return {dirty,at:new Date().toISOString(),revision:state.revision,editable:editableSnapshot(),dirty_task_ids:[...dirtyTasks],task_patches:Object.fromEntries(taskPatches),uncertain_runs:Object.fromEntries(uncertainRuns)};
  }
  function storeLocal(strict = false) {
    if (!runtime.workspace || !state || recoveryDraft) return false;
    try { runtime.storage.write("draft", draftRecord()); storageIssue = ""; return true; }
    catch (error) { storageIssue = error.message; if (strict) throw error; notice(error.message, true); return false; }
  }
  function adopt(nextState, requestSerial) {
    validateState(nextState);
    runtime.confirmState(nextState);
    const local = editableSnapshot(), existingTasks = state.tasks;
    const editedWhileWaiting = serial !== requestSerial;
    state = nextState;
    // Existing input listeners must retain a live task object after a response.
    for (const [id, task] of Object.entries(state.tasks)) {
      if (existingTasks[id]) {
        const previous = existingTasks[id];
        task.help_level = Math.max(previous.help_level || 0, task.help_level || 0);
        for (const key of ["answer_viewed","reference_viewed","feedback_help"]) task[key] = Boolean(task[key] || previous[key]);
        Object.assign(previous, task); state.tasks[id] = previous;
      }
    }
    // Another window's navigation is not a command to switch this editor.
    state.stage=local.stage;
    if(state.tasks[local.active_task])state.active_task=local.active_task;
    if(editedWhileWaiting)state.diagnostic=local.diagnostic;
    for (const [id,t] of Object.entries(local.tasks)) {
      if (!state.tasks[id] || !dirtyTasks.has(id)) continue;
      mergeEditable(state.tasks[id], taskPatches.get(id) || t);
    }
    updateStatus(); storeLocal();
  }
  function mergeEditable(task, patch) {
    for(const key of editableFields)if(key in patch) {
      if(key==="files")task.files={...task.files,...clone(patch.files)};
      else task[key]=clone(patch[key]);
    }
  }
  function changed(taskId = currentTask()?.id, field, filename) {
    if (taskId) {
      dirtyTasks.add(taskId);taskEdits.set(taskId,(taskEdits.get(taskId)||0)+1);
      const task=state.tasks[taskId],patch=taskPatches.get(taskId)||{};
      if(field==="files")patch.files={...patch.files,[filename]:task.files[filename]};
      else if(field)patch[field]=clone(task[field]);
      else Object.assign(patch,editableSnapshot().tasks[taskId]);
      taskPatches.set(taskId,patch);
    }
    serial++; dirty = true; clearTimeout(saveTimer); storeLocal(); updateStatus();
    if ($("#task-result") && (currentTask()?.last_result || displayedAttempts.has(currentTask()?.id))) renderTaskResult();
    if (!conflict && !recoveryDraft && !needsReconnect) saveTimer = setTimeout(() => saveNow().catch(showError), 700);
  }
  function syncRecoveryLock() {
    const blocked = Boolean(conflict || recoveryDraft);
    $("#main").inert = blocked; $("#navigation").inert = blocked;
  }
  function blockedReason() {
    if (!booted) return "工作区尚未连接。";
    if (operation || running || helpPending) return "当前操作完成后再切换、运行或查看帮助；编辑中的新内容仍会保留。";
    if (recoveryDraft) return "请先处理尚未同步的草稿，再继续学习或切换课程。";
    if (conflict) return "请先对照并处理两个版本，草稿仍保留。";
    if (needsReconnect || runtime.blocked) return "请先重新连接并核对版本，不会自动重发运行或新建任务。";
    return "";
  }
  function beginOperation(name, resolving = false) {
    const message = resolving ? (operation || running || helpPending ? "当前操作完成后再处理恢复。" : "") : blockedReason();
    if (message) {toast(message);return false;}
    operation = name; return true;
  }
  function updateStatus() {
    if (!state) return;
    const box = $("#save-status");
    const failed = conflict || needsReconnect || runtime.blocked || storageIssue;
    box.className = "save-indicator" + (failed ? " failed" : dirty || recoveryDraft ? " unsaved" : "");
    const message = recoveryDraft ? "有未同步草稿，等待选择" : conflict ? "版本有冲突，草稿已保留" : needsReconnect || runtime.blocked ? "连接待核对，未确认同步" : saving ? "正在保存到本机…" : dirty ? "有改动，尚未全部保存" : "已保存到本机";
    box.innerHTML = `<span class="dot"></span>${message}${storageIssue ? " · 浏览器备用副本不可用" : ""}`;
    if ($("#task-state")) $("#task-state").innerHTML = taskBadge(currentTask());
    if ($("#save-line")) $("#save-line").textContent = failed || recoveryDraft ? "请先处理上方连接或草稿提示；尚未确认全部同步。" : dirty ? "修改尚未全部保存。运行前会先保存当前内容。" : `当前草稿已保存 · 版本 ${currentTask()?.revision ?? 0}`;
    if ($("#help-status")) $("#help-status").textContent = helpLabel(currentTask());
    syncRecoveryLock();
  }
  function requireSaveReady() {
    if (!state) throw new Error("工作区尚未就绪，请先重新连接。");
    if (recoveryDraft) throw new Error("请先决定如何处理未同步草稿；原稿尚未被覆盖。");
    if (conflict) throw new Error("发现另一份更新。请先选择如何处理版本冲突，当前草稿不会被覆盖。");
    if (needsReconnect || runtime.blocked) throw new Error("连接尚未核对。请先重新连接，再决定保存或运行。");
  }
  async function saveInside() {
    requireSaveReady();
    if (!dirty) return true;
    saving = true; updateStatus();
    const sentSerial = serial;
    const taskId = dirtyTasks.has(state.active_task) ? state.active_task : dirtyTasks.values().next().value;
    const task = taskId ? state.tasks[taskId] : null;
    const taskSerial = taskEdits.get(taskId)||0;
    const body = {expected_revision:state.revision,stage:state.stage,diagnostic:clone(state.diagnostic),active_task:state.active_task};
    if (task) body.task = {id:task.id,...clone(taskPatches.get(taskId)||editableSnapshot().tasks[task.id])};
    try {
      const result = await api("/api/save", body);
      validateState(result.state);
      if (result.state.revision <= body.expected_revision) { const error = new Error("保存回复没有确认新的版本，草稿尚未清除。请重新连接核对。"); error.code = "stale_response"; throw error; }
      if (task && !result.state.tasks[task.id]) throw Object.assign(new Error("保存回复缺少当前任务；草稿仍保留。"),{code:"invalid_state"});
      if(task) {
        const confirmed=result.state.tasks[taskId];
        const differs=["code","selected_file","minimum_qty"].some(key=>key in body.task && confirmed[key]!==body.task[key])
          || Object.entries(body.task.files||{}).some(([name,text])=>confirmed.files[name]!==text);
        if(differs)throw Object.assign(new Error("保存回复中的代码、文件或参数与送出的版本不一致，尚未确认保存；草稿仍保留。"),{code:"invalid_state"});
      }
      if (taskPatches.has(taskId)) {
        const patch=taskPatches.get(taskId),sent={...body.task};delete sent.id;
        const remaining=CareerGym.acknowledgePatch(patch,sent);
        if(patch.files && sent.files) {
          const files=CareerGym.acknowledgePatch(patch.files,sent.files);
          if(Object.keys(files).length)remaining.files=files;else delete remaining.files;
        }
        if(Object.keys(remaining).length)taskPatches.set(taskId,remaining);
        else{taskPatches.delete(taskId);dirtyTasks.delete(taskId);}
      } else if ((taskEdits.get(taskId)||0)===taskSerial) dirtyTasks.delete(taskId);
      dirty = serial !== sentSerial || dirtyTasks.size > 0;
      adopt(result.state, sentSerial);
      if (!dirty && !storageIssue) notice("");
      return true;
    } catch(error) { dirty = true; if (taskId) dirtyTasks.add(taskId); throw error; }
    finally { saving = false; storeLocal(); updateStatus(); }
  }
  async function flushInside() {
    requireSaveReady();
    for (let i=0; i<16 && dirty; i++) await saveInside();
    if (dirty) throw new Error("保存期间仍有新修改。草稿已保留，请稍停输入后再保存或切换步骤。");
    return true;
  }
  function saveNow() { clearTimeout(saveTimer); return enqueue(flushInside); }
  function downloadLocal() {
    if (state) CareerGym.download({workspace:runtime.workspace,...draftRecord(),pending_recovery:recoveryDraft}, "CareerGym_当前草稿.json");
  }
  function ensureEditable(local, ids) {
    if (!local || !local.tasks || !local.diagnostic || !stages.some(([id])=>id===local.stage)) throw new Error("备用草稿的内容不完整；没有覆盖编辑器，请保留或下载原稿。");
    for (const id of ids) {
      const task=local.tasks[id];
      if (!state.tasks[id] || !task || typeof task.code!=="string" || !task.files || typeof task.files!=="object" || typeof task.files[task.selected_file]!=="string") throw new Error("备用稿含有当前工作区无法对应的任务或文件；没有覆盖编辑器，请下载两份内容后核对。");
    }
  }
  function applyEditable(local, ids, patches = {}) {
    for (const id of ids) {
      const patch=patches[id]||local.tasks[id];mergeEditable(state.tasks[id],patch);taskPatches.set(id,clone(patch));
      dirtyTasks.add(id);taskEdits.set(id,(taskEdits.get(id)||0)+1);
    }
    state.stage=local.stage;state.diagnostic=clone(local.diagnostic);
    if(state.tasks[local.active_task])state.active_task=local.active_task;
    dirty=true;serial++;
  }
  function comparisonHTML(local, remote) {
    const describe = value => JSON.stringify(value, null, 2);
    return `<p>比较包含代码、全部 CSV、所选文件、数量条件、预测以及最近步骤。帮助与运行证据沿用服务中的记录。</p><h3>当前页面草稿</h3><pre>${esc(describe(local))}</pre><h3>本机保存的版本</h3><pre>${esc(describe(remote))}</pre><button class="secondary" id="conflict-download">下载本页草稿与待恢复稿</button>`;
  }
  function showConflict() {
    clearTimeout(saveTimer);
    const box=$("#recovery");box.hidden=false;
    box.innerHTML='<strong>本机已有另一份更新，先保住两份内容。</strong><p>当前页面不会自动覆盖磁盘版本。先比较代码、文件、参数与预测；选择时会先保留备用副本。</p><div class="actions"><button class="secondary" id="compare-conflict">对照两个版本</button><button class="primary" id="keep-local">保留本页改动并保存</button><button class="quiet" id="use-server">加载磁盘版本</button></div>';
    $("#compare-conflict").onclick=()=>{openDialog("两个版本都还在",comparisonHTML(editableSnapshot(), conflict));$("#conflict-download").onclick=downloadLocal;};
    $("#keep-local").onclick=()=>resolveConflict(true);
    $("#use-server").onclick=()=>resolveConflict(false);
    updateStatus();
  }
  async function resolveConflict(keepLocal) {
    if(!conflict || !beginOperation("resolve-conflict",true))return;
    try {
      const fresh=await enqueue(()=>runtime.bootstrap());validateState(fresh.state);
      const local=editableSnapshot(), ids=[...dirtyTasks], patches=clone(Object.fromEntries(taskPatches));
      ensureEditable(local, ids);
      for(const id of ids)if(!fresh.state.tasks[id])throw new Error("本机版本缺少这份草稿的任务，尚未替换任一版本，请下载草稿后核对。");
      runtime.storage.backup("before-conflict",draftRecord());
      if(keepLocal)runtime.storage.backup("remote-version",{state:fresh.state});
      state=fresh.state;lesson=fresh.lesson||lesson;environment=fresh.environment||environment;
      conflict=null;needsReconnect=false;dirty=false;dirtyTasks.clear();taskPatches.clear();serial++;
      if(keepLocal)applyEditable(local,ids,patches);else displayedAttempts.clear();
      $("#recovery").hidden=true;storeLocal(true);render();
      if(keepLocal)await saveNow();
      render();toast(keepLocal?"本页改动已保存；原稿与刚才的磁盘版本均保留了备用副本。":"已加载磁盘版本；本页原稿已保留为备用副本。");
    }catch(error){showError(error);render();}
    finally{operation="";updateStatus();}
  }
  function offerRecovery(cached) {
    recoveryDraft=cached;clearTimeout(saveTimer);
    const box=$("#recovery");box.hidden=false;
    box.innerHTML=`<strong>找到一份尚未同步的草稿。</strong><p>记录时间：${esc(readableTime(cached.at))}。请先选择；选择前暂不编辑，也不会覆盖这份草稿。恢复内容不会恢复或改写帮助、通过记录。</p><div class="actions"><button class="primary" id="restore-local">恢复这份草稿</button><button class="secondary" id="keep-server">继续使用磁盘版本</button><button class="text-button" id="download-recovery">下载两份草稿</button></div>`;
    $("#restore-local").onclick=()=>resolveRecovery(true);
    $("#keep-server").onclick=()=>resolveRecovery(false);
    $("#download-recovery").onclick=downloadLocal;
    updateStatus();
  }
  function resolveRecovery(restore) {
    if(!recoveryDraft || !beginOperation("recover-draft",true))return;
    const cached=recoveryDraft;
    try {
      const ids=cached.dirty_task_ids || Object.keys(cached.editable?.tasks||{});
      if(restore)ensureEditable(cached.editable,ids);
      runtime.storage.backup("recovery",cached);
      if(restore) {
        runtime.storage.backup("before-recovery",draftRecord());
        applyEditable(cached.editable,ids,cached.task_patches);
        for(const [id,message] of Object.entries(cached.uncertain_runs||{}))if(state.tasks[id])uncertainRuns.set(id,message);
      }
      recoveryDraft=null;
      storeLocal(true);runtime.storage.consume("draft",cached);
      $("#recovery").hidden=true;render();toast(restore?"草稿已恢复到编辑器。点击保存后写入本机；原记录已另存副本。":"继续使用本机版本；未同步原稿已另存备用副本。");
    }catch(error){if(recoveryDraft)offerRecovery(cached);else{$("#recovery").hidden=true;render();}showError(error);}
    finally{operation="";updateStatus();}
  }
  function taskBadge(task) {
    if(!task) return '<span class="pill">尚未开始</span>';
    if (uncertainRuns.has(task.id)) return '<span class="pill warn">本次结果待核对</span>';
    if (dirtyTasks.has(task.id) && task.last_result || task.last_result?.stale || displayedAttempts.get(task.id)?.stale) return '<span class="pill warn">内容改过，需重新检查</span>';
    const labels={not_started:"尚未开始",draft:"正在做",ran:"运行过，尚未提交",passed:"这次提交通过",submitted_passed:"这次提交通过",failed:"这次提交未通过",submitted_failed:"这次提交未通过",needs_recheck:"内容改过，需重新检查",incomplete:"验证未完成，待重试",input_invalid:"请先修正文件"};
    const s = task.status || "draft";
    return `<span class="pill ${["failed","submitted_failed","input_invalid"].includes(s)?"failed":["needs_recheck","incomplete"].includes(s)?"warn":""}">${esc(labels[s]||s)}</span>`;
  }
  function helpLabel(task) {
    if(!task) return "本次还未请求帮助";
    const parts=[];
    if(task.help_level) parts.push(`提示 ${task.help_level} 级`);
    if(task.answer_viewed) parts.push("看过答案");
    if(task.reference_viewed) parts.push("参考过示范");
    if(task.feedback_help) parts.push("看过定位反馈");
    return parts.length ? parts.join(" · ") : "本次还未请求帮助";
  }
  function navRender() {
    $("#navigation").innerHTML = stages.map(([id,label],i)=>`<button class="nav-step ${state.stage===id?"active":""}" data-stage="${id}" ${state.stage===id?'aria-current="step"':''}><span class="nav-number">${String(i+1).padStart(2,"0")}</span><span>${label}</span>${state.stage===id?'<span class="arrow" aria-hidden="true">→</span>':''}</button>`).join("");
    $("#stage-name").textContent = stages.find(([id])=>id===state.stage)?.[1] || "学习工作台";
  }
  async function go(stage) {
    if (!stages.some(([id])=>id===stage) || !beginOperation("navigate")) return;
    try {
      rememberCursor();await saveNow();
      if(stage==="challenge" && !Object.values(state.tasks).some(t=>t.kind==="challenge")) {await createNewTask();return;}
      if(stage==="demo" && (["practice","challenge"].includes(state.stage) || (currentTask()?.status && currentTask().status!=="not_started"))) {
        const taskId=state.active_task;
        await enqueue(async()=>{await flushInside();const s=serial;const r=await api("/api/help",{task_id:taskId,level:"reference"});adopt(r.state,s);});
      }
      await saveNow();
      if(["practice","challenge"].includes(stage) && currentTask()?.kind!==stage) {
        const target=Object.values(state.tasks).find(t=>t.kind===stage);if(target)state.active_task=target.id;
      }
      state.stage=stage;changed(null);render();await saveNow();
      window.scrollTo({top:0,behavior:"instant"});$("#main").focus({preventScroll:true});
    } catch(error){showError(error);}
    finally{operation="";updateStatus();}
  }
  async function switchTask(taskId) {
    if(!beginOperation("switch-task"))return;
    try {
      rememberCursor();await saveNow();
      if(!state.tasks[taskId])throw new Error("找不到这个任务实例，当前草稿仍保留。");
      state.active_task=taskId;state.stage=currentTask().kind==="practice"?"practice":"challenge";
      changed(null);render();await saveNow();
    }catch(error){showError(error);}
    finally{operation="";updateStatus();}
  }
  const heading = (eyebrow,title,lead) => `<div class="page-heading"><div class="eyebrow">${esc(eyebrow)}</div><h1>${esc(title)}</h1><p class="lead">${esc(lead)}</p></div>`;
  function renderWelcome() {
    $("#main").innerHTML = `<section class="hero"><div><div class="eyebrow">第一份真实工作 · P-CSV-01</div><h1>让一份订单表，<br>说出正确的数字。</h1><p class="lead">有人取消了订单，也有人还没确认。你要写一段 Python，只统计已经确认的订单：<strong>几单、几件。</strong></p><p class="subtle">从看懂一行开始，最后换一份文件、加一个条件，再自己做一次。</p><div class="actions"><button class="primary" data-stage="diagnostic">先看看从哪里开始 <span aria-hidden="true">→</span></button></div><div class="hero-meta"><span>约 45–60 分钟，可随时暂停</span><span>Python + CSV</span></div></div><div class="hero-illustration" aria-label="示例订单：三笔已确认，共十件"><div class="file-sheet"><div class="file-top"><strong>▤ orders_demo.csv</strong><span>5 条记录</span></div><table class="mini-table"><thead><tr><th>订单</th><th>件数</th><th>状态</th></tr></thead><tbody><tr class="included"><td>A01 · 笔记本</td><td>2</td><td class="status-label">已确认 ✓</td></tr><tr class="excluded"><td>A02 · 文件夹</td><td>4</td><td class="status-label off">已取消</td></tr><tr class="included"><td>A03 · 签字笔</td><td>3</td><td class="status-label">已确认 ✓</td></tr><tr class="excluded"><td>A04 · 订书机</td><td>1</td><td class="status-label off">待确认</td></tr><tr class="included"><td>A05 · 便签</td><td>5</td><td class="status-label">已确认 ✓</td></tr></tbody></table></div><div class="result-strip"><div><p>这份示例应该得到</p><strong>3<span>单</span></strong></div><strong aria-hidden="true">→</strong><div><p>只统计已确认</p><strong>10<span>件</span></strong></div></div></div></section><section class="section-rule"><div class="eyebrow">这一课，你会亲手走完</div><div class="three-points"><div><div class="point-num">01</div><h3>看懂，再开始写</h3><p>先圈出该算的订单，看一行数据怎样变成累计结果。</p></div><div><div class="point-num">02</div><h3>修改真实文件并运行</h3><p>编辑 CSV 和代码，用本机 Python 检查自己写的逻辑。</p></div><div><div class="point-num">03</div><h3>用新条件再做一次</h3><p>增加数量门槛，保留失败与帮助记录，让进步有具体证据。</p></div></div></section><div class="inline-note"><strong>可以安心停下来。</strong> 草稿、文件和帮助记录会保存到本机。这里展示的是完整 Python 样例；其他能力仍在建设中，不会因为这一课通过就显示全部掌握。</div>`;
  }
  function diagnosticRecord(q) {const r=state.diagnostic?.answers?.[q.id];return r && typeof r==="object" ? r : {choice:r};}
  function answerMatches(input, value) {
    const text=String(value??"").trim();
    if(!input)return false;
    if(input.kind==="dictionary") {const match=/^row\s*\[\s*(['"])([a-z_]+)\1\s*\]$/.exec(text);return Boolean(match&&match[2]===input.key);}
    if(input.kind==="integer")return /^\d+$/.test(text)&&Number(text)===input.value;
    if(input.kind==="boolean")return text===(input.value?"True":"False");
    return false;
  }
  function inputFormNote(input,value){
    const text=String(value??"").trim();
    if(input?.kind==="dictionary"&&/^row\.get\(\s*(['"])([a-z_]+)\1\s*\)$/.test(text))return "row.get(...)也是Python的合法字典取值方法。本题专门练习方括号写法，请用row[...]再写一次；这里不是判定get非法。";
    if(input?.kind==="boolean"&&/^(true|false)$/i.test(text)&&!["True","False"].includes(text))return "你表达了一个真假判断，但Python常量要写True或False，首字母大写；请按这个拼写重试。";
    return "";
  }
  function diagnosticCorrect(q, record, retry=false) {
    const key=retry?"retry_value":"value",question=retry?q.remediation?.retry:q;
    if(Object.prototype.hasOwnProperty.call(record,key))return answerMatches(question?.input,record[key]);
    return false; // Old multiple-choice records do not certify the new typed action.
  }
  function inputQuestionHTML(question, record, prefix, retry=false) {
    const field=retry?"retry_draft":"draft",submitted=retry?"retry_value":"value",input=question.input||{};
    return `<form id="${prefix}-form"><label class="field-label" for="${prefix}-input">${esc(input.label||"写下你的判断")}</label><input id="${prefix}-input" class="select" style="width:100%" type="text" ${input.kind==="integer"?'inputmode="numeric"':''} maxlength="100" spellcheck="false" autocomplete="off" value="${esc(record[field]??record[submitted]??"")}" placeholder="${esc(input.placeholder||"")}"><div class="actions"><button class="primary" type="submit">核对这个小例子</button></div></form>`;
  }
  function renderDiagnostic() {
    const qs=lesson.diagnostics||[];if(!qs.length){$("#main").innerHTML=heading("起点检查","先看三个小问题","课程正在准备，刷新后继续。");return;}
    diagnosticIndex=Math.max(0,Math.min(diagnosticIndex,qs.length-1));
    const q=qs[diagnosticIndex],record=diagnosticRecord(q),hasAnswer=Object.prototype.hasOwnProperty.call(record,"value");
    const correct=diagnosticCorrect(q,record),recovered=diagnosticCorrect(q,record,true),hasRetry=Object.prototype.hasOwnProperty.call(record,"retry_value");
    const allDone=qs.every(question=>{const r=diagnosticRecord(question);return diagnosticCorrect(question,r)||diagnosticCorrect(question,r,true);});
    $("#main").innerHTML=heading("先找起点，不计课程成绩","把取值和判断亲手写一次","输入短表达式、数字或True/False。这里只核对这一个小例子，不会执行你输入的代码；答错会补一个例子，再换值重试。")+`<div class="narrow"><section class="panel"><div class="question-step"><span>小检查 ${diagnosticIndex+1} / ${qs.length}</span>${allDone?'<span class="pill">三个先修小例子已答对</span>':'<span>尚未答对的项目会保留</span>'}</div><div class="question">${esc(q.prompt)}</div>${inputQuestionHTML(q,record,"diagnostic")}${hasAnswer?`<div class="feedback ${correct?"":"bad"}"><h3>${correct?"这个例子答对了。":"先补一个小例子，再换值试试。"}</h3>${inputFormNote(q.input,record.value)?`<p>${esc(inputFormNote(q.input,record.value))}</p>`:""}${paragraph(q.explanation)}</div>`:""}${hasAnswer&&!correct?`<div class="remediation"><div class="eyebrow">${esc(q.remediation?.title||"补一下这一步")}</div>${paragraph(q.remediation?.body)}${q.remediation?.code?`<pre class="code-block">${esc(q.remediation.code)}</pre>`:""}<h3>${esc(q.remediation?.retry?.prompt||"换值再试")}</h3>${inputQuestionHTML(q.remediation.retry,record,"retry",true)}${hasRetry?`<div class="feedback ${recovered?"":"bad"}">${recovered?"换值后的例子也答对了，可以继续。":esc(inputFormNote(q.remediation.retry.input,record.retry_value)||"这次仍未答对。再对照上面的例子，保留记录后重试。")}</div>`:""}</div>`:""}<div class="actions">${diagnosticIndex>0?'<button class="secondary" id="diagnostic-prev">上一项</button>':""}${diagnosticIndex<qs.length-1?'<button class="secondary" id="diagnostic-next">下一项 →</button>':`<button class="primary" data-stage="concepts">${allDone?"看懂一行数据 →":"带着待补项看讲解 →"}</button>`}</div></section>${renderFunctionPrimer()}<p class="subtle">${allDone?"这里只核对了先修小例子，课程实作仍需自己编写、运行和提交。":"先修练习待补；也可以从侧栏打开讲解或示范，记录不会自动变成通过。"}</p></div>`;
    const bindInput=(prefix,retry)=>{
      const input=$("#"+prefix+"-input"),form=$("#"+prefix+"-form");if(!input||!form)return;
      input.addEventListener("input",()=>{const r=diagnosticRecord(q);r[retry?"retry_draft":"draft"]=input.value;state.diagnostic.answers[q.id]=r;changed(null);});
      form.onsubmit=event=>{event.preventDefault();answerDiagnostic(input.value,retry);};
    };
    bindInput("diagnostic",false);if(hasAnswer&&!correct)bindInput("retry",true);
    $("#diagnostic-prev")?.addEventListener("click",()=>{diagnosticIndex--;renderDiagnostic();});
    $("#diagnostic-next")?.addEventListener("click",()=>{diagnosticIndex++;renderDiagnostic();});bindPrimer();
  }
  function renderFunctionPrimer(){
    const p=lesson.function_primer;if(!p)return "";const r=state.diagnostic?.function_primer||{},answered=Object.prototype.hasOwnProperty.call(r,"value"),correct=answerMatches(p.input,r.value),retried=Object.prototype.hasOwnProperty.call(r,"retry_value"),retryCorrect=answerMatches(p.retry?.input,r.retry_value);
    return `<details id="function-primer" class="panel" ${answered&&!correct&&!retryCorrect?"open":""}><summary>函数参数和return还不熟？先做这个短例子</summary><h3 style="margin-top:18px">${esc(p.title)}</h3>${paragraph(p.body)}${p.code?`<pre class="code-block">${esc(p.code)}</pre>`:""}<h3>${esc(p.prompt)}</h3>${inputQuestionHTML(p,r,"primer")}${answered?`<div id="primer-feedback" class="feedback ${correct?"":"bad"}"><strong>${correct?"这个函数小例子答对了。":"先把传入值代入，再试一次。"}</strong>${paragraph(correct?p.explanation:p.remediation)}</div>`:""}${answered&&!correct?`<h3>${esc(p.retry.prompt)}</h3>${inputQuestionHTML(p.retry,r,"primer-retry",true)}${retried?`<p class="feedback ${retryCorrect?"":"bad"}">${retryCorrect?"新值答对了；接下来留意csv_path和minimum_qty分别收到什么。":"新值还没有答对，先按同一个函数的计算步骤再算一遍。"}</p>`:""}`:""}<p class="prediction-help">你的输入与重试随本课保存。这个小例子不替代代码实作，也不增加课程通过数。</p></details>`;
  }
  function bindPrimer(){
    const p=lesson.function_primer;if(!p)return;
    for(const retry of [false,true]) {
      const prefix=retry?"primer-retry":"primer",input=$("#"+prefix+"-input"),form=$("#"+prefix+"-form");if(!input||!form)continue;
      input.addEventListener("input",()=>{const r=state.diagnostic.function_primer||{};r[retry?"retry_draft":"draft"]=input.value;state.diagnostic.function_primer=r;changed(null);});
      form.onsubmit=event=>{event.preventDefault();const r=state.diagnostic.function_primer||{};r[retry?"retry_value":"value"]=input.value;r[retry?"retry_draft":"draft"]=input.value;state.diagnostic.function_primer=r;changed(null);renderDiagnostic();$("#function-primer").open=true;};
    }
  }
  function answerDiagnostic(value,retry){
    if(recoveryDraft||conflict)return;
    const qs=lesson.diagnostics,q=qs[diagnosticIndex];state.diagnostic=state.diagnostic||{answers:{},completed:false};state.diagnostic.answers=state.diagnostic.answers||{};
    const r=diagnosticRecord(q);r[retry?"retry_value":"value"]=value;r[retry?"retry_draft":"draft"]=value;r[retry?"retry_correct":"correct"]=answerMatches((retry?q.remediation.retry:q).input,value);
    state.diagnostic.answers[q.id]=r;state.diagnostic.completed=qs.every(question=>{const a=diagnosticRecord(question);return diagnosticCorrect(question,a)||diagnosticCorrect(question,a,true);});changed(null);renderDiagnostic();
  }
  function renderConcepts(){
    $("#main").innerHTML=heading("一行数据 → 一个字典 → 两个累计值","先看清楚，程序到底在算什么。","CSV 是文本文件。第一行给出列名，后面的每一行是一笔订单。")+`<div class="panel"><div class="code-caption"><span>文件里的一行</span><span>orders_demo.csv</span></div><pre class="code-block">A01,笔记本,2,confirmed</pre><p class="subtle" style="margin:15px 0">DictReader 用表头给每一格起名字：</p><pre class="code-block">{'order_id': 'A01', 'item': '笔记本',
 'quantity': '2', 'status': 'confirmed'}</pre></div><div class="concept-list">${(lesson.concepts||[]).map((c,i)=>`<section class="panel"><div class="eyebrow">${String(i+1).padStart(2,"0")}</div><h2>${esc(c.title)}</h2>${paragraph(c.body)}${c.code?`<pre class="code-block">${esc(c.code)}</pre>`:""}</section>`).join("")}</div><div class="inline-note"><strong>这一课只处理约定格式的文件。</strong> 文件检查由程序提供。你正在练的是“读一行、判断是否需要、把结果加起来”；坏数据清洗会在后续任务单独学习。</div><div class="actions"><button class="primary" data-stage="demo">跟着完整例子运行 →</button><button class="secondary" data-stage="diagnostic">返回起点检查</button></div>`;
  }
  function renderDemo(){
    $("#main").innerHTML=heading("先跟着做，不急着填空","看一行，算一行。","下面的逐行累计是固定教学演示；点击“运行完整示范”才会调用真实 Python。")+`<section class="panel"><div class="panel-header"><h2>每读一行，累计发生了什么？</h2><span class="pill">示例演示</span></div><div class="trace-grid"><div><table class="trace-table"><thead><tr><th>订单</th><th>数量</th><th>状态</th><th>累计</th></tr></thead><tbody id="trace-table"></tbody></table></div><div class="trace-reading"><div class="eyebrow" id="trace-label"></div><div class="trace-counts"><div><strong id="trace-orders">0</strong><small>已确认订单</small></div><div><strong id="trace-units">0</strong><small>已确认件数</small></div></div><p id="trace-explanation"></p></div></div><div class="trace-actions"><button class="secondary" id="trace-next">读下一行 →</button><button class="text-button" id="trace-reset">回到两个 0</button><span class="subtle">此处不会执行或评价你的代码</span></div></section><section class="panel"><div class="panel-header"><h2>完整示范代码</h2><span class="index">summary.py</span></div><pre class="code-block">${esc(lesson.example?.code||"")}</pre><div class="inline-note">${Array.isArray(lesson.example?.steps)?`<ol class="step-list">${lesson.example.steps.map(step=>`<li>${esc(step)}</li>`).join("")}</ol>`:paragraph(lesson.example?.steps)}</div><div class="actions"><button class="primary" id="run-demo">运行完整示范 <span aria-hidden="true">▷</span></button><span class="subtle">执行真实 Python，读取示例文件</span></div><div id="demo-result" class="result-panel"></div></section><div class="inline-note"><strong>下一步会撤去什么？</strong> ${esc(lesson.practice_bridge||"")}<p>点击“现在自己写”后，先在文件面板点“编辑CSV文本”。示范的固定表格不会随练习文件变化；练习结果以真实文件运行记录为准。</p></div><div class="actions"><button class="primary" data-stage="practice">现在自己写 →</button><button class="secondary" data-stage="concepts">回看一行数据</button></div>`;
    updateTrace();$("#trace-next").onclick=()=>{traceIndex=Math.min(traceIndex+1,(lesson.walkthrough||[]).length-1);updateTrace();};$("#trace-reset").onclick=()=>{traceIndex=-1;updateTrace();};
    $("#run-demo").onclick=runDemo;if(demoAttempt)$("#demo-result").innerHTML=resultHTML(demoAttempt,false);
  }
  function updateTrace(){const rows=lesson.walkthrough||[];const r=rows[traceIndex];$("#trace-table").innerHTML=rows.map((row,i)=>`<tr class="${i===traceIndex?"trace-active":""}"><td>${esc(row.order_id)}</td><td>${esc(row.quantity)}</td><td>${esc(row.status)}</td><td>${i<=traceIndex?`${esc(row.order_count)} 单 / ${esc(row.unit_count)} 件`:"—"}</td></tr>`).join("");$("#trace-label").textContent=r?`刚刚读到 ${r.order_id}`:"还没开始读文件";$("#trace-orders").textContent=r?.order_count??0;$("#trace-units").textContent=r?.unit_count??0;$("#trace-explanation").textContent=r?.explanation||"先准备两个 0。一个记订单数，另一个记总件数。";$("#trace-next").disabled=traceIndex===rows.length-1;}
  async function runDemo(){
    if(!beginOperation("demo"))return;
    running=true;
    try {
      $("#run-demo").disabled=true;$("#run-demo").textContent="正在执行真实示范…";
      await saveNow();
      await enqueue(async()=>{await flushInside();const r=await api("/api/demo",{});validateAttempt(r.attempt,null,"demo");demoAttempt=r.attempt;$("#demo-result").innerHTML=resultHTML(r.attempt,false);});
    }catch(error){showError(error);if($("#demo-result"))$("#demo-result").innerHTML='<div class="result-empty">这次示范尚未得到可确认的结果。重新连接后再决定重试。</div>';}
    finally{running=false;operation="";const b=$("#run-demo");if(b){b.disabled=false;b.textContent="再运行一次示范 ▷";}updateStatus();}
  }

  function parseCSV(text){
    const rows=[];let row=[],cell="",quoted=false;
    for(let i=0;i<text.length;i++){const c=text[i];if(c==='"'){if(quoted&&text[i+1]==='"'){cell+='"';i++;}else quoted=!quoted;}else if(c===','&&!quoted){row.push(cell);cell="";}else if((c==='\n'||c==='\r')&&!quoted){if(c==='\r'&&text[i+1]==='\n')i++;row.push(cell);rows.push(row);row=[];cell="";}else cell+=c;}
    if(cell.length||row.length){row.push(cell);rows.push(row);}if(quoted)return {error:"引号没有闭合，先检查这一行CSV。",rows};return {rows};
  }
  function gridHTML(text){const data=parseCSV(text);if(data.error)return `<p class="error-line">${esc(data.error)}</p>`;if(!data.rows.length)return '<p class="subtle">文件现在是空的。请补上表头，或切换到示例文件。</p>';const [headers,...rows]=data.rows,statusIndex=headers.indexOf("status"),idIndex=headers.indexOf("order_id"),selected=currentTask()?.prediction?.selected_order_ids||[];return `<div class="table-scroll"><table class="data-table"><thead><tr><th>要算？</th>${headers.map(c=>`<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows.map(row=>`<tr class="${row[statusIndex]==="confirmed"?"confirmed":""}"><td><input type="checkbox" data-order-select="${esc(row[idIndex]||"")}" aria-label="把订单${esc(row[idIndex]||"")}加入我的预测" ${selected.includes(row[idIndex])?"checked":""}></td>${row.map(c=>`<td>${esc(c)}</td>`).join("")}</tr>`).join("")||`<tr><td colspan="${headers.length+1}">只有表头，还没有订单。</td></tr>`}</tbody></table></div><p class="prediction-help">${rows.length} 条数据 · 先勾出你准备统计的订单。浅绿色表示已确认，新条件还要检查数量门槛。<br><span id="selected-row-count">已勾选 ${selected.length} 笔</span></p>`;}
  function workspaceOrientation(task){
    const challenge=task.kind==="challenge",header=task.selected_file==="header_only.csv";
    const first=challenge?"先看当前门槛，再把状态与数量两个条件一起用于预测。":header?"先查看header_only.csv当前文本：原始版本只有四个列名；保留代码，按实际内容重新预测并运行。":"先点‘编辑CSV文本’，找到A05行的quantity；只把这一格从5改成7（已经是7时保留），再返回表格做预测。";
    return `<section class="inline-note"><strong>从这一动作开始：</strong> ${esc(first)}<div class="small-actions"><button class="text-button" id="focus-csv">到CSV文本查看或修改</button><button class="text-button" id="focus-prediction">到预测框</button><button class="text-button" id="focus-code">到我的代码</button></div><details><summary>文件选择、参数和函数怎样接起来？</summary><p>当前文件：<strong>${esc(task.selected_file)}</strong>。运行器把下方显示的真实路径作为<strong>csv_path</strong>传给${challenge?"summarize_large_orders":"summarize_orders"}。${challenge?`页面‘每单至少’的输入值作为<strong>minimum_qty</strong>传入；修改它之后按新的值预测。`:"函数名、csv_path参数和返回的两个键保留原样。"} 无需自己调用函数，也不要把路径或门槛写死在代码里。</p><p>点击保存只保存文件；点击运行执行当前文件；点击提交才检查同一份代码能否处理多份有效输入。</p></details></section>`;
  }
  function predictionContextHTML(task){
    const parsed=parseCSV(task.files[task.selected_file]||""),rows=parsed.rows||[],idIndex=rows[0]?.indexOf("order_id")??-1;
    const visibleIds=new Set(rows.slice(1).map(row=>row[idIndex])),outside=(task.prediction?.selected_order_ids||[]).filter(id=>!visibleIds.has(id));
    return `${outside.length?`<p><strong>旧勾选不在当前文件：</strong>${outside.map(esc).join("、")}。可用下面的按钮清空当前预测。</p>`:""}<strong>当前预测对象：</strong>${esc(task.selected_file)}${task.kind==="challenge"?`，每单至少${esc(task.minimum_qty)}件`:"，只计已确认订单"}。<br>${esc(lesson.prediction_note||"换文件或参数后，请重新核对预测。")}`;
  }
  function refreshPredictionContext(changedInput=false){
    const box=$("#prediction-context"),task=currentTask();if(!box||!task)return;
    box.innerHTML=predictionContextHTML(task)+(changedInput?'<p><strong>输入刚刚改变，旧预测尚未自动重算。</strong>请重新勾选并填写；此前运行的预测仍留在历史里。</p>':"");
  }
  function renderWorkspace(){
    const task=currentTask();if(!task){$("#main").innerHTML='<p>还没有练习文件。</p><button class="primary" id="create-first">创建本课文件</button>';$("#create-first").onclick=()=>newTask();return;}
    const challenge=task.kind==="challenge", tasks=Object.values(state.tasks).filter(t=>t.kind===task.kind), file=task.selected_file, text=task.files[file]??"";
    $("#main").innerHTML=`<div class="page-heading workspace-heading"><div><div class="eyebrow">${challenge?"新条件 · 重新作出判断":"练习 · 帮助逐渐撤去"}</div><h1>${challenge?"大订单，才优先处理。":"这次，由你完成统计。"}</h1><p class="lead">${challenge?esc(lesson.challenge_intro||"只统计已确认，并且每单数量至少达到门槛的订单。等于门槛也要计入，取消订单再大也不计入。"):(file==='header_only.csv'?'当前选择header_only.csv。先看实际文件内容，重新预测，再运行同一份代码。':'先在CSV文本中修改A05数量，自己预测，再补全代码。重新打开时保留已有修改，按当前文件继续。')}</p></div><div class="workspace-status" id="task-state">${taskBadge(task)}</div></div>${workspaceOrientation(task)}${challenge?`<div class="task-switch"><label for="task-select">当前实例</label><select id="task-select" class="select">${tasks.map(t=>`<option value="${esc(t.id)}" ${t.id===task.id?"selected":""}>${esc(t.name||t.id)}</option>`).join("")}</select><button class="text-button" id="fresh-top">另开一道新任务 →</button></div>`:""}<div class="workspace-layout"><div class="data-column"><section class="panel"><div class="panel-header"><h2>1. 看文件，先算一算</h2><span class="index">真实 CSV 文件</span></div><label for="file-select" class="field-label">这次运行哪个文件？</label><div class="file-controls"><select id="file-select" class="select">${Object.keys(task.files).map(f=>`<option ${f===file?"selected":""} value="${esc(f)}">${esc(f)}</option>`).join("")}</select></div><div class="small-actions"><button class="text-button" id="download-file">下载这个文件 ↗</button><button class="text-button" id="open-folder">打开所在文件夹</button></div><p class="path" id="file-path">${esc(task.paths?.[file]||"保存后可查看实际路径")}</p><p class="prediction-help">本课文件由准备器创建；重新打开不会覆盖你已保存的修改。最近保存：${esc(readableTime(task.saved_at))}。未同步改动请看保存状态。</p><div class="tabs" role="tablist" aria-label="CSV查看方式"><button class="tab ${csvView==="table"?"active":""}" role="tab" id="csv-table-tab" aria-selected="${csvView==="table"}">表格预览</button><button class="tab ${csvView==="text"?"active":""}" role="tab" id="csv-text-tab" aria-selected="${csvView==="text"}">编辑CSV文本</button></div><div id="csv-grid" ${csvView==="table"?"":"hidden"}>${gridHTML(text)}</div><div id="csv-text-wrap" ${csvView==="text"?"":"hidden"}><label class="sr-only" for="csv-editor">CSV文件内容</label><textarea class="csv-editor" id="csv-editor" spellcheck="false" wrap="off">${esc(text)}</textarea><p class="prediction-help">修改后会自动保存，也可点击下面的“保存文件与草稿”。</p></div>${challenge?`<div class="threshold-row"><label for="minimum-qty">每单至少</label><input id="minimum-qty" class="number-field" type="number" min="1" max="999" step="1" value="${esc(task.minimum_qty)}"><span>件（包含等于）</span></div>`:""}<div class="prediction-row"><label for="predict-orders">我预测有几单？<input id="predict-orders" type="number" min="0" step="1" class="number-field" value="${esc(task.prediction?.order_count??"")}" placeholder="先自己算"></label><label for="predict-units">一共几件？<input id="predict-units" type="number" min="0" step="1" class="number-field" value="${esc(task.prediction?.unit_count??"")}" placeholder="再用代码核对"></label></div><div class="prediction-help" id="prediction-context">${predictionContextHTML(task)}</div><button class="text-button" id="clear-prediction">清空当前预测，重新判断</button>${file==="header_only.csv"?`<div class="inline-note">${esc(lesson.header_only_note)}</div>`:""}</section><section class="panel task-info"><div class="panel-header"><h3>这一步怎么做</h3></div><ol class="step-list">${(challenge?(lesson.challenge_steps||[]):(lesson.practice_steps||[])).map(s=>`<li>${esc(s)}</li>`).join("")}</ol>${challenge&&task.id==="challenge-1"?`<div class="inline-note">${esc(lesson.challenge_variations)}</div>`:""}<details><summary>会操作以后，试着解释原因（不自动判掌握）</summary>${paragraph(lesson.reflection_prompts)}</details><details><summary>查看本课的文件约定</summary>${paragraph(lesson.file_contract||"UTF-8 CSV，四列 order_id、item、quantity、status。数量为1–999的正整数；状态仅confirmed、cancelled、pending。只有表头时应返回两个0。格式检查由程序提供，坏行不会偷偷跳过。")}</details></section></div><div class="code-column"><section class="panel"><div class="panel-header"><h2>2. 写代码，让结果发生</h2><span class="index">${challenge?"challenge.py":"practice.py"}</span></div><p class="path">${esc(task.code_path||"代码会保存到本课工作区")}</p><div class="editor-wrap"><div class="line-numbers" id="line-numbers" aria-hidden="true"></div><label for="code-editor" class="sr-only">Python代码编辑器</label><textarea id="code-editor" class="code-editor" spellcheck="false" autocapitalize="off" autocomplete="off" wrap="off" aria-describedby="code-note">${esc(task.code)}</textarea></div><div class="editor-toolbar"><span class="small" id="code-note">Tab 插入4个空格 · Ctrl / ⌘ + S 保存</span><button class="text-button" id="show-indent">查看缩进</button></div><div class="run-controls"><button class="primary" id="run-code">运行我选的文件 ▷</button><button class="secondary" id="submit-code">提交本次练习 ✓</button><button class="text-button" id="save-code">保存文件与草稿</button></div><div class="save-line" id="save-line"></div><p class="prediction-help">运行用于试一试；提交才会检查更多有效文件。每次结果只对应当时的代码、文件和参数。</p></section><aside class="help-panel"><h3>卡住时，先给一点帮助</h3><div class="hint-buttons">${[1,2,3].map(n=>`<button class="hint-button ${task.help_level>=n?"seen":""}" data-hint="${n}">提示 ${n}</button>`).join("")}<button class="hint-button ${task.answer_viewed?"seen":""}" data-hint="answer">查看完整答案</button><button class="hint-button" data-hint="reference">回看示范</button><button class="hint-button" id="syntax-card">文件读取语法卡</button><button class="hint-button" id="structure-card">通用缩进说明</button></div><div id="help-body"></div><p class="help-note" id="help-status">${esc(helpLabel(task))}</p><p class="help-note">帮助会记录到这一题。看答案不会替换你的代码，也不会自动通过。</p></aside></div></div><section id="task-result" class="result-panel" aria-live="polite"></section><div class="actions">${challenge?'<button class="primary" id="new-challenge">用新文件再做一次 →</button>':'<button class="primary" data-stage="challenge">试试新的数量条件 →</button>'}<button class="secondary" data-stage="history">查看我的记录</button></div><p class="subtle" style="margin-top:14px">后续任务可以继续打开；当前任务是否通过与是否使用帮助，会分别保留。</p>`;
    bindWorkspace();renderTaskResult();renderHelp();updateStatus();restoreCursor();
  }
  function bindWorkspace(){
    const task=currentTask();
    $("#code-editor").addEventListener("input",e=>{task.code=e.target.value;updateLines();changed(task.id,"code");});
    $("#code-editor").addEventListener("scroll",e=>{$("#line-numbers").scrollTop=e.target.scrollTop;});
    $("#code-editor").addEventListener("keydown",e=>{if(e.key==="Tab"){e.preventDefault();const t=e.target,start=t.selectionStart,end=t.selectionEnd;t.setRangeText("    ",start,end,"end");task.code=t.value;updateLines();changed(task.id,"code");}});
    $("#csv-editor").addEventListener("input",e=>{task.files[task.selected_file]=e.target.value;$("#csv-grid").innerHTML=gridHTML(e.target.value);changed(task.id,"files",task.selected_file);refreshPredictionContext(true);});
    $("#csv-grid").addEventListener("change",e=>{if(!e.target.matches("[data-order-select]"))return;task.prediction=task.prediction||{};const selected=new Set(task.prediction.selected_order_ids||[]);if(e.target.checked)selected.add(e.target.dataset.orderSelect);else selected.delete(e.target.dataset.orderSelect);task.prediction.selected_order_ids=[...selected];const count=$("#selected-row-count");if(count)count.textContent=`已勾选 ${selected.size} 笔`;changed(task.id,"prediction");});
    $("#predict-orders").addEventListener("input",e=>{task.prediction=task.prediction||{};task.prediction.order_count=e.target.value;changed(task.id,"prediction");});
    $("#predict-units").addEventListener("input",e=>{task.prediction=task.prediction||{};task.prediction.unit_count=e.target.value;changed(task.id,"prediction");});
    $("#minimum-qty")?.addEventListener("input",e=>{task.minimum_qty=Number(e.target.value);changed(task.id,"minimum_qty");refreshPredictionContext(true);});
    $("#file-select").onchange=async e=>{
      const file=e.target.value;e.target.value=task.selected_file;
      if(!beginOperation("switch-file"))return;
      try{rememberCursor();await saveNow();if(!(file in task.files))throw new Error("所选文件不在当前任务中。");task.selected_file=file;changed(task.id,"selected_file");renderWorkspace();refreshPredictionContext(true);await saveNow();}catch(error){showError(error);}finally{operation="";updateStatus();}
    };
    $("#focus-csv").onclick=()=>{setCsvView("text");$("#csv-editor").scrollIntoView({block:"center",behavior:"smooth"});};
    $("#focus-prediction").onclick=()=>{$("#predict-orders").focus();$("#predict-orders").scrollIntoView({block:"center",behavior:"smooth"});};
    $("#focus-code").onclick=()=>{$("#code-editor").focus();$("#code-editor").scrollIntoView({block:"center",behavior:"smooth"});};
    $("#clear-prediction").onclick=()=>{task.prediction={order_count:"",unit_count:"",selected_order_ids:[]};changed(task.id,"prediction");$("#predict-orders").value="";$("#predict-units").value="";$("#csv-grid").innerHTML=gridHTML(task.files[task.selected_file]);refreshPredictionContext();$("#predict-orders").focus();toast("只清空这次草稿中的预测；CSV、代码和历史中的预测都保留。");};
    $("#csv-table-tab").onclick=()=>setCsvView("table");$("#csv-text-tab").onclick=()=>setCsvView("text");
    $("#run-code").onclick=()=>runTask("run");$("#submit-code").onclick=()=>runTask("submit");
    $("#save-code").onclick=()=>saveNow().then(()=>toast("文件与草稿已保存到本机。")).catch(showError);
    $("#download-file").onclick=async()=>{if(!beginOperation("download-file"))return;try{await saveNow();window.location.href=`/api/download?task_id=${encodeURIComponent(task.id)}&file=${encodeURIComponent(task.selected_file)}`;}catch(error){showError(error);}finally{operation="";}};
    $("#open-folder").onclick=async()=>{if(!beginOperation("open-folder"))return;try{await saveNow();const r=await enqueue(()=>api("/api/open-folder",{task_id:task.id}));toast(r.message||(r.opened?"已打开本课文件夹。":"此运行环境无法打开本机文件夹；文件路径显示在上方。"));}catch(error){showError(error);}finally{operation="";}};
    $("#show-indent").onclick=()=>openDialog("检查缩进，不改动你的代码",`<p>每个 · 表示一个空格，→ 表示一个Tab。这张视图只显示当前代码的缩进，不会自动改动或补写代码。</p><pre>${esc(task.code.split("\n").map((line,i)=>`${String(i+1).padStart(2," ")} ${line.replace(/ /g,"·").replace(/\t/g,"→   ")}`).join("\n"))}</pre>`);
    $$('[data-hint]').forEach(b=>b.onclick=()=>requestHelp(b.dataset.hint));
    $("#structure-card").onclick=()=>openDialog("通用缩进说明：自己组织，自己填写",paragraph(lesson.structure_reference)+"<p>这是固定的通用参考，没有本题的筛选条件，也不会改写草稿。需要本题的解法线索时，再用提示1、2、3。</p>");
    $("#syntax-card").onclick=()=>openDialog("语法参考卡",`<p>这是本课允许随时查阅的语法骨架，不包含本任务的完整解法。</p><pre>${esc(lesson.syntax_reference||"import csv")}</pre>`);
    $("#new-challenge")?.addEventListener("click",newTask);$("#fresh-top")?.addEventListener("click",newTask);
    $("#task-select")?.addEventListener("change",e=>{const taskId=e.target.value;e.target.value=state.active_task;switchTask(taskId);});
    updateLines();
  }
  function setCsvView(view){csvView=view;$("#csv-grid").hidden=view!=="table";$("#csv-text-wrap").hidden=view!=="text";for(const v of ["table","text"]){const b=$("#csv-"+v+"-tab");b.classList.toggle("active",view===v);b.setAttribute("aria-selected",String(view===v));}if(view==="text")$("#csv-editor").focus();}
  function updateLines(){const editor=$("#code-editor");if(editor)$("#line-numbers").textContent=Array.from({length:editor.value.split("\n").length},(_,i)=>i+1).join("\n");}
  function rememberCursor(){const e=$("#code-editor");if(e&&currentTask())editorCursor[currentTask().id]={start:e.selectionStart,end:e.selectionEnd,scroll:e.scrollTop};}
  function restoreCursor(){const e=$("#code-editor"),c=editorCursor[currentTask()?.id];if(e&&c){e.setSelectionRange(c.start,c.end);e.scrollTop=c.scroll;}}
  async function runTask(mode){
    if(!beginOperation("run"))return;
    running=true;
    [$("#run-code"),$("#submit-code")].filter(Boolean).forEach(b=>b.disabled=true);
    const taskId=currentTask().id;rememberCursor();let sent=false;
    try{
      await saveNow();
      await enqueue(async()=>{
        await flushInside();const requestSerial=serial;sent=true;activeRun=true;
        uncertainRuns.set(taskId,"本次请求尚未收到确认。重新连接后请核对历史，不会自动重跑。");storeLocal();
        $("#task-result").innerHTML=`<div class="result-empty"><span class="spinner"></span> 正在${mode==="submit"?"用多份真实文件检查同一份代码":"运行选定的真实CSV文件"}…<p class="prediction-help">可以继续编辑；新修改会留作下一次运行。</p></div>`;
        const r=await api("/api/run",{task_id:taskId,mode});
        validateAttempt(r.attempt,taskId,mode);mergeConcurrentState(r.state,requestSerial);
        // Even a stale attempt remains inspectable, explicitly marked as older evidence.
        displayedAttempts.set(taskId,r.attempt);uncertainRuns.delete(taskId);storeLocal();
      });
    }catch(error){if(sent)uncertainRuns.set(taskId,"本次操作没有得到可确认的结果；之前的记录不能证明这次成功。请重新连接并核对历史，再决定是否重试。");showError(error);}
    finally{running=false;activeRun=false;operation="";[$("#run-code"),$("#submit-code")].filter(Boolean).forEach(b=>b.disabled=false);renderTaskResult();storeLocal();updateStatus();if(dirty&&!conflict&&!needsReconnect)saveNow().catch(showError);}
  }
  function mergeConcurrentState(nextState, requestSerial) {
    validateState(nextState, null);
    // A help request may finish before execution but arrive after its response.
    // Its confirmed assistance can merge; the overall state must never go back.
    if(nextState.revision>=state.revision){adopt(nextState,requestSerial);return;}
    for(const [id,remote] of Object.entries(nextState.tasks))if(state.tasks[id]) {
      const local=state.tasks[id];local.help_level=Math.max(local.help_level||0,remote.help_level||0);
      for(const key of ["answer_viewed","reference_viewed","feedback_help"])local[key]=Boolean(local[key]||remote[key]);
    }
  }
  async function requestHelp(level){
    if(helpPending){toast("这条帮助仍在读取，请稍候。");return;}
    const duringRun=operation==="run" && activeRun;
    if(duringRun){if(conflict||recoveryDraft||needsReconnect){toast("请先处理连接或草稿提示。");return;}}
    else if(!beginOperation("help"))return;
    const taskId=currentTask().id;rememberCursor();helpPending=true;
    const loadHelp=async()=>{
      const s=serial,value=/^[123]$/.test(level)?Number(level):level;
      const r=await api("/api/help",{task_id:taskId,level:value});
      if(typeof r.content!=="string")throw Object.assign(new Error("帮助内容不完整，请重新连接核对帮助记录。"),{code:"invalid_response"});
      mergeConcurrentState(r.state,s);helpByTask[taskId]={level:value,content:r.content};
      if(currentTask()?.id===taskId){renderHelp();$$('[data-hint]').forEach(b=>b.classList.toggle("seen",["1","2","3"].includes(b.dataset.hint)?Number(b.dataset.hint)<=currentTask().help_level:b.dataset.hint==="answer"&&currentTask().answer_viewed));}
      storeLocal();updateStatus();
    };
    try{
      // During execution, help must not save or execute the newly typed draft.
      if(duringRun)await loadHelp();
      else{await saveNow();await enqueue(async()=>{await flushInside();await loadHelp();});}
    }catch(error){showError(error);}
    finally{helpPending=false;if(!duringRun)operation="";updateStatus();}
  }
  function renderHelp(){const target=$("#help-body"),task=currentTask();if(!target||!task)return;const h=helpByTask[task.id];if(!h){target.innerHTML="";return;}const content=typeof h.content==="string"?h.content:JSON.stringify(h.content,null,2);const code=h.level==="answer"||h.level==="reference";target.innerHTML=`<div class="help-content"><strong>${h.level==="answer"?"完整答案":h.level==="reference"?"教学示范":`提示 ${h.level}`}</strong>${code?`<pre>${esc(content)}</pre>`:`<p>${esc(content)}</p>`}<div class="small-actions"><button class="text-button" id="return-code">回到我的代码</button>${h.level==="answer"?'<button class="text-button" id="fresh-help">保留本题，另开新任务</button>':""}</div></div>`;$("#return-code").onclick=()=>{const editor=$("#code-editor");editor.focus();restoreCursor();};$("#fresh-help")?.addEventListener("click",newTask);}
  async function createNewTask(){
    rememberCursor();await saveNow();let taskId;
    await enqueue(async()=>{
      await flushInside();const s=serial;const r=await api("/api/new-task",{});validateState(r.state);
      if(typeof r.task_id!=="string" || !r.state.tasks[r.task_id] || r.state.tasks[r.task_id].kind!=="challenge")throw Object.assign(new Error("新任务回复不完整。请重新连接查看任务列表，避免重复创建。"),{code:"invalid_response"});
      // Retain the old editor until any typing during task creation has been saved.
      const previous=state.active_task,stage=state.stage;adopt(r.state,s);state.active_task=previous;state.stage=stage;taskId=r.task_id;
    });
    await saveNow();state.active_task=taskId;state.stage="challenge";changed(null);helpByTask[taskId]=null;render();await saveNow();
    window.scrollTo({top:0,behavior:"instant"});toast("新实例已准备好，原来的草稿和帮助记录都还在。");
  }
  async function newTask(){
    if(!beginOperation("new-task"))return;
    try{await createNewTask();}catch(error){showError(error);}finally{operation="";updateStatus();}
  }
  function resultObject(value){if(value===null||value===undefined)return '<span class="subtle">None（没有返回结构化结果）</span>';if(typeof value==="object"&&"order_count"in value&&"unit_count"in value){if(!Number.isInteger(value.order_count)||!Number.isInteger(value.unit_count))return `<pre>${esc(JSON.stringify(value,null,2))}</pre><small>需要返回两个整数；null 对应 Python 的 None。</small>`;return `<strong>${esc(value.order_count)} 单 / ${esc(value.unit_count)} 件</strong>`;}return `<pre>${esc(JSON.stringify(value))}</pre>`;}
  function resultHTML(a,stale){
    if(!a)return '<div class="result-empty"><strong>先预测，再运行。</strong><p class="prediction-help">这里会展示你当前代码的真实返回值、输出和错误。仅点击运行不会标为提交通过。</p></div>';
    const pass=a.status==="passed",submit=a.mode==="submit";
    const titles={passed:submit?"这次提交通过了检查。":"这次运行得到了正确结果。",failed:submit?"这次提交还需要修改。":"结果和任务要求还不一致。",incomplete:"验证没有完成，请检查后重试。",input_invalid:"先修正文件，再运行代码。"};
    const h=a.help||{},helped=h.level||h.answer||h.reference||h.feedback;
    return `<div class="result-card ${pass?"success":"failure"}"><div class="result-head"><div><div class="eyebrow">${a.mode==="demo"?"教学示范":submit?"提交检查":"实际运行"}</div><h2>${esc(titles[a.status]||a.status)}</h2></div><span class="pill ${pass?"":"warn"}">${a.mode==="demo"?"不计入练习通过":helped?"本次有帮助记录":"本次未调用帮助"}</span></div>${stale?'<div class="stale-message">这是上一版本的结果。你已修改代码、数据或参数，请重新运行和提交。</div>':""}<p>${esc(a.summary||"")}</p><div class="result-meta"><span>${esc(readableTime(a.started_at))}</span><span>耗时 ${esc(a.duration_ms??0)} ms</span><span>草稿版本 ${esc(a.task_revision??"示范")}</span>${a.snapshot?.filename?`<span>文件 ${esc(a.snapshot.filename)}</span>`:""}</div>${a.expected!==null&&a.expected!==undefined?`<div class="comparison"><div><small>应该得到</small>${resultObject(a.expected)}</div><div><small>实际返回</small>${resultObject(a.actual)}</div></div>`:""}${a.mode!=="demo"?`<p class="prediction-help">${a.snapshot?.prediction?.order_count!==undefined&&a.snapshot?.prediction?.order_count!==""&&a.snapshot?.prediction?.unit_count!==undefined&&a.snapshot?.prediction?.unit_count!==""?`我当时预测：${esc(a.snapshot.prediction.order_count)} 单 / ${esc(a.snapshot.prediction.unit_count)} 件。${a.expected&&String(a.snapshot.prediction.order_count)===String(a.expected.order_count)&&String(a.snapshot.prediction.unit_count)===String(a.expected.unit_count)?"预测与正确结果一致。":"请对照上面的正确结果，看看哪些行需要重新判断。"}`:"本次未填写完整预测；这不代表预测练习已经完成。"}</p>`:""}${a.feedback?`<div class="feedback bad"><strong>从这里开始检查</strong><p>${esc(a.feedback)}</p></div>`:""}${a.error?`<div class="feedback bad"><strong>${esc(a.error.type||"运行信息")}${a.error.line?` · 第 ${esc(a.error.line)} 行`:""}</strong><p class="error-line">${esc(a.error.message||a.error)}</p></div>`:""}${a.checks?.length?`<details ${pass?"":"open"}><summary>查看 ${a.checks.length} 项检查</summary><ul class="checks">${a.checks.map(c=>`<li><span>${esc(c.label)}</span><span class="${c.passed?"check-pass":"check-fail"}">${c.passed?"通过":c.incomplete||c.status==="incomplete"?"未完成":"未通过"}</span></li>`).join("")}</ul></details>`:""}<details><summary>查看打印输出与本次代码</summary><h3>标准输出</h3><pre>${esc(a.stdout||"（没有打印内容）")}</pre>${a.snapshot?.code?`<h3>实际执行的代码快照</h3><pre>${esc(a.snapshot.code)}</pre>`:""}${a.fingerprint?`<p class="path">版本标识 ${esc(a.fingerprint)}</p>`:""}</details><p class="prediction-help">${!pass?(a.status==="incomplete"?"本次检查没有完成，不记录通过。保留当前代码和错误证据，修正或恢复环境后再试。":a.status==="input_invalid"?"当前文件不符合本课约定。修正文件后再试；文件校验不会把坏行当作0或自动跳过。":"本次尚未通过。失败与帮助记录都会保留，修改后可重新运行或提交。"):submit?(helped?"这次是在帮助下完成的。原记录会保留，新实例可重新观察一次未调用帮助的尝试。":"这只记录本次检查通过和本次未调用帮助，不代表已认证掌握全部Python。"):a.mode==="demo"?"这是提供者的完整示范，不计入你的实作通过记录。下一步打开“自己完成统计”，动手写自己的代码。":"这是一条运行记录。提交后会检查更多有效输入；运行成功不等于提交完成。"}</p></div>`;
  }
  function renderTaskResult(){
    const box=$("#task-result"),t=currentTask();if(!box||!t||running)return;const displayed=displayedAttempts.get(t.id),a=displayed?.id===t.last_result?.id?t.last_result:displayed||t.last_result,uncertain=uncertainRuns.get(t.id);
    box.innerHTML=(uncertain?`<div class="feedback bad"><strong>本次结果待核对</strong><p>${esc(uncertain)}</p>${a?'<p>下面仅供回看上一次收到的记录。</p>':''}</div>`:"")+resultHTML(a,Boolean(a&&(uncertain||dirtyTasks.has(t.id)||a.stale||(a.task_revision!==undefined&&a.task_revision!==t.revision))));
  }
  function renderHistory(){
    const list=[...(state.attempts||[])].sort((a,b)=>String(b.started_at||"").localeCompare(String(a.started_at||"")));
    const tasks=Object.values(state.tasks||{});
    $("#main").innerHTML=heading("每次尝试，各自留下证据","你的记录，不只有一个绿勾。","代码、数据、参数和帮助都跟随具体尝试保存。以前通过的结果，不会自动证明修改后的版本正确。")+`<section class="panel"><div class="panel-header"><h2>当前草稿</h2><span class="pill">${tasks.length} 个任务实例</span></div><div class="history-list">${tasks.map(t=>`<button class="history-item" data-open-task="${esc(t.id)}"><span class="history-icon" aria-hidden="true">▤</span><span class="history-main"><strong>${esc(t.name||t.id)}</strong><p>${esc(t.kind==="practice"?"基础练习":"新条件任务")} · ${esc(helpLabel(t))}</p></span>${taskBadge(t)}</button>`).join("")}</div></section><div class="panel-header"><h2>运行与提交</h2><span class="subtle">${list.length} 条实际记录</span></div>${list.length?`<div class="history-list">${list.map(a=>`<button class="history-item" data-attempt="${esc(a.id)}"><span class="history-icon" aria-hidden="true">${a.status==="passed"?"✓":a.status==="failed"?"↻":"…"}</span><span class="history-main"><strong>${esc(a.mode==="submit"?"提交检查":a.mode==="demo"?"示范运行":"文件运行")} · ${esc(state.tasks[a.task_id]?.name||a.task_id||"完整示范")}</strong><p>${esc(a.summary||a.status)}</p></span><time>${esc(readableTime(a.started_at))}</time><span aria-hidden="true">→</span></button>`).join("")}</div>`:'<div class="result-empty">还没有运行记录。打开练习，先预测，再运行一次；即使失败，也会留下可继续改进的证据。</div>'}<div class="actions"><button class="primary" data-stage="practice">回到基础练习 →</button><button class="secondary" id="history-fresh">另开新条件任务</button></div><div class="learning-boundary"><h3>本课的能力边界</h3>${paragraph(lesson.scope||"当前只验证有效CSV读取、条件筛选、整数累计及一个业务条件变化。脏数据、数据库、ML、RAG、优化等仍是后续能力。")}<p>想隔天再检查自己，可以重新打开这里另开一个实例。系统不会把一次通过称为长期掌握。</p></div><div class="reference-links">${(lesson.references||[]).map(r=>`<a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.label)} ↗</a>`).join("")}</div>`;
    $$('[data-open-task]').forEach(b=>b.onclick=()=>switchTask(b.dataset.openTask));
    $$('[data-attempt]').forEach(b=>b.onclick=async()=>{try{const r=await api(`/api/attempt?id=${encodeURIComponent(b.dataset.attempt)}`);openDialog("这一次实际做了什么",resultHTML(r.attempt,false)+`<h3>当时选择的文件</h3><pre>${esc(r.attempt.snapshot?.csv||"此记录未提供公开CSV快照")}</pre><h3>当时的预测</h3>${predictionHistoryHTML(r.attempt)}`);}catch(e){showError(e);}});
    $("#history-fresh").onclick=newTask;
  }
  function predictionHistoryHTML(attempt) {
    const prediction = attempt.snapshot?.prediction || {};
    const hasCount = prediction.order_count !== undefined && prediction.order_count !== "";
    const hasUnits = prediction.unit_count !== undefined && prediction.unit_count !== "";
    const selected = Array.isArray(prediction.selected_order_ids) ? prediction.selected_order_ids : [];
    const kind = state.tasks[attempt.task_id]?.kind;
    const isChallenge = kind === "challenge" || String(attempt.task_id || "").startsWith("challenge-");
    return `<div class="feedback"><p><strong>我预测：</strong>${hasCount ? `${esc(prediction.order_count)} 单` : "单数未填写"}，${hasUnits ? `${esc(prediction.unit_count)} 件` : "件数未填写"}。</p><p><strong>我勾选的订单：</strong>${selected.length ? selected.map(esc).join("、") : "这次没有勾选订单"}。</p>${isChallenge ? `<p><strong>当时的数量条件：</strong>每单至少 ${esc(attempt.snapshot?.minimum_qty ?? "未记录")} 件，包含等于。</p>` : ""}</div>`;
  }
  function openDialog(title,html){$("#dialog-title").textContent=title;$("#dialog-content").innerHTML=html;$("#detail-dialog").showModal();}
  function render(){
    if(!stages.some(([id])=>id===state.stage))state.stage="welcome";
    navRender();
    ({welcome:renderWelcome,diagnostic:renderDiagnostic,concepts:renderConcepts,demo:renderDemo,practice:renderWorkspace,challenge:renderWorkspace,history:renderHistory}[state.stage]||renderWelcome)();
    updateStatus();syncRecoveryLock();
  }
  document.addEventListener("click",event=>{const target=event.target.closest("[data-stage]");if(target){event.preventDefault();go(target.dataset.stage);}});
  $("#close-dialog").onclick=()=>$("#detail-dialog").close();
  $("#detail-dialog").addEventListener("click",event=>{if(event.target===$("#detail-dialog")){const r=event.target.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)event.target.close();}});
  $("#environment-button").onclick=()=>openDialog("这次在哪里运行",`<p>本地学习工作区与 Python 运行器。CSV 和代码会保存为真实文件。</p><h3>Python</h3><pre>${esc(environment.python)}</pre><h3>工作区</h3><pre>${esc(environment.workspace)}</pre><h3>环境与版本</h3><pre>${esc(environment.platform)}\nCareerGym ${esc(version)}</pre><p>当前工作区验证Python文件练习；SQL有独立的三表工作台。Windows实机兼容和学习效果以实际试用为准。</p>`);
  runtime.bindBackupBrowser();
  runtime.bindNavigation({selector:"#switch-sql, #switch-docker, #switch-git, #switch-rules,#switch-catalog,#switch-projects",save:saveNow,isBlocked:()=>Boolean(blockedReason()),isDirty:()=>dirty,onError:showError,onBlocked:()=>toast(blockedReason() || "仍有尚未保存的修改，暂未离开本课。")});
  $("#export-state").onclick=async()=>{if(!beginOperation("export"))return;try{await saveNow();window.location.href="/api/export";}catch(error){showError(error);}finally{operation="";}};
  document.addEventListener("keydown",event=>{if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="s"&&booted){event.preventDefault();saveNow().then(()=>toast("当前内容已保存。")).catch(showError);}});
  window.addEventListener("beforeunload",event=>{if(dirty||running||operation||helpPending||recoveryDraft){storeLocal();event.preventDefault();event.returnValue="";}});
  window.addEventListener("offline",()=>{if(booted)notice("网络连接状态变化。你的本地草稿仍在；保存成功后再运行。",dirty);});
  async function reconnect(){
    if(recoveryDraft){toast("请先处理未同步草稿；这份记录仍保留。");return;}
    if(!beginOperation("reconnect",true))return;
    try{
      clearTimeout(saveTimer);storeLocal();
      const data=await enqueue(()=>runtime.bootstrap());validateState(data.state);
      lesson=data.lesson||lesson;environment=data.environment||environment;version=data.version||version;
      needsReconnect=false;
      if(dirty || conflict){conflict=data.state;showConflict();notice("已连接到原工作区。请先比较本页草稿与本机版本；没有自动重发之前的操作。",true);}
      else{adopt(data.state,serial);render();notice("已连接到原工作区。请到学习记录核对中断前的尝试；不会自动重发运行、新建或帮助请求。");}
    }catch(error){showError(error);}
    finally{operation="";updateStatus();}
  }
  async function boot(){
    if(booted)return reconnect();
    if(operation)return;operation="boot";
    try{
      const data=await runtime.bootstrap();validateState(data.state,undefined);
      state=data.state;lesson=data.lesson||{};environment=data.environment||{};version=data.version||"B4";
      booted=true;needsReconnect=false;render();
      try {
        const cached=runtime.storage.read("draft");
        for(const [id,message] of Object.entries(cached?.uncertain_runs||{}))if(state.tasks[id])uncertainRuns.set(id,message);
        if(cached?.dirty&&cached.editable)offerRecovery(cached);else{storeLocal();renderTaskResult();}
      }catch(error){storageIssue=error.message;showError(error);}
    }catch(error){$("#main").innerHTML=`<div class="loading"><div class="eyebrow">没有丢掉你的文件</div><h1>暂时无法打开工作区</h1><p>${esc(error.message)}</p><button class="primary" id="retry-boot">重新连接</button></div>`;$("#retry-boot").onclick=boot;$("#save-status").textContent="连接尚未就绪";}
    finally{operation="";updateStatus();}
  }
  boot();
})();
