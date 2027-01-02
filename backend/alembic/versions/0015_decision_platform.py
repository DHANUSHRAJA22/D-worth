"""Add Decision Platform tables (Milestones 1–12) with least-privilege grants."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0015_decision_platform"
down_revision = "0014_money_manager"
branch_labels = None
depends_on = None

TABLES = [
    "reconciliation_batches",
    "reconciliation_items",
    "liquidity_profiles",
    "financial_scenarios",
    "decision_entries",
    "exposure_profiles",
    "immune_findings",
    "analyzed_documents",
    "document_claims",
    "ai_provider_configs",
    "ai_consent_logs",
    "user_entitlements",
    "feature_usage_logs",
]


def upgrade() -> None:
    op.create_table(
        "reconciliation_batches",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_kind", sa.String(32), nullable=False),
        sa.Column("source_name", sa.String(200), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("matched_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("conflict_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unmatched_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("statement_as_of", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "content_sha256", name="uq_recon_batches_user_sha256"),
        sa.CheckConstraint("source_kind IN ('broker_csv','cas','bank_statement','manual_batch')", name="ck_recon_batches_source_kind"),
    )
    op.create_index("ix_reconciliation_batches_user_id", "reconciliation_batches", ["user_id"])

    op.create_table(
        "reconciliation_items",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), sa.ForeignKey("reconciliation_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("external_ref", sa.String(160), nullable=True),
        sa.Column("row_fingerprint", sa.String(64), nullable=False),
        sa.Column("tx_date", sa.Date(), nullable=True),
        sa.Column("amount", sa.Numeric(16, 2), nullable=True),
        sa.Column("quantity", sa.Numeric(20, 6), nullable=True),
        sa.Column("symbol_or_merchant", sa.String(160), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("match_status", sa.String(20), nullable=False),
        sa.Column("confidence", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("matched_record_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("matched_record_type", sa.String(40), nullable=True),
        sa.Column("difference_note", sa.Text(), nullable=True),
        sa.Column("raw_payload_json", sa.JSON(), nullable=False),
        sa.Column("resolution", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("match_status IN ('exact','high','uncertain','duplicate','conflict','unmatched')", name="ck_recon_items_match_status"),
        sa.CheckConstraint("resolution IN ('pending','confirmed','dismissed')", name="ck_recon_items_resolution"),
    )
    op.create_index("ix_reconciliation_items_batch_id", "reconciliation_items", ["batch_id"])
    op.create_index("ix_reconciliation_items_user_id", "reconciliation_items", ["user_id"])
    op.create_index("ix_reconciliation_items_row_fingerprint", "reconciliation_items", ["row_fingerprint"])
    op.create_index("ix_recon_items_user_status", "reconciliation_items", ["user_id", "match_status"])

    op.create_table(
        "liquidity_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cash_today", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("settlement_7d_amount", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("liquid_30d_amount", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("locked_beyond_30d", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("withdrawal_penalty_est", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("known_taxes_fees", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("emergency_reserve", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("reserved_for_goals", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("monthly_essential_expenses", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("emergency_months", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("payday_of_month", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", name="uq_liquidity_profiles_user_id"),
        sa.CheckConstraint("payday_of_month BETWEEN 1 AND 31", name="ck_liq_payday"),
        sa.CheckConstraint("emergency_months BETWEEN 1 AND 36", name="ck_liq_emergency_months"),
    )
    op.create_index("ix_liquidity_profiles_user_id", "liquidity_profiles", ["user_id"])

    op.create_table(
        "financial_scenarios",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("calc_version", sa.String(16), nullable=False, server_default="twin-v1"),
        sa.Column("horizon_months", sa.Integer(), nullable=False, server_default="24"),
        sa.Column("assumptions_json", sa.JSON(), nullable=False),
        sa.Column("events_json", sa.JSON(), nullable=False),
        sa.Column("results_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_financial_scenarios_user_id", "financial_scenarios", ["user_id"])

    op.create_table(
        "decision_entries",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("alternatives_considered", sa.Text(), nullable=True),
        sa.Column("expected_outcome", sa.Text(), nullable=True),
        sa.Column("assumptions", sa.Text(), nullable=True),
        sa.Column("proposed_monthly_cost", sa.Numeric(16, 2), nullable=True),
        sa.Column("review_date", sa.Date(), nullable=True),
        sa.Column("actual_outcome", sa.Text(), nullable=True),
        sa.Column("deviation_notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="planned"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('planned','executed','reviewed','cancelled')", name="ck_decision_entries_status"),
    )
    op.create_index("ix_decision_entries_user_id", "decision_entries", ["user_id"])

    op.create_table(
        "exposure_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("employer_name", sa.String(160), nullable=True),
        sa.Column("employer_sector", sa.String(80), nullable=True),
        sa.Column("employer_country", sa.String(64), nullable=False, server_default="India"),
        sa.Column("employer_currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("single_asset_threshold_pct", sa.Numeric(5, 2), nullable=False, server_default="25.00"),
        sa.Column("sector_threshold_pct", sa.Numeric(5, 2), nullable=False, server_default="35.00"),
        sa.Column("currency_threshold_pct", sa.Numeric(5, 2), nullable=False, server_default="85.00"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", name="uq_exposure_profiles_user_id"),
    )
    op.create_index("ix_exposure_profiles_user_id", "exposure_profiles", ["user_id"])

    op.create_table(
        "immune_findings",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dedupe_key", sa.String(120), nullable=False),
        sa.Column("finding_type", sa.String(40), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default="medium"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("estimated_savings", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("confirmed_savings", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("evidence_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "dedupe_key", name="uq_immune_findings_user_dedupe"),
        sa.CheckConstraint(
            "finding_type IN ('duplicate_charge','unusual_fee','subscription_increase',"
            "'missed_refund','insurance_renewal','unmatched_payment')",
            name="ck_immune_findings_type",
        ),
        sa.CheckConstraint("status IN ('open','investigating','resolved','dismissed')", name="ck_immune_findings_status"),
        sa.CheckConstraint("severity IN ('low','medium','high')", name="ck_immune_findings_severity"),
    )
    op.create_index("ix_immune_findings_user_id", "immune_findings", ["user_id"])

    op.create_table(
        "analyzed_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("doc_type", sa.String(32), nullable=False),
        sa.Column("filename", sa.String(240), nullable=False),
        sa.Column("content_type", sa.String(80), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("parser_used", sa.String(48), nullable=False),
        sa.Column("injection_flagged", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("injection_notes", sa.Text(), nullable=True),
        sa.Column("missing_conditions_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("doc_type IN ('loan_offer','insurance_policy','other')", name="ck_analyzed_docs_type"),
    )
    op.create_index("ix_analyzed_documents_user_id", "analyzed_documents", ["user_id"])

    op.create_table(
        "document_claims",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("analyzed_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_key", sa.String(64), nullable=False),
        sa.Column("extracted_value", sa.String(240), nullable=False),
        sa.Column("source_page", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("source_excerpt", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Numeric(5, 2), nullable=False, server_default="0.70"),
        sa.Column("confirmation_status", sa.String(20), nullable=False, server_default="unconfirmed"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("confirmation_status IN ('unconfirmed','confirmed','rejected')", name="ck_doc_claims_status"),
    )
    op.create_index("ix_document_claims_document_id", "document_claims", ["document_id"])
    op.create_index("ix_document_claims_user_id", "document_claims", ["user_id"])

    op.create_table(
        "ai_provider_configs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False, server_default="deterministic"),
        sa.Column("model_name", sa.String(120), nullable=True),
        sa.Column("ollama_endpoint", sa.String(200), nullable=True),
        sa.Column("external_data_consent", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", name="uq_ai_provider_configs_user_id"),
        sa.CheckConstraint(
            "provider IN ('deterministic','ollama','byok_openai','byok_anthropic','byok_gemini')",
            name="ck_ai_provider_configs_provider",
        ),
    )
    op.create_index("ix_ai_provider_configs_user_id", "ai_provider_configs", ["user_id"])

    op.create_table(
        "ai_consent_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("data_categories_json", sa.JSON(), nullable=False),
        sa.Column("consented", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_ai_consent_logs_user_id", "ai_consent_logs", ["user_id"])

    op.create_table(
        "user_entitlements",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tier", sa.String(20), nullable=False, server_default="free"),
        sa.Column("is_test_entitlement", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("household_members_json", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", name="uq_user_entitlements_user_id"),
        sa.CheckConstraint("tier IN ('free','pro','household')", name="ck_user_entitlements_tier"),
    )
    op.create_index("ix_user_entitlements_user_id", "user_entitlements", ["user_id"])

    op.create_table(
        "feature_usage_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("feature_key", sa.String(64), nullable=False),
        sa.Column("period_key", sa.String(7), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_feature_usage_logs_user_id", "feature_usage_logs", ["user_id"])
    op.create_index("ix_feature_usage_logs_feature_key", "feature_usage_logs", ["feature_key"])
    op.create_index("ix_feature_usage_logs_period_key", "feature_usage_logs", ["period_key"])

    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {', '.join(TABLES)} TO dworth_app"
    )


def downgrade() -> None:
    op.execute(f"REVOKE ALL ON TABLE {', '.join(TABLES)} FROM dworth_app")
    for name in reversed(TABLES):
        op.drop_table(name)
