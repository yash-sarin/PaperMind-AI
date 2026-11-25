# PaperMind AI frontend

See the [root README](../README.md) for local services, backend configuration, and the full Windows setup. Run the commands below from this directory after the backend is ready.

```powershell
Copy-Item .env.example .env.local
npm.cmd ci
npm.cmd run build -- --webpack
npm.cmd run start -- --hostname 127.0.0.1 --port 3001
```

Copy the template on a fresh setup. Keep an existing `.env.local` if one already exists. The default API URL is `http://127.0.0.1:8000/api/v1`.

For development, use `npm.cmd run dev -- --hostname 127.0.0.1`. Run the frontend regression tests with `node.exe --test tests/quiz-empty.test.cjs tests/response-evidence.test.cjs`.
