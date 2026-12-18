# B2 integration contract

Implement the full docs/full_plan/sql_pilot.md. Keep Python functional. Root owns server.py, run.py, original web/app.js/index.html, integration docs and release. Backend owns sql_engine.py, sql_executor.py, sql_data.py. Content owns sql_lesson.py. Frontend owns web/sql.html, web/sql.js, web/sql.css. Reviewer owns tests/test_sql_acceptance.py.

## Shared module and task schema

sql_lesson.STEPS is a list, in order, with IDs: select_paid, null_city, line_total, order_totals, joined_rows, paid_lines, left_on, left_where, expanded_report, report, parameter, having, robustness, build-B. expanded_report is the actual three-table expanded observation before aggregation; columns customer_id,name,order_id,item_id,line_cents, ordered by customer_id,order_id,item_id, including customers with NULL matches.
Each definition: {id,title,group,kind,goal,explanation,actions:[str],columns:[str],starter_sql:str,snapshot_id,threshold:int,prediction_prompt,reflection_prompt}. kind is step, robustness, construction. All construction starter_sql must be empty. Other starter_sql may be empty or targeted scaffolding; do not reveal final report automatically.
sql_lesson.LESSON={title,intro,diagnostics:[{id,prompt,options:[str],answer:int,remediation,retry:{prompt,options,answer}}],steps:STEPS,field_notes:dict,boundaries:[str],sources:[{title,url}]}.
sql_lesson.REFERENCES maps task ID to SQL; sql_lesson.HINTS maps task ID to three strings. Final report/reference and build answers ONLY returned by help endpoint at level3. Public lesson MUST exclude REFERENCES/HINTS final answers. Construction new instances use build-B content except dataset/title/ID.

## Backend public API

SqlEngine(root) uses root/sql exclusively. import AppError from existing engine. Methods bootstrap(), save(payload), run(task_id,mode='run'), help(task_id,level), new_task(), get_attempt(id), export(), close(). Root routes /api/sql/* to these. Bootstrap includes token added by HTTP adapter.

GET /api/sql/bootstrap -> {state,lesson,snapshots,environment,version}. snapshots is object by ID, each {id,title,description,version,tables:{customers:{columns,rows},orders:{columns,rows},order_items:{columns,rows}}}. Include actual database path and SQLite version in environment. No expected tables/reference answers in bootstrap.

state={revision:int,stage:str,active_task:str,diagnostic:object,tasks:{id:Task},history:[{id,task_id,title,mode,status,summary,created_at}],saved_at}.
Task={id,lesson_id,title,kind,sql,snapshot_id,threshold,prediction,explanation,prediction_submitted,prediction_history,revision,status,help_level,answer_viewed,feedback_help,last_result}. prediction/explanation are plain strings. kind construction starts blank. status draft,ran,passed,needs_recheck. SQL/data/threshold edits advance task revision and stale old result; explanation/prediction changes retained in evidence, invalidate only evidence-specific completion as needed.

POST /api/sql/save {expected_revision,stage?,active_task?,diagnostic?,task?:{id,sql?,snapshot_id?,threshold?,prediction?,explanation?,prediction_submitted?}} -> {state}. prediction_submitted true records a durable revision/value/threshold/dataset prediction-history entry. New construction execution requires a nonempty submitted prediction for current dataset/threshold, wrong prediction allowed. Never clear prior help/answer through save. Conflict409 details.state. Validate all changes before writing. Atomic JSON persistence.
POST /api/sql/run {task_id,mode:'run'|'submit'} -> {state,attempt}. Run executes selected snapshot only. Submit executes multi-input checks appropriate to that step. Robustness covers six variants plus base. Construction covers B/C thresholds, changed identities/data, equality/zero/empty. Require brief nonempty explanation before construction submit; cannot auto-grade prose mastery. Every check truly uses SQLite. Accept semantically equivalent queries.
POST /api/sql/help {task_id,level:1|2|3} -> {state,content:{title,text,sql?}}. level3 sets answer_viewed and returns reference. Other levels no full report answer. Mark diagnostic feedback help when revealing guidance. Must not alter task SQL.
POST /api/sql/new-task {} -> {state,task_id,snapshots}. First new construction is C exact spec; later unique changed data/IDs, empty SQL. Never replace B or its history.
GET /api/sql/attempt?id=... -> {attempt}; GET /api/sql/export -> full state/snapshots/attempts for backup.

Attempt={id,task_id,mode,status:'passed'|'failed'|'incomplete',summary,created_at,elapsed_ms,stale,actual:{columns,rows}|null,expected:{columns,rows}|null,error:{type,message}|null,feedback:[str],checks:[{name,status,expected?,actual?,message?}],snapshot:{sql,snapshot_id,snapshot_version,threshold,prediction,explanation,revision,help_level,answer_viewed,feedback_help},evidence_kind}. Evidence_kind step_check,existing_query_robustness,new_query_construction. Include engine version. Failure after run still ran, never passed. Network failure frontend says not received, no success guessing.

## SQL execution obligations

Use immutable real .sqlite databases, sqlite3 read-only URI, authorizer only necessary read/select/function callbacks, extension loading disabled, progress deadline and result cap. Reject mutations, attach, PRAGMA, multi-statement, external functions. Allow SELECT/WITH without keyword grading. Bind :threshold as integer. engine errors reported accurately. Check exact columns, types, rows and ascending identity; audit explicit ordering structurally (not words in literals/comments), while semantic correctness comes from actual execution. Reference expected data must have independent hand-calculated validation.

## Frontend obligations

Dedicated SQL table workbench, not Python editor template. Main stages welcome/data+diagnostic/workbench/history. Three real tables, clickable orders highlight related customer/items; field explanations; group selection for order_totals; data variation selector for robustness; line/column/NULL table result display. Persist predictions and short explanations. ON/WHERE actual comparison must be separately runnable. Six variants each visible and independently selectable. Track robustness and construction separately in history.
Save before actions, flush dirty queue before switching, keep per-task browser pending draft on failure/reload. Conflict shows both versions with explicit recovery. Editing while running preserves new draft and marks old result stale. Help opens beside original SQL and restores cursor without overwrite. For new construction no auto-copy/template or prefilled correct result. No claim PostgreSQL tested. Links back to Python at /, SQL at /sql.
