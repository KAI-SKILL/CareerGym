> Historical B1 Python pilot specification. Its batch scope and temporary author ownership below describe the first implementation only. The current 3.8 release includes five workbenches and six project handbooks. See README.md, RELEASE.txt, course_contracts.json and docs/b8_coverage.md for current scope; docs/python_spec.md contains the packaged Python specification. The standard-library-only rule applies to the main workbench, while project validation uses each project’s documented dependencies.

# CareerGym B1 implementation contract

Local Windows-compatible Python 3.11+ and browser application. No external packages. Bind to 127.0.0.1 only. This batch implements the complete Python pilot in ../planning_work/python_pilot.md, not SQL/Docker or the full course. Source of truth includes the current saved Page; all stage records truthful. Existing progress is not migrated.

## Files and ownership

- backend agent owns server.py, engine.py, runner.py, worker.py and tests/test_engine.py.
- frontend agent owns web/index.html, web/app.js, web/style.css.
- lesson agent owns lesson.py, docs/learning_guide.md, docs/requirements.md.
- root owns run.py, launchers, README.md, integration tests, packaging and integration repairs.

## lesson.py interface (shared module)

Exports DEMO_CSV, INDEPENDENT_CSV, DEMO_CODE, PRACTICE_CODE, CHALLENGE_CODE strings; LESSON dict for teaching content; HINTS dict with keys practice/challenge each list of 3 strings; ANSWERS dict practice/challenge strings; make_challenge(index:int)->dict with csv, minimum_qty, name. The first challenge uses B01..B05 data and min=3. Further instances use changed cases including equality boundary, cancelled-high-quantity, lower quantity; same valid input contract. LESSON is JSON serializable with intro, diagnostics (list of {id,prompt,choices:[string],answer:index,explanation,remediation:{title,body,retry:{prompt,choices,answer}}}), concepts (list of {title,body,code?}), walkthrough (list of {order_id,status,quantity,order_count,unit_count,explanation}), practice_steps (list of strings), challenge_intro, references (list {label,url}), scope. 3 primary diagnostics plus optional function primer.

## HTTP API v1

All JSON responses UTF-8; errors {error:{code,message,details?}}. GET /api/bootstrap returns {token,state,lesson,environment:{python,workspace,platform},version}. POST requests require X-CareerGym-Token and same-origin protection; local runner is for user-authored trusted practice code, not a hostile-code sandbox.

State shape:
{revision:int, stage:string, diagnostic:{answers:{},completed:false}, active_task:string, tasks:{[taskId]:task}, attempts:[attempt summaries]}

Task shape:
{id,kind:'practice'|'challenge',name,code,files:{[filename]:csvText},selected_file,minimum_qty:int,prediction:{order_count:'',unit_count:''},help_level:0,answer_viewed:false,reference_viewed:false,feedback_help:false,last_result:null,status:string,revision:int,created_at,paths:{[filename]:absolutePath},code_path:string}

Initial active task practice; default files orders_demo.csv and header_only.csv. Challenge-1 may be created on bootstrap or /api/new-task; its files orders_independent.csv + header_only.csv. No starter copied over existing edits.

- POST /api/save {expected_revision:int,stage?,diagnostic?,active_task?,task?:{id,code?,files?,selected_file?,minimum_qty?,prediction?}} -> {state}. Atomic optimistic save; conflict HTTP409 returns current state in error.details.state. Do not silently overwrite. Task revision/fingerprint becomes stale after material edit; hints cannot be erased through save.
- POST /api/run {task_id,mode:'run'|'submit'} -> {attempt,state}. Runs last saved snapshot; UI must await successful save first. Real subprocess, real disk file, timeout, output/error evidence. run only chosen file; submit multi-case validation. Inputs invalid -> input_invalid, not zero or pass. Concurrent draft changes retain attempt snapshot and mark stale in UI. Timeout/environment failures -> incomplete, not failed knowledge.
- POST /api/demo {} -> {attempt}. Run actual DEMO_CODE and DEMO_CSV in real file, never mark learner task passed.
- POST /api/help {task_id,level:1|2|3|'answer'|'reference'} -> {content,state}. Monotonic assistance per instance, answer does not replace code. Error-specific actionable advice delivered via feedback counts as feedback_help when applicable.
- POST /api/new-task {} -> {task_id,state}. Fresh challenge instance and blank/skeleton draft; preserves all old instances/history. Does not mark old instance independent.
- GET /api/attempt?id=... -> {attempt} full immutable snapshot/results. Hidden case data/expected values not sent to client; category and pass/failure only; public run shows expected/actual and selected file/version/duration/stdout.
- GET /api/download?task_id=...&file=... -> exact real file as attachment, path restricted to known task file; code filename support if simple.
- POST /api/open-folder {task_id} -> {opened,message}. Open local learner workspace folder with OS default (root returns platform capability and clear unsupported status).
- GET /api/export -> JSON attachment full learner drafts/help/public attempts (no hidden inputs), useful backup.

Attempt shape:
{id,task_id,mode,task_revision,fingerprint,started_at,duration_ms,status:'passed'|'failed'|'incomplete'|'input_invalid',summary,actual,expected,stdout,error:{type,message,line?}|null,checks:[{label,passed}],help:{level,answer,reference,feedback},snapshot:{code,filename,csv,minimum_qty,prediction},...}. Demo mode separate. Submitted pass after editing is history only; current task status needs_recheck. Successful run never sets submitted passed. Hidden expected JSON is not exposed.

UI requirements: Chinese, readable at 100%, focused single main task; steps 欢迎→起点小检查→看懂一行→完整示范→自己做→新条件→记录. Sidebar keeps useful scope/status without giant all-course menu. Visible next action, paths saved status, CSV grid+text editor, code editor (textarea with line counter acceptable), meaningful result feedback and history, independent hint levels/answer panel, no automatic answer replacement. Save debounce plus browser local unsynced recovery; cursor and draft survive navigating/help. At most one run request per task from UI, allow edit while running but display results from old revision. Keyboard focus/labels, responsive layout, empty/error states. Show delayed review as optional manual fresh task; do not schedule automation.
