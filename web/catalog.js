"use strict";
// Scope is read-only. Course engines continue to own execution and assessment.
(() => {
  const escape = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  function dependencyClosure(stages, target, route = "", selected = {}) {
    const nodes = new Map(stages.map(s => [s.id,s])), active = new Set(), done = new Set(), order = [], edges = [];
    function visit(id) {
      if(active.has(id)) throw Error("阶段前置形成循环，请先核对原规划。");
      if(done.has(id)) return;
      const node=nodes.get(id);if(!node)throw Error("缺少前置阶段，不能省略后继续显示。");
      active.add(id);
      const parents=node.requires.map(id=>({id,reason:"共同前置"}));
      for(const [branch,ids] of Object.entries(node.conditional_requirements || {})){
        const on = node.id === "S43" ? branch === route : (selected[node.id]||[]).includes(branch);
        if(on)parents.push(...ids.map(id=>({id,reason:branch})));
      }
      for(const parent of parents){edges.push({stage_id:id,requires_id:parent.id,reason:parent.reason});visit(parent.id);}
      active.delete(id);done.add(id);order.push(id);
    }
    visit(target);return {stage_ids:order,edges};
  }
  function filterItems(data, kind, {route="", includeConditional=true, query=""}={}) {
    const selection=data.routes.find(r=>r.id===route), needle=query.trim().toLocaleLowerCase();
    const allowed=new Set(selection?[...selection.core_domains,...(includeConditional?Object.keys(selection.conditional_domains):[])]:data.domains.map(d=>d.id));
    const closure=new Set(selection?selection.delivery_closure.stage_ids:[]);
    return data[kind].filter(item=>{
      const ids=kind==="domains"?[item.id]:kind==="stages"?item.domains:[item.target_domain];
      if(selection&&!ids.some(id=>allowed.has(id))&&!(kind==="stages"&&closure.has(item.id)))return false;
      if(!needle)return true;
      if(kind==="requirements"&&/^q\d{3}$/i.test(needle))return item.old_id.toLowerCase()===needle;
      if(kind==="stages"&&/^s\d{2}$/i.test(needle))return item.id.toLowerCase()===needle;
      if(kind==="domains"&&/^d\d{2}$/i.test(needle))return item.id.toLowerCase()===needle;
      return JSON.stringify(item).toLocaleLowerCase().includes(needle);
    });
  }
  globalThis.CareerGymCatalog=Object.freeze({dependencyClosure,filterItems});
  if(typeof document==="undefined")return;
  const $=id=>document.getElementById(id);
  let data=null, view="domains", selectedConditions={}, detailReturn=null;
  const unit=id=>data.units.find(u=>u.id===id), stage=id=>data.stages.find(s=>s.id===id), domain=id=>data.domains.find(d=>d.id===id), requirement=id=>data.requirements.find(r=>r.old_id===id);
  const currentRoute=()=>data.routes.find(r=>r.id===$("route-select").value);
  const list=values=>`<ul>${(values||[]).map(v=>`<li>${escape(v)}</li>`).join("")}</ul>`;
  const section=(title,html)=>`<section class="detail-section"><h3>${escape(title)}</h3>${html}</section>`;
  function status(item){return item.implementation?.status||"完整原要求尚未逐条验收";}
  function stageButtons(ids){return `<div class="dependency-list">${ids.map(id=>`<button type="button" data-stage="${escape(id)}">${escape(id)} · ${escape(stage(id)?.name||id)}</button>`).join("")||"<span>无需其他阶段。</span>"}</div>`;}
  function unitLinks(ids){return ids.map(id=>{const u=unit(id);return u?`<a class="inline-link" href="${escape(u.href)}">打开 ${escape(u.title)} ↗</a>`:"";}).join("");}
  function unitSources(u){return `<p class="unit-sources">明确来源：${u.source_requirement_ids.map(id=>`<button type="button" class="source-button" data-requirement="${escape(id)}" aria-label="查看 ${escape(id)} 原要求及当前覆盖">${escape(id)}</button>`).join(" ")}<span>局部覆盖</span></p>`;}
  function variantsHTML(u){return u.task_variants?.length?`<details class="unit-variants"><summary>主任务、迁移与追加约束</summary>${list(u.task_variants.map(v=>v.title))}</details>`:"";}
  function requirementCoverageHTML(r){
    const coverage=r.implementation;
    return `<p class="detail-note detail-warning">${escape(coverage.status)}。${escape(coverage.mapping_note)} 整条要求的完成状态仍为未完成。</p>${coverage.related_unit_ids.length?section("明确关联的局部单元",coverage.related_unit_ids.map(id=>{const u=unit(id);return `<div class="coverage-unit"><h4>${escape(u.title)} · ${escape(u.id)}</h4><p>${escape(u.operation)}</p><p><strong>证据：</strong>${escape(u.evidence)}</p><p>${escape(u.engineering)}；${escape(u.human_validation)}。</p><p>${escape(u.boundary)}</p>${variantsHTML(u)}${unitLinks([id])}</div>`;}).join("")):""}`;
  }
  function routeRole(item,kind){
    const route=currentRoute();if(!route)return "";
    const ids=kind==="domains"?[item.id]:kind==="stages"?item.domains:[item.target_domain];
    if(ids.some(id=>route.core_domains.includes(id)))return "核心领域中的候选能力";
    if(ids.some(id=>Object.hasOwn(route.conditional_domains,id)))return "条件领域 · 按所选作品需要进入";
    return kind==="stages"&&route.delivery_closure.stage_ids.includes(item.id)?"当前路线交付所需的前置阶段":"";
  }
  function renderUnits(){
    $("available-units").innerHTML=data.units.map(u=>`<article class="unit-card"><div class="unit-top"><span class="unit-kind">${escape(u.course)} · ${escape(u.id)}</span><span class="chip">${escape(u.implementation)}</span></div><h3>${escape(u.title)}</h3>${unitSources(u)}<p>${escape(u.operation)}</p><p><strong>实际证据：</strong>${escape(u.evidence)}</p><div class="unit-meta"><span class="chip${u.course==="docker"||u.course==="rules"?" pending":""}">${escape(u.engineering)}</span><span class="chip pending">${escape(u.human_validation)}</span></div><p class="boundary">${escape(u.boundary)}</p>${variantsHTML(u)}<a href="${escape(u.href)}" class="open-unit">打开工作台 <span aria-hidden="true">↗</span></a></article>`).join("");
    bindDetailLinks($("available-units"));
    $("available-units").setAttribute("aria-busy","false");
  }
  function renderRoute(){
    const route=currentRoute(),host=$("route-description");host.hidden=!route;
    if(!route)return;
    host.innerHTML=`<h3>${escape(route.name)} · 完整交付需要什么</h3><p>${escape(route.final_evidence)}</p><p>${escape(route.view_note)}</p><details><summary>查看从 S47 完整作品交接追溯的默认前置（${route.delivery_closure.stage_ids.length} 个阶段）</summary>${stageButtons(route.delivery_closure.stage_ids)}<p class="meta-line">这里包含目标本身，并按前置先后列出；是依赖关系，不是已排好的课表。只选 ${escape(route.name)} 分支，未合并其他四条路线。单个阶段详情可单独探索额外条件，不会变更选课或学习记录。</p></details><details><summary>哪些领域只在条件成立时加入？</summary>${Object.entries(route.conditional_domains).map(([id,reason])=>`<p><strong>${escape(id)} ${escape(domain(id).name)}</strong>：${escape(reason)}</p>`).join("")}</details>`;
    bindDetailLinks(host);
  }
  function renderResults(){
    if(!data)return;
    const items=filterItems(data,view,{route:$("route-select").value,includeConditional:$("include-conditional").checked,query:$("catalog-search").value});
    const names={domains:"领域",stages:"阶段",requirements:"原要求"},total=data[view].length;
    $("result-count").textContent=`显示 ${items.length} / ${total} 个${names[view]}；其他内容仍在完整范围中。`;
    const host=$("catalog-results");
    host.innerHTML=items.map(item=>{
      const id=view==="requirements"?item.old_id:item.id,title=view==="requirements"?item.original_title:item.name;
      const sub=view==="domains"?`${item.capability_stage_ids.length} 个候选阶段 · ${item.requirement_ids.length} 条原要求`:view==="stages"?`所属领域：${item.domains.map(id=>`${id} ${domain(id).name}`).join("、")}`:`${item.target_domain} · ${item.original_skill}`;
      const desc=view==="domains"?item.outcomes[0]:view==="stages"?(item.requires.length?`共同前置：${item.requires.join("、")}`:"共同前置：无；从本阶段所需操作开始。") : item.original_task;
      const short=desc.length>130?desc.slice(0,130)+"…":desc;
      return `<article class="map-card"><div class="map-card-head"><span class="scope-id">${escape(id)}</span><h3>${escape(title)}</h3></div><p>${escape(sub)}</p>${routeRole(item,view)?`<div class="route-role">${escape(routeRole(item,view))}</div>`:""}<p>${escape(short)}</p><div class="card-bottom"><span class="chip${status(item)==="待建设"?" pending":""}">${escape(status(item))}</span><button class="detail-button" data-kind="${view}" data-id="${escape(id)}" aria-label="查看 ${escape(id)} ${escape(title)}的完整详情">完整目标与验收 ↗</button></div></article>`;
    }).join("")||'<div class="empty"><h3>这个筛选下没有匹配内容</h3><p>可以换关键词，或清除筛选查看完整的 120 条原要求。</p></div>';
    host.querySelectorAll("[data-kind]").forEach(button=>button.onclick=()=>showDetail(button.dataset.kind,button.dataset.id,button));
    host.setAttribute("aria-busy","false");
    document.querySelectorAll("[data-view]").forEach(button=>button.setAttribute("aria-pressed",String(button.dataset.view===view)));
  }
  function requirementHTML(r){
    const keep=r.must_preserve;
    return `<p class="meta-line">${escape(r.old_id)} · ${escape(r.original_skill)} · 主登记 ${escape(r.target_domain)}</p>${requirementCoverageHTML(r)}${section("原始任务",`<p>${escape(r.original_task)}</p>`)}${section("必须交出的真实产物",list(keep.real_deliverables))}${section("必须保留的可观察行为与验收",list(keep.observable_behaviours_and_acceptance))}${section("换条件再做",`<p>${escape(keep.transfer_challenge)}</p><p><strong>追加约束：</strong>${escape(keep.additional_new_constraint)}</p>`)}${section("设计衔接与原先修来源",`<p>${escape(r.contract_issue_or_redesign_note)}</p><p>${escape(r.dependency_policy)}</p><p>原先修编号：${escape(r.original_prerequisite_ids.join("、")||"无")}。这些是来源记录，新版阶段前置另列。</p>`)}<p class="source-note">原设计基线状态：${escape(r.build_status)}。不把设计基线自动改写为最新完成或学习结果。</p>`;
  }
  function requirementDetails(ids){return ids.map(id=>{const r=requirement(id);return `<details class="requirement-summary"><summary>${escape(r.old_id)} · ${escape(r.original_title)}</summary>${requirementHTML(r)}</details>`;}).join("");}
  function domainCoreHTML(d){return `${section("需要形成的能力",list(d.outcomes))}${section("真实交付物",list(d.deliverables))}${section("验收依据",list(d.acceptance))}${section("这些做法不能代替实作",list(d.counterexamples))}${section("先修与跨领域衔接",list([...d.prerequisites,...d.cross_dependencies]))}`;}
  function domainHTML(d){return `<p class="detail-note">${escape(status(d))}。整个领域尚未完整实现或验收；相关单元不自动覆盖该领域所有要求。</p>${unitLinks(d.implementation.unit_ids)}${section("候选能力阶段",stageButtons(d.capability_stage_ids))}${domainCoreHTML(d)}${section(`${d.requirement_ids.length} 条原要求全文`,requirementDetails(d.requirement_ids))}`;}
  function closureHTML(s){
    const closure=dependencyClosure(data.stages,s.id,$("route-select").value,selectedConditions);
    return `${stageButtons(closure.stage_ids)}<p class="meta-line">包含当前阶段。只加入下方已选条件；未选择路线时，S43 仅展开共同前置。</p><details><summary>逐条查看为什么需要这些前置</summary><ul>${closure.edges.map(e=>`<li>${escape(e.stage_id)} 需要 ${escape(e.requires_id)}：${escape(data.condition_names[e.reason]||e.reason)}</li>`).join("")||"<li>本阶段没有共同前置。</li>"}</ul></details>`;
  }
  function stageHTML(s){
    const conditional=Object.entries(s.conditional_requirements||{});
    const conditionHTML=conditional.length?conditional.map(([key,ids])=>`<div class="condition-row">${s.id==="S43"?`<strong>${escape(data.condition_names[key]||key)}</strong>${key===$("route-select").value?' <span class="chip">当前路线</span>':''}`:`<label><input type="checkbox" data-condition="${escape(key)}" data-condition-stage="${escape(s.id)}" ${(selectedConditions[s.id]||[]).includes(key)?"checked":""}> ${escape(data.condition_names[key]||key)}</label>`}<p>条件成立时加入：${ids.map(id=>`${escape(id)} ${escape(stage(id).name)}`).join("、")}</p></div>`).join(""):"<p>本阶段没有另列条件分支。</p>";
    return `<p class="detail-note">${escape(status(s))}；这是候选能力阶段，不是已经完成的一节课，也不判断个人掌握。</p>${unitLinks(s.implementation.unit_ids)}${section("共同前置",stageButtons(s.requires))}${section("进入这个阶段前，需要走过哪些能力",`<div id="detail-closure">${closureHTML(s)}</div>`)}${section("只在相应条件下加入",conditionHTML+(s.id==="S43"?'<p class="meta-line">关闭详情后，在地图上选择一条路线；不同路线的要求不会自动合并。</p>':""))}${section("为什么这样安排",`<p>${escape(s.note)}</p>`)}${s.domains.map(id=>`<details class="requirement-summary"><summary>所属领域 ${escape(id)} ${escape(domain(id).name)}：完整目标与验收</summary>${domainCoreHTML(domain(id))}</details>`).join("")}${section("所属领域的原要求",`<p class="meta-line">${escape(s.requirement_mapping_note)}</p>${requirementDetails(s.domain_requirement_ids)}`)}`;
  }
  function bindDetailLinks(host){
    host.querySelectorAll("[data-stage]").forEach(button=>button.onclick=()=>showDetail("stages",button.dataset.stage,button));
    host.querySelectorAll("[data-requirement]").forEach(button=>button.onclick=()=>showDetail("requirements",button.dataset.requirement,button));
  }
  function showDetail(kind,id,opener){
    const item=kind==="domains"?domain(id):kind==="stages"?stage(id):requirement(id);if(!item)return;
    if(!$("catalog-detail").open)detailReturn=opener;
    $("detail-title").textContent=`${id} · ${kind==="requirements"?item.original_title:item.name}`;
    $("detail-content").innerHTML=kind==="domains"?domainHTML(item):kind==="stages"?stageHTML(item):requirementHTML(item);
    bindDetailLinks($("detail-content"));
    $("detail-content").querySelectorAll("[data-condition]").forEach(input=>input.onchange=()=>{
      const values=new Set(selectedConditions[input.dataset.conditionStage]||[]);if(input.checked)values.add(input.dataset.condition);else values.delete(input.dataset.condition);selectedConditions[input.dataset.conditionStage]=[...values];
      $("detail-closure").innerHTML=closureHTML(item);bindDetailLinks($("detail-closure"));
    });
    if(!$("catalog-detail").open)$("catalog-detail").showModal();
    $("catalog-detail").scrollTop=0;$("close-detail").focus();
  }
  async function load(){
    $("catalog-notice").hidden=true;
    try{
      const response=await fetch("/api/catalog",{cache:"no-store"});if(!response.ok)throw Error(`课程地图暂时无法读取（${response.status}）。原学习记录没有被修改。`);
      const value=await response.json();
      if(value.schema_version!==1||!Array.isArray(value.units)||["domains","stages","requirements","routes"].some(k=>!Array.isArray(value[k])||value[k].length!==value.counts?.[k]))throw Error("课程范围数据不完整，尚未显示为可用地图。");
      data=value;
      $("route-select").innerHTML='<option value="">所有路线与完整范围</option>'+data.routes.map(r=>`<option value="${escape(r.id)}">${escape(r.name)}</option>`).join("");
      renderUnits();renderRoute();renderResults();
    }catch(e){$("catalog-notice").hidden=false;$("catalog-notice").textContent=e.message;const retry=document.createElement("button");retry.textContent="重新读取";retry.className="quiet";retry.onclick=load;$("catalog-notice").append(retry);$("available-units").setAttribute("aria-busy","false");$("catalog-results").setAttribute("aria-busy","false");}
  }
  $("catalog-search").addEventListener("input",renderResults);
  $("route-select").addEventListener("change",()=>{selectedConditions={};renderRoute();renderResults();});
  $("include-conditional").addEventListener("change",renderResults);
  $("reset-filters").onclick=()=>{$("catalog-search").value="";$("route-select").value="";$("include-conditional").checked=true;selectedConditions={};renderRoute();renderResults();};
  document.querySelectorAll("[data-view]").forEach(button=>button.onclick=()=>{view=button.dataset.view;renderResults();});
  $("close-detail").onclick=()=>$("catalog-detail").close();
  $("catalog-detail").addEventListener("close",()=>{if(detailReturn?.isConnected)detailReturn.focus();});
  load();
})();
