---
name: typescript-design
description: >-
  TypeScript mistakes agents make and the strict tsc/lint gate that catches
  them. Use when writing or reviewing TypeScript or JavaScript.
license: MIT
---

# TypeScript Design

Follow the repo's existing `tsconfig` and linter. Only add what is missing; never loosen or rewrite working config.

## Mistakes to avoid

- `any`, `@ts-ignore`, or `as` casts to silence errors. Use `unknown` and narrow.
- Trusting external data. Parse HTTP bodies, env, JSON, and DB rows once with the repo's schema library (Zod if none).
- Optional-boolean soup. Model states as discriminated unions and end switches with a `never` check.
- New plain `.js` files in a TypeScript project.
- Swallowed errors (`catch {}`) or `catch (e)` used as if `e` were an `Error`.
- Barrel `index.ts` files that re-export everything.

## Gate

Add these to `scripts/check.sh` (the Stop hook runs it before the agent finishes):

```bash
npx tsc --noEmit
npx eslint .   # or the repo's linter, e.g. biome check .
npm test
```

New projects start with `"strict": true` and `"noUncheckedIndexedAccess": true`.
