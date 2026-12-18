"""v8 feature expansion: negotiated terms, payment agreements, contract lifecycle,
notes, documents, clearing agreements, Alpha sync states (FR-014 .. FR-025).

Backward compatible: every new column on an existing table is NULLable or has a server
default, so rows created before v8 keep working unchanged.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MONEY = sa.Numeric(14, 2)
AREA = sa.Numeric(9, 2)


def _ts() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    # ------------------------------------------------------------------ catalog / crm
    op.add_column("units", sa.Column("contract_area", AREA, nullable=True))
    op.add_column("customers", sa.Column("reference_code", sa.String(20), nullable=True))
    op.create_unique_constraint("uq_customers_reference_code", "customers", ["reference_code"])
    op.execute(
        """
        WITH numbered AS (
          SELECT id, row_number() OVER (ORDER BY created_at, id) AS n FROM customers
        )
        UPDATE customers c SET reference_code = 'CUS-' || lpad(numbered.n::text, 5, '0')
        FROM numbered WHERE numbered.id = c.id AND c.reference_code IS NULL
        """
    )

    # ------------------------------------------------------------------ reservations
    for name, type_ in (
        ("contract_area", AREA),
        ("list_price", MONEY),
        ("list_price_per_m2", MONEY),
        ("negotiated_price_per_m2", MONEY),
        ("agreement_total", MONEY),
        ("discount_amount", MONEY),
        ("discount_pct", sa.Numeric(7, 3)),
        ("settlement_method", sa.String(32)),
        ("planned_bank_amount", MONEY),
        ("planned_cash_amount", MONEY),
        ("planned_clearing_amount", MONEY),
        ("approved_at", sa.DateTime(timezone=True)),
        ("approval_note", sa.Text()),
    ):
        op.add_column("reservations", sa.Column(name, type_, nullable=True))
    op.add_column(
        "reservations",
        sa.Column("currency", sa.String(3), server_default="EUR", nullable=False),
    )
    op.add_column(
        "reservations",
        sa.Column("approval_status", sa.String(32), server_default="NOT_REQUIRED", nullable=False),
    )
    op.add_column(
        "reservations",
        sa.Column("approved_by", sa.UUID(), sa.ForeignKey("users.id"), nullable=True),
    )
    op.create_check_constraint(
        "ck_reservations_negotiated_positive",
        "reservations",
        "negotiated_price_per_m2 IS NULL OR negotiated_price_per_m2 > 0",
    )

    op.create_table(
        "reservation_installments",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("reservation_id", sa.UUID(), sa.ForeignKey("reservations.id"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("amount", MONEY, nullable=False),
        sa.Column("planned_method", sa.String(32), nullable=False),
        sa.Column("description", sa.String(200), nullable=True),
        *_ts(),
        sa.CheckConstraint("amount > 0", name="ck_reservation_installments_amount_positive"),
        sa.UniqueConstraint(
            "reservation_id", "seq", name="uq_reservation_installments_reservation_id_seq"
        ),
    )
    op.create_index(
        "ix_reservation_installments_reservation_id",
        "reservation_installments",
        ["reservation_id"],
    )

    # ------------------------------------------------------------------ sales
    for name, type_ in (
        ("contract_area", AREA),
        ("list_price_per_m2", MONEY),
        ("negotiated_price_per_m2", MONEY),
        ("settlement_method", sa.String(32)),
        ("planned_bank_amount", MONEY),
        ("planned_cash_amount", MONEY),
        ("planned_clearing_amount", MONEY),
        ("unit_released_at", sa.DateTime(timezone=True)),
    ):
        op.add_column("sales", sa.Column(name, type_, nullable=True))
    op.drop_index("uq_sales_open_unit", table_name="sales")
    op.create_index(
        "uq_sales_open_unit",
        "sales",
        ["unit_id"],
        unique=True,
        postgresql_where=sa.text("status NOT IN ('CANCELLED', 'REVOKED')"),
    )
    op.add_column("installments", sa.Column("description", sa.String(200), nullable=True))
    op.create_check_constraint(
        "ck_receipts_collection_method", "receipts", "method IN ('CASH', 'BANK')"
    )

    # ------------------------------------------------------------------ clearing
    op.create_table(
        "clearing_agreements",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("company_id", sa.UUID(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("number", sa.String(32), nullable=False, unique=True),
        sa.Column("partner_name", sa.String(200), nullable=False),
        sa.Column("partner_tax_id", sa.String(32), nullable=True),
        sa.Column("customer_id", sa.UUID(), sa.ForeignKey("customers.id"), nullable=True),
        sa.Column("project_id", sa.UUID(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("building_id", sa.UUID(), sa.ForeignKey("buildings.id"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("agreement_date", sa.Date(), nullable=False),
        sa.Column("expected_completion", sa.Date(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("difference_settlement_method", sa.String(32), nullable=True),
        sa.Column("alpha_reference", sa.String(64), nullable=True),
        sa.Column("created_by", sa.UUID(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_by", sa.UUID(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        *_ts(),
    )
    for col in ("company_id", "customer_id", "project_id", "status"):
        op.create_index(f"ix_clearing_agreements_{col}", "clearing_agreements", [col])

    op.create_table(
        "clearing_units",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "agreement_id", sa.UUID(), sa.ForeignKey("clearing_agreements.id"), nullable=False
        ),
        sa.Column("unit_id", sa.UUID(), sa.ForeignKey("units.id"), nullable=False),
        sa.Column("agreed_value", MONEY, nullable=False),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
        sa.CheckConstraint("agreed_value > 0", name="ck_clearing_units_agreed_value_positive"),
    )
    op.create_index("ix_clearing_units_agreement_id", "clearing_units", ["agreement_id"])
    op.create_index("ix_clearing_units_unit_id", "clearing_units", ["unit_id"])
    op.create_index(
        "uq_clearing_units_active_unit",
        "clearing_units",
        ["unit_id"],
        unique=True,
        postgresql_where=sa.text("released_at IS NULL"),
    )

    op.create_table(
        "clearing_items",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "agreement_id", sa.UUID(), sa.ForeignKey("clearing_agreements.id"), nullable=False
        ),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("agreed_value", MONEY, nullable=False),
        *_ts(),
        sa.CheckConstraint("agreed_value > 0", name="ck_clearing_items_agreed_value_positive"),
    )
    op.create_index("ix_clearing_items_agreement_id", "clearing_items", ["agreement_id"])

    op.create_table(
        "clearing_settlements",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "agreement_id", sa.UUID(), sa.ForeignKey("clearing_agreements.id"), nullable=False
        ),
        sa.Column("item_id", sa.UUID(), sa.ForeignKey("clearing_items.id"), nullable=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column(
            "reverses_id",
            sa.UUID(),
            sa.ForeignKey("clearing_settlements.id"),
            nullable=True,
            unique=True,
        ),
        sa.Column("amount", MONEY, nullable=False),
        sa.Column("method", sa.String(16), nullable=True),
        sa.Column("settled_on", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(100), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.UUID(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=False, unique=True),
        *_ts(),
        sa.CheckConstraint("amount > 0", name="ck_clearing_settlements_amount_positive"),
        sa.CheckConstraint(
            "(kind = 'REVERSAL') = (reverses_id IS NOT NULL)",
            name="ck_clearing_settlements_reversal_link",
        ),
        sa.CheckConstraint(
            "kind <> 'DIFFERENCE_PAYMENT' OR method IN ('CASH', 'BANK')",
            name="ck_clearing_settlements_difference_method",
        ),
    )
    op.create_index(
        "ix_clearing_settlements_agreement_id", "clearing_settlements", ["agreement_id"]
    )
    op.create_index("ix_clearing_settlements_settled_on", "clearing_settlements", ["settled_on"])

    # ------------------------------------------------------------------ contracts
    op.alter_column("contracts", "sale_id", existing_type=sa.UUID(), nullable=True)
    op.alter_column("contracts", "number", existing_type=sa.String(32), type_=sa.String(48))
    op.add_column(
        "contracts",
        sa.Column(
            "clearing_agreement_id",
            sa.UUID(),
            sa.ForeignKey("clearing_agreements.id"),
            nullable=True,
        ),
    )
    op.add_column(
        "contracts",
        sa.Column("contract_type", sa.String(32), server_default="PROMISE", nullable=False),
    )
    op.add_column(
        "contracts",
        sa.Column("parent_contract_id", sa.UUID(), sa.ForeignKey("contracts.id"), nullable=True),
    )
    for name, type_ in (
        ("rep_number", sa.String(32)),
        ("kol_number", sa.String(32)),
        ("notarized_on", sa.Date()),
        ("notary_name", sa.String(200)),
        ("reference_number", sa.String(64)),
        ("contract_area", AREA),
        ("price_per_m2", MONEY),
        ("total_amount", MONEY),
        ("reason", sa.Text()),
        ("review", postgresql.JSONB(astext_type=sa.Text())),
        ("approved_at", sa.DateTime(timezone=True)),
    ):
        op.add_column("contracts", sa.Column(name, type_, nullable=True))
    op.add_column(
        "contracts", sa.Column("currency", sa.String(3), server_default="EUR", nullable=False)
    )
    for name in ("requested_by", "approved_by"):
        op.add_column(
            "contracts", sa.Column(name, sa.UUID(), sa.ForeignKey("users.id"), nullable=True)
        )
    op.create_check_constraint(
        "ck_contracts_has_agreement",
        "contracts",
        "sale_id IS NOT NULL OR clearing_agreement_id IS NOT NULL",
    )
    op.create_index("ix_contracts_rep_kol", "contracts", ["rep_number", "kol_number"])
    op.create_index("ix_contracts_clearing_agreement_id", "contracts", ["clearing_agreement_id"])
    # Legacy rows: snapshot the agreed value on existing contracts.
    op.execute(
        "UPDATE contracts c SET total_amount = s.final_price, currency = s.currency "
        "FROM sales s WHERE s.id = c.sale_id AND c.total_amount IS NULL"
    )

    # ------------------------------------------------------------------ notes
    op.create_table(
        "entity_notes",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=False),
        sa.Column("author_id", sa.UUID(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("visibility", sa.String(32), nullable=False),
        sa.Column("title", sa.String(200), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        *_ts(),
    )
    op.create_index("ix_entity_notes_entity", "entity_notes", ["entity_type", "entity_id"])

    # ------------------------------------------------------------------ documents
    op.create_table(
        "documents",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("doc_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("contract_id", sa.UUID(), sa.ForeignKey("contracts.id"), nullable=True),
        sa.Column("sale_id", sa.UUID(), sa.ForeignKey("sales.id"), nullable=True),
        sa.Column("customer_id", sa.UUID(), sa.ForeignKey("customers.id"), nullable=True),
        sa.Column("unit_id", sa.UUID(), sa.ForeignKey("units.id"), nullable=True),
        sa.Column(
            "clearing_agreement_id",
            sa.UUID(),
            sa.ForeignKey("clearing_agreements.id"),
            nullable=True,
        ),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False, unique=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("replaces_id", sa.UUID(), sa.ForeignKey("documents.id"), nullable=True),
        sa.Column("scan_result", sa.String(200), nullable=True),
        sa.Column("uploaded_by", sa.UUID(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("archived_reason", sa.Text(), nullable=True),
        *_ts(),
    )
    for col in (
        "status",
        "contract_id",
        "sale_id",
        "customer_id",
        "unit_id",
        "clearing_agreement_id",
        "sha256",
    ):
        op.create_index(f"ix_documents_{col}", "documents", [col])
    op.create_table(
        "document_access_log",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("document_id", sa.UUID(), sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("ip", postgresql.INET(), nullable=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_document_access_log_document_id", "document_access_log", ["document_id"])

    # ------------------------------------------------------------------ integration
    op.add_column("integration_outbox", sa.Column("external_id", sa.String(128), nullable=True))
    op.add_column(
        "integration_outbox",
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "integration_sync_runs",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("target", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("counts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("triggered_by", sa.UUID(), sa.ForeignKey("users.id"), nullable=True),
        *_ts(),
    )
    op.create_table(
        "integration_reconciliation_lines",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("run_id", sa.UUID(), sa.ForeignKey("integration_sync_runs.id"), nullable=False),
        sa.Column("customer_id", sa.UUID(), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("external_code", sa.String(128), nullable=True),
        sa.Column("messaj_balance", MONEY, nullable=False),
        sa.Column("alpha_balance", MONEY, nullable=True),
        sa.Column("difference", MONEY, nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_integration_reconciliation_lines_run_id",
        "integration_reconciliation_lines",
        ["run_id"],
    )
    op.create_index(
        "ix_integration_reconciliation_lines_customer_id",
        "integration_reconciliation_lines",
        ["customer_id"],
    )

    # ------------------------------------------------------------------ allocation integrity
    # Cross-table rule the partial unique indexes cannot express: a unit is never held by a
    # clearing allocation and by an active reservation / open sale at the same time.
    # Services also lock the unit row (SELECT ... FOR UPDATE); this is the last line.
    checks = {
        "clearing_units": (
            "NEW.released_at IS NULL",
            "EXISTS (SELECT 1 FROM reservations WHERE unit_id = NEW.unit_id "
            "AND status = 'ACTIVE') OR EXISTS (SELECT 1 FROM sales WHERE unit_id = NEW.unit_id "
            "AND status NOT IN ('CANCELLED', 'REVOKED'))",
        ),
        "reservations": (
            "NEW.status = 'ACTIVE'",
            "EXISTS (SELECT 1 FROM clearing_units WHERE unit_id = NEW.unit_id "
            "AND released_at IS NULL)",
        ),
        "sales": (
            "NEW.status NOT IN ('CANCELLED', 'REVOKED')",
            "EXISTS (SELECT 1 FROM clearing_units WHERE unit_id = NEW.unit_id "
            "AND released_at IS NULL)",
        ),
    }
    for table, (applies, conflict) in checks.items():
        op.execute(
            f"""
            CREATE FUNCTION {table}_allocation_free() RETURNS trigger AS $$
            BEGIN
              IF {applies} AND ({conflict}) THEN
                RAISE EXCEPTION 'unit % already allocated', NEW.unit_id
                  USING ERRCODE = 'unique_violation';
              END IF;
              RETURN NEW;
            END $$ LANGUAGE plpgsql;
            CREATE TRIGGER trg_{table}_allocation BEFORE INSERT ON {table}
            FOR EACH ROW EXECUTE FUNCTION {table}_allocation_free();
            """
        )
    # Clearing settlements, like receipts, are never deleted.
    op.execute(
        """
        CREATE FUNCTION clearing_settlements_no_delete() RETURNS trigger AS $$
        BEGIN RAISE EXCEPTION 'clearing settlements are immutable; post a REVERSAL'; END
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_clearing_settlements_no_delete BEFORE DELETE ON clearing_settlements
        FOR EACH ROW EXECUTE FUNCTION clearing_settlements_no_delete();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_clearing_settlements_no_delete ON clearing_settlements")
    op.execute("DROP FUNCTION IF EXISTS clearing_settlements_no_delete()")
    for table in ("clearing_units", "reservations", "sales"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_allocation ON {table}")
        op.execute(f"DROP FUNCTION IF EXISTS {table}_allocation_free()")

    op.drop_table("integration_reconciliation_lines")
    op.drop_table("integration_sync_runs")
    op.drop_column("integration_outbox", "confirmed_at")
    op.drop_column("integration_outbox", "external_id")
    op.drop_table("document_access_log")
    op.drop_table("documents")
    op.drop_table("entity_notes")

    op.drop_index("ix_contracts_clearing_agreement_id", table_name="contracts")
    op.drop_index("ix_contracts_rep_kol", table_name="contracts")
    op.drop_constraint("ck_contracts_has_agreement", "contracts", type_="check")
    for name in (
        "requested_by",
        "approved_by",
        "currency",
        "rep_number",
        "kol_number",
        "notarized_on",
        "notary_name",
        "reference_number",
        "contract_area",
        "price_per_m2",
        "total_amount",
        "reason",
        "review",
        "approved_at",
        "parent_contract_id",
        "contract_type",
        "clearing_agreement_id",
    ):
        op.drop_column("contracts", name)
    op.execute("DELETE FROM contracts WHERE sale_id IS NULL")
    op.alter_column("contracts", "number", existing_type=sa.String(48), type_=sa.String(32))
    op.alter_column("contracts", "sale_id", existing_type=sa.UUID(), nullable=False)

    op.drop_table("clearing_settlements")
    op.drop_table("clearing_items")
    op.drop_table("clearing_units")
    op.drop_table("clearing_agreements")

    op.drop_constraint("ck_receipts_collection_method", "receipts", type_="check")
    op.drop_column("installments", "description")
    op.drop_index("uq_sales_open_unit", table_name="sales")
    op.create_index(
        "uq_sales_open_unit",
        "sales",
        ["unit_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'CANCELLED'"),
    )
    for name in (
        "contract_area",
        "list_price_per_m2",
        "negotiated_price_per_m2",
        "settlement_method",
        "planned_bank_amount",
        "planned_cash_amount",
        "planned_clearing_amount",
        "unit_released_at",
    ):
        op.drop_column("sales", name)

    op.drop_table("reservation_installments")
    op.drop_constraint("ck_reservations_negotiated_positive", "reservations", type_="check")
    for name in (
        "contract_area",
        "list_price",
        "list_price_per_m2",
        "negotiated_price_per_m2",
        "agreement_total",
        "discount_amount",
        "discount_pct",
        "settlement_method",
        "planned_bank_amount",
        "planned_cash_amount",
        "planned_clearing_amount",
        "approved_at",
        "approval_note",
        "currency",
        "approval_status",
        "approved_by",
    ):
        op.drop_column("reservations", name)
    op.drop_constraint("uq_customers_reference_code", "customers", type_="unique")
    op.drop_column("customers", "reference_code")
    op.drop_column("units", "contract_area")
