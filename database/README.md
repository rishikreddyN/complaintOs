# ComplaintOS database

Part 2 uses Supabase PostgreSQL as the canonical store for exactly three application tables:

- `complaints` — original customer complaints. Product, payment method, and location may be null when the customer did not provide them.
- `investigations` — one-to-many investigation hypotheses and findings.
- `resolutions` — one-to-many intervention attempts and outcomes.

## Setup

1. Open the Supabase project dashboard.
2. Select **SQL Editor** and create a new query.
3. Paste and run [`schema.sql`](./schema.sql) on a fresh project.
4. Put the Supabase project URL and a server-only service-role key in `backend/.env`:

   ```env
   SUPABASE_URL=https://your-project.supabase.co
   SUPABASE_KEY=your-server-only-key
   ```

Never expose the service-role key to a frontend. RLS is enabled and no public write policies are created.

## Seed deterministic history

From the `backend` directory with the existing environment active:

```bash
source .venv/bin/activate
python -m scripts.seed_data
```

The generator creates 100 deterministic ShopSphere complaints, 106 investigations, and 110 resolutions. Re-running it upserts stable UUIDs and complaint IDs; it does not delete existing records.

The schema also creates the `next_complaint_id()` RPC backed by a PostgreSQL sequence. Part 3 uses this allocator for concurrency-safe human-readable IDs and accepts an optional `Idempotency-Key` request header to avoid duplicate inserts on retries.

Verify with the Supabase SQL Editor:

```sql
select count(*) from complaints;
select category, count(*) from complaints group by category order by category;
select outcome, count(*) from resolutions group by outcome order by outcome;
select count(*) from investigations i left join complaints c on c.id = i.complaint_id where c.id is null;
select count(*) from resolutions r left join complaints c on c.id = r.complaint_id where c.id is null;
```

The last two queries should return zero. The seed contains both verified and unverified outcomes, failed and successful interventions, pending investigations, and repeated resolution attempts.

## Safe demo reset

Only run this when the `C001`–`C100` identifiers are reserved for the ComplaintOS demo dataset. The foreign keys cascade child records when complaints are removed:

```sql
delete from complaints where complaint_id ~ '^C(00[1-9]|0[1-9][0-9]|100)$';
```

Do not run this reset against a shared production dataset without reviewing the target rows first.

## Verified versus suspected findings

`suspected_cause` is always the initial hypothesis. `confirmed_cause` is nullable and is populated only when `investigation_status = 'confirmed'` and supporting evidence exists. A successful resolution outcome does not update or confirm an investigation automatically.
