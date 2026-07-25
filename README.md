# Angular + FastAPI JWT Login Demo (MongoDB, production-ready)

JWT-based authentication with a MongoDB-backed FastAPI service and an
Angular frontend, built around patterns that hold up in production:

- **Short-lived access tokens** (15 min JWT) kept in memory on the client,
  never in `localStorage` - limits what an XSS bug could steal.
- **Refresh token rotation**: a long-lived opaque refresh token lives in an
  `httpOnly`, `Secure`, `SameSite=Strict` cookie. Every time it's used it's
  revoked and replaced, so a stolen-and-reused token is detectable (the
  whole token family is revoked when that happens).
- **Hashed refresh tokens at rest** - only a SHA-256 hash is stored in
  MongoDB, with a TTL index that auto-deletes expired ones.
- **Rate limiting** on `/auth/*` routes to slow down brute force.
- **Security headers**, **CORS locked to known origins**, structured
  logging, and error handlers that don't leak internals in production.
- **Docker** setup with a non-root user, multi-stage build, and Gunicorn +
  Uvicorn workers.

## Architecture

```
Login  --------------------------> POST /auth/login
                                    - verifies password
                                    - returns access_token (JSON body)
                                    - sets refresh_token (httpOnly cookie)

Every API call  -------------------> Authorization: Bearer <access_token>
                                     (attached by an HTTP interceptor)

Access token expires / page reload -> POST /auth/refresh
                                       - reads refresh_token cookie
                                       - rotates it, returns new access_token

Logout ----------------------------> POST /auth/logout
                                      - revokes the refresh token, clears cookie
```

## Backend (FastAPI + MongoDB)

### Local development

```bash
cd backend
cp .env.example .env
# edit .env: set a real JWT_SECRET_KEY (openssl rand -hex 32),
# set COOKIE_SECURE=false for plain HTTP localhost testing

python -m venv venv
source venv/bin/activate   # venv\Scripts\activate on Windows
pip install -r requirements.txt

# make sure MongoDB is running locally, e.g.:
# docker run -d -p 27017:27017 mongo:7

uvicorn app.main:app --reload
```

API docs: `http://localhost:8000/docs`. Try the flow there:
1. `POST /auth/register`
2. `POST /auth/login` (form fields `username`/`password`) - note this sets a
   cookie, which the Swagger UI will store for subsequent calls
3. `GET /users/me` with the returned access token as a Bearer token
4. `POST /auth/refresh` to rotate and get a new access token
5. `POST /auth/logout` to revoke the refresh token

### Running the full stack with Docker Compose

```bash
# from the repo root
cd backend && cp .env.example .env && cd ..
# edit backend/.env: set JWT_SECRET_KEY, CORS_ORIGINS for your frontend origin

echo "MONGO_ROOT_USER=admin" >> .env
echo "MONGO_ROOT_PASSWORD=$(openssl rand -hex 16)" >> .env

docker compose --env-file .env up --build
```

This brings up MongoDB (with auth enabled, data persisted in a named
volume) and the backend behind Gunicorn.

## Frontend (Angular, standalone components)

Copy the contents of `frontend/src/` into an existing Angular 17+ project
(standalone, created via `ng new my-app --standalone`), or start fresh and
copy these files into `src/app/` and `src/environments/`:

- `auth.service.ts`, `auth.interceptor.ts`, `auth.guard.ts`
- `app.routes.ts`, `app.config.ts`
- `login/`, `dashboard/`
- `environments/environment.ts`, `environments/environment.prod.ts`

Bootstrap with `appConfig` in `main.ts`:

```typescript
import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { AppComponent } from './app/app.component';

bootstrapApplication(AppComponent, appConfig);
```

Run it:

```bash
npm install
ng serve
```

For a production build, `ng build --configuration production` swaps in
`environment.prod.ts` automatically (this is wired up by default in
`angular.json` when you scaffold with `ng new`) - just make sure
`apiUrl` there points at your real API origin over HTTPS.

## Production checklist

Beyond what's already implemented above, before you actually deploy:

- **HTTPS everywhere.** Put a reverse proxy (nginx, Caddy, or your cloud
  load balancer) in front of the backend to terminate TLS. `COOKIE_SECURE`
  must be `true` in production - the browser will silently refuse to send
  the refresh cookie over plain HTTP otherwise.
- **Real secrets management.** Don't ship `.env` files to servers by hand
  or commit them. Use your platform's secrets manager (AWS Secrets
  Manager, GCP Secret Manager, Doppler, Vault, etc.) to inject
  `JWT_SECRET_KEY` and `MONGODB_URL` at deploy time.
- **Lock down CORS_ORIGINS** to your exact production frontend origin(s) -
  never `*`, especially since `allow_credentials=True` is required for the
  cookie flow (browsers reject wildcard origins with credentials anyway).
- **MongoDB hardening**: run with authentication enabled (already the case
  in the compose file), restrict network access (private VPC / firewall,
  no public bind), and set up regular backups. For managed hosting,
  MongoDB Atlas handles most of this for you.
- **Monitoring & logging**: ship the app's structured logs to a log
  aggregator (CloudWatch, Datadog, Loki, etc.) and add uptime monitoring
  against `/health`.
- **Horizontal scaling**: the Gunicorn worker count in the `Dockerfile`
  (currently 4) should roughly match available CPU cores per container;
  scale out with more container replicas behind a load balancer rather
  than one huge worker count.
- **Dependency updates**: keep `requirements.txt` and `package.json`
  patched - enable Dependabot or similar.
- **CSRF**: because authenticated requests use the `Authorization` header
  (not an auto-sent cookie) for the actual API calls, CSRF risk is low -
  the refresh cookie is scoped to `/auth` and `SameSite=Strict`, so it
  won't even be sent on cross-site requests.

## File map

```
backend/
  app/
    main.py            FastAPI app, middleware, exception handlers, lifespan
    config.py          Environment-driven settings (pydantic-settings)
    database.py        Motor (async MongoDB) connection + indexes
    security.py         Password hashing, JWT, refresh token helpers
    dependencies.py     get_current_user dependency
    middleware.py        Security headers middleware
    models/
      user.py           UserCreate / UserOut schemas
      token.py          AccessToken schema
    routers/
      auth.py           register / login / refresh / logout
      users.py          GET /users/me
  requirements.txt
  .env.example
  Dockerfile
  .dockerignore

docker-compose.yml       MongoDB + backend stack

frontend/src/
  environments/          environment.ts / environment.prod.ts
  app/
    auth.service.ts       Login/refresh/logout, in-memory access token
    auth.interceptor.ts    Attaches token, refreshes + retries on 401
    auth.guard.ts          Route guard
    app.routes.ts
    app.config.ts          Router, interceptor, startup session restore
    login/                 Login page
    dashboard/              Example protected page
```
