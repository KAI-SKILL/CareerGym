"use strict";
// Infrastructure only. Each course owns its editor, execution and assessment.
((root) => {
  const copy = value => JSON.parse(JSON.stringify(value));
  function error(code, message) {const e = new Error(message);e.code = code;return e;}
  function validateState(value, currentRevision) {
    if (!value || !Number.isInteger(value.revision) || value.revision < 0) throw error("invalid_state", "没有收到完整学习状态，尚未确认保存或执行完成。当前草稿仍保留。");
    if (Number.isInteger(currentRevision) && value.revision < currentRevision) throw error("stale_response", "收到的保存响应早于本页已知版本，尚未清除草稿。请重新连接并比较版本。");
    return value;
  }
  function serialQueue() {let tail = Promise.resolve();return action => {const next = tail.catch(() => {}).then(action);tail = next;return next;};}
  function acknowledgePatch(current, sent) {
    const remaining = {...current};
    for (const [key,value] of Object.entries(sent || {})) if (JSON.stringify(remaining[key]) === JSON.stringify(value)) delete remaining[key];
    return remaining;
  }
  function download(value, name, type = "application/json") {
    const text = typeof value === "string" ? value : JSON.stringify(value,null,2);
    const url = URL.createObjectURL(new Blob([text],{type}));const link = document.createElement("a");link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function createRuntime({course, bootstrap: bootstrapPath, onConflict, validateState: validateCourse} = {}) {
    if (!["python","sql","docker","git","rules"].includes(course) || typeof bootstrapPath !== "string") throw error("runtime_configuration", "课程连接配置不完整。");
    let identity = null, token = "", namespace = "", blocked = false, bootstrapSerial = 0, latestRevision = -1;
    const owner = root.crypto?.randomUUID?.() || `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
    const source = new WeakMap();
    function ready() {if (!identity) throw error("workspace_unbound", "尚未确认学习目录身份，请先重新连接。");}
    const ownedSlot=slot=>slot==="draft"||slot==="feedback-draft";
    function key(slot) {ready();return namespace + ":" + slot + (ownedSlot(slot) ? ":"+owner : "");}
    function encode(value,meta={}) {return JSON.stringify({schema:1,workspace:identity,owner,created_at:new Date().toISOString(),...meta,stamp:`${Date.now()}:${Math.random()}`,value});}
    function decode(raw) {
      let envelope;try {envelope=JSON.parse(raw);} catch (_) {throw error("draft_unreadable", "浏览器中的备用草稿无法读取，原内容未删除；请保留此页面并下载当前稿。");}
      if (!envelope || envelope.schema !== 1 || envelope.workspace?.id !== identity.id || envelope.workspace?.course !== course) throw error("draft_identity", "备用草稿的学习目录或课程身份不一致，没有载入或覆盖它。");
      return envelope;
    }
    function setVerified(storageKey, raw) {try {root.localStorage.setItem(storageKey,raw);if(root.localStorage.getItem(storageKey)!==raw)throw new Error();} catch (_) {throw error("draft_storage_failed", "浏览器未能保留备用副本，因此没有丢弃当前草稿。请下载副本或保留页面。");}}
    const storage = {
      key,
      read(slot) {
        ready();let candidates=[];
        if(ownedSlot(slot)) {
          const prefix=namespace+":"+slot+":";
          for(let i=0;i<root.localStorage.length;i++) {const k=root.localStorage.key(i);if(k?.startsWith(prefix))candidates.push(k);}
        } else candidates=[key(slot)];
        const values=candidates.map(k=>{const raw=root.localStorage.getItem(k);return raw==null?null:{key:k,raw,...decode(raw)};}).filter(Boolean);
        if(ownedSlot(slot))values.sort((a,b)=>Number(b.value?.dirty)-Number(a.value?.dirty) || Number(b.key===key(slot))-Number(a.key===key(slot)) || String(b.value?.at||b.stamp).localeCompare(String(a.value?.at||a.stamp)));
        const selected=values[0];if(!selected)return null;const value=copy(selected.value);
        if(value && typeof value==="object")source.set(value,{key:selected.key,raw:selected.raw});
        return value;
      },
      write(slot,value) {ready();setVerified(key(slot),encode(value));return true;},
      remove(slot) {ready();try{root.localStorage.removeItem(key(slot));return true;}catch(_){throw error("draft_storage_failed","备用记录尚未移除，原内容仍保留。");}},
      backup(label,value) {ready();const safe=String(label).replace(/[^a-zA-Z0-9_-]/g,"_").slice(-60);setVerified(namespace+":backup:"+safe+":"+owner+":"+Date.now()+":"+Math.random().toString(36).slice(2),encode(value,{label:String(label)}));return true;},
      listBackups(){ready();const entries=[];for(let i=0;i<root.localStorage.length;i++){const k=root.localStorage.key(i);if(!k?.startsWith(namespace+":backup:"))continue;const item=decode(root.localStorage.getItem(k));entries.push({id:k,label:item.label||"保留的草稿",created_at:item.created_at||new Date(Number(item.stamp.split(":")[0])).toISOString(),value:copy(item.value)});}return entries.sort((a,b)=>b.created_at.localeCompare(a.created_at));},
      consume(slot,value) {
        ready();const saved=source.get(value);if(!saved)return false;
        // A second tab may have edited since this copy was read. Never remove it.
        if(root.localStorage.getItem(saved.key)!==saved.raw)return false;
        root.localStorage.removeItem(saved.key);source.delete(value);return true;
      }
    };
    function acceptBootstrap(data) {
      validateState(data?.state);
      const incoming=data?.workspace;
      if(!incoming || typeof incoming.id!=="string" || !/^[A-Za-z0-9_-]{8,128}$/.test(incoming.id) || incoming.course!==course || typeof data.token!=="string" || !data.token) throw error("invalid_bootstrap", "连接信息缺少有效的学习目录、课程身份或令牌，尚未接管当前草稿。");
      if(identity && identity.id!==incoming.id) {blocked=true;throw error("workspace_changed", "本机服务已切换到另一个学习目录。原草稿仍留在原目录的备用区；没有把它写入新目录。请下载原稿，并在新页面打开目标目录。");}
      validateCourse?.(data.state);
      validateState(data.state, latestRevision);
      identity={id:incoming.id,course};namespace="careergym:b4:"+identity.id+":"+course;token=data.token;latestRevision=Math.max(latestRevision,data.state.revision);blocked=false;
      return data;
    }
    async function request(path,body) {
      if(body!==undefined){ready();if(blocked)throw error("workspace_changed","学习目录已经变化，当前页面的原稿不能写到新目录。请下载原稿并另开页面。");}
      let response;
      try {response=await root.fetch(path,{cache:"no-store",...(body===undefined?{}:{method:"POST",body:JSON.stringify(body)}),headers:{...(body===undefined?{}:{"Content-Type":"application/json","X-CareerGym-Token":token}),...(identity?{"X-CareerGym-Workspace":identity.id}:{})}});}
      catch (_) {throw error("connection_unknown", "没有收到本机服务结果，不能确认保存或执行是否完成。草稿仍保留；请重新连接并核对历史，不会自动重发操作。");}
      let data;try {data=await response.json();} catch (_) {throw error("invalid_response", "本机返回的内容不是可读取的结果，尚未确认成功。请保留草稿并重新连接。");}
      if(!data || typeof data!=="object" || Array.isArray(data))throw error("invalid_response","本机返回的结果缺少完整信息，尚未确认成功。");
      if(!response.ok){const e=error(data.error?.code||"request_failed",data.error?.message||`操作未完成（${response.status}）`);e.status=response.status;e.details=data.error?.details;if(e.code==="workspace_changed")blocked=true;if(response.status===409&&e.details?.state){validateState(e.details.state);onConflict?.(e);}throw e;}
      return data;
    }
    const bootstrap = async()=>{const serial=++bootstrapSerial;const data=await request(bootstrapPath);if(serial!==bootstrapSerial)throw error("stale_bootstrap","较早的连接响应已被忽略，当前令牌和草稿保持不变。");return acceptBootstrap(data);};
    function confirmState(value){validateState(value);validateCourse?.(value);latestRevision=Math.max(latestRevision,value.revision);return value;}
    function bindBackupBrowser(){
      const button=document.querySelector("#browser-backups");if(!button)return()=>{};
      const handler=()=>{const dialog=document.querySelector("#detail-dialog"),title=document.querySelector("#dialog-title"),content=document.querySelector("#dialog-content");if(!dialog||!title||!content)return;
        title.textContent="本浏览器保留的草稿副本";
        const escape=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
        try{const rows=storage.listBackups();content.innerHTML=`<p>这里只列出当前学习目录、当前课程的备用稿。下载不会修改实验文件或清除其他版本。</p>${rows.length?rows.map((row,index)=>`<article class="panel"><strong>${escape(new Date(row.created_at).toLocaleString())}</strong><p>${escape(row.label)}</p><button class="secondary" data-backup-index="${index}">下载这份完整草稿 JSON</button></article>`).join(""):"<p>当前课程还没有另存的备用稿。</p>"}`;Array.from(content.querySelectorAll("[data-backup-index]")).forEach(link=>link.onclick=()=>{const row=rows[Number(link.dataset.backupIndex)];download(row.value,`CareerGym_${course}_备用草稿_${row.created_at.replace(/[:.]/g,"-")}.json`);});}catch(e){content.textContent=e.message;}
        if(!dialog.open)dialog.showModal();
      };
      button.addEventListener("click",handler);return()=>button.removeEventListener("click",handler);
    }
    function bindNavigation({selector=".course-links a",save,isBlocked=()=>false,isDirty=()=>false,onError=()=>{},onBlocked=()=>{}}) {
      let leaving=false;
      const handler=async event=>{event.preventDefault();const target=event.currentTarget.getAttribute("href");if(leaving)return;if(isBlocked()||blocked){onBlocked();return;}leaving=true;try{await save();if(isBlocked()||isDirty()||blocked){onBlocked();return;}const url=new URL(target,root.location.href);if(url.origin!==root.location.origin)throw error("navigation_target","课程链接不属于当前本机服务。");root.location.assign(url.href);}catch(e){onError(e);}finally{leaving=false;}};
      const links=Array.from(document.querySelectorAll(selector));links.forEach(link=>link.addEventListener("click",handler));return()=>links.forEach(link=>link.removeEventListener("click",handler));
    }
    return {request,bootstrap,acceptBootstrap,confirmState,storage,bindNavigation,bindBackupBrowser,get workspace(){return identity?{...identity}:null;},get blocked(){return blocked;}};
  }
  root.CareerGym=Object.freeze({createRuntime,serialQueue,acknowledgePatch,validateState,download});
})(globalThis);
