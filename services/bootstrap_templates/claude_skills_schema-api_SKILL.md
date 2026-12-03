---
name: schema-api
description: Safely generate or audit database migrations and backend API endpoints with zero-downtime lock checks, strict validation, and Done-List verification. Invoke explicitly with /schema-api [task].
disable-model-invocation: true
allowed-tools: Read, Grep, Glob, Edit, Write, Bash(git status *), Bash(git diff *)
---

# SCHEMA & API ENGINEERING PROTOCOL

Task specification: `$ARGUMENTS`

## Step 1: Minimal Convention Discovery
Before proposing or writing code, read **only** what is required to match repository patterns:
1. Locate and read **1 recent migration file** to match ORM syntax, naming conventions, and timestamp format.
2. Locate and read **1 representative entity/model** and **1 controller/router + DTO/validator** to match auth decorators, validation rules, error handling, and response envelopes.
3. Do not scan unrelated modules or load entire directories.

## Step 2: Pre-Flight Plan & 5-Point Done List
Output a concise plan before creating or editing files:
- **Target Files:** Exact paths to create or modify.
- **Schema Delta:** Tables, columns, types, indexes, and constraints affected.
- **API Contract:** HTTP method, route path, auth requirement, request payload, success status, and error codes.
- **Done List:** 5 concrete, verifiable checks covering reversibility, lock safety, validation, transactions, and contract compatibility.

## Step 3: Database Migration Guardrails
Enforce these rules on all schema changes:
- **Strict Reversibility:** Implement a complete `down` / rollback method that cleanly reverses `up` without data corruption.
- **Zero-Downtime & Lock Safety:** Flag and avoid blocking operations on populated tables—specifically `DROP COLUMN`, narrowing column types, adding `NOT NULL` without a default or phased backfill, and creating unindexed foreign keys. Split breaking changes into expand-and-contract phases.
- **Data Integrity:** Define explicit `NOT NULL` constraints, `UNIQUE` constraints, foreign key `ON DELETE` rules, and composite indexes matching expected `WHERE` / `ORDER BY` query paths.

## Step 4: API Endpoint & Contract Guardrails
Enforce these rules on all endpoint implementations:
- **Boundary Validation & Auth:** Validate all path, query, and body inputs via strict schema/DTO rules (reject unknown fields where supported). Attach explicit authentication guards and verify resource ownership to prevent IDOR.
- **Transactions & Idempotency:** Wrap multi-table writes in an explicit database transaction. Require idempotency keys or natural unique constraints on non-idempotent state-changing writes (payments, ledger entries, redemptions).
- **Safe Error Mapping:** Catch constraint violations (e.g., unique key conflicts) and map them to clean HTTP status codes (`400`, `401`, `403`, `404`, `409`, `422`) without exposing raw SQL messages or stack traces.
- **Backward Compatibility:** Never rename or remove existing response fields on versioned endpoints without flagging a breaking contract change.

## Step 5: Self-Audit & Next Command
1. Verify every item on the Step 2 **Done List** against the written code as `[PASS]` or `[FAIL]`, and fix any `[FAIL]` items in the same turn.
2. Output the exact local CLI command for the developer to generate, verify, or apply the migration manually.
