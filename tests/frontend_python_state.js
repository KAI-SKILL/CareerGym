"use strict";
// Deterministic state/race regressions against the actual frontend functions.
// A minimal DOM is used; these checks are not browser interaction tests.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const root = path.resolve(__dirname, "..");
const copy = value => JSON.parse(JSON.stringify(value));
const deferred = () => {let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
const response = (value,status=200) => ({ok:status>=200&&status<300,status,json:async()=>value});
const tick = async () => {for(let i=0;i<12;i++)await Promise.resolve();};
function initial() {
  const task=id=>({id,kind:id==="a"?"practice":"challenge",revision:1,code:`code-${id}`,files:{"orders.csv":`csv-${id}`,"other.csv":"other"},selected_file:"orders.csv",minimum_qty:3,prediction:{},help_level:0,answer_viewed:false,reference_viewed:false,feedback_help:false,last_result:null,status:"draft"});
  return {revision:10,stage:"practice",active_task:"a",diagnostic:{answers:{},completed:false},tasks:{a:task("a"),b:task("b")},attempts:[]};
}
function attempt(task="a",mode="run") {return {id:"attempt-1",task_id:task,mode,status:"passed",task_revision:1,snapshot:{code:"code-a",csv:"csv-a"},help:{level:0},started_at:"2026-01-01T00:00:00Z"};}
function harness() {
  const elements=new Map(),handlers=new Map(),requests=[],memory=new Map();let failStorage=false;
  const element=selector=>{
    if(!elements.has(selector))elements.set(selector,{selector,innerHTML:"",textContent:"",hidden:false,value:"",disabled:false,dataset:{},listeners:{},classList:{toggle(){},add(){},remove(){}},setAttribute(){},getAttribute(name){return name==="href"?this.href:null;},addEventListener(name,fn){this.listeners[name]=fn;},removeEventListener(){},focus(){},showModal(){},close(){},setSelectionRange(){},getBoundingClientRect(){return {};}});
    return elements.get(selector);
  };
  const storage={get length(){return memory.size;},key(i){return [...memory.keys()][i]||null;},getItem(k){return memory.get(k)??null;},setItem(k,v){if(failStorage)throw Error("quota");memory.set(k,String(v));},removeItem(k){memory.delete(k);}};
  const context={console,URL,Blob,Date,Math,Map,Set,WeakMap,Promise,JSON,crypto:{randomUUID:()=>"test-tab"},localStorage:storage,
    location:{href:"http://localhost:8000/",origin:"http://localhost:8000",assign(value){this.href=value;}},
    document:{querySelector:element,querySelectorAll:()=>[],addEventListener(name,fn){handlers.set(name,fn);},createElement:()=>({click(){}})},
    setTimeout:()=>1,clearTimeout(){},scrollTo(){},addEventListener(name,fn){handlers.set(name,fn);},
    fetch:async(url,options)=>{const d=deferred();requests.push({url,options,...d});return d.promise;}
  };
  context.window=context;vm.createContext(context);
  vm.runInContext(fs.readFileSync(path.join(root,"web/common.js"),"utf8"),context);
  let source=fs.readFileSync(path.join(root,"web/app.js"),"utf8");
  source=source.replace("  boot();\n})();",`  globalThis.pythonTest={
    seed(value){state=clone(value);booted=true;runtime.acceptBootstrap({state,workspace:{id:"workspace-test",course:"python"},token:"token-one"});render=()=>updateStatus();renderWorkspace=()=>updateStatus();renderHelp=()=>{};},
    get state(){return state;},get dirty(){return dirty;},get operation(){return operation;},get conflict(){return conflict;},get recovery(){return recoveryDraft;},get serial(){return serial;},
    get reconnectNeeded(){return needsReconnect;},runtime,dirtyTasks,taskPatches,taskEdits,uncertainRuns,displayedAttempts,
    changed,adopt,saveInside,saveNow,go,switchTask,runTask,requestHelp,newTask,reconnect,offerRecovery,resolveRecovery,resolveConflict,storeLocal,editableSnapshot,renderTaskResult,bindWorkspace,
    setConflict(value){conflict=value;showConflict();},setNeedsReconnect(value){needsReconnect=value;}
  };
})();`);
  vm.runInContext(source,context);
  const app=context.pythonTest;app.seed(initial());
  return {app,context,requests,memory,element,failStorage(value){failStorage=value;},nextReply(value,status=200){const req=requests.find(r=>!r.done);assert.ok(req,"expected pending request");req.done=true;req.resolve(response(value,status));return req;}};
}
const tests=[];const test=(name,run)=>tests.push({name,run});
test("invalid JSON, absent state, and non-advancing revisions never acknowledge a save",async()=>{
  for(const invalid of ["json",{}, {state:{revision:11}}, {state:{...initial(),revision:9}}, {state:initial()}]) {
    const h=harness();h.app.state.tasks.a.code="unsynced";h.app.changed("a","code");const save=h.app.saveInside();await tick();
    if(invalid==="json")h.requests[0].resolve({ok:true,status:200,json:async()=>{throw Error("bad JSON");}});else h.nextReply(invalid);
    await assert.rejects(save);assert.equal(h.app.dirty,true);assert.equal(h.app.state.tasks.a.code,"unsynced");assert.equal(h.app.dirtyTasks.has("a"),true);
    assert.equal(h.requests[0].options.headers["X-CareerGym-Workspace"],"workspace-test");
  }
});
test("late save preserves later edits and accepts unrelated server fields/tasks",async()=>{
  const h=harness(),object=h.app.state.tasks.a;object.code="first";h.app.changed("a","code");const save=h.app.saveInside();await tick();
  object.code="second";h.app.changed("a","code");object.files["orders.csv"]="new csv";h.app.changed("a","files","orders.csv");
  const remote=initial();remote.revision=11;remote.tasks.a.code="first";remote.tasks.a.files["other.csv"]="external other";remote.tasks.b.code="external B";remote.tasks.a.help_level=2;
  h.nextReply({state:remote});await save;
  assert.equal(h.app.state.tasks.a,object,"editor retains its live object");assert.equal(object.code,"second");assert.equal(object.files["orders.csv"],"new csv");assert.equal(object.files["other.csv"],"external other");assert.equal(h.app.state.tasks.b.code,"external B");assert.equal(object.help_level,2);assert.equal(h.app.dirty,true);
  const save2=h.app.saveInside();await tick();const body=JSON.parse(h.requests[1].options.body);assert.equal(body.task.code,"second");assert.deepEqual(body.task.files,{"orders.csv":"new csv"});
  const saved=copy(h.app.state);saved.revision=12;saved.tasks.a.revision=2;h.nextReply({state:saved});await save2;assert.equal(h.app.dirty,false);
});
test("failed pre-switch save keeps task and prevents concurrent task creation",async()=>{
  const h=harness();h.app.state.tasks.a.code="keep";h.app.changed("a","code");const moving=h.app.switchTask("b");await tick();assert.equal(h.app.operation,"switch-task");await h.app.newTask();assert.equal(h.requests.length,1);
  h.nextReply({error:{code:"save_failed",message:"disk full"}},500);await moving;assert.equal(h.app.state.active_task,"a");assert.equal(h.app.state.tasks.a.code,"keep");assert.equal(h.app.dirty,true);assert.equal(h.app.operation,"");
});
test("running help is independent, does not save new typing, and merges out-of-order evidence",async()=>{
  const h=harness();const running=h.app.runTask("run");await tick();assert.equal(h.requests[0].url,"/api/run");
  h.app.state.tasks.a.code="typed while running";h.app.changed("a","code");const helping=h.app.requestHelp("2");await tick();
  assert.equal(h.requests[1].url,"/api/help");assert.equal(h.requests.length,2,"help does not save the next draft or wait behind execution");
  const helpState=initial();helpState.revision=12;helpState.tasks.a.help_level=2;h.requests[1].done=true;h.requests[1].resolve(response({state:helpState,content:"inspect the condition"}));await helping;
  assert.equal(h.app.state.tasks.a.code,"typed while running");assert.equal(h.app.state.tasks.a.help_level,2);
  const runState=initial();runState.revision=11;runState.tasks.a.last_result=null;const a=attempt();a.stale=true;h.nextReply({state:runState,attempt:a});await running;
  assert.equal(h.app.state.revision,12);assert.equal(h.app.state.tasks.a.code,"typed while running");assert.equal(h.app.state.tasks.a.help_level,2);assert.equal(h.app.state.tasks.a.last_result,null,"backend last_result is not replaced by stale attempt");assert.equal(h.app.displayedAttempts.get("a").id,a.id);assert.equal(h.app.uncertainRuns.size,0);
  await tick();assert.equal(h.requests[2].url,"/api/save","queued new typing saves only after run returns");const saved=copy(h.app.state);saved.revision=13;h.nextReply({state:saved});await tick();
});
test("late help does not roll back a newer run response or dirty fields",async()=>{
  const h=harness();const running=h.app.runTask("submit");await tick();const helping=h.app.requestHelp("answer");await tick();
  const newer=initial();newer.revision=12;newer.tasks.a.answer_viewed=true;newer.tasks.a.last_result=attempt("a","submit");h.nextReply({state:newer,attempt:attempt("a","submit")});await running;
  h.app.state.tasks.a.code="later draft";h.app.changed("a","code");const older=initial();older.revision=11;older.tasks.a.answer_viewed=true;h.nextReply({state:older,content:"answer text"});await helping;
  assert.equal(h.app.state.revision,12);assert.equal(h.app.state.tasks.a.answer_viewed,true);assert.equal(h.app.state.tasks.a.code,"later draft");
});
test("failed run stays visibly uncertain instead of redisplaying an old pass as current",async()=>{
  const h=harness();h.app.state.tasks.a.last_result=attempt();const running=h.app.runTask("run");await tick();h.requests[0].reject(Error("offline"));await running;
  assert.equal(h.app.uncertainRuns.has("a"),true);assert.match(h.element("#task-result").innerHTML,/本次结果待核对/);assert.match(h.element("#task-result").innerHTML,/下面仅供回看上一次/);assert.equal(h.app.reconnectNeeded,true);assert.equal(h.requests.length,1);
});
test("recovery decision freezes editor and backup failure preserves original draft",async()=>{
  const h=harness(),cached={dirty:true,at:"2026-01-01",revision:9,editable:h.app.editableSnapshot(),dirty_task_ids:["a"],task_patches:{a:{code:"recovered code"}}};cached.editable.tasks.a.code="recovered code";h.app.offerRecovery(cached);
  assert.equal(h.element("#main").inert,true);assert.equal(h.app.storeLocal(),false);h.failStorage(true);h.app.resolveRecovery(false);assert.equal(h.app.recovery,cached);assert.equal(h.app.state.tasks.a.code,"code-a");
  h.failStorage(false);h.app.resolveRecovery(true);assert.equal(h.app.recovery,null);assert.equal(h.app.state.tasks.a.code,"recovered code");assert.equal(h.app.dirty,true);assert.equal(h.element("#main").inert,false);assert.ok([...h.memory.keys()].some(k=>k.includes(":backup:recovery:")));
});
test("using remote conflict version cannot discard local edits if backup fails",async()=>{
  const h=harness();h.app.state.tasks.a.code="keep local";h.app.changed("a","code");const remote=initial();remote.revision=11;remote.tasks.a.code="remote";h.app.setConflict(remote);h.failStorage(true);
  const resolving=h.app.resolveConflict(false);await tick();h.nextReply({state:remote,workspace:{id:"workspace-test",course:"python"},token:"token-two"});await resolving;
  assert.equal(h.app.state.tasks.a.code,"keep local");assert.equal(h.app.dirty,true);assert.ok(h.app.conflict);
});
test("reconnect refreshes token, offers conflict, and never repeats a mutation",async()=>{
  const h=harness();h.app.state.tasks.a.code="local";h.app.changed("a","code");h.app.setNeedsReconnect(true);const reconnect=h.app.reconnect();await tick();assert.equal(h.requests[0].url,"/api/bootstrap");
  const remote=initial();remote.revision=11;h.nextReply({state:remote,workspace:{id:"workspace-test",course:"python"},token:"token-two"});await reconnect;
  assert.equal(h.app.state.tasks.a.code,"local");assert.ok(h.app.conflict);assert.equal(h.requests.length,1);assert.equal(h.app.reconnectNeeded,false);
});
test("course-rejected high revision does not poison later bootstrap",async()=>{
  const h=harness();h.app.state.tasks.a.code="still local";h.app.changed("a","code");const save=h.app.saveInside();await tick();h.nextReply({state:{revision:999}});await assert.rejects(save);h.app.setNeedsReconnect(true);
  const reconnect=h.app.reconnect();await tick();h.nextReply({state:initial(),workspace:{id:"workspace-test",course:"python"},token:"valid-new-token"});await reconnect;
  assert.equal(h.app.reconnectNeeded,false);assert.ok(h.app.conflict);assert.equal(h.app.state.tasks.a.code,"still local");
});
test("save acknowledgement must contain the sent code and retain existing tasks",async()=>{
  for(const loseTask of [false,true]) {
    const h=harness();h.app.state.tasks.a.code="sent code";h.app.changed("a","code");const save=h.app.saveInside();await tick();const remote=initial();remote.revision=11;
    if(loseTask){delete remote.tasks.b;remote.tasks.a.code="sent code";}
    h.nextReply({state:remote});await assert.rejects(save);assert.equal(h.app.state.tasks.a.code,"sent code");assert.ok(h.app.state.tasks.b);assert.equal(h.app.dirty,true);
  }
});
test("backend stale marker supersedes the original display copy of the same attempt",async()=>{
  const h=harness(),a=attempt();h.app.displayedAttempts.set("a",copy(a));h.app.state.tasks.a.last_result={...a,stale:true};h.app.renderTaskResult();assert.match(h.element("#task-result").innerHTML,/这是上一版本的结果/);
});
test("different workspace on reconnect does not adopt its state or allow writes",async()=>{
  const h=harness();h.app.state.tasks.a.code="original directory";h.app.changed("a","code");h.app.setNeedsReconnect(true);const reconnect=h.app.reconnect();await tick();
  h.nextReply({state:{...initial(),revision:20},workspace:{id:"other-workspace",course:"python"},token:"other-token"});await reconnect;
  assert.equal(h.app.state.tasks.a.code,"original directory");assert.equal(h.app.runtime.workspace.id,"workspace-test");assert.equal(h.app.runtime.blocked,true);await assert.rejects(h.app.saveNow());assert.equal(h.requests.length,1);
});
(async()=>{for(const {name,run} of tests){await run();console.log("PASS",name);}console.log(`${tests.length} Python frontend state regressions passed (VM, not browser).`);})().catch(error=>{console.error(error);process.exitCode=1;});
