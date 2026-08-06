# The Instant Replay Room — Frontend

The referee-themed frontend for the **Scott Foster NBA Rule RAG** (see `../MVP.md`).
Describe a play → "Official Review" → citation-backed ruling stamped like an
instant-replay verdict.

## Stack

- Next.js 16 (App Router) + React 19 + TypeScript
- Tailwind CSS v4 (CSS-based `@theme` config in `src/app/globals.css`)
- Neobrutalist design language (thick ink borders, hard offset shadows, flat
  saturated color) inspired by [neobrutalism.dev](https://www.neobrutalism.dev/)
- Fonts: Anton (display) · Space Grotesk (body) · Space Mono (rule citations)

## Run it

```bash
npm install     # uses the Walmart npm registry (see note below)
npm run dev     # http://localhost:3000
npm run build   # production build + typecheck
```

> **npm registry note:** public npm is unreachable on the Walmart network.
> This machine is configured to use
> `https://pypi.ci.artifacts.walmart.com/artifactory/api/npm/external-npm/`.

## Architecture

| File                              | Job                                                  |
| --------------------------------- | ---------------------------------------------------- |
| `src/app/page.tsx`                | Orchestrates the `input → reviewing → result` phases |
| `src/components/Scoreboard.tsx`   | Arena marquee header                                 |
| `src/components/ReviewConsole.tsx`| Play-description input + example plays               |
| `src/components/ReviewingOverlay.tsx`| The "Official Review in progress" sequence         |
| `src/components/RulingCard.tsx`   | The verdict stamp + full ruling breakdown            |
| `src/lib/types.ts`                | Response schema (mirrors the backend)                |
| `src/lib/mockRulings.ts`          | **Frontend stand-in** for the RAG backend            |

## Wiring the real backend

Everything is frontend-only right now. `requestRuling()` in
`src/lib/mockRulings.ts` fakes retrieval latency + keyword matching. Swap it for
a real call to `POST /api/v1/rulings` — the `Ruling` type already matches the
schema in `MVP.md`:

```ts
export async function requestRuling(question: string): Promise<Ruling> {
  const res = await fetch("/api/v1/rulings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  return res.json();
}
```

No component changes needed — the UI already renders every field
(`ruling`, `call`, `explanation`, `rule_number`, `section`, `penalty`,
`assumptions`, `missing_information`, `citations`).

## Accessibility

- Visible keyboard focus rings, semantic landmarks, `aria-live` on the review
  status, and `prefers-reduced-motion` honored (all animation disabled).
- Responsive down to mobile.
