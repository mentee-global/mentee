<h1 align="center">
  <a href="https://www.menteeglobal.org/"><img src="https://i.imgur.com/DSHhzX9.png" alt="MENTEE Logo" width="150"></a>
  <br/>
  MENTEE
  </br>
</h1>

<p align="center">
    <img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square">
</p>

<h4 align="center">A mentorship platform connecting immigrant and refugee youth with a global network of mentors.</h4>

<p align="center">
  <a href="#overview">Overview</a> •
  <a href="#tech-stack">Tech Stack</a> •
  <a href="#getting-started">Getting Started</a> •
  <a href="#common-commands">Commands</a> •
  <a href="#project-structure">Structure</a> •
  <a href="#deployment">Deployment</a> •
  <a href="#license">License</a>
</p>

> Currently maintained by Juan Velasquez, Director of IT at MENTEE ([LinkedIn](https://www.linkedin.com/in/juanvelasquezacevedo/)).

## Overview

MENTEE is a web platform that connects immigrant and refugee youth with a global
network of volunteer mentors.

- Live app: https://app.menteeglobal.org/
- Official site: https://menteeglobal.org/

It supports the full mentorship lifecycle:

- **Profiles & discovery:** mentors, mentees, and partner organizations create
  profiles and find one another through the Explore directory.
- **Applications & onboarding:** guided, multi-step applications for mentors and
  mentees, with an admin review flow.
- **Messaging & video:** real-time chat and in-app video sessions.
- **Events:** mentors and partners can schedule and manage events.
- **Notifications:** transactional emails for key account and application events.
- **Admin dashboard:** account management, application review, and reporting.
- **Internationalization:** the interface is available in multiple languages.

## Tech Stack

| Layer    | Technologies                                                        |
| -------- | ------------------------------------------------------------------- |
| Frontend | React, Ant Design, Redux Toolkit, i18next, Socket.IO client         |
| Backend  | Flask, MongoEngine (MongoDB), Flask-SocketIO + eventlet, Firebase   |
| Tooling  | pnpm workspace (monorepo), uv (Python), Prettier, Black             |
| Hosting  | Railway                                                             |

The repository is a **pnpm monorepo** containing the React `frontend` and the Flask
`backend`. The backend is managed as a [uv](https://docs.astral.sh/uv/) project, and
pnpm orchestrates both sides from the repository root.

## Getting Started

### Prerequisites

- [nvm](https://github.com/nvm-sh/nvm): Node version manager. The repo pins
  **Node 22.21.0** and **pnpm 11.3.0** (via `.nvmrc` and `package.json`).
- [pnpm](https://pnpm.io/) `11.3.0`
- [uv](https://docs.astral.sh/uv/): Python package and virtualenv manager. The backend
  targets **Python 3.10**.

### Environment configuration

The app integrates with external services (database, authentication, email, etc.) and
reads its configuration from local environment files that are **not** committed to the
repository. Before running, obtain the required values from the team and create:

- `backend/.env`
- `backend/firebase_service_key.json`
- `frontend/.env`

> Never commit `.env` files, service keys, or any credentials. Treat all secrets as sensitive.

### Install & run

```bash
nvm use      # switch to the pinned Node version
pnpm setup   # install frontend (pnpm) and backend (uv) dependencies
pnpm dev     # run the frontend, backend API, and notification worker together
```

- Frontend: http://localhost:3000
- Backend: http://localhost:8000

To run a single side, use `pnpm dev:frontend` or `pnpm dev:backend`.

## Common Commands

Run from the repository root:

| Command                     | Description                                                          |
| --------------------------- | -------------------------------------------------------------------- |
| `pnpm dev`                  | Run the frontend, backend API, and notification worker               |
| `pnpm build`                | Build the production frontend assets (served by Flask)               |
| `pnpm format`               | Format all code (Prettier for the frontend, Black for the backend)   |
| `pnpm format:check`         | Check formatting without writing (used by CI)                        |
| `pnpm export:requirements`  | Regenerate `requirements.txt` from `uv.lock` after backend dep changes |

## Project Structure

```
.
├── frontend/             # React app (pnpm workspace)
├── backend/              # Flask API (uv project)
├── package.json          # workspace root (orchestration scripts)
├── pnpm-workspace.yaml   # pnpm workspace definition
└── Procfile              # Legacy Heroku process definitions (unused on Railway)
```

## Deployment

Railway deploys `main` to [production](https://app.menteeglobal.org) and `dev`
to [development](https://dev.menteeglobal.org). Railway's Wait for CI setting
holds each deployment until the GitHub Code Format Check and Railway Validation
workflows pass.

Railway builds the image from `Dockerfile.railway`. The build runs `pnpm build`
to generate `frontend/artifacts`, which Flask serves, and installs backend
dependencies from `backend/pyproject.toml` and `backend/uv.lock` with
`uv sync --frozen --no-dev`.

`backend/Dockerfile` is not the Railway image. It installs from `requirements.txt`.

| Railway service | Start command |
| --- | --- |
| `web`, `web-prod` | `uv run --no-dev python scripts/railway_entrypoint.py web` |
| `worker`, `worker-prod` | `uv run --no-dev python scripts/railway_entrypoint.py worker` |
| `clock-prod` | `uv run --no-dev python scripts/emails.py` |

See the [Railway CI guide](deploy/railway/CI.md) for branch, environment, and
deployment details.

## License

[MIT](https://github.com/mentee-global/mentee/blob/main/LICENSE) licensed. Copyright (c) 2021-2026 MENTEE.
