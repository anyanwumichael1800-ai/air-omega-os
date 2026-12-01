-- ============================================================================
-- AIR OMEGA Server — initial schema (Supabase / Postgres 15+)
-- Run with:  python scripts/migrate.py        (uses DATABASE_URL)
-- or paste into the Supabase SQL editor.
-- Idempotent: safe to run more than once.
-- ============================================================================

create extension if not exists pgcrypto;
create extension if not exists citext;
create extension if not exists vector;

-- ── Users & sessions ────────────────────────────────────────────────────────
create table if not exists users (
  id                 uuid primary key default gen_random_uuid(),
  email              citext not null unique,
  username           citext not null unique,
  password_hash      text   not null,
  access_key         text   not null unique,
  display_name       text,
  email_verified_at  timestamptz,
  tier               text   not null default 'free',
  tier_expires_at    timestamptz,
  status             text   not null default 'active' check (status in ('active','suspended')),
  is_admin           boolean not null default false,
  created_at         timestamptz not null default now(),
  last_login_at      timestamptz
);

create table if not exists sessions (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null references users(id) on delete cascade,
  token_hash   text not null unique,
  user_agent   text,
  created_at   timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  expires_at   timestamptz not null,
  revoked_at   timestamptz
);
create index if not exists sessions_user_idx on sessions(user_id);

-- One table for both e-mail verification and password-reset challenges.
create table if not exists email_challenges (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null references users(id) on delete cascade,
  purpose      text not null check (purpose in ('verify_email','reset_password')),
  code_hash    text not null,          -- HMAC of the 6-digit code
  token_hash   text not null unique,   -- sha256 of the link token
  attempts     int  not null default 0,
  expires_at   timestamptz not null,
  consumed_at  timestamptz,
  created_at   timestamptz not null default now()
);
create index if not exists email_challenges_user_idx on email_challenges(user_id, purpose, created_at desc);

-- ── Payments (Paystack) ─────────────────────────────────────────────────────
create table if not exists payments (
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null references users(id) on delete cascade,
  provider         text not null default 'paystack',
  reference        text not null unique,
  plan             text not null,
  amount_minor     bigint not null,            -- kobo / cents
  currency         text not null,
  status           text not null default 'pending'
                   check (status in ('pending','success','failed','abandoned')),
  failure_reason   text,
  provider_payload jsonb,
  paid_at          timestamptz,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);
create index if not exists payments_user_idx on payments(user_id, created_at desc);

create table if not exists webhook_events (
  id          bigint generated always as identity primary key,
  provider    text not null,
  event       text,
  reference   text,
  payload     jsonb,
  received_at timestamptz not null default now()
);

-- ── Usage metering & throttling ─────────────────────────────────────────────
create table if not exists usage_events (
  id         bigint generated always as identity primary key,
  user_id    uuid not null references users(id) on delete cascade,
  kind       text not null,                    -- chat | image | tts | vision | upload
  created_at timestamptz not null default now()
);
create index if not exists usage_user_kind_idx on usage_events(user_id, kind, created_at desc);

create table if not exists rate_events (
  key text not null,
  ts  timestamptz not null default now()
);
create index if not exists rate_events_key_idx on rate_events(key, ts desc);

-- ── Conversations & messages (full history, forever) ────────────────────────
create table if not exists conversations (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references users(id) on delete cascade,
  title       text not null default 'New conversation',
  summary     text,                            -- rolling summary of older turns
  summarized_upto bigint not null default 0,   -- last message id folded into summary
  archived    boolean not null default false,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index if not exists conversations_user_idx on conversations(user_id, updated_at desc);

create table if not exists messages (
  id              bigint generated always as identity primary key,
  conversation_id uuid not null references conversations(id) on delete cascade,
  user_id         uuid not null references users(id) on delete cascade,
  role            text not null check (role in ('user','assistant','system','tool')),
  content         text not null,
  meta            jsonb not null default '{}'::jsonb,
  embedding       vector(1536),
  fts             tsvector generated always as (to_tsvector('simple', content)) stored,
  created_at      timestamptz not null default now()
);
create index if not exists messages_conv_idx on messages(conversation_id, id);
create index if not exists messages_user_idx on messages(user_id, id desc);
create index if not exists messages_fts_idx  on messages using gin(fts);
create index if not exists messages_vec_idx  on messages using hnsw (embedding vector_cosine_ops);

-- ── Long-term memory: distilled facts the assistant keeps about each user ──
create table if not exists memories (
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null references users(id) on delete cascade,
  kind             text not null default 'fact'
                   check (kind in ('fact','preference','event','person','goal','skill','note')),
  content          text not null,
  importance       real not null default 0.5 check (importance >= 0 and importance <= 1),
  embedding        vector(1536),
  fts              tsvector generated always as (to_tsvector('simple', content)) stored,
  source_message_id bigint,
  access_count     int not null default 0,
  last_accessed_at timestamptz,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);
create index if not exists memories_user_idx on memories(user_id, importance desc);
create index if not exists memories_fts_idx  on memories using gin(fts);
create index if not exists memories_vec_idx  on memories using hnsw (embedding vector_cosine_ops);

-- ── Knowledge base: uploaded documents, chunked and embedded ────────────────
create table if not exists documents (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null references users(id) on delete cascade,
  filename   text not null,
  mime       text,
  chars      int  not null default 0,
  created_at timestamptz not null default now()
);
create index if not exists documents_user_idx on documents(user_id, created_at desc);

create table if not exists document_chunks (
  id          bigint generated always as identity primary key,
  document_id uuid not null references documents(id) on delete cascade,
  user_id     uuid not null references users(id) on delete cascade,
  chunk_index int  not null,
  content     text not null,
  embedding   vector(1536),
  fts         tsvector generated always as (to_tsvector('simple', content)) stored
);
create index if not exists chunks_user_idx on document_chunks(user_id, document_id);
create index if not exists chunks_fts_idx  on document_chunks using gin(fts);
create index if not exists chunks_vec_idx  on document_chunks using hnsw (embedding vector_cosine_ops);

-- ── Generated media registry (images/audio live in Storage or on disk) ─────
create table if not exists media (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null references users(id) on delete cascade,
  kind       text not null,                    -- image | audio
  url        text not null,
  prompt     text,
  created_at timestamptz not null default now()
);
create index if not exists media_user_idx on media(user_id, created_at desc);

create table if not exists feedback (
  id         bigint generated always as identity primary key,
  user_id    uuid references users(id) on delete set null,
  message_id bigint,
  reaction   text,
  note       text,
  created_at timestamptz not null default now()
);

-- ── Security: lock every table away from Supabase's public Data API ─────────
-- The server connects with the database owner role (bypasses RLS). Turning RLS
-- on with NO policies means the public anon / authenticated API keys can read
-- nothing, even though the tables live in the exposed `public` schema.
do $$
declare t text;
begin
  foreach t in array array['users','sessions','email_challenges','payments','webhook_events',
    'usage_events','rate_events','conversations','messages','memories','documents',
    'document_chunks','media','feedback']
  loop
    execute format('alter table %I enable row level security', t);
    if exists (select 1 from pg_roles where rolname = 'anon') then
      execute format('revoke all on %I from anon', t);
    end if;
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
      execute format('revoke all on %I from authenticated', t);
    end if;
  end loop;
end $$;
