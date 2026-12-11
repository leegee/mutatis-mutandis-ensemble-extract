#!/usr/bin/env bash

echo ---------------------------------------------------------------------
echo Shall use Bun and Concurrently to start Vite and Uvicorn dev servers.
echo CTRL+C to quit both.
echo
echo Vist http://localhost:5173
echo ---------------------------------------------------------------------

bunx concurrently -k -n api,web -c blue,green \
  "cd backend && bash start-server.sh" \
  "cd frontend && bun run dev"
