-- ComplaintOS backend permissions migration.
-- Execute this in the Supabase SQL Editor as a database owner/postgres role.
-- RLS remains enabled. No public or browser-facing policies are created.

begin;

grant usage on schema public to service_role;

grant select, insert, update on table public.complaints to service_role;
grant select, insert, update on table public.investigations to service_role;
grant select, insert, update on table public.resolutions to service_role;

grant usage, select on sequence public.complaint_number_seq to service_role;
grant execute on function public.next_complaint_id() to service_role;

commit;

-- Verification queries. These should report service_role privileges and no
-- enabled policies for service_role are required because the backend key
-- bypasses RLS. Do not run these from frontend code.
select table_name, privilege_type
from information_schema.role_table_grants
where grantee = 'service_role'
  and table_schema = 'public'
  and table_name in ('complaints', 'investigations', 'resolutions')
order by table_name, privilege_type;

select table_schema as schemaname,
       table_name as tablename,
       c.relrowsecurity as rowsecurity,
       c.relforcerowsecurity as forcerowsecurity
from information_schema.tables t
join pg_catalog.pg_class c
  on c.relname = t.table_name
join pg_catalog.pg_namespace n
  on n.oid = c.relnamespace
 and n.nspname = t.table_schema
where t.table_schema = 'public'
  and t.table_name in ('complaints', 'investigations', 'resolutions')
order by t.table_name;
