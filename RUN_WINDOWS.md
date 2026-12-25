# Run InternIQ BD on Windows

1. Install Docker Desktop and start its Linux container engine.
2. Open PowerShell in the extracted `interniq-bd` folder.
3. Create and edit environment settings:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set a strong `POSTGRES_PASSWORD` and a unique `JWT_SECRET` of at least 48 characters. Keep the password in `DATABASE_URL` consistent with `POSTGRES_PASSWORD`.

4. Build and start the full stack, including the automated feed worker:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f api feed_worker
```

5. Open:
- Web: http://localhost:3000
- API docs: http://localhost:8000/docs

The worker automatically checks active, registered RSS/Atom sources based on `FEED_SYNC_INTERVAL_MINUTES`. New imported listings remain pending until an administrator verifies them. The worker also closes listings whose configured expiry timestamp has passed.

## Worker operations

```powershell
# Inspect worker logs
docker compose logs -f feed_worker

# Restart worker only
docker compose restart feed_worker

# Stop the stack
docker compose down
```

Do not run multiple `feed_worker` replicas yet; distributed worker locking is not implemented. Keep feed registration limited to trusted public HTTPS XML feeds. Do not use demo credentials in a public deployment.

## Phase 5 optional AI provider

The platform starts without an AI provider and uses deterministic retrieval/feedback fallbacks. To enable an OpenAI-compatible service, add these values to `.env`:

```env
AI_BASE_URL=https://api.openai.com/v1
AI_API_KEY=your_private_provider_key
AI_MODEL=your_available_model_name
AI_TIMEOUT_SECONDS=25
```

Then recreate the API container:

```powershell
docker compose up -d --force-recreate api
```

Check `GET http://localhost:8000/api/v1/ai/status` while authenticated to confirm provider configuration. Never expose `AI_API_KEY` in frontend environment variables or source control.
