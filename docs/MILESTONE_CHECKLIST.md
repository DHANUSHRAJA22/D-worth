# D-worth Production Evolution — Milestone Checklist

Updated sequentially as each milestone is implemented, verified, and reviewed.

| Milestone | Scope | Status | Verification |
| --- | --- | --- | --- |
| **M0** | Stabilize existing project (splits, FX, privacy mode, single-flight refresh, CI, Vercel/Neon readiness) | Complete | `pytest` 5/5 (`test_milestone0_stabilization.py`), `vitest` 48/48, CI + Vercel/Neon configs |
| **M1** | Financial Truth Engine (evidence batches, deterministic matching, conflicts, history) | Complete | `pytest` PASS + live `/api/v1/decisions/reconciliation` |
| **M2** | Liquidity & Commitments (Survival Map, Smart Commitment Calendar, Safe-to-Spend) | Complete | `pytest` PASS (paid EMI not deducted twice; ₹1L − ₹40k reserve) + live UI verified |
| **M3** | Financial Digital Twin (isolated scenarios, runway, breach month, comparison) | Complete | `pytest` PASS (car + career break, `twin-v1`, isolated) + live UI |
| **M4** | Decision Journal & Rehearsal (reasons, alternatives, outcomes, EMI rehearsal) | Complete | `pytest` PASS + live UI |
| **M5** | Wealth Exposure Graph (asset/sector/country/currency/employment + unknown + alerts) | Complete | `pytest` PASS + live UI |
| **M6** | Money Time Machine (dated cash-flow benchmark replay with coverage warnings) | Complete | `pytest` PASS (50% partial coverage, no invented prices) + live replay 100% |
| **M7** | Financial Immune System (duplicate/fee/subscription/refund/insurance/unmatched alerts) | Complete | `pytest` PASS (estimated vs confirmed savings) + live UI |
| **M8** | Document Offer Analysis (loan/insurance claims, page/excerpt links, injection defense) | Complete | `pytest` PASS (injection flagged, unconfirmed claims, missing conditions) |
| **M9** | Read-Only AI Assistant (7 typed tools, structured output, deterministic default) | Complete | `pytest` PASS (car + career break + injection guard) + live UI |
| **M10** | API Keys & AI Providers (no-key, loopback Ollama, SSRF allowlist, session-only BYOK, consent) | Complete | `pytest` PASS (SSRF blocked) + consent log table + no plaintext keys in DB |
| **M11** | Financial Passport (JSON/CSV export, redaction, SHA-256 integrity, round-trip verify) | Complete | `pytest` PASS (PAN redacted, checksum OK) + live export SHA-256 |
| **M12** | Free / Pro / Household Entitlements (backend enforcement, usage tracking) | Complete | `pytest` PASS (free tier keeps core + export + BYOK free; payments disabled) |
| **Reg/Privacy** | India SEBI IA, DPDP Act, privacy/consent/retention documentation | Complete | `docs/decisions/AI_AND_REGULATORY_REVIEW.md` |
| **Deploy** | Vercel + Neon configs & runbook (awaiting connected account credentials) | Config Ready (Blocked on Credentials) | `vercel.json`, `backend/api/index.py`, `.github/workflows/ci.yml`, `DEPLOYMENT_VERCEL_NEON.md` |
