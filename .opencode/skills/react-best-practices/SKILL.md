---
name: React Best Practices
description: Build accessible, typed D-worth React/Next.js interfaces that present backend financial values faithfully without browser-side valuation.
---

# D-worth frontend workflow

Invoke for UI/components, browser API integration, accessibility or frontend performance. Read root `AGENTS.md` and `frontend/AGENTS.md`. Before using a Next.js API, inspect the installed `frontend/node_modules/next/dist/docs/` guide required by the local instructions and retrieve current version-specific docs through Context7 when needed.

## Checklist

- Preserve strict TypeScript and existing component/API-client patterns; separate presentation from business logic.
- Keep authoritative calculations on the backend; format decimal strings without converting them to binary floats.
- Preserve same-origin HttpOnly session-cookie and CSRF flows. Never place tokens in localStorage/sessionStorage.
- Display provenance/freshness/as-of and stale, partial or excluded-value warnings without relabeling data.
- Use semantic elements, keyboard access, visible focus, labels, accessible announcements and responsive layouts.
- Implement loading, empty, success and error states; avoid unnecessary effects and dependencies.
- Ask QA to own component and browser journey tests; report only checks actually run.

## References

- [Next.js docs](https://nextjs.org/docs)
- [React docs](https://react.dev/learn)
- [WAI-ARIA Authoring Practices](https://www.w3.org/WAI/ARIA/apg/)
- [D-worth frontend instructions](../../../frontend/AGENTS.md)
