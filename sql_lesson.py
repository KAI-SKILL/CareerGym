"""Plain-language SQL learning content; reference solutions stay server-side.

LESSON is safe for the initial learning page. REFERENCES and HINTS must only
be returned through the recorded help endpoint, never copied into bootstrap.
"""

REFERENCES = {
    'select_paid': """SELECT order_id, customer_id
FROM orders
WHERE status = 'paid'
ORDER BY order_id;""",
    'null_city': """SELECT customer_id, name
FROM customers
WHERE city IS NULL
ORDER BY customer_id;""",
    'line_total': """SELECT item_id, qty * unit_price_cents AS line_cents
FROM order_items
WHERE order_id = 101
ORDER BY item_id;""",
    'order_totals': """SELECT order_id, SUM(qty * unit_price_cents) AS order_cents
FROM order_items
GROUP BY order_id
ORDER BY order_id;""",
    'joined_rows': """SELECT o.order_id, o.status, i.item_id,
       i.qty * i.unit_price_cents AS line_cents
FROM orders AS o
JOIN order_items AS i ON i.order_id = o.order_id
ORDER BY o.order_id, i.item_id;""",
    'paid_lines': """SELECT o.order_id, o.status, i.item_id,
       i.qty * i.unit_price_cents AS line_cents
FROM orders AS o
JOIN order_items AS i ON i.order_id = o.order_id
WHERE o.status = 'paid'
ORDER BY o.order_id, i.item_id;""",
    'left_on': """SELECT c.customer_id, c.name, o.order_id, o.status
FROM customers AS c
LEFT JOIN orders AS o
  ON o.customer_id = c.customer_id AND o.status = 'paid'
ORDER BY c.customer_id, o.order_id;""",
    'left_where': """SELECT c.customer_id, c.name, o.order_id, o.status
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id
WHERE o.status = 'paid'
ORDER BY c.customer_id, o.order_id;""",
    'expanded_report': """SELECT c.customer_id, c.name, o.order_id, i.item_id,
       i.qty * i.unit_price_cents AS line_cents
FROM customers AS c
LEFT JOIN orders AS o
  ON o.customer_id = c.customer_id AND o.status = 'paid'
LEFT JOIN order_items AS i ON i.order_id = o.order_id
ORDER BY c.customer_id, o.order_id, i.item_id;""",
    'report': """SELECT c.customer_id, c.name,
       COUNT(DISTINCT o.order_id) AS paid_orders,
       COALESCE(SUM(i.qty * i.unit_price_cents), 0) AS revenue_cents
FROM customers AS c
LEFT JOIN orders AS o
  ON o.customer_id = c.customer_id AND o.status = 'paid'
LEFT JOIN order_items AS i ON i.order_id = o.order_id
GROUP BY c.customer_id, c.name
ORDER BY c.customer_id;""",
    'parameter': """SELECT item_id
FROM order_items
WHERE unit_price_cents >= :threshold
ORDER BY item_id;""",
    'having': """SELECT order_id, SUM(qty * unit_price_cents) AS order_cents
FROM order_items
GROUP BY order_id
HAVING SUM(qty * unit_price_cents) >= :threshold
ORDER BY order_id;""",
    'build-B': """SELECT c.customer_id, c.name,
       COUNT(DISTINCT o.order_id) AS paid_orders,
       COALESCE(SUM(i.qty * i.unit_price_cents), 0) AS revenue_cents
FROM customers AS c
LEFT JOIN orders AS o
  ON o.customer_id = c.customer_id AND o.status = 'paid'
LEFT JOIN order_items AS i ON i.order_id = o.order_id
GROUP BY c.customer_id, c.name
HAVING COALESCE(SUM(i.qty * i.unit_price_cents), 0) >= :threshold
ORDER BY c.customer_id;""",
}
REFERENCES['robustness'] = REFERENCES['report']


def _step(id, title, group, goal, explanation, actions, columns,
          prediction_prompt, reflection_prompt, *, starter_sql='',
          snapshot_id='base', threshold=0, kind='step', **extra):
    return dict(id=id, title=title, group=group, kind=kind, goal=goal,
                explanation=explanation, actions=actions, columns=columns,
                starter_sql=starter_sql, snapshot_id=snapshot_id,
                threshold=threshold, prediction_prompt=prediction_prompt,
                reflection_prompt=reflection_prompt, **extra)


STEPS = [
    _step('select_paid', '先找出已经支付的订单', '1 挑出需要的行',
          '从orders选择已支付订单，只输出order_id和customer_id，按订单编号升序排列。',
          '先看orders表的每一行：一行是一张订单。status记录状态，paid是已支付，pending是待支付，cancelled是已取消。SELECT后写要看的列，FROM后写表名；WHERE决定留下哪些原始行。文本值写在单引号里，例如\'paid\'。ORDER BY order_id把结果按订单编号从小到大排好。',
          ['先在数据表找出paid订单，把编号写进预测。',
           '补全草稿中的条件；不要改变原数据或把编号写死。',
           '运行并对照预测；再点“检查这一步”确认查询适用于检查数据。'],
          ['order_id', 'customer_id'], '哪些订单编号应出现？它们分别属于哪位客户？',
          '如果paid改为pending，这个WHERE条件会留下什么订单？',
          starter_sql="SELECT order_id, customer_id\nFROM orders\nWHERE -- 在这里写状态条件\nORDER BY order_id;"),
    _step('null_city', '城市未知，应该怎样找', '1 挑出需要的行',
          '找出city未知的客户，输出customer_id和name，按客户编号升序排列。',
          'NULL表示没有已知值，不等于空字符串，也不等于0。先尝试city = NULL，观察是否符合你在表里看到的记录；普通等号不能把未知判成相等。检查是否为未知要写city IS NULL。结果为空也是一次真实查询结果，必须与问题要求对照，不能只看有没有报错。',
          ['在customers表找到city显示NULL的那一行，写下预测。',
           '尝试查询，再使用IS NULL检查未知值。',
           '只输出要求的两列，检查查询并写一句差异原因。'],
          ['customer_id', 'name'], '哪个客户的城市未知？不是哪座城市名字最短。',
          '为什么city = NULL和city IS NULL的结果会不同？'),
    _step('line_total', '先算一条明细多少钱', '2 从明细算到订单',
          '查询订单101的明细，输出item_id和line_cents，按明细编号升序排列。',
          '订单101买了两包咖啡豆和一份滤纸。数量乘单价，分别是3000分和500分；把同一订单的明细加起来，才得到这张订单的3500分。现在先只算每一行：qty * unit_price_cents。AS line_cents只是给这个计算结果起一个列名，不会改动原表。金额统一用整数分；这里没有税、折扣或汇率。',
          ['点击订单101，找到对应明细并手算两行金额。',
           '写SELECT，计算乘法，并只保留order_id=101的明细。',
           '可把查询中的101改成103再运行，观察新结果；这属于探索。检查本步前改回101，因为本步目标明确是订单101。'],
          ['item_id', 'line_cents'], '订单101每条明细分别是多少分？写明细编号和金额。',
          '一条明细金额和一张订单总额有什么不同？'),
    _step('order_totals', '同一订单的明细放在一起算', '2 从明细算到订单',
          '为每张订单计算全部明细总额，输出order_id和order_cents，按订单编号升序排列。',
          '先把order_id相同的明细圈成一组。GROUP BY就是告诉数据库：订单号相同的放在一起计算；SUM把这一组的每条金额加起来。原来订单101有两行明细，分组后只输出一行订单总额。这叫改变了“一行代表什么”：从一条明细变成一张订单。本步包括所有状态的订单，暂时不筛paid。',
          ['在数据区按订单号观察或圈选同组明细，先算出每组金额。',
           '去掉只查101的限制，按order_id分组，对qty乘单价求SUM。',
           '给总额列起名order_cents，显式排序，运行并与手算逐行对照。'],
          ['order_id', 'order_cents'], '写出每张订单的编号和总额；哪些明细被放进同一组？',
          '为什么分组后行数变少了？此时一行代表什么？'),
    _step('joined_rows', '把订单状态接到每条明细旁边', '3 亲眼看见连接展开',
          '连接orders和order_items，输出order_id、status、item_id、line_cents，按订单号、明细号升序排列。',
          'orders里一行是一张订单，order_items里一行是一条明细。JOIN按两边的order_id配对：订单101会与自己的两条明细各配一次，订单103会配三次。编号重复出现在结果里并不意味着多出订单，而是每条明细都带上了所属订单的信息。o和i是表的短名字，o.order_id明确表示orders里的编号。',
          ['先预测101和103分别会出现几行，再点击它们查看对应明细。',
           '用订单编号连接两表；不要把order_id和item_id当成相同的身份。',
           '暂时不分组、不筛状态，运行后数一数结果行。'],
          ['order_id', 'status', 'item_id', 'line_cents'], '订单101和103各出现几行？整张结果表应有几行？',
          '连接后的这一行是一张订单，还是一条带订单信息的明细？'),
    _step('paid_lines', '只留下已支付明细，别把它们当订单数', '3 亲眼看见连接展开',
          '在两表连接结果中只保留paid，输出相同四列，按订单号、明细号升序排列。',
          '沿用刚才的两表连接，但现在只留下paid订单的明细。过滤依据是订单状态，每条明细的金额依然是数量乘单价。请先数不同的订单编号，再数明细行：这两个数字可能不同。筛选只是删去不符合条件的行，没有自动把一张订单的多条明细合在一起。',
          ['从上一步自己的草稿继续，或者重新写同样的连接。',
           '加入paid条件，预测留下哪些订单及多少条明细。',
           '运行后对照行数和金额；说明为什么明细行数不能直接作为订单数。'],
          ['order_id', 'status', 'item_id', 'line_cents'], 'paid订单包含几条明细？这些明细金额相加是多少分？',
          '为什么不能把此结果的行数直接称为已支付订单数？'),
    _step('left_on', '把paid写在连接条件里', '4 保留没有已支付订单的客户',
          '把每位客户与其paid订单左连接，输出customer_id、name、order_id、status，按客户号、订单号排序。',
          '店长要看到每位客户，所以从customers出发。LEFT JOIN会保留左边客户，即使右边没有符合ON条件的订单；这时右边订单列显示NULL。把paid写在ON里，意思是“给这个客户寻找已支付订单”。陈记有待支付订单，吴记没有任何订单；两者都没有符合条件的paid订单，但仍要保留客户行。下面是专门用于比较的教学查询，运行它不代表已经完成最终三表报表。',
          ['先预测陈记与吴记会不会出现，订单号位置会是什么。',
           '运行本步提供的ON示范，查看客户是否全部保留。',
           '检查本步后，到下一步比较WHERE版本；两次草稿和结果分别保留。'],
          ['customer_id', 'name', 'order_id', 'status'], '陈记、吴记是否出现？各自的order_id和status应该显示什么？',
          '客户仍存在但订单列为NULL，表达的是怎样的事实？',
          starter_sql=REFERENCES['left_on'], demo_sql=REFERENCES['left_on']),
    _step('left_where', '再把同一条件放到WHERE', '4 保留没有已支付订单的客户',
          '实际运行paid放在WHERE的对照查询，输出同样四列和顺序；说明哪些客户消失了。',
          '这次先按客户编号左连接，再用WHERE筛整个连接结果。只有状态确实是paid的行会留下，pending和右边补出的NULL行都会被筛掉。对照上一步，观察客户3、4发生了什么。本步要求执行这个对照版本，所以本步查询可以通过；但它不满足最终“全部客户都出现”的报表口径。如果另一个业务只要已支付客户，这个WHERE版本可以合理，不能背成“WHERE永远错”。',
          ['先预测相较ON版本会少哪些客户。',
           '真实运行WHERE示范，与上一任务的结果比较。',
           '在原因框写出消失的客户和原因，不要只写“ON更好”。'],
          ['customer_id', 'name', 'order_id', 'status'], '哪个客户会消失？哪个客户仍可能有多行？',
          '本题为何需要ON版本？换成什么业务口径时WHERE版本可以合理？',
          starter_sql=REFERENCES['left_where'], demo_sql=REFERENCES['left_where']),
    _step('expanded_report', '先看三表展开，一行究竟是什么', '5 合成报表，检查数的是什么',
          '从全部客户出发，接上paid订单与明细。输出客户编号、姓名、订单编号、明细编号、行金额，按客户号、订单号、明细号排序。',
          '把前面两种连接合起来，但先不做任何计数或求和。客户的一张订单可能有多条明细，因此同一客户、同一订单会反复出现。没有paid订单的客户仍有一行，右侧订单号、明细号和行金额为NULL。先看清这张展开表，再决定怎样统计；这一步通过只说明你看到了连接结果，还不是最终客户报表。',
          ['先预测客户1会展开几行，客户3和4会出现什么。',
           '运行提供的三表展开示范，沿着客户号→订单号→明细号查看每一行。',
           '在预测或解释里明确选择：最终要数客户、订单还是明细？再进入汇总步骤。'],
          ['customer_id', 'name', 'order_id', 'item_id', 'line_cents'], '客户1有几行？客户3、4右边哪些列为NULL？最终想数的是客户、订单还是明细？',
          '客户1的展开行数与不同订单数一样吗？客户3那一行为什么不是一张真实订单？',
          starter_sql=REFERENCES['expanded_report'], demo_sql=REFERENCES['expanded_report']),
    _step('report', '自己合成每位客户的小报表', '5 合成报表，检查数的是什么',
          '保留全部客户，统计paid订单数与明细总额，输出指定四列，按customer_id升序排列。',
          '先观察三表展开，再决定要数客户、订单还是明细。本题要数订单身份：同一订单接出多条明细时只能计一单，可用COUNT(DISTINCT o.order_id)。没有匹配订单的客户仍保留一行，所以COUNT(*)会把占位行误数成1。SUM没有有效输入时得到NULL；本题确认没有符合口径的订单，要求显示0，因此可用COALESCE把这个汇总NULL转为0。价格本来就是非空整数，不能把此规则推广成“未知价格等于免费”。你也可以先按订单汇总再连接客户，或使用相关子查询；实际结果成立即可。',
          ['点击查看第9步的真实展开记录，先数清订单身份与NULL占位行；若还没有记录，回第9步明确运行。',
           '预测四位客户的订单数和总额，并注明你要数的对象。',
           '自行组织四列汇总查询：保留客户、只算paid、按客户身份分组、显式排序。',
           '运行后逐格对照手算，再检查这一步。原数据正确还不够，下一部分会改变数据。'],
          ['customer_id', 'name', 'paid_orders', 'revenue_cents'], '我数的是客户、订单还是明细？逐个写出客户编号、paid订单数和金额分。',
          '为什么不会漏客户，也不会把一张订单的多条明细数成多单？'),
    _step('parameter', '先认识参数框：换数值，不改查询', '6 先学参数，再筛汇总',
          '找出单价至少达到threshold分的明细，只输出item_id，按明细编号升序排列。',
          ':threshold是从页面参数框传给数据库的整数，不是列名，也不是需要加引号的文字。运行端使用参数绑定；你只改参数框，不需要把1500写死在SQL里。注意这里比较的是单价unit_price_cents，不是数量乘单价，也不是订单总额。先用这个小问题看清参数从哪里进入查询。',
          ['先读参数框1500分，预测哪些明细单价达标。',
           '运行本步示范，再只改参数框，例如改为1501，观察相等的明细是否离开结果。',
           '检查这一步会使用不同参数；一次结果正确不等于参数用对了。'],
          ['item_id'], '哪些item_id的单价至少达到当前参数？',
          '参数改了以后，为什么不应该改SQL中的数字？',
          threshold=1500, starter_sql=REFERENCES['parameter'], demo_sql=REFERENCES['parameter']),
    _step('having', '先算一整单，再判断是否达标', '6 先学参数，再筛汇总',
          '列出全部明细总额至少达到threshold分的订单，输出order_id和order_cents，按订单编号排序。',
          'WHERE先筛原始明细行，HAVING在每组总额算好之后筛组。两条都不到阈值的小金额，加起来可能达标，因此不能提前用WHERE按单条金额删掉它们。本教学小例只看订单总额，不考虑支付状态，所以取消订单104也可能出现；它不能被当作已支付客户收入报表。“至少”包含相等，比较符号是>=。',
          ['先按订单号把明细分组，预测当前阈值下哪些订单留下。',
           '用3500运行示范，再改为3501，观察边界变化。',
           '对照WHERE筛明细和HAVING筛总额的区别，写一句具体解释。',
           '这是跟随示例完成；下一部分的新需求会从空白开始。'],
          ['order_id', 'order_cents'], '先算每张订单总额，再写达到当前阈值的订单编号。',
          '为什么不能先用WHERE qty * unit_price_cents >= :threshold筛掉小额明细？',
          threshold=3500, starter_sql=REFERENCES['having'], demo_sql=REFERENCES['having']),
    _step('robustness', '原查询换一份数据，还成立吗', '7 已有查询经数据变化验证',
          '保留同一业务口径，用原有客户报表查询检查六种独立数据变化。输出四列，按客户编号排序。',
          '这一部分检验已有查询能否适应数据变化。每个变化都从最初17行单独生成，不是在上一个变化上继续修改：订单变paid、订单取消、拆分同额明细、客户同名、全部pending、新增无订单客户。先看当前快照说明，预测受影响的行，再执行已有查询。业务要求没变时，不应为了恢复旧数字而改变统计口径。这份记录叫“已有查询经变化验证”，与下一部分从空白组织新查询分别记录。',
          ['可明确选择把自己之前的报表草稿带到这里；不会把参考答案自动填入。',
           '点击一种数据变化，查看三张真实表，先保存预测。',
           '运行同一查询，对照变化是否合理；分别体验六种变化。',
           '检查会执行基线和六个变化；解释这次是只需重跑，还是发现原查询逻辑要修。'],
          ['customer_id', 'name', 'paid_orders', 'revenue_cents'], '这次数据改了什么？哪些客户行会变化，哪些保持不变？',
          '需要改SQL还是只需重跑？如果修改了SQL，是业务变化还是原逻辑有问题？',
          kind='robustness'),
    _step('build-B', '新需求：从空白写出达标客户', '8 新需求自行组织查询',
          '只联系已支付明细总额至少达到threshold分的客户。输出customer_id、name、paid_orders、revenue_cents，按客户编号升序排列。',
          '这是新数据和新要求。请从空白草稿开始，先算每位客户全部paid明细的总额，再决定是否达到参数门槛。阈值为0时，零订单客户也达标；恰好等于门槛的客户必须保留。可以展开全部真实数据，但首次作答不提供完整预期表或查询骨架。先提交预测再运行；预测可以错，修改前后的预测都会保留。',
          ['查看当前快照，逐个客户手算paid订单数和总额，再判断当前阈值。',
           '把预测写进框内并提交；随后从空白编辑区自行编写查询。',
           '实际运行，说明为何阈值比较不能提前用于单条明细，再提交检查。',
           '需要帮助时可逐级查看；帮助属于本次记录。另开新实例会给新数据和空白草稿，原记录仍保留。'],
          ['customer_id', 'name', 'paid_orders', 'revenue_cents'], '按客户写出我预测的订单数和总额，再列出达到当前threshold的客户。',
          '为什么不能直接按单条明细金额筛阈值？至少举一个多条金额相加的情况。',
          snapshot_id='B', threshold=3000, kind='construction'),
]

# Concrete actions supplement the original 14 goals; these are teaching prompts,
# not expected result tables or an alternative acceptance rule.
_ACTION_GUIDES = {
    'select_paid': {
        'row_unit': '输出一行代表一张符合状态条件的订单。',
        'first_action': '先只看orders表的status，把paid行的订单号和客户号写进预测，再补WHERE条件。',
        'after_run': '把实际返回的每个订单号与预测核对；有遗漏时先回到orders的原行，再检查条件。',
        'prediction_format': '订单号 → 客户号：……；我预计共……行。',
    },
    'null_city': {
        'row_unit': '输出一行代表一位城市未知的客户；没有行也是有效查询结果。',
        'first_action': '先在customers表找到显示NULL的位置并记下客户号，再展开下方“普通等号的对照”并运行。',
        'after_run': '先记下等号版本实际返回几行，再只把city = NULL改成city IS NULL重新运行；比较的是未知判断，不是查询能否执行。',
        'prediction_format': '我从原表找到客户……；等号版本预计……行，IS NULL版本预计……行。',
        'probes': [{'title': '普通等号的对照：先观察，不作为本步答案',
                    'question': '原表明明有未知城市，为什么这条合法查询仍可能返回零行？运行后再改为IS NULL。',
                    'sql': 'SELECT customer_id, name\nFROM customers\nWHERE city = NULL\nORDER BY customer_id;'}],
    },
    'line_total': {
        'row_unit': '输出一行代表订单101的一条明细，金额单位是分。',
        'first_action': '点订单101，找到高亮的明细；分别写“item_id：qty × unit_price_cents”，再执行乘法查询。',
        'after_run': '逐条核对item_id和乘法结果。改成103属于探索；检查本步前把条件改回101。',
        'prediction_format': '明细……：……件 × ……分 = ……分；另一条：……。',
    },
    'order_totals': {
        'row_unit': '输出从“一条明细”变成“一张订单的全部明细总额”。本步包括全部状态。',
        'first_action': '先勾选属于同一order_id的明细并记到预测；再取用上一份自己的草稿，或从空白重写。',
        'after_run': '每个订单号只应有一行。用圈选的明细逐项相加，对照该订单的order_cents。',
        'prediction_format': '订单……由明细……、……组成；我手算总额……分。',
        'carry_from': 'line_total', 'lookback': 'line_total',
    },
    'joined_rows': {
        'row_unit': '输出一行仍是一条明细，只是旁边多了所属订单的状态。',
        'first_action': '点101和103，分别数对应明细；先记录订单号会出现几次，再按order_id连接两表。',
        'after_run': '同一个order_id出现多次时，同时看item_id是否不同；不要为了去掉正常展开而加DISTINCT。',
        'prediction_format': '订单101预计……行，订单103预计……行；每一行代表……。',
    },
    'paid_lines': {
        'row_unit': '输出仍是明细；paid只改变保留哪些行，不会把明细合成订单。',
        'first_action': '明确取用上一步自己的连接草稿，再写下会留下的订单号和明细条数，最后加入paid条件。',
        'after_run': '分开数“实际结果行数”和“不同order_id的个数”，再核对明细金额之和；两种数不能互换。',
        'prediction_format': '留下订单……；不同订单……张，明细……条，金额合计……分。',
        'carry_from': 'joined_rows', 'lookback': 'joined_rows',
    },
    'left_on': {
        'row_unit': '每行是一位客户与一张匹配订单；未匹配客户仍保留一行，订单列为NULL。',
        'first_action': '先分别描述陈记和吴记在原表中的订单情况，再运行编辑器内paid在ON的示范。',
        'after_run': '对照客户号3、4：客户列保留，哪些右侧订单列变成NULL？可展开不筛状态的对照，再比较paid放进ON改变了哪些匹配。',
        'prediction_format': '客户3原有……订单，ON版本预计……；客户4原有……订单，ON版本预计……。',
        'probes': [{'title': '不筛状态的左连接：看清匹配发生前的差别',
                    'question': '先不要求paid，陈记会匹配到哪张订单？吴记的订单列是什么？对照后回到本步提供的ON示范。',
                    'sql': 'SELECT c.customer_id, c.name, o.order_id, o.status\nFROM customers AS c\nLEFT JOIN orders AS o ON o.customer_id = c.customer_id\nORDER BY c.customer_id, o.order_id;'}],
    },
    'left_where': {
        'row_unit': '先产生客户—订单行，再让WHERE只留下条件为真的行；NULL比较不会为真。',
        'first_action': '先打开“查看上一份真实结果”看ON版本，预测3、4是否还会出现，再运行当前WHERE版本。',
        'after_run': '对照两次实际输出和SQL，指出具体消失的客户。此步通过表示对照现象符合要求，不表示WHERE版本可直接当全部客户报表。',
        'prediction_format': 'ON版本有客户……；WHERE版本预计少客户……，因为其status为……。',
        'lookback': 'left_on',
    },
    'expanded_report': {
        'row_unit': '输出是客户—订单—明细展开行；没有匹配订单时仍有客户占位行。',
        'first_action': '先预测客户1会展开几行、客户3右侧会是什么，再运行示范。运行后分别记结果行数、非NULL订单号出现次数和不同订单号个数。',
        'after_run': '先用眼睛数清三种数量，不急着写计数函数。客户3那一行保留的是客户身份，不是一张真实订单。',
        'prediction_format': '客户……：结果……行；非NULL订单号出现……次；不同订单号……个。',
        'lookback': 'left_on',
    },
    'report': {
        'row_unit': '最终一行是一位客户；订单数按订单身份计，金额按每条有效明细累加。',
        'first_action': '先查看第9步的真实展开结果，把客户1和3的三种数量分开，再决定报表应采用哪种订单计数。',
        'after_run': '逐客户核对身份、订单数、金额三件事；保留零订单客户。当前数据符合后，仍需执行本步多输入检查。',
        'prediction_format': '客户……：我数的是……；paid订单……张；全部paid明细合计……分。',
        'lookback': 'expanded_report',
        'counting_guide': [
            'COUNT(*)数结果中的行，包括左连接为了保留客户而补出的一行。',
            'COUNT(o.order_id)只数非NULL的订单号出现次数；同一订单接出多条明细时仍会重复计入。',
            'COUNT(DISTINCT o.order_id)数不同的非NULL订单身份。它与“按金额去重”是两回事。',
            'SUM逐条加有效明细金额。同额明细仍各自有效，不能用SUM(DISTINCT 金额)去掉它们。',
            '没有可加金额时SUM得到NULL；本课已确认没有符合paid口径的明细，才用COALESCE表达为0。未知价格不等于0。',
        ],
    },
    'parameter': {
        'row_unit': '一行是单价达标的一条明细；此处尚不比较行金额或分组总额。',
        'first_action': '先核对参数框为1500分，只读unit_price_cents列写预测；运行后仅把参数改为1501，重新预测再运行。',
        'after_run': '核对两次实际记录中的threshold与返回item_id。SQL保留:threshold，不把新门槛写死进语句。',
        'prediction_format': '当前门槛……分；单价达标的item_id预计……。只改门槛后预计……。',
    },
    'having': {
        'row_unit': '先得到一行一张订单的总额，再按该总额筛订单；本教学步暂不筛支付状态。',
        'first_action': '先按订单手算完整总额。用3500运行HAVING示范，再只改参数为3501，重新预测并运行。',
        'after_run': '需要理解筛选时机时，保持同一参数，导入下方WHERE对照再运行；它语法有效，但先丢掉小额明细，回答的不是本步问题。',
        'prediction_format': '订单……总额……分；与当前门槛……比较，应保留/不保留。',
        'lookback': 'order_totals',
        'probes': [{'title': '先筛明细的WHERE对照：语法有效，统计问题不同',
                    'question': '保持同一threshold再运行。某订单的各条金额都小于门槛、合计却达标时，这个版本会先丢掉什么？比较后恢复HAVING示范再检查本步。',
                    'sql': 'SELECT order_id, SUM(qty * unit_price_cents) AS order_cents\nFROM order_items\nWHERE qty * unit_price_cents >= :threshold\nGROUP BY order_id\nORDER BY order_id;'}],
    },
    'robustness': {
        'row_unit': '每份独立快照仍输出一行一位客户；业务口径没有改变。',
        'first_action': '先取用自己写的报表，再只选一种变化，读变化说明，提交受影响客户的预测，然后运行。',
        'after_run': '六个变化逐个预测与运行后，再检查整组。整组查询通过不代表六次手算都已提交或正确；分别查看活动记录。',
        'prediction_format': '当前变化……；受影响客户……；订单数预计……，金额预计……；其余……不变。',
        'lookback': 'report',
    },
    'build-B': {
        'row_unit': '先汇总到客户，再判断累计金额是否至少达到参数；阈值0也要考虑零订单客户。',
        'first_action': '先看这份新快照，逐客户手算paid订单数与总额，再判断当前门槛；提交自己的预测后从空白写查询。',
        'after_run': '先对照自己手算与当前实际输出，解释为什么不能先筛小额明细，再提交多参数、多数据检查。',
        'prediction_format': '客户……：paid订单……张，总额……分；与门槛……比较，应保留/不保留。',
    },
}
for _definition in STEPS:
    _definition.update(_ACTION_GUIDES[_definition['id']])
    _definition['learning_mode'] = ('跟随示范并比较真实结果' if _definition.get('demo_sql') else
                                    '从空白组织新需求' if _definition['kind'] == 'construction' else
                                    '自己的查询与手算对照')

# Fix instructions that previously assumed an unavailable previous editor/result.
_by_id = {s['id']: s for s in STEPS}
_by_id['order_totals']['actions'] = [
    '圈选相同order_id的明细，记录所属订单和手算总额；圈选本身不计为理解正确。',
    '可点击取用自己的上一份SQL。将输出item_id改为order_id，行金额改为SUM(qty * unit_price_cents)，别名改为order_cents。',
    '去掉WHERE只查101的限制，在ORDER BY之前加GROUP BY order_id，并把排序改为order_id；运行核对五个订单组。',
    '当前快照核对后，再检查这一步；本步不筛支付状态。',
]
_by_id['joined_rows']['starter_sql'] = """SELECT o.order_id, o.status, i.item_id,
       i.qty * i.unit_price_cents AS line_cents
FROM orders AS o
JOIN order_items AS i ON -- 补写两边订单号的匹配条件
ORDER BY o.order_id, i.item_id;"""
_by_id['joined_rows']['actions'][1] = '草稿给出JOIN的摆放位置，ON后仍需你补匹配条件：比较两边的order_id，不是item_id。补完才能执行；也可自行重写。'
_by_id['parameter']['parameter_label'] = '单价门槛（分）'
_by_id['having']['parameter_label'] = '一整张订单的全部明细总额门槛（分）'
_by_id['build-B']['parameter_label'] = '一位客户的paid累计金额门槛（分）'

HINTS = {
    'select_paid': [
        '只观察orders.status这一列。哪几行恰好写着paid？不要把pending当成支付完成。',
        "先看这个结构：SELECT order_id, customer_id FROM orders WHERE status = ___ ORDER BY order_id; 空位是文本值，需要单引号。",
        '参考把paid文本用于WHERE，输出两列，再显式按订单号排序。编号来自表，不在查询里写固定的101、102、103。'],
    'null_city': [
        '在customers表中找到city显示NULL的行；它是未知，不是文字“NULL”。',
        '查询未知值用IS NULL。可以先写SELECT customer_id, name FROM customers，再加上城市的未知判断和排序。',
        '参考使用city IS NULL；它不会把空字符串或数值0当成未知。'],
    'line_total': [
        '点击订单101，先核对它关联的是哪两条item_id；每条分别算数量乘单价。',
        '乘法表达式是qty * unit_price_cents，结果列命名为line_cents；WHERE限制的是order_id。',
        '参考只查询订单101，保留每条明细；AS只是输出列名，乘法没有把两条明细相加。'],
    'order_totals': [
        '找出order_id相同的明细。要把它们放在同一组，而不是按商品名合并。',
        '中间结构：SELECT order_id, SUM(qty * unit_price_cents) AS order_cents FROM order_items GROUP BY ___ ORDER BY order_id; 用订单身份填分组位置。',
        '参考按order_id分组。SUM对每组的明细金额相加，输出一行订单总额；ORDER BY另外保证显示顺序。'],
    'joined_rows': [
        '观察订单101的一行和它的两条明细。配对依据是两边相同的订单编号。',
        '把orders取短名o，order_items取短名i；JOIN条件应连接o.order_id与i.order_id。输出金额仍是i.qty乘i.unit_price_cents。',
        '参考只做连接和行金额计算，没有聚合。订单号重复是因为每条匹配明细各输出一行。'],
    'paid_lines': [
        '先检查101、102、103对应的明细；104和105的状态能算作paid吗？',
        '沿用两表连接，在WHERE筛o.status；金额仍逐条计算，排序同时使用订单号和明细号。',
        '参考筛选paid的明细。多条结果可能属于同一张订单，不能把返回行数直接当成订单数。'],
    'left_on': [
        '先看陈记和吴记：一个有pending订单，一个没有订单。店长仍要看到这两个客户。',
        '以customers为左表，把客户编号相等和paid两个匹配条件都放到ON；不再用WHERE删掉右侧NULL。',
        '参考在ON选择可匹配的paid订单。未匹配客户仍保留，订单列显示NULL，不是假造一张订单。'],
    'left_where': [
        '和上一任务逐行比较陈记、吴记。WHERE status=paid会怎样处理pending和NULL？',
        '这个对照查询先按客户编号左连接，然后在WHERE要求o.status等于paid。保留相同四列与排序便于对照。',
        '参考会过滤掉无paid行的客户。这正是本对照任务要观察的现象；它不是最终全部客户报表。'],
    'expanded_report': [
        '只沿编号检查匹配：客户编号连接订单，订单编号连接明细。先观察客户3、4是否还在。',
        'customers左连接paid订单，再左连接order_items。暂时不使用GROUP BY，保留每条明细和没有匹配的客户占位行。',
        '参考真实展开三张表。客户1出现多行，因为同一个客户的订单又连接到各条明细；NULL占位行保留客户，不表示多出订单。'],
    'report': [
        '先看客户3、4是否还在，再看101和103的订单号为何重复。你要数的是不同订单身份。',
        '按这个顺序组织：客户左连接paid订单→接明细→按客户编号和姓名分组→数不同订单编号并加明细金额→无符合口径金额显示0→按编号排序。不要按金额去重。',
        '参考用COUNT(DISTINCT o.order_id)避免多明细重复计单，用COALESCE处理本题已确认无paid金额的情况。GROUP BY保留客户身份；同名客户仍分开。先按订单汇总再连接或相关子查询也可，只要语义和结果一致。'],
    'parameter': [
        '看当前参数的单位：分。这里比较的是unit_price_cents，不是整条金额。',
        '参数占位符写:threshold，不加引号。WHERE unit_price_cents >= :threshold会使用当前框中的整数。',
        '参考通过绑定参数比较单价。数字不写死在SQL里，所以相同查询可以在不同门槛重新执行。'],
    'having': [
        '先把同一订单的所有明细金额加起来，再和阈值比较。别先删除金额小的明细。',
        '在GROUP BY order_id后添加HAVING，比较SUM(qty * unit_price_cents)与:threshold；至少包含相等。',
        '参考先分组求和，再用HAVING筛组。它没有筛支付状态，所以取消订单可能出现；这是本步教学口径。'],
    'robustness': [
        '先只看当前快照说明，找出和基线不同的订单、明细或客户。业务口径仍是全部客户的paid报表。',
        '检查四件事：按编号区分同名客户、按订单身份计数、逐条累加有效金额、保留无paid客户。金额相同不意味着明细重复无效。',
        '参考与基础客户报表相同，SQL规则不随旧答案数字变化。六个变化检查的是已有查询稳健性，不等于从空白组织了新需求。'],
    'build-B': [
        '阈值比较的是一位客户累计金额。先在纸上算到客户层面，再判断是否保留；不要按单条明细金额决定去留。',
        '处理顺序：连接客户与paid订单和明细→按客户身份汇总→保留总额≥参数→排序。可回看前一步的单表HAVING示范，再自己组织客户连接。',
        '参考在客户汇总后使用HAVING，把已支付总额和绑定参数比较。COALESCE让没有符合口径金额的客户得到0，因此threshold=0时仍会保留；>=保留相等边界。这次看过参考的记录会保留，另开新实例才是新的观察。'],
}

LESSON = {
    'title': '从三张表，做出客户小报表',
    'intro': '店长想看每位客户已支付了几单、共多少钱；还没支付或从未下单的客户也要出现。先看数据，再逐步写出自己的查询。',
    'diagnostics': [
        {'id': 'relationship', 'prompt': 'orders的一行写着customer_id=2。它属于哪个客户？',
         'options': ['编号2的阿莫店', '订单编号2', 'customers的第二列'], 'answer': 0,
         'remediation': '一张表记录一类对象，一行记录一个对象。customers.customer_id是客户的唯一编号；orders.customer_id指向这个编号。它不是行号，也不是第几列。找到编号相同的客户即可。',
         'retry': {'prompt': '另一张订单写着customer_id=3，应关联到谁？',
                   'options': ['订单103', '编号3的陈记', '所有城市未知的客户'], 'answer': 1}},
        {'id': 'paid', 'prompt': '从当前五张订单中，只挑状态为paid的订单，应选哪些？',
         'options': ['101、102、103', '101、102、103、104', '所有订单'], 'answer': 0,
         'remediation': 'paid是已支付，pending是待支付，cancelled是已取消。这里逐行读status，只有恰好为paid的行符合要求；订单存在不表示已经支付。',
         'retry': {'prompt': '三张新订单：201 paid、202 pending、203 paid。只挑已支付，应选哪些？',
                   'options': ['201、202', '201、202、203', '201、203'], 'answer': 2}},
        {'id': 'select', 'prompt': 'SELECT customer_id, name FROM customers ORDER BY customer_id; 会展示什么？',
         'options': ['所有客户的编号和姓名，按编号排序', '只展示编号叫name的客户', '修改客户姓名'], 'answer': 0,
         'remediation': 'SELECT后列出要展示的列，FROM后写从哪张表取数据，ORDER BY决定结果显示顺序。这条查询只读数据，不修改姓名。',
         'retry': {'prompt': 'SELECT order_id, status FROM orders ORDER BY order_id; 会展示哪两列？',
                   'options': ['客户编号与城市', '订单编号与状态', '订单编号与金额'], 'answer': 1}},
    ],
    'steps': STEPS,
    'field_notes': {
        'customers': '客户表：一行一位客户。customer_id唯一；姓名不保证唯一。同名客户不能合并。',
        'customers.customer_id': '客户唯一编号。关联和分组应保留这个身份，不能只凭姓名。',
        'customers.name': '客户姓名。非空，但不同客户可以同名。',
        'customers.city': '城市。NULL表示未知，不等于空字符串或0。',
        'orders': '订单表：一行一张订单。customer_id指向所属客户；status记录支付状态。',
        'orders.order_id': '订单唯一编号。订单与明细通过这个编号对应。',
        'orders.customer_id': '所属客户编号，必须能在customers中找到。',
        'orders.status': 'paid=已支付；pending=待支付；cancelled=已取消。本报表只统计paid。',
        'order_items': '明细表：一行一条商品明细。同一订单、同一商品都可以出现多条合法明细。',
        'order_items.item_id': '明细唯一编号。不能把它当订单编号使用。',
        'order_items.order_id': '这条明细属于哪张订单。',
        'order_items.product': '商品名。商品同名不等于明细无效或重复。',
        'order_items.qty': '正整数数量。本课没有负数退货。',
        'order_items.unit_price_cents': '非空、非负整数单价，单位分。行金额=数量×单价。',
    },
    'boundaries': [
        '本课实际执行SQLite查询。SQLite通过不等于已经在PostgreSQL验证。',
        '金额统一用整数分，不包含税、退款、折扣或汇率；revenue_cents只是本课约定的已支付明细总额。',
        '每张订单至少有一条合法明细，数量为正整数，价格非空。缺明细和未知价格属于后续数据质量任务。',
        '步骤检查、已有查询变化验证、新需求自行组织查询分别记录；一次通过不能称为已掌握全部SQL。',
        '本次未请求帮助仅描述本次系统记录，不证明从未看过外部答案；一句解释也不等于经过人工评阅。',
    ],
    'sources': [
        {'title': 'SQLite SELECT：连接、筛选、分组与排序', 'url': 'https://www.sqlite.org/lang_select.html'},
        {'title': 'SQLite聚合函数：COUNT、SUM与NULL', 'url': 'https://www.sqlite.org/lang_aggfunc.html'},
        {'title': 'PostgreSQL 17：表表达式、外连接与HAVING', 'url': 'https://www.postgresql.org/docs/17/queries-table-expressions.html'},
    ],
}
