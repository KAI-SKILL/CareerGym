-- Keep customers without paid orders; filtering in WHERE would lose them.
SELECT c.customer_id, c.name, c.region,
       COUNT(o.order_id) AS paid_order_count,
       COALESCE(SUM(o.amount_cents),0) AS paid_value_cents
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id=c.customer_id AND o.status='paid'
GROUP BY c.customer_id,c.name,c.region
ORDER BY c.customer_id;
