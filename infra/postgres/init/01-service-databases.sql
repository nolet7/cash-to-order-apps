-- Runs once, when the erp-pgdata volume is first created.
-- One role and one database per service (ADR 0004). Passwords here are development-only;
-- production credentials come from a secret store and are never committed.
CREATE ROLE erp_app LOGIN PASSWORD 'erp-dev-only';
CREATE DATABASE erp OWNER erp_app;

-- WMS (phase 3)
CREATE ROLE wms_app LOGIN PASSWORD 'wms-dev-only';
CREATE DATABASE wms OWNER wms_app;

-- TMS (phase 4)
CREATE ROLE tms_app LOGIN PASSWORD 'tms-dev-only';
CREATE DATABASE tms OWNER tms_app;

-- CRM (phase 5)
CREATE ROLE crm_app LOGIN PASSWORD 'crm-dev-only';
CREATE DATABASE crm OWNER crm_app;

-- Knowledge (phase 6). The vector extension is created by the superuser, which the service role cannot do.
CREATE ROLE knowledge_app LOGIN PASSWORD 'knowledge-dev-only';
CREATE DATABASE knowledge OWNER knowledge_app;
\connect knowledge
CREATE EXTENSION IF NOT EXISTS vector;
