# SmartSchedule AI frontend

The Next.js App Router frontend talks to the existing FastAPI service through `services/timetables.ts` and `lib/api-client.ts`.

1. Copy `.env.example` to `.env.local` and set Clerk keys plus `NEXT_PUBLIC_API_BASE_URL`.
2. Run `npm ci`.
3. Run `npm run dev`.

Run `npm run typecheck`, `npm run lint`, and `npm run build` before reviewing a Phase 3 change. Saved timetable APIs remain owner-scoped by the FastAPI bearer-token verifier.
