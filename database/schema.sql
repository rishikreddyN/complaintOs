-- ComplaintOS Part 2 schema.
-- Run this file in the Supabase SQL Editor with a backend service-role key
-- available only to trusted server-side processes.

create extension if not exists pgcrypto;

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = timezone('utc', now());
    return new;
end;
$$;

create table if not exists public.complaints (
    id uuid primary key default gen_random_uuid(),
    complaint_id text not null unique,
    category text not null check (category in (
        'refund_delay', 'delivery_delay', 'wrong_product',
        'product_quality', 'order_cancellation'
    )),
    description text not null check (length(trim(description)) > 0),
    product text check (product is null or length(trim(product)) > 0),
    payment_method text check (payment_method is null or payment_method in (
        'UPI', 'Credit Card', 'Debit Card', 'COD', 'Net Banking', 'Wallet', 'Other'
    )),
    location text check (location is null or length(trim(location)) > 0),
    order_date date,
    delay_days integer check (delay_days is null or delay_days >= 0),
    idempotency_key text,
    status text not null default 'open' check (status in (
        'open', 'investigating', 'resolved', 'closed'
    )),
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.investigations (
    id uuid primary key default gen_random_uuid(),
    complaint_id uuid not null references public.complaints(id) on delete cascade,
    suspected_cause text not null check (length(trim(suspected_cause)) > 0),
    confirmed_cause text,
    evidence_count integer not null default 0 check (evidence_count >= 0),
    confidence numeric(4, 3) check (confidence is null or (confidence >= 0 and confidence <= 1)),
    investigation_status text not null default 'pending' check (investigation_status in (
        'pending', 'investigating', 'confirmed', 'inconclusive', 'rejected'
    )),
    notes text not null default '',
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    check (investigation_status <> 'confirmed' or confirmed_cause is not null),
    check (confirmed_cause is null or evidence_count > 0)
);

create table if not exists public.resolutions (
    id uuid primary key default gen_random_uuid(),
    complaint_id uuid not null references public.complaints(id) on delete cascade,
    action_taken text not null check (length(trim(action_taken)) > 0),
    outcome text not null check (outcome in ('successful', 'failed', 'temporary', 'pending')),
    outcome_verified boolean not null default false,
    resolution_date timestamptz,
    recurrence_observed boolean,
    notes text not null default '',
    created_at timestamptz not null default timezone('utc', now())
);

create index if not exists complaints_category_idx on public.complaints(category);
create index if not exists complaints_status_idx on public.complaints(status);
create index if not exists complaints_payment_method_idx on public.complaints(payment_method);
create index if not exists complaints_created_at_idx on public.complaints(created_at);
create index if not exists investigations_complaint_id_idx on public.investigations(complaint_id);
create index if not exists resolutions_complaint_id_idx on public.resolutions(complaint_id);
create index if not exists resolutions_outcome_idx on public.resolutions(outcome);
alter table public.complaints add column if not exists idempotency_key text;
alter table public.complaints alter column product drop not null;
alter table public.complaints alter column payment_method drop not null;
alter table public.complaints alter column location drop not null;

create unique index if not exists complaints_idempotency_key_idx
on public.complaints(idempotency_key) where idempotency_key is not null;

create sequence if not exists public.complaint_number_seq start with 101;

create or replace function public.next_complaint_id()
returns text
language plpgsql
security definer
set search_path = public
as $$
declare
    next_number bigint;
begin
    loop
        next_number := nextval('public.complaint_number_seq');
        exit when not exists (
            select 1 from public.complaints where complaint_id = format('C%s', lpad(next_number::text, 3, '0'))
        );
    end loop;
    return format('C%s', lpad(next_number::text, 3, '0'));
end;
$$;

drop trigger if exists complaints_set_updated_at on public.complaints;
create trigger complaints_set_updated_at
before update on public.complaints
for each row execute function public.set_updated_at();

drop trigger if exists investigations_set_updated_at on public.investigations;
create trigger investigations_set_updated_at
before update on public.investigations
for each row execute function public.set_updated_at();

-- RLS is enabled without public policies. The backend service-role key bypasses
-- RLS; never expose it to a browser or frontend application.
alter table public.complaints enable row level security;
alter table public.investigations enable row level security;
alter table public.resolutions enable row level security;

-- The backend uses the Supabase service-role/secret key. Explicit grants are
-- required when these tables were created by a role that did not grant the
-- PostgREST role access. Run this block in the Supabase SQL Editor once.
grant usage on schema public to service_role;
grant select, insert, update on public.complaints to service_role;
grant select, insert, update on public.investigations to service_role;
grant select, insert, update on public.resolutions to service_role;
grant usage, select on sequence public.complaint_number_seq to service_role;
grant execute on function public.next_complaint_id() to service_role;
