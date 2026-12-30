"""Vodafone Cash wallet numbers: wallets, wallet moves, wallet_id on payments

New tables plus nullable columns. Existing rows stay unassigned (wallet_id NULL).

Revision ID: 0025_vodafone_wallets
Revises: 0024_app_settings
"""
import os
import shutil
import sqlite3
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0025_vodafone_wallets'
down_revision: Union[str, None] = '0024_app_settings'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ('sales_payments', 'purchase_payments', 'party_payments', 'expenses', 'sales_returns', 'purchase_returns', 'advances')


def _backup_sqlite() -> None:
    """Safety copy of the database file before anything changes (SQLite only; never blocks the migration)."""
    try:
        bind = op.get_bind()
        if bind.dialect.name != 'sqlite':
            return
        db = bind.engine.url.database
        if not db or not os.path.exists(db) or os.path.getsize(db) == 0:
            return
        folder = os.environ.get('MAM_BACKUP_DIR') or os.path.join(os.path.dirname(db), 'backups')
        os.makedirs(folder, exist_ok=True)
        dest = os.path.join(folder, 'before-vodafone-numbers-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '.db')
        src = sqlite3.connect(db)
        try:
            out = sqlite3.connect(dest)
            try:
                src.backup(out)
            finally:
                out.close()
        finally:
            src.close()
    except Exception as e:  # a failed copy must not stop the upgrade, but is visible in the log
        print('WARNING: could not make the safety copy of the database:', e)


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _has_col(table: str, col: str) -> bool:
    return col in [c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)]


def _has_index(table: str, name: str) -> bool:
    return name in [i['name'] for i in sa.inspect(op.get_bind()).get_indexes(table)]


def upgrade() -> None:
    # Every step checks first, so a run that stopped half way can simply be run again.
    _backup_sqlite()
    for t in TABLES:   # leftovers of a batch rebuild that was cut short; they are only scratch copies
        if _has_table('_alembic_tmp_' + t):
            op.drop_table('_alembic_tmp_' + t)
    if not _has_table('wallets'):
        _create_wallets()
    if not _has_table('wallet_moves'):
        _create_moves()
    for t in TABLES:
        if not _has_col(t, 'wallet_id'):
            with op.batch_alter_table(t) as b:
                b.add_column(sa.Column('wallet_id', sa.Integer(), sa.ForeignKey('wallets.id')))
        if not _has_index(t, f'ix_{t}_wallet_id'):
            op.create_index(f'ix_{t}_wallet_id', t, ['wallet_id'])


def _create_wallets() -> None:
    op.create_table(
        'wallets',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('company_id', sa.Integer(), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('number', sa.String(30), nullable=False),
        sa.Column('label', sa.String(100)),
        sa.Column('status', sa.String(20), nullable=False, server_default='active'),
        sa.Column('is_default', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('opening_balance', sa.Numeric(12, 2), nullable=False, server_default='0'),
        sa.Column('limit_amount', sa.Numeric(12, 2)),
        sa.Column('note', sa.String(300)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('company_id', 'number', name='uq_wallets_company_id_number'),
        sa.CheckConstraint("status IN ('active','full','unavailable')", name='ck_wallets_wallet_status_valid'))
    op.create_index('ix_wallets_company_id', 'wallets', ['company_id'])


def _create_moves() -> None:
    op.create_table(
        'wallet_moves',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('company_id', sa.Integer(), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('wallet_id', sa.Integer(), sa.ForeignKey('wallets.id'), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('to_wallet_id', sa.Integer(), sa.ForeignKey('wallets.id')),
        sa.Column('moved_on', sa.Date(), nullable=False),
        sa.Column('note', sa.String(300)),
        sa.Column('status', sa.String(20), nullable=False, server_default='posted'),
        sa.Column('created_by_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('amount > 0', name='ck_wallet_moves_wallet_move_amount_positive'),
        sa.CheckConstraint("kind IN ('withdraw_cash','deposit_cash','fee','transfer')", name='ck_wallet_moves_wallet_move_kind_valid'),
        sa.CheckConstraint("status IN ('posted','voided')", name='ck_wallet_moves_wallet_move_status_valid'))
    op.create_index('ix_wallet_moves_company_id', 'wallet_moves', ['company_id'])
    op.create_index('ix_wallet_moves_wallet_id', 'wallet_moves', ['wallet_id'])


def downgrade() -> None:
    for t in reversed(TABLES):
        if _has_col(t, 'wallet_id'):
            with op.batch_alter_table(t) as b:
                if _has_index(t, f'ix_{t}_wallet_id'):
                    b.drop_index(f'ix_{t}_wallet_id')
                b.drop_column('wallet_id')
    if _has_table('wallet_moves'):
        op.drop_table('wallet_moves')
    if _has_table('wallets'):
        op.drop_table('wallets')
