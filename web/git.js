"use strict";

(() => {
  const $ = (s, root=document) => root.querySelector(s);
  const $$ = (s, root=document) => Array.from(root.querySelectorAll(s));
  const esc = value => String(value ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const clone = value => JSON.parse(JSON.stringify(value));
  const editable = ["stage","selected_file","prediction","explanation","commit_message"];
  const actionNames = {init:"初始化这份Git仓库",inspect:"检查当前Git状态",stage:"暂存勾选文件",unstage:"取消勾选文件的暂存",commit:"创建这次提交",run:"运行当前报告",verify:"检查固定提交的交付",ignore_demo:"运行已跟踪文件的忽略反例"};
  const effects = {init:"仅在本课目录创建Git仓库并使用明确标注的合成练习身份；不改全局配置。",inspect:"读取当前工作区、暂存区和提交，不修改文件。",stage:"把勾选文件现在的内容放入暂存区；不提交。",unstage:"从暂存区撤回勾选文件；工作区内容仍保留。",commit:"把暂存区内容写入一笔真实提交；未暂存内容不进入它。",run:"用当前目录的真实文件运行提供的程序，会生成本机output产物。",verify:"核对真实历史，再到新目录检出固定SHA并运行；不会替你提交。",ignore_demo:"在独立教学仓库实际演示，主仓库不改动；演示不计独立掌握。"};
  const statusNames = {passed:"这次检查通过",failed:"这次未通过",error:"执行发生错误",incomplete:"检查尚未完成",unknown:"结果未确认",completed:"操作已完成",success:"操作已完成",ran:"已运行"};
  let state=null,lesson={},environment={},version="",busy=false,saving=false,transitioning=false,unknown=false,conflict=null,recoveryPending=null;
  let metaPatch={},saveTimer,toastTimer,helpText="";
  const pending=new Map(),selections=new Map();
  const enqueue=CareerGym.serialQueue();
  const project=()=>state?.projects?.[state.active_project];
  const step=()=>lesson.steps?.find(s=>s.id===project()?.stage)||lesson.steps?.[0]||{};
  const dirty=()=>Object.keys(metaPatch).length>0||pending.size>0;
  const blocked=()=>busy||transitioning||unknown||!!conflict||!!recoveryPending||runtime.blocked;
  const filesDirty=id=>Object.keys(pending.get(id)?.files||{}).length>0;
  const runtime=CareerGym.createRuntime({course:"git",bootstrap:"/api/git/bootstrap",validateState:validateCourseState,onConflict:e=>{if(e.details?.state){validateCourseState(e.details.state);conflict=e.details.state;showConflict();}}});

  function validateCourseState(next){
    CareerGym.validateState(next);
    if(!next.projects||typeof next.projects!=="object"||Array.isArray(next.projects)||!Array.isArray(next.history)||typeof next.stage!=="string")throw Error("没有收到完整Git工作区与历史，尚未确认保存。");
    for(const [id,p]of Object.entries(next.projects)){
      if(!p||p.id!==id||typeof p.files!=="object"||!p.files||Array.isArray(p.files)||Object.values(p.files).some(x=>typeof x!=="string")||!Number.isInteger(p.revision))throw Error("Git项目文件或版本不完整，当前草稿仍保留。");
      if(editable.some(k=>typeof p[k]!=="string"))throw Error("Git项目缺少可恢复的输入字段，当前草稿仍保留。");
    }
    if(next.active_project&&!next.projects[next.active_project])throw Error("返回的当前Git项目不存在，未接管该状态。");
    if(state&&Object.keys(state.projects).some(id=>!next.projects[id]))throw Error("返回状态丢失已有项目，没有清除当前草稿。");
    return next;
  }
  function time(value){const d=new Date(value);return Number.isNaN(d.valueOf())?String(value||""):d.toLocaleString("zh-CN",{month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit"});}
  function toast(text){clearTimeout(toastTimer);$("#toast").textContent=text;$("#toast").hidden=false;toastTimer=setTimeout(()=>$("#toast").hidden=true,4500);}
  function snapshot(){return {dirty:dirty(),at:new Date().toISOString(),revision:state?.revision,meta:clone(metaPatch),patches:Object.fromEntries([...pending].map(([id,p])=>[id,clone(p)]))};}
  function cache(){if(state&&runtime.workspace&&!recoveryPending)runtime.storage.write("draft",snapshot());}
  function downloadLocal(){CareerGym.download(snapshot(),"CareerGym_Git_未同步草稿.json");}
  function notice(text){const box=$("#notice");box.hidden=!text;box.innerHTML=text?`<strong>${esc(text)}</strong><div class="actions"><button class="secondary" id="reconnect">读取当前事实，不重发操作</button><button class="quiet" id="download-local">下载未同步草稿</button><button class="quiet" id="retry-save">保存当前草稿</button></div>`:"";$("#reconnect")?.addEventListener("click",reconnect);$("#download-local")?.addEventListener("click",downloadLocal);$("#retry-save")?.addEventListener("click",()=>saveNow().catch(showError));}
  function showError(e){notice(e.message||"操作未完成，当前草稿没有被丢弃。");updateStatus();}
  function updateStatus(){
    const box=$("#save-status");if(!box)return;
    const label=!state?"尚未连接":runtime.blocked?"学习目录已变化":unknown?"操作结果未确认":conflict?"需要比较两个版本":recoveryPending?"有未同步稿待处理":busy?"真实操作执行中":saving?"正在保存":transitioning?"正在保留当前进度":dirty()?"本页有未同步修改":"已保存到本机";
    box.className="save-indicator"+(dirty()||saving?" unsaved":"")+(unknown||conflict||runtime.blocked?" failed":"");box.innerHTML=`<span class="dot"></span>${esc(label)}`;
    $("#file-save-note")&&( $("#file-save-note").textContent=dirty()?"有未同步修改；实际Git仍以已保存文件为准。":"文件草稿已保存；保存没有替你暂存或提交。" );
    lock();
  }
  function lock(){
    const freeze=blocked();
    $$("#main button,#main input,#main select,#main textarea,#navigation button").forEach(e=>{e.disabled=freeze;});
    if($("#git-editor")&&project())$("#git-editor").readOnly=!(project().editable_files||[]).includes(project().selected_file);
    $$(".git-readonly").forEach(e=>e.readOnly=true);
    $("#main")?.setAttribute("aria-busy",busy?"true":"false");
  }
  function patchProject(patch,schedule=true,internal=false){
    const p=project();if(!p||(!internal&&blocked()))return;
    const previous=pending.get(p.id)||{};
    const next={...previous,...clone(patch)};
    if(patch.files)next.files={...(previous.files||{}),...patch.files};
    if(patch.files)p.files={...p.files,...patch.files};
    for(const [key,value]of Object.entries(patch))if(key!=="files")p[key]=value;
    pending.set(p.id,next);
    if(patch.files&&p.last_result)p.last_result={...p.last_result,stale:true};
    if(patch.files&&p.validation)p.validation={...p.validation,stale:true};
    try{cache();}catch(e){showError(e);}updateStatus();
    if(schedule){clearTimeout(saveTimer);saveTimer=setTimeout(()=>saveNow().catch(showError),700);}
  }
  function applyPending(next){
    const copy=clone(next);Object.assign(copy,metaPatch);
    for(const [id,patch]of pending){const p=copy.projects[id];if(!p)continue;for(const [key,value]of Object.entries(patch))if(key==="files")p.files={...p.files,...value};else p[key]=value;if(patch.files&&p.last_result)p.last_result.stale=true;if(patch.files&&p.validation)p.validation.stale=true;}
    return copy;
  }
  function merge(next){validateCourseState(next);if(state&&next.revision<state.revision)throw Error("返回的Git状态较旧，当前稿与证据未覆盖。");runtime.confirmState(next);state=applyPending(next);updateStatus();cache();}
  function assertAcknowledged(next,body){
    validateCourseState(next);CareerGym.validateState(next,state.revision);if(next.revision<=body.expected_revision)throw Error("保存响应没有新版本，未确认保存。");
    for(const [k,v]of Object.entries(body))if(!["expected_revision","project"].includes(k)&&JSON.stringify(next[k])!==JSON.stringify(v))throw Error("保存确认未包含这次页面选择，当前稿仍保留。");
    if(body.project){const p=next.projects[body.project.id];for(const [k,v]of Object.entries(body.project)){if(k==="id")continue;if(k==="files"){for(const [name,text]of Object.entries(v))if(p.files[name]!==text)throw Error("保存确认未包含这次文件内容，当前稿仍保留。");}else if(JSON.stringify(p[k])!==JSON.stringify(v))throw Error("保存确认缺少这次输入，当前稿仍保留。");}}
  }
  function dropAcknowledged(current,sent){const out={...current};for(const [k,v]of Object.entries(sent)){if(k==="files"){const files={...(out.files||{})};for(const [name,text]of Object.entries(v))if(files[name]===text)delete files[name];if(Object.keys(files).length)out.files=files;else delete out.files;}else if(JSON.stringify(out[k])===JSON.stringify(v))delete out[k];}return out;}
  async function saveOne(){
    if(!dirty())return;
    if(busy||unknown||conflict||recoveryPending||runtime.blocked)throw Error("先处理当前操作或两个版本，未同步草稿不会自动覆盖本机文件。");
    const id=pending.has(state.active_project)?state.active_project:pending.keys().next().value;
    const sent=id?clone(pending.get(id)):null,meta=clone(metaPatch);
    const body={expected_revision:state.revision,...meta,...(id?{project:{id,...sent}}:{})};
    cache();saving=true;updateStatus();
    try{const r=await runtime.request("/api/git/save",body);assertAcknowledged(r.state,body);
      if(id){const rest=dropAcknowledged(pending.get(id)||{},sent);if(Object.keys(rest).length)pending.set(id,rest);else pending.delete(id);}
      metaPatch=CareerGym.acknowledgePatch(metaPatch,meta);merge(r.state);
    }finally{saving=false;updateStatus();}
  }
  function saveNow(){clearTimeout(saveTimer);return enqueue(async()=>{let turns=0;while(dirty()){if(++turns>15)throw Error("输入仍在持续更新，请稍停后再保存或切换。");await saveOne();}return true;});}
  async function go(stage){if(blocked())return;transitioning=true;updateStatus();try{await saveNow();if(!["welcome","history"].includes(stage)&&!project()){toast("先创建自己的独立项目，再开始操作。");return;}metaPatch={...metaPatch,stage};if(!["welcome","history"].includes(stage))patchProject({stage},false,true);cache();await saveNow();helpText="";window.scrollTo({top:0,behavior:"instant"});$("#main").focus({preventScroll:true});}catch(e){showError(e);}finally{transitioning=false;render();}}
  async function switchProject(id){if(blocked()||!state.projects[id])return;transitioning=true;updateStatus();try{await saveNow();metaPatch={active_project:id,stage:state.projects[id].stage};cache();await saveNow();helpText="";}catch(e){showError(e);}finally{transitioning=false;render();}}
  async function switchFile(name){if(blocked()||!Object.hasOwn(project()?.files||{},name))return;transitioning=true;updateStatus();try{await saveNow();patchProject({selected_file:name},false,true);await saveNow();}catch(e){showError(e);}finally{transitioning=false;render();}}
  async function mutate(path,extra={}){
    if(blocked())return;
    let submitted=false;transitioning=true;updateStatus();
    try{await saveNow();busy=true;transitioning=false;updateStatus();cache();
      submitted=true;const result=await runtime.request(path,{expected_revision:state.revision,...extra});
      validateCourseState(result.state);if(result.state.revision<=state.revision)throw Error("操作返回缺少新状态，结果尚未确认。");
      merge(result.state);notice("");if(result.content)helpText=typeof result.content==="string"?result.content:result.content.text||JSON.stringify(result.content);
      return result;
    }catch(e){if(submitted&&(!e.status||e.status>=500)){unknown=true;notice((e.message||"未收到完整结果")+" 请读取当前事实核对；不会自动重复提交或新建。");}else showError(e);}
    finally{busy=false;transitioning=false;updateStatus();render();}
  }
  function perform(action){const p=project();if(!p)return;
    const paths=[...(selections.get(p.id)||new Set())];
    if(["stage","unstage"].includes(action)&&!paths.length){toast("先在文件清单里勾选本次要处理的文件。");return;}
    if(action==="commit"&&!p.commit_message.trim()){toast("先写一句这次提交的目的，再创建提交。");$("#commit-message")?.focus();return;}
    return mutate("/api/git/action",{project_id:p.id,action,...(["stage","unstage"].includes(action)?{paths}:{}),...(action==="commit"?{message:p.commit_message}:{})});
  }
  async function reconnect(){if(busy||saving||transitioning)return;transitioning=true;updateStatus();try{const r=await runtime.bootstrap();validateCourseState(r.state);lesson=r.lesson||lesson;environment=r.environment||environment;unknown=false;
      if(dirty()){conflict=r.state;showConflict();notice("已读取最新状态。先比较草稿，再明确选择保留哪一版；没有重发操作。");}
      else{merge(r.state);notice("已读取当前Git事实与历史。上次操作请按最新记录判断，没有自动重发。");render();}
    }catch(e){showError(e);}finally{transitioning=false;updateStatus();}}
  function dialog(title,html){$("#dialog-title").textContent=title;$("#dialog-content").innerHTML=html;if(!$("#detail-dialog").open)$("#detail-dialog").showModal();}
  function showConflict(){if(!conflict)return;const box=$("#recovery");box.hidden=false;box.innerHTML=`<strong>两个版本都保留着</strong><p>另一页或本机文件已有更新。先对照，不会静默覆盖。</p><div class="actions"><button class="secondary" id="compare-conflict">比较两份内容</button><button class="primary" id="keep-local">保留本页修改并保存</button><button class="secondary" id="use-server">先备份本页，再加载本机版本</button></div>`;
    $("#compare-conflict").onclick=()=>{const id=state.active_project;dialog("本页与本机内容",`<div class="git-conflict-grid"><section><h3>本页稿</h3><pre>${esc(JSON.stringify(state.projects[id],null,2))}</pre></section><section><h3>本机版本</h3><pre>${esc(JSON.stringify(conflict.projects[id],null,2))}</pre></section></div><button class="secondary" id="conflict-download">下载本页修改</button>`);$("#conflict-download").onclick=downloadLocal;};
    $("#keep-local").onclick=async()=>{if(busy||saving||transitioning)return;transitioning=true;updateStatus();try{runtime.storage.backup("明确保留前的本页Git稿",snapshot());const r=await runtime.bootstrap();validateCourseState(r.state);state=applyPending(r.state);conflict=null;unknown=false;box.hidden=true;await saveNow();render();notice("");toast("已将明确选择的本页修改保存。");}catch(e){showError(e);}finally{transitioning=false;updateStatus();}};
    $("#use-server").onclick=()=>{if(busy||saving||transitioning)return;try{runtime.storage.backup("加载本机版本前的Git稿",snapshot());validateCourseState(conflict);if(conflict.revision<state.revision)throw Error("本机版本又有更新，请重新读取后比较。");runtime.confirmState(conflict);state=clone(conflict);conflict=null;pending.clear();metaPatch={};unknown=false;box.hidden=true;cache();render();notice("");toast("已加载本机版本，原稿保留在浏览器备用副本。");}catch(e){showError(e);}};updateStatus();
  }
  function offerRecovery(saved){recoveryPending=saved;const box=$("#recovery");box.hidden=false;box.innerHTML=`<strong>找到上次未同步的Git草稿</strong><p>${esc(time(saved.at))}。恢复会先放回编辑器，仍需保存后才进入实际文件。</p><div class="actions"><button class="primary" id="restore-draft">恢复到编辑器</button><button class="secondary" id="leave-draft">保留副本，使用本机版本</button><button class="quiet" id="download-recovery">下载这份草稿</button></div>`;
    $("#download-recovery").onclick=()=>CareerGym.download(saved,"CareerGym_Git_恢复草稿.json");
    $("#restore-draft").onclick=()=>{try{if(!saved.patches||Object.keys(saved.patches).some(id=>!state.projects[id]))throw Error("备用稿的项目无法对应当前目录，请先下载保留。");for(const [id,p]of Object.entries(saved.patches)){if(p.files&&Object.keys(p.files).some(name=>!(state.projects[id].editable_files||[]).includes(name)))throw Error("备用稿含当前不允许编辑的文件，没有自动套用。");}runtime.storage.backup("恢复前的Git备用稿",saved);for(const [id,p]of Object.entries(saved.patches))pending.set(id,clone(p));metaPatch=clone(saved.meta||{});if(metaPatch.active_project&&!state.projects[metaPatch.active_project])delete metaPatch.active_project;state=applyPending(state);recoveryPending=null;box.hidden=true;cache();runtime.storage.consume("draft",saved);render();toast("已恢复到编辑器，尚未写入本机文件。");}catch(e){showError(e);}};
    $("#leave-draft").onclick=()=>{try{runtime.storage.backup("未采用的Git恢复稿",saved);runtime.storage.consume("draft",saved);recoveryPending=null;box.hidden=true;cache();render();}catch(e){showError(e);}};updateStatus();
  }

  function nav(){const p=project();$("#navigation").innerHTML=`<button class="nav-step ${state.stage==="welcome"?"active":""}" data-go="welcome"><span class="nav-number">○</span><span>先看这次交付</span></button>`+(lesson.steps||[]).map((s,i)=>`<button class="nav-step ${!["welcome","history"].includes(state.stage)&&p?.stage===s.id?"active":""}" data-go="${esc(s.id)}"><span class="nav-number">${i+1}</span><span>${esc(s.title)}</span></button>`).join("")+`<button class="nav-step ${state.stage==="history"?"active":""}" data-go="history"><span class="nav-number">✓</span><span>我的操作与证据</span></button>`;$$('[data-go]',$("#navigation")).forEach(b=>b.onclick=()=>go(b.dataset.go));$("#stage-name").textContent=state.stage==="welcome"?"先看这次交付":state.stage==="history"?"我的操作与证据":step().title||"项目工作台";}
  function treeIntro(){return `<div class="git-trees" aria-label="工作区、暂存区、提交各自保留不同版本"><div class="git-tree"><span class="tree-number">01</span><h3>工作区</h3><p>现在能编辑的文件</p><span class="tree-command">保存文件</span></div><div class="git-tree"><span class="tree-number">02</span><h3>暂存区</h3><p>准备放入下一次提交的版本</p><span class="tree-command">git add</span></div><div class="git-tree current"><span class="tree-number">03</span><h3>提交</h3><p>可按SHA再次取出的版本</p><span class="tree-command">git commit</span></div></div>`;}
  function welcome(){return `${environment.available===false?`<div class="git-boundary"><strong>当前环境尚未就绪</strong><p>${esc(environment.message||"没有可用Git。可阅读和准备文件，实作尚未执行。")}</p></div>`:""}<section class="git-hero"><div><div class="eyebrow">S06 初阶 · GIT-P01</div><h1>文件改好了，<br>怎样让别人拿到<br>同一个版本？</h1><p class="lead">用真实Git选好提交边界，亲眼看见三个版本。最后换一个目录，取出固定提交再运行，核对交出去的内容。</p><div class="actions"><button class="primary" id="prepare-project">创建独立项目 →</button>${project()?'<button class="secondary" id="continue-project">继续当前项目</button>':""}</div><p class="page-note">需要本机Git和Python。只在本课独立目录操作，不需要GitHub账号。</p></div><div class="git-hero-art"><h2>同一个文件，可以有三个版本</h2>${treeIntro()}<p class="git-flow-note">暂存后再改文件，新的修改仍留在工作区。<br>提交拿走的是暂存区里的那一版。</p></div></section><section class="git-intro-points"><div><h3>有目的地选择</h3><p>源码、数据和说明需要交付；本机产物与合成配置标记留在本机。</p></div><div><h3>看真实差异</h3><p>检查工作区、暂存区与HEAD，不用命令选择题替代操作。</p></div><div><h3>换目录再运行</h3><p>检查固定提交里的文件与结果，保留失败、帮助和新条件记录。</p></div></section><div class="git-boundary"><strong>本课范围：</strong>${esc(lesson.requirement_scope||"首次Git暂存与提交。")}<br>报告程序由课程提供；它跑通不代表你已经会独立编写程序。分支、语义合并、SQL报告仓库与环境审计继续保留在后续课程。</div><details class="panel"><summary>开始前要会什么？哪些东西由课程提供？</summary><h3>先修</h3><ul>${(lesson.prerequisites||[]).map(x=>`<li>${esc(x)}</li>`).join("")}</ul><h3>已提供</h3><ul>${(lesson.provided||[]).map(x=>`<li>${esc(x)}</li>`).join("")}</ul></details>`;}
  function currentStatus(p){const v=p.validation;if(v?.stale||filesDirty(p.id))return "内容已变，需要重新检查";return v?.status==="passed"?"本次交付检查通过":"交付检查尚未通过";}
  function projectBar(p){return `<div class="git-projectbar"><label for="project-select">当前独立项目<select class="git-select" id="project-select">${Object.values(state.projects).map(x=>`<option value="${esc(x.id)}" ${x.id===p.id?"selected":""}>${esc(x.title)}</option>`).join("")}</select></label><div class="actions"><button class="secondary" data-action="inspect">读取当前Git事实</button><button class="quiet" id="new-project">另开新条件</button></div></div><p class="current-path">实际目录：${esc(p.path)}</p><div class="git-facts"><div class="git-fact"><span>当前提交</span><strong>${esc(p.inspection?.head?p.inspection.head.slice(0,12):"尚无提交")}</strong></div><div class="git-fact"><span>交付检查</span><strong>${esc(currentStatus(p))}</strong></div><div class="git-fact"><span>本次帮助</span><strong>${p.answer_viewed?"看过完整参考":p.help_level?`用到提示 ${p.help_level}`:"未调用提示"}</strong></div></div>`;}
  function requirement(p){const change=p.change_request||p.task_brief||p.requirement||"请按本项目README中的新需求操作，保留原始版本作为第一次提交。";return `<div class="git-boundary"><strong>这份项目的变化任务</strong><p><strong>先提交完整、可运行的原始版本，再做下面的数据变化。</strong>第 4 步保留原始数据，第 5—6 步才编辑并提交新要求。</p><p>${esc(typeof change==="string"?change:JSON.stringify(change,null,2))}</p>${p.expected_result!==undefined?`<details><summary>核对原始版本与新要求的输出</summary><h3>原始版本要求（先提交这一版）</h3><pre>${esc(JSON.stringify(p.baseline_result,null,2))}</pre><h3>数据变化后的要求（第二次交付）</h3><pre>${esc(JSON.stringify(p.expected_result,null,2))}</pre><p class="page-note">这是任务要求，不是已经运行得到的结果。</p></details>`:""}</div>`;}
  function teaching(p){const s=step(),index=(lesson.steps||[]).findIndex(x=>x.id===s.id);return `<div class="page-heading"><div class="eyebrow">第 ${index+1} / ${(lesson.steps||[]).length} 步 · 真实Git</div><h1>${esc(s.title)}</h1><p class="lead">${esc(s.intent)}</p></div><section class="git-step"><h2>这一步怎样做</h2><ol class="step-list">${(s.instructions||[]).map(x=>`<li>${esc(x)}</li>`).join("")}</ol><div class="observation"><strong>操作后要核对的现象（尚不是执行结果）</strong><p>${esc(s.expected)}</p></div><details class="recovery-note"><summary>没有出现这些现象时</summary><p>${esc(s.recovery)}</p></details><div class="actions">${(s.actions||[]).map((a,i)=>`<button class="${i===0?"primary":"secondary"}" data-action="${esc(a)}">${esc(actionNames[a]||a)} ▷</button>`).join("")}${s.id==="transfer"?'<button class="primary" id="transfer-project">另开独立新条件 →</button>':""}</div><div class="git-action-guide">${(s.actions||[]).map(a=>`<div><strong>${esc(actionNames[a])}：</strong>${esc(effects[a])}</div>`).join("")}</div></section>`;}
  function fileWorkspace(p){const names=Object.keys(p.files),selected=names.includes(p.selected_file)?p.selected_file:names[0],editableFile=(p.editable_files||[]).includes(selected),checked=selections.get(p.id)||new Set();return `<div class="git-workspace"><section class="panel"><h2>1. 看文件，再保存修改</h2><label class="git-label" for="file-select">当前文件</label><select class="git-select" id="file-select">${names.map(n=>`<option value="${esc(n)}" ${n===selected?"selected":""}>${esc(n)}${(p.editable_files||[]).includes(n)?"":" · 只读"}</option>`).join("")}</select><p class="page-note">${editableFile?"这里编辑的是本课目录中的真实文件；保存后Git才会看到改变。":"这份文件由课程提供，只读查看。提供程序不计为你的独立编程成果。"}</p><textarea class="git-editor" id="git-editor" maxlength="50000" aria-label="Git项目文件编辑器" spellcheck="false" ${editableFile?"":"readonly"}>${esc(p.files[selected]||"")}</textarea><div class="actions"><button class="secondary" id="save-files">保存文件与说明</button><button class="quiet" id="download-file">下载当前文件</button></div><p id="file-save-note" class="page-note">保存文件不会替你暂存或提交。</p></section><section class="panel"><h2>2. 明确选择这次要处理的文件</h2><p class="page-note">勾选只代表操作对象。点击“暂存”才会改变暂存区，点击“提交”才会产生提交。</p><div class="git-file-list">${names.map(name=>{const ignored=(p.inspection?.ignored||[]).includes(name),tracked=(p.inspection?.tracked||[]).includes(name);return `<label class="git-file-choice"><input type="checkbox" data-select-file="${esc(name)}" ${checked.has(name)?"checked":""}><span><code>${esc(name)}</code><small>${ignored?"最近检查：已忽略":tracked?"最近检查：已跟踪":"最近检查：尚未跟踪"}</small></span></label>`;}).join("")}</div><p class="git-selection-note" id="selected-count">已勾选 ${checked.size} 个文件。</p><div class="actions"><button class="secondary" data-action="stage">暂存勾选文件</button><button class="quiet" data-action="unstage">取消勾选文件的暂存</button></div><label class="git-label" for="commit-message">这次提交解决了什么？</label><textarea class="git-message" id="commit-message" maxlength="500" placeholder="例如：保存可运行的原始订单报告">${esc(p.commit_message)}</textarea><div class="actions"><button class="primary" data-action="commit">创建这次提交 ▷</button></div><p class="page-note">提交使用暂存区内容。提交说明会保存；执行前请先看下方暂存差异。</p></section></div>`;}
  function facts(p){const i=p.inspection||{},files=i.file_states||[],selected=files.find(x=>x.path===p.selected_file);const diff=(title,body,text)=>`<section class="git-diff"><h3>${title}</h3><p>${body}</p>${text?`<pre>${esc(text)}</pre>`:'<div class="empty">这份差异为空；仍需结合status核对未跟踪文件。</div>'}</section>`;return `<section class="git-evidence"><h2>真实Git状态与三个版本</h2><p class="page-note">以下来自最近一次真实检查。输入框尚未保存的文字不会进入Git；外部改动后请明确点击“读取当前Git事实”。</p>${treeIntro()}<details open><summary>git status · 先看文件在哪一层</summary><pre>${esc(i.status||(i.initialized?"工作区干净（git status --porcelain 没有输出）。":"尚未初始化仓库，暂时没有Git状态。"))}</pre></details><div class="git-diff-grid">${diff("工作区 → 暂存区的差异","git diff：保存后的文件与上次暂存之间有什么不同。",i.diff)}${diff("暂存区 → HEAD的差异","git diff --cached：下一次提交准备带走什么。",i.cached_diff)}</div><details><summary>查看当前文件的三个真实版本</summary>${selected?`<p class="page-note">${esc(selected.path)} · 来自最近检查，空缺与空文件分别显示。</p><div class="git-trees">${[["worktree","工作区"],["index","暂存区"],["head","HEAD提交"]].map(([key,label])=>`<section class="git-tree"><h3>${label}</h3><pre>${selected[key]===null||selected[key]===undefined?"这一层没有该文件":esc(selected[key]===""?"（存在，但内容为空）":selected[key])}</pre></section>`).join("")}</div>`:'<p>最近检查中还没有这个文件的三版本内容。</p>'}</details><details><summary>真实提交历史与忽略清单</summary><pre>${esc(i.log||"尚无提交历史。")}</pre><p class="page-note">最近检查时忽略：${esc((i.ignored||[]).join("、")||"无")}</p></details></section>`;}
  function commandHTML(c){const args=c.argv||c.command||c.args||"";return `<div class="git-command"><header>${esc(c.cwd?"目录："+c.cwd:"")} · 退出码 ${esc(c.returncode??c.exit_code??c.code??"未确认")}${c.duration_ms!==undefined?` · ${esc(c.duration_ms)} ms`:""}</header><code>${esc(Array.isArray(args)?args.map(x=>/\s/.test(String(x))?JSON.stringify(x):x).join(" "):args)}</code>${c.stdout?`<p class="git-stream-label">标准输出</p><pre>${esc(c.stdout)}</pre>`:""}${c.stderr?`<p class="git-stream-label">标准错误</p><pre>${esc(c.stderr)}</pre>`:""}${!c.stdout&&!c.stderr?'<p class="page-note">此命令没有输出文字，请结合退出码判断。</p>':""}${c.timed_out?'<p class="page-note">此命令超时，不能按成功推断。</p>':""}${c.output_truncated?'<p class="page-note">输出超出记录上限，当前只显示截取内容。</p>':""}</div>`;}
  function resultHTML(a){if(!a)return '<div class="git-empty">这里还没有当前项目的真实执行记录。阅读步骤不会产生完成证据。</div>';const stale=a.stale||filesDirty(a.project_id),label=stale?"过去的执行记录 · 当前内容需要重新核对":statusNames[a.status]||"已有操作记录";return `<section class="git-result ${stale?"stale":esc(a.status)}"><div class="eyebrow">${esc(actionNames[a.action]||a.action||"真实操作")} · ${esc(time(a.created_at))}</div><h2>${esc(label)}</h2><p>${esc(a.message||"")}</p>${a.action!=="verify"?'<p class="page-note">这次操作不等于整课交付检查通过，也不自动证明理解或长期掌握。</p>':""}${a.commit?`<p>提交：<code>${esc(a.commit)}</code></p>`:""}${a.checks?`<ul class="git-checks">${(Array.isArray(a.checks)?a.checks:Object.entries(a.checks).map(([name,value])=>({name,...(typeof value==="object"?value:{passed:value})}))).map(c=>`<li>${esc(typeof c==="string"?c:c.detail||c.message||c.name||c.id||JSON.stringify(c))}${typeof c==="object"&&typeof c.passed==="boolean"?`：${c.passed?"符合":"未符合"}`:""}</li>`).join("")}</ul>`:""}${a.actual!==undefined?`<details><summary>本次实际结果与任务要求</summary><h3>实际结果</h3><pre>${esc(JSON.stringify(a.actual,null,2))}</pre>${a.expected!==undefined?`<h3>要求</h3><pre>${esc(JSON.stringify(a.expected,null,2))}</pre>`:""}</details>`:""}<details ${(a.status==="failed"||a.status==="error")?"open":""}><summary>查看 ${(a.commands||[]).length} 条真实命令与返回</summary>${(a.commands||[]).map(commandHTML).join("")||"<p>此记录没有命令输出；不要据此推断执行成功。</p>"}</details></section>`;}
  function thoughts(p){return `<section class="panel"><h2>把你的判断留下来</h2><label class="git-label" for="prediction">操作前，我认为这次提交会包含什么？</label><textarea class="git-thought" id="prediction" maxlength="4000" placeholder="写出文件名、版本以及你打算交付的变化。">${esc(p.prediction)}</textarea><label class="git-label" for="explanation">看过真实结果后，为什么是这一版？</label><textarea class="git-thought" id="explanation" maxlength="4000" placeholder="例如：暂存后我又改了README，因此工作区比暂存区多了一句……">${esc(p.explanation)}</textarea><p class="page-note">文字随草稿保存。写了说明不等于理解已被认证；可用自己的实际diff支持判断。</p></section>`;}
  function workbench(p){const index=lesson.steps.findIndex(x=>x.id===p.stage),next=lesson.steps[index+1];return (p.read_error?`<div class="git-boundary"><strong>当前文件读取未完成</strong><p>${esc(p.read_error.message||"保留原文件，请检查实际目录后重新读取。")}</p></div>`:"")+projectBar(p)+teaching(p)+requirement(p)+fileWorkspace(p)+facts(p)+`<div id="task-result">${resultHTML(p.last_result)}</div>`+(p.validation&&p.validation.id!==p.last_result?.id?`<details class="panel"><summary>上次交付检查的完整证据 · ${esc(currentStatus(p))}</summary>${resultHTML(p.validation)}</details>`:"")+thoughts(p)+`<section class="git-help"><h3>卡住时，再多看一点线索</h3><div class="actions"><button class="secondary" data-help="1">提示1 · 看哪里</button><button class="secondary" data-help="2">提示2 · 怎样组织</button><button class="quiet" data-help="3">完整参考顺序</button></div><p>${p.answer_viewed?"本项目看过完整参考":p.help_level?`本项目用到提示${p.help_level}`:"本项目尚未调用提示"}。帮助不会改写文件、执行命令或清除失败记录。</p>${helpText?`<div class="git-help-content">${esc(helpText)}</div>`:""}</section><div class="git-next"><p>切换步骤只移动学习位置。提交、帮助与验收各自保留。</p><div class="actions">${next?`<button class="primary" id="next-step" data-next="${esc(next.id)}">下一步：${esc(next.title)} →</button>`:'<button class="primary" id="show-history">查看操作与证据</button>'}</div></div>`;}
  function historyHTML(){return `<div class="page-heading"><div class="eyebrow">真实仓库 · 每次操作</div><h1>我的操作与证据</h1><p class="lead">每条记录对应当时文件、暂存区与提交。旧结果保留，不能代替当前状态。</p></div><div class="git-history">${[...state.history].reverse().map(a=>`<button data-attempt="${esc(a.id)}"><strong>${esc(actionNames[a.action]||a.action)} · ${esc(statusNames[a.status]||a.status)}</strong><small>${esc(time(a.created_at))} · ${esc(state.projects[a.project_id]?.title||a.project_id||"")}${a.stale?" · 旧版本记录":""}</small><p>${esc(a.message||"")}</p></button>`).join("")||'<div class="git-empty">还没有真实操作记录。先创建独立项目，逐步完成。</div>'}</div>`;}
  function bindMain(){
    $("#prepare-project")?.addEventListener("click",()=>mutate("/api/git/prepare"));$("#continue-project")?.addEventListener("click",()=>go(project().stage));
    $("#project-select")?.addEventListener("change",e=>switchProject(e.target.value));
    ["#new-project","#transfer-project"].forEach(id=>$(id)?.addEventListener("click",()=>mutate("/api/git/new-task")));
    $$('[data-action]',$("#main")).forEach(b=>b.onclick=()=>perform(b.dataset.action));
    $$('[data-help]',$("#main")).forEach(b=>b.onclick=()=>mutate("/api/git/help",{project_id:project().id,level:Number(b.dataset.help)}));
    $("#file-select")?.addEventListener("change",e=>switchFile(e.target.value));
    $("#git-editor")?.addEventListener("input",e=>{const p=project();if((p.editable_files||[]).includes(p.selected_file))patchProject({files:{[p.selected_file]:e.target.value}});});
    $("#git-editor")?.addEventListener("keydown",e=>{if(e.key==="Tab"&&!e.target.readOnly&&!blocked()){e.preventDefault();const t=e.target,start=t.selectionStart;t.setRangeText("    ",start,t.selectionEnd,"end");patchProject({files:{[project().selected_file]:t.value}});}});
    for(const key of ["prediction","explanation","commit_message"]){const id=key==="commit_message"?"commit-message":key;$("#"+id)?.addEventListener("input",e=>patchProject({[key]:e.target.value}));}
    $$('[data-select-file]',$("#main")).forEach(e=>e.onchange=()=>{const id=project().id,set=selections.get(id)||new Set();e.checked?set.add(e.dataset.selectFile):set.delete(e.dataset.selectFile);selections.set(id,set);$("#selected-count").textContent=`已勾选 ${set.size} 个文件。`;});
    $("#save-files")?.addEventListener("click",()=>saveNow().then(()=>toast("当前文件与说明已保存；Git暂存区没有自动改变。")).catch(showError));
    $("#download-file")?.addEventListener("click",()=>CareerGym.download(project().files[project().selected_file],project().selected_file.split("/").pop(),"text/plain;charset=utf-8"));
    $("#next-step")?.addEventListener("click",e=>go(e.currentTarget.dataset.next));$("#show-history")?.addEventListener("click",()=>go("history"));
    $$('[data-attempt]',$("#main")).forEach(b=>b.onclick=async()=>{try{const data=await runtime.request("/api/git/attempt?id="+encodeURIComponent(b.dataset.attempt));dialog("本次真实操作记录",resultHTML(data.attempt||data));}catch(e){showError(e);}});
  }
  function render(){if(!state)return;nav();const p=project();$("#main").innerHTML=state.stage==="history"?historyHTML():state.stage==="welcome"||!p?welcome():workbench(p);bindMain();updateStatus();}
  async function boot(){try{const data=await runtime.bootstrap();validateCourseState(data.state);state=data.state;lesson=data.lesson||{};environment=data.environment||{};version=data.version||"";render();const saved=runtime.storage.read("draft");if(saved?.dirty)offerRecovery(saved);else cache();}catch(e){$("#main").innerHTML='<div class="page-heading"><h1>Git工作台暂时没有打开</h1><p class="lead">原文件与记录保留。可以重新连接，或回到其他课程。</p></div>';showError(e);}}
  $("#close-dialog").onclick=()=>$("#detail-dialog").close();
  $("#environment-button").onclick=()=>dialog("实际Git与Python环境",`<div class="git-env"><p>程序版本：${esc(version)}</p><pre>${esc(JSON.stringify(environment,null,2))}</pre><p>Git缺失或不可用属于环境问题，实作保持未完成。</p></div>`);
  $("#export-state").onclick=async()=>{try{await saveNow();const data=await runtime.request("/api/git/export");CareerGym.download(data,"CareerGym_Git_学习记录.json");}catch(e){showError(e);}};
  $(".course-home").onclick=e=>{e.preventDefault();if(state)go("welcome");};
  runtime.bindBackupBrowser();
  runtime.bindNavigation({save:saveNow,isBlocked:blocked,isDirty:dirty,onError:showError,onBlocked:()=>toast("先核对当前操作或恢复草稿，再切换课程。")});
  if(typeof CareerGymFeedback!=="undefined")CareerGymFeedback.attach(runtime,()=>({course:"git",label:step().title||"Git学习起点",context:{stage:state?.stage||"loading",...(project()?{project_id:project().id,draft_version:project().revision}:{}),...(state?{revision:state.revision}:{}),...(project()?.last_result?.id?{attempt_id:project().last_result.id}:{})}}));
  window.addEventListener("beforeunload",e=>{try{cache();}catch(_){}if(dirty()||busy||transitioning||unknown){e.preventDefault();e.returnValue="";}});
  document.addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="s"){e.preventDefault();saveNow().then(()=>toast("草稿已保存，暂存与提交仍由你明确发起。")).catch(showError);}});
  boot();
})();
