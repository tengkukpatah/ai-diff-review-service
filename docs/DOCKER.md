# Run the API with Docker Compose

Docker packages the HTTP service with Python and the review libraries. The [CLI](CLI.md) runs directly on your machine so it can read your local Git index. You can use either one independently.

## Start on Windows

Start Docker Desktop using Linux containers. Open PowerShell in the repository folder that contains `docker-compose.yml`. Check that `docker version` shows a server and that `docker compose version` works.

```powershell
$env:API_TOKEN = [guid]::NewGuid().ToString("N")
docker compose config --quiet
docker compose up --build --wait
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health
```

The first build downloads a Python base image and dependencies. Wait for the API to become healthy. The health response should include `status` set to `ok`. Keep this terminal open for the remaining steps. No host Python installation or model is required to start the API.

Open [Swagger UI](http://127.0.0.1:8000/docs). Use `$env:API_TOKEN | Set-Clipboard` to copy the token, select **Authorize**, and paste just the token. Follow the [example request](../README.md#submit-a-review) and replace the clipboard contents afterward. Keep the token private.

## Start on Linux or macOS

```sh
export API_TOKEN="$(openssl rand -hex 32)"
docker compose config --quiet
docker compose up --build --wait
docker compose ps
curl -fsS http://127.0.0.1:8000/health
```

## Verify a complete review

If you have Python on the host, use the included smoke test. It submits a small JavaScript change, checks that requests without a token fail, and looks for a console log on line 2. Success prints a job ID.

```powershell
$jobId = python scripts/smoke_api.py
$jobId
```

To check persistence, wait until no reviews are running. Recreate the container and read the same job from the named volume.

```powershell
docker compose up --force-recreate --wait
python scripts/smoke_api.py --verify $jobId
```

In Bash, use `job_id=$(python3 scripts/smoke_api.py)` and then `python3 scripts/smoke_api.py --verify "$job_id"` after recreating the container. The two IDs should match.

## Stop and restart

Run `docker compose down` to stop the API. Compose keeps the named volume containing SQLite data. To start again, set a token in the current terminal and run `docker compose up --wait`. Rebuild after changing application code or dependencies.

The local API stores submitted diffs, findings and events in `/data/review.db`. Anyone with the API token and a job ID can read that job. Use synthetic or approved patches. Keep one API container per volume because the worker queue and rate limiter are local to one process.

## Optional Ollama connection

The default `mock` provider uses built-in rules. For `llm`, start Ollama on your host and pull the model with `ollama pull llama3.2:3b`. Confirm the host service is reachable from the container.

```sh
docker compose exec api python -c "import os, httpx; print(httpx.get(os.environ['OLLAMA_BASE_URL'] + '/api/tags', timeout=5).status_code)"
```

A response of 200 confirms connectivity. Check the installed model with `ollama list` and change the example request's provider to `llm`.

Inside Docker, `127.0.0.1` refers to the container. Compose defaults to `http://host.docker.internal:11434` for the host service. A host process listening only on loopback may be unreachable, particularly on Linux. Use an approved reachable endpoint via `DOCKER_OLLAMA_BASE_URL` or use the [host CLI](CLI.md#local-model). The API sends added lines to the configured endpoint. Keep the model service private.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Docker cannot reach its server | Start Docker Desktop and wait for the engine to finish starting. |
| Compose asks for API_TOKEN | Set the token in the same terminal that runs Compose. The sample token command generates a new value each time. |
| Port 8000 is in use | Set `$env:DIFFGUARD_PORT = "8080"` before starting. Use port 8080 in your URLs. The smoke test reads the same variable. |
| API returns 401 | Reuse the token from startup. If you changed it, run `docker compose up --wait` and authorize again. |
| Container is unhealthy | Inspect `docker compose logs --tail 80 api`. Avoid posting private diffs, tokens or unredacted configuration. |
| A review failed after a restart | Submit a new request with a fresh idempotency key. The database persists, while unfinished background tasks stop with the container. |
