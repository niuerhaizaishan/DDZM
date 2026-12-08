"""Adopt the verified 20261115_113 deployment into the canonical migration chain.

This is a one-time bridge for the historical server overlay, whose migration
IDs differ from the repository. Run on a restored database first, with writers
stopped and a fresh backup before production. All changes share one transaction.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from dzmm_bot.core.schema import Base


LEGACY_REVISION = "20261115_113"
TARGET_REVISION = "20261117_117_heat_values_compat"
ADDED_COLUMNS = {
    "command_definitions": {
        "is_custom": sa.Column("is_custom", sa.Boolean(), nullable=False, server_default=sa.false()),
        "reply_type": sa.Column("reply_type", sa.String(32), nullable=True),
        "reply_value": sa.Column("reply_value", sa.Text(), nullable=True),
    },
    "game_settings": {
        "season_title_minimum_rank_order": sa.Column("season_title_minimum_rank_order", sa.Integer(), nullable=False, server_default="8"),
        "season_title_daily_reward": sa.Column("season_title_daily_reward", sa.Integer(), nullable=False, server_default="5"),
    },
    "group_chats": {
        "ban_operator_platform_ids": sa.Column("ban_operator_platform_ids", sa.JSON(), nullable=False, server_default="[]"),
    },
    "texas_holdem_games": {
        "rake_percent_snapshot": sa.Column("rake_percent_snapshot", sa.Integer(), nullable=False, server_default="0"),
        "rake_amount": sa.Column("rake_amount", sa.Integer(), nullable=False, server_default="0"),
    },
}
NEW_TABLE_PREFIXES = ("chess_", "club_", "doudizhu_", "drawguess_", "mahjong_", "mistrealm_")
NEW_TABLES = {"company_season_titles", "custom_command_image_uploads", "group_ban_requests"}
PRESERVED_TABLES = ("users", "stock_exchange", "relationships", "relationship_intimacy", "relationship_control", "relationship_applications", "relationship_intimacy_events", "honor_awards", "equipment_ownerships", "workstation_components")
AUDIT_TABLES = {"company_seasons", "company_season_settlements"}


def run_migration(connection, root, filename):
    spec = importlib.util.spec_from_file_location('adoption_' + filename.removesuffix('.py'), root / 'migrations/versions' / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with Operations.context(MigrationContext.configure(connection)):
        module.upgrade()


def fingerprint(connection, table_name):
    table = sa.Table(table_name, sa.MetaData(), autoload_with=connection)
    rows = [json.dumps(dict(row), sort_keys=True, default=str, ensure_ascii=False) for row in connection.execute(sa.select(table)).mappings()]
    return {"rows": len(rows), "sha256": hashlib.sha256("\n".join(sorted(rows)).encode()).hexdigest()}


def schema_gap(connection):
    inspector = sa.inspect(connection)
    tables = set(inspector.get_table_names())
    absent_tables = set(Base.metadata.tables) - tables
    absent_columns = {}
    for table in Base.metadata.sorted_tables:
        if table.name in tables:
            actual = {c["name"] for c in inspector.get_columns(table.name)}
            absent = set(table.columns.keys()) - actual
            if absent:
                absent_columns[table.name] = absent
    return absent_tables, absent_columns


def adopt(connection, root):
    revisions = list(connection.execute(sa.text("SELECT version_num FROM alembic_version")).scalars())
    if revisions == [TARGET_REVISION]:
        assert schema_gap(connection) == (set(), {}), "Canonical revision has incomplete schema"
        return {"status": "already-adopted", "revision": TARGET_REVISION}
    if revisions != [LEGACY_REVISION]:
        raise RuntimeError(f"Unsupported legacy revisions: {revisions}")
    tables = set(sa.inspect(connection).get_table_names())
    if not set(PRESERVED_TABLES) <= tables:
        raise RuntimeError("Historical deployment tables are incomplete; refusing adoption")
    missing_tables, missing_columns = schema_gap(connection)
    unexpected_tables = {t for t in missing_tables if t not in NEW_TABLES and not t.startswith(NEW_TABLE_PREFIXES)}
    unexpected_columns = {t: sorted(cols - set(ADDED_COLUMNS.get(t, {}))) for t, cols in missing_columns.items() if cols - set(ADDED_COLUMNS.get(t, {}))}
    if unexpected_tables or unexpected_columns:
        raise RuntimeError(f"Unrecognized schema gap: {sorted(unexpected_tables)}, {unexpected_columns}")
    if tables & AUDIT_TABLES and not AUDIT_TABLES <= tables:
        raise RuntimeError('Partial company-season audit schema; refusing adoption')
    preserved_names = sorted(set(PRESERVED_TABLES) | (tables & AUDIT_TABLES))
    before = {name: fingerprint(connection, name) for name in preserved_names}
    operations = Operations(MigrationContext.configure(connection))
    if not tables & AUDIT_TABLES:
        run_migration(connection, root, '20261111_112_company_seasons.py')
    for table_name, columns in missing_columns.items():
        for column_name in sorted(columns):
            operations.add_column(table_name, ADDED_COLUMNS[table_name][column_name]._copy())
    Base.metadata.create_all(connection)
    if not any(fk['referred_table'] == 'company_seasons' for fk in sa.inspect(connection).get_foreign_keys('company_season_titles')):
        operations.create_foreign_key('company_season_titles_season_code_fkey', 'company_season_titles', 'company_seasons', ['season_code'], ['code'])
    for table_name, name, condition in (
        ("game_settings", "ck_game_settings_season_title_minimum_rank_order", "season_title_minimum_rank_order >= 1 AND season_title_minimum_rank_order <= 1000"),
        ("game_settings", "ck_game_settings_season_title_daily_reward", "season_title_daily_reward >= 0 AND season_title_daily_reward <= 999"),
        ("texas_holdem_games", "ck_texas_holdem_games_rake_percent_snapshot", "rake_percent_snapshot >= 0 AND rake_percent_snapshot <= 100"),
        ("texas_holdem_games", "ck_texas_holdem_games_rake_amount", "rake_amount >= 0"),
    ):
        constraints = {c['name'] for c in sa.inspect(connection).get_check_constraints(table_name)}
        if name not in constraints:
            operations.create_check_constraint(name, table_name, condition)
    settings = Base.metadata.tables['club_game_economy_settings']
    existing_games = set(connection.execute(sa.select(settings.c.game)).scalars())
    for game in ('mahjong', 'chess', 'doudizhu', 'drawguess', 'texas', 'zhajinhua', 'blackjack', 'niuniu'):
        if game not in existing_games:
            connection.execute(settings.insert().values(game=game, coin_stakes=[5, 10, 20], rake_percent=20))
    for filename in ('20261117_115_random_event_30_20.py', '20261117_117_estrus_heat_values_compat.py'):
        run_migration(connection, root, filename)
    assert schema_gap(connection) == (set(), {}), "Schema remains incomplete"
    after = {name: fingerprint(connection, name) for name in preserved_names}
    if after != before:
        raise RuntimeError("Business data changed during schema adoption; transaction must roll back")
    connection.execute(sa.text("UPDATE alembic_version SET version_num = :revision"), {'revision': TARGET_REVISION})
    return {'status': 'adopted', 'from': LEGACY_REVISION, 'revision': TARGET_REVISION, 'created_tables': sorted(missing_tables), 'added_columns': {t: sorted(cols) for t, cols in missing_columns.items()}, 'preserved': after}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--apply', action='store_true', help='Commit the verified adoption; otherwise roll back the rehearsal')
    args = parser.parse_args()
    engine = sa.create_engine(os.environ['DZMM_DATABASE_URL'])
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            result = adopt(connection, args.root)
            if args.apply:
                transaction.commit()
            else:
                transaction.rollback()
            print(json.dumps({**result, 'committed': args.apply}, ensure_ascii=False, indent=2))
        except BaseException:
            transaction.rollback()
            raise
    engine.dispose()


if __name__ == '__main__':
    main()
