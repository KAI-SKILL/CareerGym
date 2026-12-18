"""Small immutable SQL teaching snapshots and independently calculated oracles.

Learner SQL is always executed by SQLite. Python arithmetic here is only the
independent expectation used to compare its returned rows, never the execution.
"""
from __future__ import annotations
import copy
import hashlib
import json
import sqlite3
from pathlib import Path

COLUMNS = {
    'customers': ['customer_id', 'name', 'city'],
    'orders': ['order_id', 'customer_id', 'status'],
    'order_items': ['item_id', 'order_id', 'product', 'qty', 'unit_price_cents'],
}
SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE customers(customer_id INTEGER PRIMARY KEY, name TEXT NOT NULL, city TEXT);
CREATE TABLE orders(order_id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
 status TEXT NOT NULL CHECK(status IN ('paid','pending','cancelled')));
CREATE TABLE order_items(item_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id),
 product TEXT NOT NULL, qty INTEGER NOT NULL CHECK(qty>0), unit_price_cents INTEGER NOT NULL CHECK(unit_price_cents>=0));
'''
BASE = {
 'customers': [[1,'阿林店','Auckland'],[2,'阿莫店','Hamilton'],[3,'陈记',None],[4,'吴记','Auckland']],
 'orders': [[101,1,'paid'],[102,1,'paid'],[103,2,'paid'],[104,2,'cancelled'],[105,3,'pending']],
 'order_items': [[1001,101,'咖啡豆',2,1500],[1002,101,'滤纸',1,500],[1003,102,'纸杯',3,400],
                 [1004,103,'茶叶',1,2000],[1005,103,'杯子',2,600],[1006,103,'勺子',1,300],
                 [1007,104,'水壶',1,5000],[1008,105,'布袋',2,800]],
}
VARIANTS = ['base','paid105','cancel101','split_item','same_name','all_pending','new_customer']
TITLES = {
 'base': ('原始17行','四位客户、五张订单、八条明细。'),
 'paid105': ('变化1：105已支付','从原始快照开始，把105改成paid；其他字段不变。'),
 'cancel101': ('变化2：101取消','从原始快照开始，把101改成cancelled；其他字段不变。'),
 'split_item': ('变化3：拆分同额明细','把1005数量改为1，新增1009：订单103、杯子、1件、600分。'),
 'same_name': ('变化4：两位客户同名','把客户2的姓名也改成阿林店；客户身份仍由编号区分。'),
 'all_pending': ('变化5：全部待支付','把所有订单改成pending，仍需保留每位客户。'),
 'new_customer': ('变化6：新增未下单客户','新增客户5、新店、Dunedin；没有新增订单。'),
 'B': ('新需求B','从原始快照同时调整四条明细，并把105改为paid；请重新手算。'),
 'C': ('新需求C','客户重新编号和改名，104与105已支付，102的明细改变；请从空白查询开始。'),
}

def dataset(snapshot_id):
    data=copy.deepcopy(BASE)
    items={r[0]:r for r in data['order_items']}
    orders={r[0]:r for r in data['orders']}
    if snapshot_id=='paid105': orders[105][2]='paid'
    elif snapshot_id=='cancel101': orders[101][2]='cancelled'
    elif snapshot_id=='split_item':
        items[1005][3]=1;data['order_items'].append([1009,103,'杯子',1,600])
    elif snapshot_id=='same_name': data['customers'][1][1]='阿林店'
    elif snapshot_id=='all_pending':
        for order in data['orders']: order[2]='pending'
    elif snapshot_id=='new_customer': data['customers'].append([5,'新店','Dunedin'])
    elif snapshot_id=='B':
        items[1001][3]=1;items[1003][3]=5;items[1005][3]=1;items[1006][4]=400;orders[105][2]='paid'
    elif snapshot_id=='C' or snapshot_id.startswith(('N-','H-')):
        offset=10 if snapshot_id=='C' else 10*int(snapshot_id[2:])
        names=['松柏店','海湾店','星辰店','新桥店']
        for i,row in enumerate(data['customers']):
            row[0]+=offset;row[1]=names[i] if snapshot_id=='C' else f'{"校验" if snapshot_id.startswith("H-") else "练习"}{snapshot_id[2:]}·{names[i]}'
        for row in data['orders']: row[1]+=offset
        orders[104][2]='paid';orders[105][2]='paid'
        items[1003][3]=2;items[1003][4]=500
        if snapshot_id.startswith(('N-','H-')):
            n=int(snapshot_id[2:]);items[1001][3]=n%7+1;items[1006][4]=300+(n%9)*100
    elif snapshot_id!='base': raise ValueError('Unknown SQL snapshot')
    return data

def content_version(data):
    return hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]

def create_snapshot(folder,snapshot_id):
    data=dataset(snapshot_id);version=content_version(data)
    path=Path(folder)/f'{snapshot_id}-{version}.sqlite'
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():
        temp=path.with_suffix('.sqlite.tmp')
        try:
            with sqlite3.connect(temp) as conn:
                conn.executescript(SCHEMA)
                for name,cols in COLUMNS.items():
                    conn.executemany(f'INSERT INTO {name} VALUES ({",".join("?" for _ in cols)})',data[name])
                conn.commit()
            temp.replace(path)
        finally: temp.unlink(missing_ok=True)
    # Verify immutable fixtures rather than accepting edited files under old IDs.
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as conn:
        for name in COLUMNS:
            rows=[list(r) for r in conn.execute(f'SELECT * FROM {name} ORDER BY 1')]
            if rows!=sorted(data[name],key=lambda r:r[0]):
                raise RuntimeError(f'提供的SQL快照已改变，不能继续把它当作原快照：{path}')
    title,description=TITLES.get(snapshot_id,(f'新需求{snapshot_id}','新的客户编号、姓名和金额；原任务与帮助记录继续保留。'))
    return {'id':snapshot_id,'title':title,'description':description,'version':version,
            'kind':'variant' if snapshot_id in VARIANTS[1:] else ('base' if snapshot_id=='base' else 'construction'),
            'path':str(path),'file_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'tables':{name:{'columns':cols,'rows':data[name]} for name,cols in COLUMNS.items()}}

def public_snapshot(snapshot):
    return {k:copy.deepcopy(v) for k,v in snapshot.items() if k not in {'file_sha256'}}

def report_rows(data):
    totals={order[0]:sum(item[3]*item[4] for item in data['order_items'] if item[1]==order[0]) for order in data['orders']}
    result=[]
    for customer in sorted(data['customers'],key=lambda r:r[0]):
        paid=[order for order in data['orders'] if order[1]==customer[0] and order[2]=='paid']
        result.append([customer[0],customer[1],len(paid),sum(totals[o[0]] for o in paid)])
    return result

def expected_result(task_id,snapshot_id,threshold=0):
    data=dataset(snapshot_id);customers=data['customers'];orders=data['orders'];items=data['order_items']
    totals={order[0]:sum(item[3]*item[4] for item in items if item[1]==order[0]) for order in orders}
    if task_id=='select_paid':
        columns=['order_id','customer_id'];rows=[[o[0],o[1]] for o in sorted(orders) if o[2]=='paid']
    elif task_id=='null_city':
        columns=['customer_id','name'];rows=[[c[0],c[1]] for c in sorted(customers) if c[2] is None]
    elif task_id=='line_total':
        columns=['item_id','line_cents'];rows=[[i[0],i[3]*i[4]] for i in sorted(items) if i[1]==101]
    elif task_id in {'order_totals','having'}:
        columns=['order_id','order_cents'];rows=[[oid,total] for oid,total in sorted(totals.items()) if task_id=='order_totals' or total>=threshold]
    elif task_id in {'joined_rows','paid_lines'}:
        columns=['order_id','status','item_id','line_cents'];rows=[]
        for o in sorted(orders):
            if task_id=='paid_lines' and o[2]!='paid':continue
            for i in sorted(items):
                if i[1]==o[0]:rows.append([o[0],o[2],i[0],i[3]*i[4]])
    elif task_id=='expanded_report':
        columns=['customer_id','name','order_id','item_id','line_cents'];rows=[]
        for c in sorted(customers):
            paid=[o for o in sorted(orders) if o[1]==c[0] and o[2]=='paid']
            if not paid:rows.append([c[0],c[1],None,None,None])
            for o in paid:
                for i in sorted(items):
                    if i[1]==o[0]:rows.append([c[0],c[1],o[0],i[0],i[3]*i[4]])
    elif task_id in {'left_on','left_where'}:
        columns=['customer_id','name','order_id','status'];rows=[]
        for c in sorted(customers):
            paid=[o for o in sorted(orders) if o[1]==c[0] and o[2]=='paid']
            if paid:
                rows.extend([[c[0],c[1],o[0],o[2]] for o in paid])
            elif task_id=='left_on':rows.append([c[0],c[1],None,None])
    elif task_id=='parameter':
        columns=['item_id'];rows=[[i[0]] for i in sorted(items) if i[4]>=threshold]
    else:
        columns=['customer_id','name','paid_orders','revenue_cents'];rows=report_rows(data)
        if task_id.startswith('build-'):rows=[r for r in rows if r[3]>=threshold]
    return {'columns':columns,'rows':rows}

def construction_thresholds(snapshot_id):
    if snapshot_id=='B':return [0,1600,3000,4000,4001]
    if snapshot_id=='C':return [0,1600,4500,8500,8501]
    amounts=sorted(set(r[3] for r in report_rows(dataset(snapshot_id))))
    return list(dict.fromkeys([0]+amounts+[max(amounts)+1]))

# Independent, literal hand calculation fixtures. A change to data or oracle that
# disagrees must fail loudly instead of silently redefining correct answers.
assert report_rows(dataset('base'))==[[1,'阿林店',2,4700],[2,'阿莫店',1,3500],[3,'陈记',0,0],[4,'吴记',0,0]]
assert report_rows(dataset('B'))==[[1,'阿林店',2,4000],[2,'阿莫店',1,3000],[3,'陈记',1,1600],[4,'吴记',0,0]]
assert report_rows(dataset('C'))==[[11,'松柏店',2,4500],[12,'海湾店',2,8500],[13,'星辰店',1,1600],[14,'新桥店',0,0]]
