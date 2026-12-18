"""Learning content for the real-file Python pilot.

The fixed walkthrough is a teaching example. It is not an execution trace of a
learner's code. Real execution is owned by the runner, and assistance is recorded
by the engine for the current task instance.
"""

import csv
import io


DEMO_CSV = """order_id,item,quantity,status
A01,笔记本,2,confirmed
A02,文件夹,4,cancelled
A03,签字笔,3,confirmed
A04,订书机,1,pending
A05,便签,5,confirmed
"""

INDEPENDENT_CSV = """order_id,item,quantity,status
B01,手套,2,confirmed
B02,护目镜,5,confirmed
B03,口罩,8,cancelled
B04,围裙,3,confirmed
B05,耳塞,1,confirmed
"""

DEMO_CODE = '''import csv

def summarize_orders(csv_path):
    order_count = 0
    unit_count = 0
    with open(csv_path, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["status"] == "confirmed":
                order_count += 1
                unit_count += int(row["quantity"])
    return {"order_count": order_count, "unit_count": unit_count}
'''

PRACTICE_CODE = '''import csv

def summarize_orders(csv_path):
    # TODO 1：把两个 None 换成开始记账时应该有的数字。
    order_count = None
    unit_count = None
    with open(csv_path, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            # TODO 2：把 False 换成“这条订单已经确认”的判断。
            if False:
                # TODO 3：用两行累计代替 pass：一行记单数，一行记件数。
                pass
    return {"order_count": order_count, "unit_count": unit_count}
'''

CHALLENGE_CODE = '''import csv

def summarize_large_orders(csv_path, minimum_qty):
    # 只统计已确认、并且每单件数至少达到 minimum_qty 的订单。
    # 返回两个整数：{"order_count": 单数, "unit_count": 件数}
    # 从这里自己组织代码；文件打开语法可以查看参考卡。
    pass
'''

CHALLENGE_ANSWER = '''import csv

def summarize_large_orders(csv_path, minimum_qty):
    order_count = 0
    unit_count = 0
    with open(csv_path, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            quantity = int(row["quantity"])
            if row["status"] == "confirmed" and quantity >= minimum_qty:
                order_count += 1
                unit_count += quantity
    return {"order_count": order_count, "unit_count": unit_count}
'''

ANSWERS = {"practice": DEMO_CODE, "challenge": CHALLENGE_ANSWER}

HINTS = {
    "practice": [
        "先在数据里找一条 confirmed 和一条 cancelled。哪一条可以进入统计？"
        "单数是在数订单，件数是在加 quantity；这两个数字的变化不一样。",
        "两个累计值应在循环开始前准备好。每次循环先看 row['status']；"
        "符合条件后，单数增加1，件数增加这一行的数量。quantity 读出来是文本，要先用 int 转成整数。",
        "条件可以写成 if row['status'] == 'confirmed':。"
        "在这个条件里面分别累计 order_count 和 unit_count。"
        "别把两个起始值放进循环；return 要等全部行读完再执行。",
    ],
    "challenge": [
        "每一行要同时满足两个条件：状态是什么、数量达到多少？"
        "请各找一条取消但数量很大的订单，以及一条数量刚好等于门槛的已确认订单，分别判断。",
        "先用 quantity = int(row['quantity']) 得到数字，再分别检查状态和数量。"
        "两个判断用 and 连接；“至少”包含刚好相等的情况。",
        "过滤条件可以写成：if row['status'] == 'confirmed' and quantity >= minimum_qty:。"
        "符合条件之后才累计单数与件数；循环外返回两个整数。",
    ],
}

LESSON = {
    "id": "P-CSV-01",
    "title": "把一份订单表，变成两个可靠的数字",
    "subtitle": "真实文件 · Python 条件统计",
    "intro": "你会拿到一份订单表。有人取消了订单，也有人还没确认。"
    "你要让程序只统计已经确认的订单：几单、几件。最后换一份文件、增加一个条件再做一次。",
    "start_label": "先用3分钟看看从哪里开始",
    "estimated_time": "主线约45–60分钟，可随时保存离开；补课时间另计。",
    "diagnostics": [
        {
            "id": "dictionary",
            "input": {"kind": "dictionary", "key": "status", "label": "写出取值表达式", "placeholder": "在这里输入 Python 表达式"},
            "prompt": "row = {'status': 'confirmed'}。本题练习方括号取值，请用 row[...] 写出取出状态的 Python 表达式。",
            "explanation": "方括号里填列名 status，取出来的值才是 confirmed。列名像柜子的标签，值是柜子里的东西。",
            "remediation": {
                "title": "先补：从字典取一格数据",
                "body": "把 {'item': '笔记本', 'quantity': '2'} 看成一小张带标签的记录。"
                "row['item'] 取出笔记本；row['quantity'] 取出文本 '2'。方括号里写的是标签，不是想取出的答案。",
                "retry": {
                    "prompt": "换一条记录：row = {'item': '手套', 'quantity': '5'}。请用方括号 row[...] 写出取出数量的表达式。",
                    "input": {"kind": "dictionary", "key": "quantity", "label": "写出新的取值表达式", "placeholder": "用这次的列名"},
                },
            },
        },
        {
            "id": "accumulation",
            "input": {"kind": "integer", "value": 6, "label": "输入最后的整数", "placeholder": "例如：0"},
            "prompt": "total 从0开始，先执行 total += 2，再执行 total += 4。最后是多少？",
            "explanation": "+= 表示在原来基础上继续加：0 → 2 → 6。它不是把前面的结果换掉。",
            "remediation": {
                "title": "先补：把几次结果加起来",
                "body": "你手里先有0件，拿到3件，再拿到1件，就有4件。"
                "程序中 total += n 就是 total = total + n。起始的0只放在循环前；"
                "如果每次循环都重新写 total = 0，就会忘掉前面已经拿到的东西。",
                "retry": {
                    "prompt": "total 从0开始，依次加3、1、4。最后是多少？",
                    "input": {"kind": "integer", "value": 8, "label": "输入换值后的整数", "placeholder": "自己再累加一次"},
                },
            },
        },
        {
            "id": "boundary",
            "input": {"kind": "boolean", "value": True, "label": "输入 True 或 False", "placeholder": "Python 的真假值"},
            "prompt": "规则是“至少3件”。判断 3 >= 3 的结果是什么？",
            "explanation": ">= 表示大于或等于。所以3件满足“至少3件”；> 则只接受超过3件。",
            "remediation": {
                "title": "先补：至少包含等于",
                "body": "“至少5件”接受5件、6件、7件；4件不够。"
                ">= 把边界上的5也包括进来，> 不包括。True 表示符合，False 表示不符合。",
                "retry": {
                    "prompt": "门槛改成至少5件。判断 5 >= 5，输入 True 或 False。",
                    "input": {"kind": "boolean", "value": True, "label": "输入新的真假判断", "placeholder": "包含刚好等于吗？"},
                },
            },
        },
    ],
    "diagnostic_policy": "这些小检查只帮助选择讲解起点，不计课程通过。不会时先补一个例子再换值试；"
    "你也可以先看完整示范，待补的知识仍会保留标记。",
    "function_primer": {
        "title": "看懂函数交接：传入什么，交回什么",
        "body": [
            "def double(n) 给一段计算起名字。调用 double(3) 时，参数 n 收到数字3；return 把算出的6交回调用者。n 是变量名，同一个名字在下一次调用时可以收到不同数字。",
            "本课运行器负责调用你的函数：文件下拉框决定 csv_path 收到哪个真实文件路径；新条件页的‘每单至少’决定 minimum_qty 收到哪个整数。保留函数名和参数名，不用在代码底部手写调用，也不用把电脑路径抄进代码。",
            "print 显示文字，return 交回结果。即使打印出正确数字，函数没有 return 时，运行器拿到的仍可能是 None。return 左边的缩进决定何时交回；放进循环会提前结束。",
        ],
        "code": "def double(n):\n    return n * 2\n\n# 调用 double(3)：n 收到3，调用者拿到6。",
        "prompt": "现在调用 double(5)，调用者拿到哪个整数？",
        "input": {"kind": "integer", "value": 10, "label": "输入 return 交回的值", "placeholder": "先代入这一次的 n"},
        "explanation": "这次 n 收到5，return 交回5乘2，即10。这是理解小例子的检查，不代表已经会独立写函数。",
        "remediation": "把 n 换成传入的数再算。double(3) 中是3乘2；return 负责把结果交回。不要把函数名、参数名或 print 当作返回值。",
        "retry": {"prompt": "换值再试：double(4) 交回哪个整数？", "input": {"kind": "integer", "value": 8, "label": "输入新调用的返回值", "placeholder": "这次 n 是4"}},
    },
    "concepts": [
        {
            "title": "变量名负责记住值，等号负责存进去",
            "body": "order_count、unit_count 是两个变量名，分别记单数与件数。order_count = 0 把0存给单数；order_count += 1 在已有值上加1。判断用两个等号 ==，例如状态是否等于 confirmed；单个 = 是赋值。这里是在补符号含义，还没有运行你的代码。",
            "code": "total = 0\ntotal += 2  # 此时 total 是2\ntotal += 4  # 此时 total 是6",
        },
        {
            "title": "先读懂文件中的一行",
            "body": "第一行 order_id,item,quantity,status 是四个列名。"
            "A01,笔记本,2,confirmed 表示编号A01的订单，商品是笔记本，买了2件，状态是已确认。"
            "confirmed 是已确认，cancelled 是已取消，pending 是待确认。只选已确认的行。",
            "code": "order_id,item,quantity,status\nA01,笔记本,2,confirmed",
        },
        {
            "title": "读出来的数量，暂时还是文本",
            "body": "csv.DictReader 会把列名和一行内容配成字典。"
            "row['quantity'] 得到的是文本 '2'，带引号。要把件数加起来，先用 int('2') 得到数字2。"
            "'2' 和 '3' 拼在一起是 '23'；数字2加3才是5。",
            "code": "row = {'order_id': 'A01', 'item': '笔记本', 'quantity': '2', 'status': 'confirmed'}\nquantity = int(row['quantity'])  # 数字2",
        },
        {
            "title": "单数和件数，各记一本账",
            "body": "一条符合条件的订单，让单数增加1；件数则增加这一行的quantity。"
            "笔记本订单是1单、2件，签字笔订单是1单、3件。不能把单数也直接加quantity。"
            "两个累计值从0开始，只在循环前准备一次。",
            "code": "order_count += 1\nunit_count += int(row['quantity'])",
        },
        {
            "title": "让程序自己一行一行读",
            "body": "open 按你选择的路径打开真实文件；encoding='utf-8' 用来读中文。"
            "newline='' 让csv模块处理换行。with 这一段结束时会关闭文件。"
            "for 每次拿到一行，if 只让符合条件的行进入累计。这些文件打开参数可以随时查看，不必背写。",
            "code": "with open(csv_path, encoding='utf-8', newline='') as file:\n    for row in csv.DictReader(file):\n        # 这里每次处理一行\n        pass",
        },
        {
            "title": "全部处理完，再交回结果",
            "body": "先对齐缩进：两个起始值和return都在def里面，同样缩进4个空格；return不属于for或if。return放在循环外，让所有行都有机会被处理。"
            "把return放在循环里，可能第一行就提前结束。"
            "本课要求交回一个字典，里面有order_count和unit_count两个整数；运行器会把它们显示出来。",
            "code": 'return {"order_count": order_count, "unit_count": unit_count}',
        },
    ],
    "walkthrough": [
        {"order_id": "A01", "status": "confirmed", "quantity": 2, "order_count": 1, "unit_count": 2,
         "explanation": "已确认，计入：单数加1，件数加2。"},
        {"order_id": "A02", "status": "cancelled", "quantity": 4, "order_count": 1, "unit_count": 2,
         "explanation": "已取消，不进入累计；两本账保持不变。"},
        {"order_id": "A03", "status": "confirmed", "quantity": 3, "order_count": 2, "unit_count": 5,
         "explanation": "已确认，再加1单、3件，现在2单5件。"},
        {"order_id": "A04", "status": "pending", "quantity": 1, "order_count": 2, "unit_count": 5,
         "explanation": "还没确认，不计入，保持2单5件。"},
        {"order_id": "A05", "status": "confirmed", "quantity": 5, "order_count": 3, "unit_count": 10,
         "explanation": "已确认，最后加1单、5件，合计3单10件。"},
    ],
    "walkthrough_label": "固定示例演示：帮助理解累计，不是你当前代码的执行轨迹。",
    "example": {
        "code": DEMO_CODE,
        "csv": DEMO_CSV,
        "initial_prediction": {"order_count": 3, "unit_count": 10},
        "steps": [
            "先圈出A01、A03、A05，它们都是confirmed。",
            "准备两个0，分别记录单数和件数。",
            "逐行读取，只有confirmed的行才累计。",
            "全部读完，再return两个整数。点击运行完整示范才会真正执行代码。",
        ],
    },
    "practice_steps": [
        "在‘这次运行哪个文件’选择 orders_demo.csv。下方路径是实际文件位置；无需把路径抄到代码。重新打开时先看当前内容，不会强制还原你的修改。",
        "点‘编辑CSV文本’，找到以A05开头的整行，只把quantity位置的5改成7，保留编号、逗号、商品和confirmed。若这一格已经是7，保留它即可。",
        "点‘表格预览’，自己勾出该计入的订单，再填写几单、几件。勾选只是你的预测，不会替程序过滤文件。点‘保存文件与草稿’，确认显示已保存。",
        "到代码框按TODO依次完成起始值、状态判断、两次累计。None表示还没填写数值；False使分支暂不执行；pass只占位置。保留函数名、参数和返回格式，缩进用4个空格。",
        "点‘运行我选的文件’，再看下方‘应该得到’与‘实际返回’。这次只跑当前CSV；对照结果及代码快照，定位一个问题再改，不会因此直接标为提交通过。",
        "在文件下拉框改选 header_only.csv。保留代码，先看它只剩四个列名；不要把文件删成空白。点‘清空当前预测，重新判断’，再填写这份文件的预测；原运行记录里的预测会保留。",
        "再次点‘运行我选的文件’。没有订单，for循环不进入任何一行，两个起始值应保持为0；这与缺少表头的空文件不同。",
        "点‘提交本次练习’，让同一份代码接受多份有效文件的检查。通过后再打开新条件任务；之前的文件、失败和帮助记录会保留。",
    ],
    "practice_bridge": "这次保留文件读取外壳，撤去起始值、条件与累计。先改真实CSV，再自己写TODO；示范代码没有自动复制到草稿里。",
    "prediction_note": "勾选和预测只记录你的判断，不会改写CSV，也不会替代码筛行。换文件、改CSV或改门槛后，旧预测仍会保留，请重新核对；不要把旧数字当成新情境的答案。",
    "header_only_note": "header_only.csv的原始版本保留四个列名，没有订单行；若你后来改过内容，以当前CSV文本为准。for读不到订单，累计变量保持起始值。完全空白的文件连列名都没有，属于输入格式错误，不能当成0单0件。",
    "challenge_steps": [
        "先确认当前文件和‘每单至少’的数值。运行器会把它们分别交给csv_path和minimum_qty，不要在代码里写死文件名或门槛。",
        "按状态、数量两个条件重新勾选订单并填写预测。取一条取消的大订单、一条刚好等于门槛的已确认订单，分别说明为什么算或不算。",
        "从函数外壳组织读取、判断、累计和return。文件读取语法卡可随时查看；提示逐层展开，完整答案不会替换你的草稿。",
        "先运行当前文件并对照结果。再只改页面门槛，保持代码不变，重新预测并运行，观察程序是否真的使用了minimum_qty。",
        "最后提交多文件检查。需要重新尝试无本题帮助的新情境时，另开新任务；旧题与帮助记录继续保留。",
    ],
    "challenge_variations": "第一次的新条件文件未被修改时：先用门槛3，再改成1，最后改成6；每次先预测、再运行同一份代码。这里不自动填预测，也不替你改门槛。后续新实例请按它自己的文件和门槛重新判断。",
    "reflection_prompts": [
        "如果把起始的0放进for循环，前面已经算过的订单会怎样？先用两条已确认订单口头或纸上说明。",
        "为什么只有表头时仍能得到两个0？请指出哪两行先执行、哪一段不会执行。",
        "只改门槛、不改代码时，为什么结果应该随条件变化？请说出minimum_qty从哪里来。",
    ],
    "challenge_intro": "仓库要优先处理大订单。只统计已经确认，并且每单数量至少达到minimum_qty的订单。"
    "刚好等于门槛也要计入；取消的订单再大也不计入。这次只给函数外壳，请自己组织读取、判断和累计。",
    "challenge_prediction": "先看实际选中的文件和当前门槛，在纸上或预测框里算一遍。每换一个门槛，都重新判断哪些行应该计入。",
    "file_contract": [
        "CSV第一行是四个唯一列名：order_id、item、quantity、status；列顺序可以改变。",
        "一行是一张订单，order_id不能重复；quantity是1–999的整数文本。",
        "status只能是confirmed、cancelled或pending。商品名可含中文；含逗号时按CSV规则用双引号包住。",
        "只有表头也算有效文件，应该返回0单0件；空文件、缺列、坏数量不是本课有效输入。",
        "文件格式检查由程序提供，你这节练的是统计逻辑。发现文件格式错误时，先修文件再运行。",
        "程序可以读取输入文件，不能改写它。代码必须使用传入的csv_path，不能固定只读演示文件。",
    ],
    "structure_reference": [
        "def下一层（4个空格）：放每次调用都要重新准备的累计变量；变量先准备，再进入文件循环。",
        "with下一层（8个空格）：放for。for下一层（12个空格）：放每一行的判断。if下一层（16个空格）：只在条件成立时累计。",
        "读完所有行后：return退回def下一层（4个空格），与起始变量对齐。只在文件结束后交回结果；别把return留在for里。",
        "每个冒号引出下一层。按Tab可插入4个空格；页面的‘查看缩进’只帮助你看清现有空格，不会替你重排代码。",
    ],
    "syntax_reference": "import csv\n\nwith open(csv_path, encoding='utf-8', newline='') as file:\n    for row in csv.DictReader(file):\n        pass\n\n# 列名取值：row['quantity']\n# 文本变整数：int('2')\n# 大于或等于：quantity >= minimum_qty",
    "help_policy": "提示随时可以看，不扣罚，也不会替换你的草稿。看过本题提示或答案后，会如实记录为有帮助的尝试。"
    "做一份新任务时会另记帮助情况；“本次未调用帮助”只描述这次记录，不代表能力认证。",
    "completion_next": "这次练习通过，说明你在本课约定的有效CSV上完成了读取和统计。"
    "下一步尝试一个新条件；之后还要学习坏数据处理、异常和更大的文件。这些后续能力仍在完整建设范围内。",
    "review_intro": "隔一段时间再来，可以打开一份新的任务，从较少的代码提示开始重做。"
    "这是你手动发起的复习，不会自动安排提醒，也不阻塞后续学习。",
    "references": [
        {"label": "Python官方：csv与DictReader", "url": "https://docs.python.org/3.11/library/csv.html"},
        {"label": "Python官方：文件读写、with与encoding", "url": "https://docs.python.org/3.11/tutorial/inputoutput.html#reading-and-writing-files"},
        {"label": "Python官方：int函数", "url": "https://docs.python.org/3.11/library/functions.html#int"},
    ],
    "scope": "本课支持真实CSV读取、条件筛选、整数累计和调整一个业务条件。"
    "尚不能据此宣称会处理任意Excel、脏数据、重复订单清洗、大文件或生产数据管道。"
    "SQL三表工作台与Docker故障实验可从侧栏分别打开；Docker实作需要本机引擎。数据、机器学习、RAG与优化继续按完整范围建设。",
}


def make_challenge(index: int) -> dict:
    """Return a fresh public dataset; index 1 is the specified B dataset.

    Later instances keep the same skill but change the threshold and cases.
    Expected values are deliberately not part of this payload; the real engine
    computes public expectations and independently checks unseen valid inputs.
    """
    if isinstance(index, bool) or not isinstance(index, int) or index < 1:
        raise ValueError("challenge index must be a positive integer")
    if index == 1:
        return {
            "csv": INDEPENDENT_CSV,
            "minimum_qty": 3,
            "name": "新条件：已确认的大订单",
        }
    threshold = 2 + (index * 3) % 8
    # A quantity exactly at the boundary, one below it, two valid larger
    # orders, and large cancelled/pending orders. Shuffle the presentation
    # deterministically so position is not a reliable decision rule.
    rows = [
        (f"N{index:03d}-01", "工作手套", threshold, "confirmed"),
        (f"N{index:03d}-02", "收纳袋", threshold + 5, "cancelled"),
        (f"N{index:03d}-03", "标签纸", threshold - 1, "confirmed"),
        (f"N{index:03d}-04", "文件盒", threshold + 2, "confirmed"),
        (f"N{index:03d}-05", "保护套", threshold + 6, "pending"),
        (f"N{index:03d}-06", "刀,叉套装", threshold + 3 + index % 4, "confirmed"),
    ]
    shift = index % len(rows)
    rows = rows[shift:] + rows[:shift]
    if index % 2:
        rows.reverse()
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["order_id", "item", "quantity", "status"])
    writer.writerows(rows)
    return {"csv": stream.getvalue(), "minimum_qty": threshold,
            "name": f"新条件第{index}次：按当前门槛重新判断"}
