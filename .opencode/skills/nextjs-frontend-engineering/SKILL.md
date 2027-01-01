---
name: Next.js Frontend Engineering
description: Implement or review D-worth Next.js App Router, React, TypeScript, styling, routing, security headers and browser API work using the installed framework version.
---

# Workflow

1. Read `AGENTS.md`, `frontend/AGENTS.md`, relevant route/components and `frontend/package.json`.
2. Follow the local Next.js agent instruction: read the relevant guide under `frontend/node_modules/next/dist/docs/` before writing any Next.js-specific code. Use Context7 for current version-specific documentation where appropriate.
3. Assign `frontend/src/**` application files to `frontend-engineer`; give tests/E2E files to QA. Avoid overlapping edits.
4. Preserve same-origin API proxy, cookie/CSRF conventions and CSP/security headers. Never add browser token persistence.
5. Keep authoritative valuation out of the browser; pass backend decimal strings through presentation-only string formatters.
6. Cover accessible keyboard behavior, semantic markup, responsive presentation, provenance and all loading/empty/error/success states.
7. Run the existing typecheck, lint, Vitest and build commands; ask QA to execute the relevant Playwright journey.

# D-worth constraints

Use the accepted phase scope and fixture warning. Do not add trading, real market providers, analytics or cloud services without product approval. Keep component code free from financial formula semantics.

# References

- [Next.js documentation](https://nextjs.org/docs)
- [React documentation](https://react.dev/learn)
- [D-worth frontend instructions](../../../frontend/AGENTS.md)
