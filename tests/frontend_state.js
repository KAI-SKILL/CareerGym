// Exercise the delivered course code with deferred transport responses.
// No browser layout is simulated; DOM methods are inert for state-level checks.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const root=path.resolve(__dirname,'..');
const clone=v=>JSON.parse(JSON.stringify(v));
function harness(course){
  const nodes=new Map(),store=new Map(),requests=[];
  const node=key=>{if(!nodes.has(key))nodes.set(key,{innerHTML:'',textContent:'',hidden:false,value:'',dataset:{},classList:{toggle(){},add(){},remove(){}},querySelector:sel=>node(key+sel),querySelectorAll:()=>[],closest:()=>node('parent'),addEventListener(){},removeEventListener(){},setAttribute(){},getAttribute:()=>'/sql',focus(){},replaceWith(){},checkValidity:()=>true});return nodes.get(key);};
  const context={console,structuredClone,URL,Blob,Map,Set,WeakMap,Date,Promise,JSON,Math,setTimeout:()=>1,clearTimeout(){},localStorage:{get length(){return store.size;},key:i=>[...store.keys()][i],getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)},location:{href:'http://localhost:8765/'+course,origin:'http://localhost:8765',assign(){}},document:{querySelector:node,querySelectorAll:()=>[],addEventListener(){},createElement:()=>node('created')},addEventListener(){},scrollTo(){},fetch:(url,options)=>new Promise((resolve,reject)=>requests.push({url,body:options.body?JSON.parse(options.body):null,resolve:value=>resolve({ok:true,status:200,json:async()=>clone(value)}),reject}))};
  context.window=context;vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(root,'web/common.js'),'utf8'),context);
  let source=fs.readFileSync(path.join(root,'web',course+'.js'),'utf8');
  const map=course==='sql'?'pending':'patches',change=course==='sql'?'changeTask':'edit',merge=course==='sql'?'mergeState':'merge',help=course==='sql'?'requestHelp':'help';
  const hook=`globalThis.testCourse={set(v){state=v;runtime.acceptBootstrap({workspace:{id:'workspace_test_1',course:'${course}'},token:'valid-token',state:v});cacheKey=runtime.storage.key('draft');},get:()=>state,dirty,saveNow,change:${change},merge:${merge},help:${help},patch:()=>${map}.get('one'),busy(){${course==='sql'?'running=true;queryActive=true;':"job={id:'job-one',action:'start',status:'running'};"}},idle(){${course==='sql'?'running=false;queryActive=false;':'job=null;'}}};`;
  const suffix=course==='sql'?/  boot\(\);\n\}\)\(\);\s*$/:/init\(\);\n\}\)\(\);\s*$/;
  assert.ok(suffix.test(source),'test hooks attach without changing delivered code');source=source.replace(suffix,hook+'\n})();');vm.runInContext(source,context);
  const record=course==='sql'?{id:'one',sql:'first',snapshot_id:'base',threshold:100,prediction:'prediction',explanation:'explanation',revision:0,status:'draft',last_result:null}:{id:'one',compose:'first',port:18080,prediction:'prediction',explanation:'explanation',selected_evidence:[],stage:'edit',config_revision:0,config_hash:'h0',environment:{status:'unknown'},ownership:{status:'owned'},validation:{status:'incomplete'}};
  const state={revision:0,stage:course==='sql'?'workbench':'edit',diagnostic:{},history:[],[course==='sql'?'active_task':'active_project']:'one',[course==='sql'?'tasks':'projects']:{one:record}};
  const h=context.testCourse;h.set(clone(state));return{h,requests,state,collection:course==='sql'?'tasks':'projects',field:course==='sql'?'sql':'compose'};
}
async function tick(){for(let i=0;i<12;i++)await Promise.resolve();}
let count=0;
async function test(name,fn){await fn();console.log('PASS '+name);count++;}
(async()=>{
 for(const course of ['sql','docker']){
  await test(course+': delayed save preserves newer edits',async()=>{const {h,requests,state,collection,field}=harness(course);h.change('one',{[field]:'sent'},false);const pending=h.saveNow();await tick();assert.equal(requests.length,1);h.change('one',{[field]:'newer',explanation:'new explanation'},false);const first=clone(state);first.revision=1;first[collection].one[field]='sent';requests[0].resolve({state:first});await tick();assert.equal(h.get()[collection].one[field],'newer');assert.equal(h.patch()[field],'newer');assert.equal(requests.length,2);const second=clone(h.get());second.revision=2;requests[1].resolve({state:second});await pending;assert.equal(h.dirty(),false);assert.equal(h.get()[collection].one.explanation,'new explanation');});
  for(const bad of ['missing collection','missing target','missing field'])await test(course+': '+bad+' does not acknowledge draft',async()=>{const {h,requests,state,collection,field}=harness(course);h.change('one',{[field]:'must survive'},false);const pending=h.saveNow();await tick();const incomplete=bad==='missing collection'?{revision:1}:bad==='missing target'?{revision:1,[collection]:{}}:clone(state);incomplete.revision=1;if(bad==='missing field')delete incomplete[collection].one[field];requests[0].resolve({state:incomplete});await assert.rejects(pending);assert.equal(h.dirty(),true);assert.equal(h.get()[collection].one[field],'must survive');});
  await test(course+': same revision cannot acknowledge save',async()=>{const {h,requests,state,collection,field}=harness(course);h.change('one',{[field]:'not confirmed'},false);const pending=h.saveNow();await tick();requests[0].resolve({state});await assert.rejects(pending);assert.equal(h.dirty(),true);assert.equal(h.get()[collection].one[field],'not confirmed');});
  await test(course+': stale save cannot clear pending fields',async()=>{const {h,requests,state,collection,field}=harness(course);h.change('one',{[field]:'my draft'},false);const pending=h.saveNow();await tick();const newer=clone(state);newer.revision=3;h.merge(newer);const stale=clone(state);stale.revision=1;requests[0].resolve({state:stale});await assert.rejects(pending);assert.equal(h.get().revision,3);assert.equal(h.patch()[field],'my draft');});
  await test(course+': running help never submits next draft',async()=>{const {h,requests,state,collection,field}=harness(course);h.busy();h.change('one',{[field]:'next draft'},false);const helping=h.help(1);await tick();assert.equal(requests.length,1);assert.equal(requests[0].url,`/api/${course}/help`);const next=clone(state);next.revision=1;next[collection].one.help_level=1;requests[0].resolve({state:next,content:{text:'hint'},help:{level:1,text:'hint'}});await helping;assert.equal(h.get()[collection].one[field],'next draft');assert.equal(h.patch()[field],'next draft');assert.equal(h.get()[collection].one.help_level,1);assert.equal(requests.length,1);});
 }
 console.log(`${count} frontend state checks passed`);
})().catch(e=>{console.error(e);process.exitCode=1;});
