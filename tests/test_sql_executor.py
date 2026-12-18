"""Real SQLite execution bounds and statement-shape checks."""
import hashlib
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sql_executor import execute_query, MAX_ROWS


class SqlExecutorTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='sql executor 中文 ')
        self.path = Path(self.directory.name) / 'a #? snapshot.sqlite'
        with sqlite3.connect(self.path) as con:
            con.execute('CREATE TABLE customers(customer_id INTEGER PRIMARY KEY, name TEXT, city TEXT)')
            con.executemany('INSERT INTO customers VALUES(?,?,?)', [(1, '甲', None), (2, '乙', 'Auckland')])
        self.digest = hashlib.sha256(self.path.read_bytes()).hexdigest()

    def tearDown(self):
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), self.digest)
        self.directory.cleanup()

    def run_query(self, sql, **kwargs):
        return execute_query(self.path, sql, **kwargs)

    def test_actual_read_bound_parameter_null_and_unicode_path(self):
        r = self.run_query('SELECT customer_id, name, city FROM customers WHERE customer_id >= :threshold ORDER BY customer_id', threshold=1)
        self.assertEqual(r['status'], 'ok', r)
        self.assertEqual(r['columns'], ['customer_id', 'name', 'city'])
        self.assertEqual(r['rows'], [[1, '甲', None], [2, '乙', 'Auckland']])
        self.assertTrue(r['ordered'])

    def test_cte_and_correlated_query_are_allowed(self):
        r = self.run_query('WITH x AS (SELECT customer_id, name FROM customers) SELECT x.customer_id, (SELECT COUNT(*) FROM customers c WHERE c.customer_id <= x.customer_id) AS n FROM x ORDER BY x.customer_id')
        self.assertEqual(r['status'], 'ok', r)
        self.assertEqual(r['rows'], [[1, 1], [2, 2]])

    def test_write_attach_pragma_extension_and_multi_statement_are_rejected(self):
        statements = ["DELETE FROM customers", "WITH x AS (SELECT 1) DELETE FROM customers",
                      "ATTACH DATABASE ':memory:' AS extra", 'PRAGMA user_version=8',
                      "SELECT load_extension('absent')", "SELECT * FROM pragma_table_info('customers')",
                      "SELECT 1; SELECT 2", 'SELECT * FROM sqlite_master']
        for sql in statements:
            with self.subTest(sql=sql):
                self.assertEqual(self.run_query(sql)['status'], 'error')

    def test_order_audit_ignores_literals_comments_nested_and_quoted_identifiers(self):
        statements = ["SELECT 'ORDER BY' AS value", 'SELECT 1 AS "ORDER BY"',
                      'SELECT customer_id FROM customers /* ORDER BY customer_id */',
                      'SELECT customer_id FROM (SELECT customer_id FROM customers ORDER BY customer_id)',
                      'WITH x AS (SELECT customer_id FROM customers ORDER BY customer_id) SELECT customer_id FROM x']
        for sql in statements:
            with self.subTest(sql=sql):
                r = self.run_query(sql)
                self.assertEqual(r['status'], 'ok', r)
                self.assertFalse(r['ordered'])
        self.assertTrue(self.run_query('SELECT customer_id FROM customers ORDER /*comment*/ BY customer_id')['ordered'])

    def test_engine_error_is_preserved_and_empty_query_is_distinct(self):
        r = self.run_query('SELECT missing FROM customers ORDER BY customer_id')
        self.assertEqual(r['error']['type'], 'OperationalError')
        self.assertIn('no such column', r['error']['message'])
        self.assertEqual(self.run_query('   ')['error']['type'], 'EmptyQuery')

    def test_recursive_timeout_and_cancel_are_incomplete(self):
        sql = 'WITH RECURSIVE x(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM x) SELECT SUM(n) FROM x'
        r = self.run_query(sql, timeout=0.01)
        self.assertEqual(r['status'], 'incomplete', r)
        self.assertEqual(r['error']['type'], 'Timeout')
        event = threading.Event(); event.set()
        self.assertEqual(self.run_query('SELECT 1', cancel_event=event)['error']['type'], 'Cancelled')

    def test_row_cap_and_large_value_are_not_success(self):
        sql = 'WITH RECURSIVE x(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM x WHERE n<1000) SELECT n FROM x'
        r = self.run_query(sql)
        self.assertEqual(r['status'], 'incomplete', r)
        self.assertEqual(len(r['rows']), MAX_ROWS)
        r = self.run_query('SELECT randomblob(1000000000)')
        self.assertEqual(r['status'], 'incomplete', r)
        self.assertEqual(r['error']['type'], 'ResourceLimit')

    def test_blob_and_nonfinite_values_cannot_break_json_transport(self):
        for sql in ["SELECT x'00'", 'SELECT 9e999']:
            self.assertEqual(self.run_query(sql)['error']['type'], 'UnsupportedValue')


if __name__ == '__main__':
    unittest.main()
