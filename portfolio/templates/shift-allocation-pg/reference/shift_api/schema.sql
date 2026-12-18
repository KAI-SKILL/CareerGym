-- Version 1: new synthetic schema, NOT a historic-data migration.
CREATE TABLE sites (
 site_id text PRIMARY KEY, tenant_id text NOT NULL, name text NOT NULL,
 UNIQUE(site_id, tenant_id)
);
CREATE TABLE employees (
 employee_id text PRIMARY KEY, site_id text NOT NULL REFERENCES sites(site_id),
 name text NOT NULL, UNIQUE(employee_id, site_id)
);
CREATE TABLE shifts (
 shift_id text PRIMARY KEY, site_id text NOT NULL REFERENCES sites(site_id),
 required_headcount integer NOT NULL CHECK(required_headcount >= 0),
 capacity integer NOT NULL CHECK(capacity >= required_headcount),
 UNIQUE(shift_id, site_id)
);
CREATE TABLE principals (
 principal_id text PRIMARY KEY, tenant_id text NOT NULL,
 role text NOT NULL CHECK(role IN ('manager','employee')),
 employee_id text REFERENCES employees(employee_id),
 source_system text NOT NULL,
 token_hash text NOT NULL UNIQUE, expires_at timestamptz NOT NULL,
 enabled boolean NOT NULL DEFAULT true
);
CREATE TABLE principal_sites (
 principal_id text REFERENCES principals(principal_id),
 site_id text REFERENCES sites(site_id), PRIMARY KEY(principal_id,site_id)
);
CREATE TABLE assignments (
 assignment_id text PRIMARY KEY, shift_id text NOT NULL, employee_id text NOT NULL,
 site_id text NOT NULL, state text NOT NULL CHECK(state IN ('active','cancelled')),
 version integer NOT NULL CHECK(version > 0),
 UNIQUE(shift_id, employee_id),
 FOREIGN KEY(shift_id, site_id) REFERENCES shifts(shift_id,site_id),
 FOREIGN KEY(employee_id, site_id) REFERENCES employees(employee_id,site_id)
);
CREATE INDEX assignments_active_shift ON assignments(shift_id) WHERE state='active';
CREATE TABLE event_receipts (
 source_system text NOT NULL, event_id text NOT NULL,
 principal_id text NOT NULL REFERENCES principals(principal_id),
 operation text NOT NULL CHECK(operation IN ('create','cancel','restore')),
 payload_hash text NOT NULL, assignment_id text NOT NULL REFERENCES assignments(assignment_id),
 response jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(source_system,event_id)
);
