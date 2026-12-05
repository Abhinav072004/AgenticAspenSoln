# ASPEN.AI — Database Schema

PostgreSQL 16 + pgvector in production. SQLite is used for local development and tests
through portable column types. Primary keys are UUIDs. Timestamps are UTC, timezone-aware.
Migrations live in `backend/alembic/versions`.

## Phase 1 tables (implemented)

### users
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| email | varchar(320) unique, indexed | stored lower-case |
| password_hash | varchar(255) | bcrypt |
| full_name | varchar(200) | |
| role | varchar(20) | `user` \| `admin` (platform role) |
| plan | varchar(20) | `free` \| `pro` \| `team`, default `free` (migration 0003) |
| email_verified | bool | default false |
| is_active | bool | default true |
| created_at / updated_at | timestamptz | |

### user_profiles (1:1 users)
`user_id` PK/FK → users ON DELETE CASCADE, `user_type` (student, researcher, faculty,
process_engineer, …), `institution`, `domains` JSON (list of taxonomy keys), `preferences` JSON.

### organizations / organization_members
`organizations(id, name, slug unique, created_at)`.
`organization_members(organization_id FK, user_id FK, role owner|admin|member, created_at)`, PK (organization_id, user_id).
These support future org workspaces. Resources have a nullable `organization_id`.

### sessions
`id` uuid PK (the JWT `sid` claim), `user_id` FK CASCADE, `created_at`, `expires_at`,
`revoked_at` nullable, `user_agent`, `ip`. Index on `user_id`.

### email_tokens
`id`, `user_id` FK CASCADE, `purpose` (verify_email | reset_password), `token_hash`
(sha256, unique), `expires_at`, `used_at`.

### projects
`id`, `owner_id` FK CASCADE (indexed), `organization_id` FK SET NULL, `name`, `description`,
`domain` (taxonomy key), `created_at`, `updated_at`.

### conversations
`id`, `owner_id` FK CASCADE (indexed), `project_id` FK SET NULL, `title`, `mode`
(general | research | simulation | troubleshooting), `created_at`, `updated_at` (indexed with owner for listing).

### messages
`id`, `conversation_id` FK CASCADE (indexed), `role` (user | assistant | system), `content` text,
`citations` JSON (list of `{marker, document_id, filename, page, snippet}` + `invalid` markers),
`model`, `provider`, `tokens_in`, `tokens_out`, `created_at`.

### conversation_documents
`conversation_id` FK CASCADE, `document_id` FK CASCADE. PK (conversation_id, document_id).
Documents that ground a conversation.

### documents
`id`, `owner_id` FK CASCADE (indexed), `project_id` FK SET NULL, `filename`, `content_type`,
`size_bytes`, `sha256` (indexed with owner), `storage_key`, `status` (processing | ready | failed),
`error`, `title`, `authors` JSON, `abstract`, `keywords` JSON, `doi`, `year`, `page_count`,
`venue`, `metadata_source` (pdf | crossref; Phase 2), `summary` JSON (structured AI summary: objective, methodology, conditions, parameters,
results, conclusions, limitations, future work), `created_at`, `updated_at`.

### document_chunks
`id`, `document_id` FK CASCADE (indexed), `owner_id` FK CASCADE (indexed; denormalized for
isolation), `chunk_index`, `page_start`, `page_end`, `section`, `text`, `token_count`,
`embedding` (pgvector `vector` on Postgres / JSON on SQLite), `embedding_model`.
Unique (document_id, chunk_index).

### saved_calculations
`id`, `owner_id` FK CASCADE (indexed), `project_id` FK SET NULL, `calculator_id`, `title`,
`inputs` JSON, `result` JSON (outputs, steps, warnings), `created_at`.

### usage_records
`id`, `user_id` FK CASCADE (indexed), `kind` (chat | summary | embedding), `provider`, `model`,
`tokens_in`, `tokens_out`, `created_at` (indexed). Feeds future usage limits and billing.

### audit_logs
`id`, `user_id` FK SET NULL (nullable), `action`, `resource_type`, `resource_id`, `ip`,
`details` JSON, `created_at` (indexed).

## Phase 2 tables (implemented, migration 0002)

### extractions
`id`, `owner_id` FK CASCADE (indexed), `document_id` FK CASCADE (indexed), `template` (e.g. gasification),
`status` (queued | processing | ready | failed), `error`, `data` JSON, `provider`, `model`, `created_at`, `updated_at`.
Unique on (`document_id`, `template`). `data.fields[key]` is a list of observations: normalized `value`/`value_max`/`unit`,
the `reported` value and unit, `text`, `conditions`, verbatim `quote`, `page_start`/`page_end`/`section`/`chunk_id`, and
`status` (verified | partial | unverified | rejected). `data.stats` holds counts. A queued or processing row that has not been updated
for 10 minutes is reported as `interrupted` (for example after a free-tier restart) and can be re-run.

## Phase 6 tables (implemented, migration 0003)

### api_keys
`id`, `owner_id` FK CASCADE (indexed), `name`, `prefix` (first 10 characters, for display), `key_hash` (SHA-256, unique),
`created_at`, `last_used_at` (updated at most every 5 minutes), `revoked_at`. The key itself is never stored.

Agent runs need no table of their own: they are `conversations` with `mode = 'agent'`, and each assistant message keeps the
step trace and grounding results in `messages.citations`. Plan limits are counted from `usage_records` and `documents`.

## Planned tables

| Phase | Table | Purpose |
|---|---|---|
| later | `collections`, `collection_documents` | Nested collections. Projects already group papers, so this is deferred until it's needed |
| 3 | `datasets` | Uploaded process-data files with column metadata |
| 6 | `subscriptions`, `payments` | Billing, once a payment provider is connected |

## Isolation rule

Every read and write on `projects`, `conversations`, `messages` (via conversation),
`documents`, `document_chunks` and `saved_calculations` is filtered by `owner_id = current_user.id`.
A resource that belongs to another user returns **404**, not 403, so its existence is not revealed.
