# ComplaintOS

## Clone

```bash
git clone <REPOSITORY_URL>
cd complaintOs
```

## Backend setup

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Copy [backend/.env.example](./backend/.env.example) to `backend/.env` and add your real credentials:

```env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-server-only-key
GROQ_API_KEY=your-groq-api-key
HINDSIGHT_API_KEY=your-hindsight-api-key
HINDSIGHT_BASE_URL=https://your-hindsight-endpoint
```

Run the API:

```bash
uvicorn app.main:app --reload
```

API: http://127.0.0.1:8000  
Docs: http://127.0.0.1:8000/docs

## Frontend setup

Open a second terminal:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Copy [frontend/.env.example](./frontend/.env.example) to `frontend/.env`.
It contains:

```env
VITE_API_URL=http://127.0.0.1:8000
```
