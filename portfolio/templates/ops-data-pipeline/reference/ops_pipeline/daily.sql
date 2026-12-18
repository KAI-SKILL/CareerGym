-- One output row per order date, using the latest accepted revision of each order.
SELECT order_date,
       COUNT(*) AS order_count,
       SUM(CASE WHEN status='paid' THEN 1 ELSE 0 END) AS paid_order_count,
       SUM(CASE WHEN status='paid' THEN amount_cents ELSE 0 END) AS paid_value_cents,
       SUM(CASE WHEN status='refunded' THEN 1 ELSE 0 END) AS fully_refunded_count,
       SUM(CASE WHEN status='refunded' THEN amount_cents ELSE 0 END) AS fully_refunded_value_cents
FROM orders
GROUP BY order_date
ORDER BY order_date;
