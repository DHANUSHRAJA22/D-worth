# AI, Parser Evaluations & India Regulatory / Privacy Review

## 1. Dependency Evaluations (Zero Unnecessary Bloat)

| Component | Decision | Rationale |
| --- | --- | --- |
| **Docling** (PDF offer analysis) | Deferred / optional | Heavy PyTorch/OCR footprint unsuitable for free-tier serverless deployments. Current implementation uses safe stdlib text/PDF scanning (`pdf_text_scan_fallback`) with strict 5 MB size cap, MIME validation, prompt-injection quarantining, and verbatim source excerpts. |
| **Pydantic AI** (Assistant orchestration) | Compatible & optional | Python 3.12 + Pydantic 2.14 match Pydantic AI requirements. Default production-safe path uses a **zero-key deterministic tool router** executing the 7 typed read-only tools directly so financial numbers are never hallucinated and zero paid APIs are required. |
| **NVIDIA Hosted Inference** | Not enabled by default | Verify current commercial usage rights, data retention policy, and privacy terms before transmitting real financial data. Synthetic-data prototyping only. |
| **pgvector** | Deferred | Current document claim counts are small enough that exact/case-insensitive server-side PostgreSQL retrieval returns deterministic results without adding extension requirements on local PostgreSQL or Neon free tier. |

## 2. India Regulatory Review (SEBI & Privacy)

- **SEBI (Investment Advisers) Regulations:** D-worth provides **educational explanations, historical record analytics, and user-defined deterministic simulations only**. It does **not** place trades, execute brokerage orders, or issue personalized buy/sell securities recommendations.
- **Before launching paid personalized advice:** Obtain formal legal review under SEBI IA / Research Analyst regulations, add formal risk profiling, or partner with a SEBI-registered Investment Adviser (RIA).
- **Digital Personal Data Protection Act (DPDP Act) Alignment:**
  - **Data minimization:** External AI requests exclude PAN, account/card numbers, and unrelated documents via deterministic regex redaction.
  - **Explicit consent:** Recorded in `ai_consent_logs` before enabling external provider egress.
  - **Portability & deletion:** Free-tier **Financial Passport** exports full user records (`dworth-passport-v1`, JSON/CSV + SHA-256 manifest); uploaded offer documents support immediate deletion.
  - **Key safety:** BYOK API keys default to session-only and are never stored in `localStorage`, PostgreSQL plaintext, logs, or exports.
