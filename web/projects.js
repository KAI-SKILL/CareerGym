(function () {
  'use strict';

  const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const list = value => Array.isArray(value) ? value.filter(x => typeof x === 'string' && x.trim()) : [];
  const slug = value => typeof value === 'string' && /^[a-z0-9][a-z0-9-]{0,79}$/.test(value);
  function safePath(value) {
    return typeof value === 'string' && value.length > 0 && value.length < 400 &&
      !/[\\\x00-\x1f:]/.test(value) && !value.startsWith('/') &&
      value.split('/').every(part => part && part !== '.' && part !== '..');
  }
  function safeURL(value) {
    if (typeof value !== 'string') return null;
    try { const parsed = new URL(value); return ['https:', 'http:'].includes(parsed.protocol) && !parsed.username && !parsed.password ? parsed.href : null; }
    catch (_) { return null; }
  }
  const ul = values => `<ul>${list(values).map(x => `<li>${esc(x)}</li>`).join('')}</ul>`;
  const tags = values => `<div class="tags">${list(values).map(x => `<span class="tag">${esc(x)}</span>`).join('')}</div>`;

  function validateIndex(value) {
    if (!value || value.schema_version !== 1 || !Array.isArray(value.projects) || !value.projects.length) throw Error('项目目录没有完整返回，请重试；不会把空目录当成已完成。');
    const ids = new Set();
    value.projects.forEach(project => {
      if (!project || !slug(project.id) || typeof project.title !== 'string' || !project.title.trim() || ids.has(project.id)) throw Error('项目目录格式不完整或编号重复。');
      ids.add(project.id);
    });
    return value;
  }
  function validateGuide(value, id) {
    if (!value || value.schema_version !== 1 || value.id !== id || typeof value.title !== 'string' || !Array.isArray(value.phases) || !value.phases.length) throw Error('项目手册身份或步骤不完整，未显示其他项目的材料。');
    for (const field of ['role_targets','prerequisites','provider_supplied','learner_work','deliverables']) {
      if (!Array.isArray(value[field]) || value[field].some(item=>typeof item!=='string')) throw Error('项目手册缺少前置、提供内容或交付说明。');
    }
    if (!value.independent_change || value.independent_change.answer_provided!==false || !Array.isArray(value.independent_change.acceptance) || !Array.isArray(value.independent_change.evidence) || !value.cv || !Array.isArray(value.cv.safe_after_independent_work) || !Array.isArray(value.cv.must_not_claim)) throw Error('手册缺少独立变更或简历贡献边界。');
    const ids = new Set();
    value.phases.forEach(phase => {
      if (!phase || !slug(phase.id) || ids.has(phase.id) || typeof phase.title !== 'string' || !phase.title.trim() || typeof phase.working_directory !== 'string' || !phase.commands || !Array.isArray(phase.commands.powershell) || !Array.isArray(phase.commands.posix)) throw Error('项目步骤缺少编号、工作目录或平台命令。');
      if (!Array.isArray(phase.copy_files) || phase.copy_files.some(path => !safePath(path))) throw Error('手册文件路径不属于可预览的项目材料。');
      for (const field of ['expected','evidence','learn']) if (!Array.isArray(phase[field]) || phase[field].some(item=>typeof item!=='string')) throw Error('步骤缺少预期现象、证据或学习说明。');
      if (!Array.isArray(phase.troubleshooting) || phase.troubleshooting.some(item=>!item || typeof item.symptom!=='string' || typeof item.fix!=='string')) throw Error('步骤排错说明不完整。');
      for (const shell of ['powershell', 'posix']) if (phase.commands[shell].some(command => typeof command !== 'string')) throw Error('手册命令格式不完整。');
      ids.add(phase.id);
    });
    return value;
  }
  function projectFiles(guide) {
    return [...new Set(guide.phases.flatMap(phase => phase.copy_files))].sort((a,b) => a.localeCompare(b));
  }
  function fileList(files, className='file-list') {
    if (!files.length) return '<p class="small-note">这一步不复制参考文件，按本步说明检查或操作。</p>';
    return `<ul class="${className}">${files.map(path => `<li><button class="file-link" data-action="file" data-path="${esc(path)}">${esc(path)}<span>查看完整内容 ↗</span></button></li>`).join('')}</ul>`;
  }
  function commandHTML(command, index, shell) {
    return `<div class="command-card"><div class="command-top"><span>${shell === 'powershell' ? 'PowerShell' : 'macOS / Linux 终端'} · 命令 ${index + 1}</span><button data-action="copy-command" data-command-index="${index}" aria-label="复制第 ${index + 1} 条命令">复制命令</button></div><pre>${esc(command)}</pre></div>`;
  }
  function phaseHTML(phase, index, total, shell) {
    const commands = phase.commands[shell];
    const fixes = Array.isArray(phase.troubleshooting) ? phase.troubleshooting.filter(x => x && typeof x.symptom === 'string' && typeof x.fix === 'string') : [];
    return `<article class="phase-panel" aria-labelledby="phase-heading"><p class="phase-label">第 ${index + 1} 步 / 共 ${total} 步 · ${esc(phase.id)}</p><h2 id="phase-heading" tabindex="-1">${esc(phase.title)}</h2><p class="phase-purpose">${esc(phase.why || '')}</p><div class="where"><strong>在哪个目录做</strong><code>${esc(phase.working_directory)}</code></div><section class="phase-block"><h3><span class="ordinal">1</span>本步要用的材料</h3><p class="hint">文件名均相对于项目根目录。可以先查看源码，再按下面的命令逐步构建。</p>${fileList(phase.copy_files)}</section><section class="phase-block"><h3><span class="ordinal">2</span>在终端逐条执行</h3><p class="hint">先确认终端所在目录。每条命令结束后看输出，再继续；这里的复制按钮不会执行命令。</p>${commands.length ? commands.map((command,i) => commandHTML(command,i,shell)).join('') : '<p class="pending">这一步没有终端命令，请完成上面的阅读或判断，并保存下面要求的证据。</p>'}</section><div class="expect-grid"><section class="expect-card"><h3><span aria-hidden="true">↳</span> 应该看到什么</h3>${ul(phase.expected)}</section><section class="expect-card evidence"><h3>这一轮保存什么证据</h3>${ul(phase.evidence)}</section></div>${fixes.length ? `<section class="troubleshooting"><h3>没有得到这个结果，怎么查</h3>${fixes.map(item => `<details><summary>${esc(item.symptom)}</summary><p>${esc(item.fix)}</p></details>`).join('')}</section>` : ''}${list(phase.learn).length ? `<section class="learn-note"><h3>做完这一步，再解释这些问题</h3>${ul(phase.learn)}</section>` : ''}<div class="phase-buttons"><button class="secondary" data-action="previous" ${index === 0 ? 'disabled' : ''}>← 上一步</button><button class="primary" data-action="next" ${index === total - 1 ? 'disabled' : ''}>下一步：继续阅读 →</button></div><p class="reading-only">当前是阅读位置。执行、测试、修改与交付证据要在本机保存；打开下一步不会把本步标成完成。</p></article>`;
  }
  function overviewHTML(guide) {
    return `<section class="project-overview"><p class="eyebrow">${esc(guide.id)} · 独立项目文件夹</p><h2>${esc(guide.title)}</h2><p class="subline">${esc(guide.title_en || '')}</p><p class="overview-goal">${esc(guide.goal || '')}</p>${tags(guide.role_targets)}<details><summary>先看前置、提供内容与需要自己做的部分</summary><div class="overview-grid"><div><h3>开始前准备</h3>${ul(guide.prerequisites)}</div><div><h3>课程已提供</h3>${ul(guide.provider_supplied)}</div><div><h3>需要你实际完成</h3>${ul(guide.learner_work)}</div><div><h3>最终交付物</h3>${ul(guide.deliverables)}</div></div></details><div class="delivery-strip"><span>创建文件夹</span><span>逐步构建</span><span>运行与查错</span><span>独立变更</span><span>验收与GitHub交付</span></div></section>`;
  }
  function handoffHTML(guide) {
    const change = guide.independent_change || {}, cv = guide.cv || {};
    return `<section class="handoff-panel"><p class="eyebrow">从参考流程走向自己的作品</p><h2>完成流程以后，独立改一项需求</h2><h3>${esc(change.title || '独立变更任务')}</h3><p>${esc(change.brief || '请按项目交付标准定义并实现一个可检查的变化。')}</p><p class="small-note">参考程序与手册由课程提供。这项变更需要你自己实现、测试和解释；材料复制记录不等于独立完成记录。</p><details><summary>独立变更的验收要求</summary>${ul(change.acceptance)}</details><details><summary>交付时带上这些证据</summary>${ul(change.evidence)}</details><details><summary>简历怎样如实写</summary><p>完成独立修改并取得自己的验收记录后，再按实际情况填写或改写下面的英文描述。不要把提供的代码、演示数据或参考结果当成本人已实现的工作经历。</p><ul class="resume-lines">${list(cv.safe_after_independent_work).map(line => `<li>${esc(line)}</li>`).join('')}</ul><div class="cv-boundary"><strong>不能直接写成已有成果</strong>${ul(cv.must_not_claim)}</div></details><p class="small-note" style="margin-top:20px">上传前还要检查依赖、敏感信息、README复现步骤与实际测试记录。</p><a class="primary" href="/portfolio-publish.html">打开GitHub与项目交付手册 ↗</a></section>`;
  }
  function marketHTML(market) {
    if (!market || typeof market !== 'object') return '';
    const roles = Array.isArray(market.roles) ? market.roles : [];
    const sources = Array.isArray(market.sources) ? market.sources : [];
    const summary = Array.isArray(market.summary) ? market.summary.join(' ') : typeof market.summary === 'string' ? market.summary : '';
    const sourceLink = source => {
      const href = safeURL(source.url);
      const title=href ? `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(source.title || source.id || source.url)}</a>` : esc(source.title || source.id || '来源链接尚未提供');
      return title + (source.status ? ` <span class="small-note">（${esc(source.status)}）</span>` : '');
    };
    return `${summary ? `<p>${esc(summary)}</p>` : ''}${market.as_of ? `<p class="small-note">研究日期：${esc(market.as_of)}${market.timezone ? ' · '+esc(market.timezone) : ''}</p>` : ''}${market.full_report_href === '/market' ? '<p><a class="secondary report-link" href="/market">查看完整岗位样本与研究说明 ↗</a></p>' : ''}<p class="small-note">这是岗位家族与实际工作内容的映射，不是按搜索结果数量计算的职位排名。招聘要求、资历和工具栈须逐条看来源。</p><div class="market-grid">${roles.map(role => `<article class="market-role"><h3>${esc(role.title || role.name || role.id || '')}</h3>${ul(role.work)}<h4>招聘中出现的工具与技能</h4>${tags(role.tools)}${list(role.project_ids).length ? `<p class="small-note">本批相关项目：${list(role.project_ids).map(esc).join(' · ')}</p>` : '<p class="small-note">本批项目仅覆盖部分能力；这类岗位的专项实操继续保留。</p>'}${list(role.source_ids).length ? `<p class="small-note">依据：${list(role.source_ids).map(id => {const item=sources.find(s=>s.id===id);return item ? sourceLink(item) : esc(id);}).join('；')}</p>` : ''}</article>`).join('')}</div>${list(market.limitations).length ? `<details class="market-sources"><summary>这些来源能说明什么，不能说明什么</summary>${ul(market.limitations)}</details>` : ''}${sources.length ? `<details class="market-sources"><summary>查看本批岗位研究来源</summary><ol>${sources.map(source => `<li>${sourceLink(source)}${source.date || source.accessed_at || source.retrieved_at ? ` <span class="small-note">${esc(source.date || source.accessed_at || source.retrieved_at)}</span>` : ''}</li>`).join('')}</ol></details>` : ''}`;
  }

  function createApp(env) {
    const doc = env.document;
    const $ = selector => doc.querySelector(selector);
    let catalog = null, guide = null, projectId = '', phaseId = '', shell = 'powershell';
    let guideRequest = 0, fileRequest = 0, sourceText = '', sourcePath = '', toastTimer = null;
    let loading = false;

    function notice(message) { const target=$('#projects-notice');target.textContent=message || '';target.hidden=!message; }
    function sourceNotice(message) { const target=$('#source-notice');target.textContent=message || '';target.hidden=!message; }
    function toast(message) { const node=$('#copy-status');node.textContent=message;node.hidden=false;if(toastTimer)env.clearTimeout(toastTimer);toastTimer=env.setTimeout(()=>{node.hidden=true;},4500); }
    function currentPhase() { return guide?.phases.find(p=>p.id===phaseId) || null; }
    function readingURL(replace) {
      if (!guide) return;
      const url = new URL(env.location.href);url.searchParams.set('project',guide.id);url.searchParams.set('phase',phaseId);url.searchParams.set('shell',shell);
      env.history[replace ? 'replaceState' : 'pushState'](null,'',url.pathname+url.search+url.hash);
    }
    async function request(url) {
      const response = await env.fetch(url,{method:'GET',headers:{Accept:'application/json'},cache:'no-store'});
      let result;try { result=await response.json(); } catch (_) { throw Error('本机返回的内容不是完整数据。请确认程序仍在运行，然后重试。'); }
      if (!response.ok) throw Error(result?.error?.message || result?.message || `读取没有完成（${response.status}）。`);
      return result;
    }
    function renderCards() {
      const target=$('#project-cards');target.setAttribute('aria-busy','false');
      target.innerHTML = catalog.projects.map((project,index)=>`<article class="project-card${project.id===projectId?' selected':''}"><span class="number">项目 ${String(index+1).padStart(2,'0')}${Number.isInteger(project.phases_count)?` · ${project.phases_count}个构建阶段`:''}</span><h3>${esc(project.title)}</h3><p class="project-goal">${esc(project.goal || '')}</p>${tags(project.role_targets)}<button class="${project.id===projectId?'secondary':'primary'}" data-action="project" data-project="${esc(project.id)}" aria-pressed="${project.id===projectId}">${project.id===projectId?'正在阅读这份手册':'打开项目手册 →'}</button></article>`).join('');
    }
    function render() {
      if (catalog) renderCards();
      if (!guide) return;
      $('#phase-project-title').textContent=guide.title;
      $('#phase-navigation').innerHTML=guide.phases.map((phase,index)=>`<button data-action="phase" data-phase="${esc(phase.id)}" ${phase.id===phaseId?'aria-current="step"':''}><span>${String(index+1).padStart(2,'0')}</span>${esc(phase.title.replace(/^\d{2}\s*[｜|]\s*|^\d{2}\s+/,''))}</button>`).join('');
      const index=guide.phases.findIndex(phase=>phase.id===phaseId), phase=guide.phases[index];
      $('#project-content').setAttribute('aria-busy','false');
      $('#project-content').innerHTML=overviewHTML(guide)+`<div class="reading-bar"><span>只显示本平台的命令，切换不会执行操作。</span><div class="shell-toggle" role="group" aria-label="终端平台"><button data-action="shell" data-shell="powershell" aria-pressed="${shell==='powershell'}">Windows · PowerShell</button><button data-action="shell" data-shell="posix" aria-pressed="${shell==='posix'}">macOS / Linux</button></div></div>`+phaseHTML(phase,index,guide.phases.length,shell)+`<details class="source-tree"><summary>查看项目全部参考文件路径</summary><p>这些路径来自本手册各阶段的材料清单，不读取你本机项目中的修改。选择文件可看课程提供的完整内容。</p>${fileList(projectFiles(guide),'tree-items')}</details>`+handoffHTML(guide);
    }
    async function selectProject(id, requestedPhase, replace=false) {
      if (!catalog?.projects.some(project=>project.id===id)) {notice('这个项目不在当前目录中，请选择下方已列出的项目。');return;}
      const ticket=++guideRequest;++fileRequest;projectId=id;guide=null;phaseId='';loading=true;sourceText='';sourcePath='';
      if ($('#source-dialog').open) $('#source-dialog').close();
      renderCards();$('#phase-navigation').innerHTML='';$('#phase-project-title').textContent='正在读取步骤';$('#project-content').setAttribute('aria-busy','true');$('#project-content').innerHTML='<p class="empty">正在读取这份项目手册……</p>';
      try {
        const data=validateGuide(await request('/api/projects/guide?id='+encodeURIComponent(id)),id);
        if (ticket!==guideRequest) return;
        guide=data;phaseId=guide.phases.some(phase=>phase.id===requestedPhase)?requestedPhase:guide.phases[0].id;
        loading=false;notice(requestedPhase && phaseId!==requestedPhase?'链接中的步骤不在这份手册内，已显示第一步；没有修改任何项目文件。':'');
        render();readingURL(replace);
        if (!replace) $('#project-workbench').scrollIntoView?.({block:'start',behavior:'auto'});
      } catch (error) {
        if (ticket!==guideRequest) return;
        loading=false;guide=null;$('#project-content').setAttribute('aria-busy','false');$('#phase-project-title').textContent='手册尚未打开';$('#project-content').innerHTML=`<div class="failure"><h2>这份手册还没有读完整</h2><p>${esc(error.message)}</p><button class="primary" data-action="retry-guide">重新读取这份手册</button></div>`;
      }
    }
    function selectPhase(id, replace=false) {
      if (!guide || !guide.phases.some(phase=>phase.id===id)) {notice('这一步不属于当前手册；请从左侧阶段列表选择。');return;}
      phaseId=id;notice('');render();readingURL(replace);
      if (!replace) {$('#phase-heading').focus?.({preventScroll:true});$('#phase-heading').scrollIntoView?.({block:'start',behavior:'auto'});}
    }
    function setShell(value, replace=false) { if (!['powershell','posix'].includes(value)) return;shell=value;if(guide){render();readingURL(replace);if(!replace)$('[data-shell="'+shell+'"]').focus?.({preventScroll:true});} }
    async function openFile(path) {
      if (!guide || !safePath(path) || !projectFiles(guide).includes(path)) {notice('文件不在当前手册的参考材料清单中。');return;}
      const ticket=++fileRequest, requestedProject=guide.id;sourceText='';sourcePath='';
      $('#source-title').textContent=path;$('#source-code').textContent='正在读取文件……';$('#source-copy').disabled=true;$('#source-manual').hidden=true;sourceNotice('');$('#source-dialog').showModal();
      try {
        const result=await request('/api/projects/file?id='+encodeURIComponent(requestedProject)+'&path='+encodeURIComponent(path));
        if(ticket!==fileRequest || guide?.id!==requestedProject) return;
        if (!result || result.path!==path || result.kind!=='text' || result.provided!==true || typeof result.content!=='string') throw Error('文件身份或内容未完整返回，未显示旧文件。');
        sourceText=result.content;sourcePath=path;$('#source-code').textContent=sourceText;$('#source-copy').disabled=false;
      } catch(error) {
        if(ticket!==fileRequest) return;
        sourceText='';sourcePath='';$('#source-code').textContent='';$('#source-copy').disabled=true;sourceNotice(error.message);
      }
    }
    async function copyText(text) {
      if(typeof text!=='string') return false;
      try {
        if(!env.navigator?.clipboard?.writeText) throw Error('clipboard unavailable');
        await env.navigator.clipboard.writeText(text);toast('已复制完整内容；尚未执行任何命令。');return true;
      } catch (_) {
        $('#copy-text').value=text;$('#copy-dialog').showModal();$('#copy-text').focus();$('#copy-text').select();toast('自动复制没有完成，请在弹出的文本框中手动复制。');return false;
      }
    }
    async function action(event) {
      const target=event.target.closest('[data-action]');if(!target || target.disabled)return;
      const kind=target.dataset.action;
      if(kind==='project') await selectProject(target.dataset.project);
      else if(kind==='phase') selectPhase(target.dataset.phase);
      else if(kind==='shell') setShell(target.dataset.shell);
      else if(kind==='retry-guide') await selectProject(projectId);
      else if(kind==='file') await openFile(target.dataset.path);
      else if(kind==='copy-command') {
        const index=Number(target.dataset.commandIndex), commands=currentPhase()?.commands[shell];
        if(Number.isInteger(index)&&index>=0&&commands&&index<commands.length)await copyText(commands[index]);
      } else if(kind==='previous'||kind==='next') {
        const index=guide?.phases.findIndex(phase=>phase.id===phaseId), next=index+(kind==='next'?1:-1);
        if(guide && next>=0 && next<guide.phases.length)selectPhase(guide.phases[next].id);
      } else if(kind==='retry-index') await boot();
    }
    function bind() {
      doc.addEventListener('click',event=>{action(event).catch(error=>notice(error.message));});
      $('#source-close').onclick=()=>{++fileRequest;$('#source-dialog').close();};
      $('#source-copy').onclick=()=>{if(sourcePath)copyText(sourceText);};
      $('#source-manual').onclick=()=>{if(sourcePath){$('#copy-text').value=sourceText;$('#copy-dialog').showModal();$('#copy-text').focus();$('#copy-text').select();}};
      $('#copy-close').onclick=()=>$('#copy-dialog').close();
      $('#copy-select').onclick=()=>{$('#copy-text').focus();$('#copy-text').select();};
      env.addEventListener('popstate',()=>{
        if(!catalog)return;const params=new URL(env.location.href).searchParams;shell=params.get('shell')==='posix'?'posix':'powershell';
        const id=params.get('project')||catalog.projects[0].id, phase=params.get('phase');
        if(guide?.id===id)selectPhase(guide.phases.some(p=>p.id===phase)?phase:guide.phases[0].id,true);else selectProject(id,phase,true);
      });
    }
    async function boot() {
      notice('');$('#project-cards').setAttribute('aria-busy','true');
      try {
        catalog=validateIndex(await request('/api/projects'));
        const market=marketHTML(catalog.market);$('#market-section').hidden=!market;$('#market-content').innerHTML=market;
        const params=new URL(env.location.href).searchParams;shell=params.get('shell')==='posix'?'posix':'powershell';
        const requested=params.get('project'), id=catalog.projects.some(project=>project.id===requested)?requested:catalog.projects[0].id;
        await selectProject(id,params.get('phase'),true);
        if(requested && requested!==id)notice('链接中的项目不在当前目录内，已打开第一个项目手册。');
      } catch (error) {
        $('#project-cards').setAttribute('aria-busy','false');$('#project-cards').innerHTML=`<div class="failure"><h3>项目目录尚未读完整</h3><p>${esc(error.message)}</p><button class="primary" data-action="retry-index">重新读取项目目录</button></div>`;$('#project-content').setAttribute('aria-busy','false');$('#project-content').innerHTML='<p class="empty">先读取上面的项目目录，再打开具体流程手册。</p>';
      }
    }
    return {boot,bind,render,selectProject,selectPhase,setShell,openFile,copyText,action,setCatalog(value){catalog=validateIndex(value);},getState:()=>({catalog,guide,projectId,phaseId,shell,sourceText,sourcePath,loading})};
  }
  const API={esc,safePath,safeURL,validateIndex,validateGuide,projectFiles,phaseHTML,overviewHTML,handoffHTML,marketHTML,createApp};
  if(typeof module!=='undefined' && module.exports) module.exports=API;
  if(typeof window!=='undefined' && typeof document!=='undefined') {const app=createApp(window);app.bind();app.boot();}
})();
