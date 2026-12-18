"use strict";
// Voluntary local reports. They never change course or assessment state.
(() => {
  const clone=x=>JSON.parse(JSON.stringify(x));
  const names={python:"Python 文件练习",sql:"SQL 三表查询",docker:"Docker 故障实验",git:"Git 版本交付",rules:"规则与批次"};
  const categories={instruction:"不知道下一步做什么",operation:"找不到按钮或不会操作",concept:"不明白为什么",environment:"环境或程序出错",other:"其他反馈"};
  function attach(runtime,getContext){
    const open=document.querySelector("#feedback-open");
    if(!open)return;
    let model=null,saving=false,unknown=false;
    const panel=document.createElement("dialog");panel.className="feedback-dialog";panel.id="feedback-dialog";panel.setAttribute("aria-labelledby","feedback-title");
    panel.innerHTML='<div class="dialog-header"><h2 id="feedback-title">记录这一步的卡点</h2><button class="icon-button" id="feedback-close" aria-label="关闭卡点记录">×</button></div><div class="feedback-body"><p>记下实际遇到的困难，之后可以据此修改讲解。记录只保存到本机，不改变练习结果。</p><p class="feedback-context" id="feedback-context"></p><div class="feedback-status" id="feedback-status" role="status"></div><form class="feedback-form" id="feedback-form"><label>卡在哪里？<select id="feedback-category"><option value="instruction">不知道下一步做什么</option><option value="operation">找不到按钮或不会操作</option><option value="concept">不明白为什么</option><option value="environment">环境或程序出错</option><option value="other">其他反馈</option></select></label><label>具体发生了什么？<textarea id="feedback-observed" maxlength="4000" placeholder="例如：要求我修改某一行，但我没找到在哪里输入。"></textarea></label><details><summary>补充原本想做的事和希望得到的说明（可选）</summary><label>我原本想完成什么？<textarea id="feedback-expected" maxlength="4000"></textarea></label><label>我希望怎样说明？<textarea id="feedback-question" maxlength="4000"></textarea></label></details><label>这条记录来自<select id="feedback-reporter"><option value="learner">我的实际学习体验</option><option value="developer">开发检查</option></select></label><div class="actions"><button type="submit" class="primary" id="feedback-submit">保存这条卡点</button><button type="button" class="secondary" id="feedback-reconcile" hidden>核对这条记录是否已保存</button><button type="button" class="quiet" id="feedback-draft-download">下载当前记录草稿</button></div></form><div class="actions"><button class="secondary" id="feedback-list">查看本课记录</button><button class="quiet" id="feedback-export">下载本课反馈</button><button class="quiet" id="feedback-new">记录当前步骤的新卡点</button></div><div id="feedback-records"></div></div>';
    document.body.append(panel);
    const q=s=>panel.querySelector(s),message=t=>{q("#feedback-status").textContent=t;};
    function uuid(){return crypto.randomUUID();}
    function capture(){
      const c=getContext();if(!c||!names[c.course]||!runtime.workspace)throw Error("请先打开一个已连接的课程，再记录具体步骤。");
      const context={};for(const key of ["stage","task_id","project_id","revision","draft_version","attempt_id"]){if(c.context?.[key]!==undefined&&c.context[key]!==null)context[key]=c.context[key];}
      return {course:c.course,label:c.label||names[c.course],context,category:"instruction",expected_action:"",observed:"",question:"",reported_by:"learner",client_event_id:uuid(),at:new Date().toISOString(),dirty:true,unknown:false};
    }
    function persist(){if(model)runtime.storage.write("feedback-draft",model);}
    function fill(){
      q("#feedback-context").textContent=`记录位置：${names[model.course]} · ${model.label}。这里记录打开面板时的步骤。`;
      q("#feedback-category").value=model.category;q("#feedback-observed").value=model.observed;q("#feedback-expected").value=model.expected_action;q("#feedback-question").value=model.question;q("#feedback-reporter").value=model.reported_by;
      unknown=!!model.unknown;lock();
    }
    function collect(){
      model.category=q("#feedback-category").value;model.observed=q("#feedback-observed").value;model.expected_action=q("#feedback-expected").value;model.question=q("#feedback-question").value;model.reported_by=q("#feedback-reporter").value;
    }
    function lock(){
      for(const e of panel.querySelectorAll("#feedback-form textarea,#feedback-form select"))e.disabled=saving||unknown;
      q("#feedback-submit").disabled=saving||unknown;q("#feedback-new").disabled=saving||unknown;q("#feedback-reconcile").hidden=!unknown;q("#feedback-reconcile").disabled=saving;
    }
    function payload(){const p={};for(const k of ["course","context","category","expected_action","observed","question","reported_by","client_event_id"])p[k]=clone(model[k]);return p;}
    function entryValid(e){
      if(!e||e.client_event_id!==model.client_event_id||e.course!==model.course||e.source!=="self_report"||typeof e.id!=="string")return false;
      if(e.category!==model.category||e.reported_by!==model.reported_by||!e.context)return false;
      if(Object.keys(e.context).length!==Object.keys(model.context).length||Object.keys(model.context).some(k=>e.context[k]!==model.context[k]))return false;
      for(const key of ["observed","expected_action","question"])if(typeof e[key]!=="string"||(!e.redactions_applied&&e[key]!==model[key]))return false;
      return true;
    }
    function finish(e){
      if(!entryValid(e))throw Error("返回的记录不完整，尚未确认保存。");
      // Keep the submitted text visible; a new report is an explicit action.
      unknown=false;model.unknown=false;model.saved_id=e.id;model.dirty=false;persist();runtime.storage.consume("feedback-draft",model);lock();q("#feedback-submit").disabled=true;
      message("这条卡点已保存，练习结果保持原样。可以关闭面板继续学习。");
    }
    open.onclick=()=>{try{
      const saved=runtime.storage.read("feedback-draft");
      model=saved||capture();fill();message(unknown?"上次没有收到完整确认。先核对是否已经保存，不会自动重复提交。":model.saved_id?"这是上次已保存的卡点，可查看记录或记录当前步骤的新卡点。":"");
      if(model.saved_id)q("#feedback-submit").disabled=true;
      if(!panel.open)panel.showModal();
    }catch(e){message(e.message);if(!panel.open)panel.showModal();}};
    q("#feedback-close").onclick=()=>panel.close();
    q("#feedback-form").addEventListener("input",()=>{if(saving||unknown||!model)return;collect();delete model.saved_id;model.client_event_id=uuid();model.dirty=true;model.at=new Date().toISOString();q("#feedback-submit").disabled=false;try{persist();message("");}catch(e){message(e.message);}});
    q("#feedback-form").onsubmit=async event=>{event.preventDefault();if(saving||unknown||!model||model.saved_id)return;collect();if(![model.observed,model.expected_action,model.question].some(s=>s.trim())){message("请至少写一句实际遇到的情况，再保存。");return;}saving=true;lock();try{persist();}catch(e){saving=false;lock();message(e.message);return;}
      try{const result=await runtime.request("/api/feedback",payload());finish(result.entry);}
      catch(e){
        // A transport failure or invalid success response can follow a commit.
        if(!e.status||e.status>=500){unknown=true;model.unknown=true;try{persist();}catch(_){}message(e.message+" 请核对记录是否已保存。");}
        else message(e.message);
      }finally{saving=false;lock();if(model.saved_id)q("#feedback-submit").disabled=true;}
    };
    q("#feedback-reconcile").onclick=async()=>{if(!model||saving)return;saving=true;lock();try{const data=await runtime.request("/api/feedback?course="+model.course);if(!Array.isArray(data.entries)||!Number.isInteger(data.unreadable_count)||data.unreadable_count<0)throw Error("没有读取到完整记录，尚未确认结果。");const found=data.entries.find(e=>e.client_event_id===model.client_event_id);if(found)finish(found);else if(data.unreadable_count){message("存在无法读取的反馈记录，不能确认这条是否保存。请先下载当前草稿并保留原文件。");}else{unknown=false;model.unknown=false;persist();message("当前记录中没有这条卡点。可明确点击保存，程序会沿用同一个记录编号，避免重复。");}}catch(e){message(e.message);}finally{saving=false;lock();if(model?.saved_id)q("#feedback-submit").disabled=true;}};
    q("#feedback-draft-download").onclick=()=>{if(!model)return;collect();CareerGym.download(model,"CareerGym_卡点草稿.json");};
    q("#feedback-new").onclick=()=>{if(saving||unknown)return;try{if(model&&!model.saved_id&&[model.observed,model.expected_action,model.question].some(s=>s.trim()))runtime.storage.backup("未提交的卡点",model);if(model)runtime.storage.consume("feedback-draft",model);model=capture();persist();fill();message("");q("#feedback-records").replaceChildren();}catch(e){message(e.message);}};
    q("#feedback-list").onclick=async()=>{try{const course=model?.course||getContext()?.course;const data=await runtime.request("/api/feedback?course="+course);if(!Array.isArray(data.entries))throw Error("没有收到完整反馈列表。");const host=q("#feedback-records");host.replaceChildren();if(!data.entries.length){const p=document.createElement("p");p.textContent="本课还没有已保存的反馈。";host.append(p);}for(const e of [...data.entries].reverse()){const box=document.createElement("section");box.className="feedback-record";const title=document.createElement("strong");title.textContent=categories[e.category]||"反馈";const meta=document.createElement("small");meta.textContent=`${e.created_at} · ${e.reported_by==="developer"?"开发检查":"学习体验（自报）"} · ${e.context.stage||"课程"}`;box.append(title,document.createElement("br"),meta);for(const [key,label]of [["expected_action","原本想做"],["observed","实际情况"],["question","希望说明"]]){if(e[key]){const p=document.createElement("p");p.textContent=label+"："+e[key];box.append(p);}}host.append(box);}if(data.unreadable_count)message("有部分记录暂时无法读取，原文件仍保留。");}catch(e){message(e.message);}};
    q("#feedback-export").onclick=async()=>{try{const course=model?.course||getContext()?.course;const data=await runtime.request("/api/feedback/export?course="+course);if(!Array.isArray(data.entries))throw Error("没有收到完整导出内容。");CareerGym.download(data,"CareerGym_"+course+"_试用反馈.json");message("已下载本课反馈；实际学习体验与开发检查分别标注。");}catch(e){message(e.message);}};
  }
  globalThis.CareerGymFeedback=Object.freeze({attach});
})();
