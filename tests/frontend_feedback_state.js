"use strict";
// Execute shipped feedback handlers with controlled transport completion.
// This checks state behavior; it is not a browser or human-learning study.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const code=fs.readFileSync(require('node:path').join(__dirname,'../web/feedback.js'),'utf8');
const copy=x=>JSON.parse(JSON.stringify(x));
function setup(){
  const nodes=new Map(),saved=new Map(),backups=[],downloads=[],calls=[];
  class Element{
    constructor(){this.listeners={};this.children=[];this.value='';this.disabled=false;this.hidden=false;this.open=false;this.textContent='';}
    set innerHTML(s){this.html=s;for(const match of s.matchAll(/id="([^"]+)"/g))nodes.set('#'+match[1],new Element());}
    setAttribute(){} querySelector(s){return nodes.get(s)||null;}
    querySelectorAll(){return ['#feedback-category','#feedback-observed','#feedback-expected','#feedback-question','#feedback-reporter'].map(s=>nodes.get(s));}
    append(...elements){this.children.push(...elements);} replaceChildren(...elements){this.children=elements;}
    addEventListener(name,fn){this.listeners[name]=fn;} showModal(){this.open=true;} close(){this.open=false;}
  }
  nodes.set('#feedback-open',new Element());
  let seq=0,where={course:'python',label:'自己完成统计',context:{stage:'practice',task_id:'practice',revision:2,draft_version:1}};
  const runtime={workspace:{id:'workspace-test',course:'python'},storage:{read:k=>saved.has(k)?copy(saved.get(k)):null,write:(k,v)=>{saved.set(k,copy(v));},backup:(label,v)=>backups.push({label,value:copy(v)}),consume:()=>false},request:async(path,payload)=>{calls.push({path,payload:payload&&copy(payload)});return {entry:{...copy(payload),id:'report-1',source:'self_report',created_at:'2026-11-16T00:00:00Z',redactions_applied:false}};}};
  const sandbox={document:{querySelector:s=>nodes.get(s),createElement:()=>new Element(),body:new Element()},crypto:{randomUUID:()=>`00000000-0000-4000-8000-${String(++seq).padStart(12,'0')}`},CareerGym:{download:(v,n)=>downloads.push({value:copy(v),name:n})},Date,console};
  vm.createContext(sandbox);vm.runInContext(code,sandbox);sandbox.CareerGymFeedback.attach(runtime,()=>copy(where));
  const node=s=>nodes.get(s),open=()=>node('#feedback-open').onclick(),input=(selector,value)=>{node(selector).value=value;node('#feedback-form').listeners.input();},submit=()=>node('#feedback-form').onsubmit({preventDefault(){}});
  return {nodes,node,runtime,saved,calls,backups,downloads,open,input,submit,setWhere:x=>where=x};
}
async function test(name,fn){await fn();console.log('PASS '+name);}
(async()=>{
  await test('capture the observed step and keep developer feedback separate',async()=>{
    const s=setup();s.open();s.setWhere({course:'python',label:'另一步',context:{stage:'transfer'}});s.input('#feedback-observed','找不到编辑CSV入口');s.input('#feedback-reporter','developer');await s.submit();
    assert.equal(s.calls.length,1);assert.equal(s.calls[0].payload.context.stage,'practice');assert.equal(s.calls[0].payload.reported_by,'developer');assert.equal(s.saved.get('feedback-draft').dirty,false);assert.equal(s.node('#feedback-submit').disabled,true);assert.match(s.node('#feedback-status').textContent,/已保存/);
  });
  await test('unknown completion reconciles one committed report without POST replay',async()=>{
    const s=setup();s.open();s.input('#feedback-observed','未看到保存结果');let entry,posts=0;
    s.runtime.request=async(path,p)=>{if(p){posts++;entry={...copy(p),id:'one',source:'self_report'};throw Error('连接中断');}return {entries:[entry],unreadable_count:0};};
    await s.submit();assert.equal(posts,1);assert.equal(s.node('#feedback-observed').disabled,true);assert.equal(s.saved.get('feedback-draft').unknown,true);
    await s.node('#feedback-reconcile').onclick();assert.equal(posts,1);assert.equal(s.saved.get('feedback-draft').saved_id,'one');assert.equal(s.saved.get('feedback-draft').unknown,false);
  });
  await test('incomplete or mismatching acknowledgements remain unconfirmed',async()=>{
    for(const kind of ['missing','different']){
      const s=setup();s.open();s.input('#feedback-observed','必须保留此句');s.runtime.request=async(path,p)=>({entry:kind==='missing'?{id:'one',source:'self_report',client_event_id:p.client_event_id,course:p.course}:{...copy(p),id:'one',source:'self_report',observed:'不同的一句'}});
      await s.submit();assert.equal(s.saved.get('feedback-draft').unknown,true);assert.equal(s.saved.get('feedback-draft').observed,'必须保留此句');assert.equal(s.saved.get('feedback-draft').saved_id,undefined);
    }
  });
  await test('editing a saved report creates a new event instead of rewriting it',async()=>{
    const s=setup();s.open();s.input('#feedback-observed','第一条观察');await s.submit();const first=s.calls[0].payload.client_event_id;s.input('#feedback-observed','第二条观察');await s.submit();assert.equal(s.calls.length,2);assert.notEqual(s.calls[1].payload.client_event_id,first);assert.equal(s.calls[0].payload.observed,'第一条观察');
  });
  await test('failed local backup does not discard text or begin server submission',async()=>{
    const s=setup();s.open();s.input('#feedback-observed','还没有保存的内容');s.runtime.storage.write=()=>{throw Error('存储已满');};await s.submit();assert.equal(s.calls.length,0);assert.equal(s.node('#feedback-observed').value,'还没有保存的内容');assert.match(s.node('#feedback-status').textContent,/存储已满/);
  });
  await test('a new step report first keeps the unsent previous report',async()=>{
    const s=setup();s.open();s.input('#feedback-observed','旧步骤未发送');s.setWhere({course:'python',label:'新的条件',context:{stage:'transfer',task_id:'transfer-1'}});s.node('#feedback-new').onclick();assert.equal(s.backups.length,1);assert.equal(s.backups[0].value.observed,'旧步骤未发送');assert.equal(s.saved.get('feedback-draft').context.stage,'transfer');assert.equal(s.calls.length,0);
  });
  await test('unreadable record blocks an unsafe conclusion that an unknown save did not happen',async()=>{
    const s=setup();s.open();s.input('#feedback-observed','未知提交');s.runtime.request=async(path,p)=>{if(p)throw Error('响应丢失');return {entries:[],unreadable_count:1};};await s.submit();await s.node('#feedback-reconcile').onclick();assert.equal(s.saved.get('feedback-draft').unknown,true);assert.equal(s.node('#feedback-submit').disabled,true);
  });
  console.log('7 feedback handler checks passed (VM, not a human trial).');
})().catch(error=>{console.error(error);process.exitCode=1;});
