"""Configure tournament escalation, bound decay, events and welcome names."""
from alembic import op
import sqlalchemy as sa

revision = "20261215_129_game_rules"
down_revision = "20261215_128_stock_volatility"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("texas_holdem_settings") as batch:
        batch.add_column(sa.Column("deathmatch_maximum_buy_in", sa.Integer(), nullable=False, server_default="100"))
        batch.add_column(sa.Column("deathmatch_blind_increase_hands", sa.Integer(), nullable=False, server_default="3"))
        batch.create_check_constraint("ck_texas_deathmatch_buy_in", "deathmatch_maximum_buy_in BETWEEN 1 AND 99999")
        batch.create_check_constraint("ck_texas_deathmatch_blind_hands", "deathmatch_blind_increase_hands BETWEEN 1 AND 100")
        batch.alter_column("brawl_minimum_buy_in", existing_type=sa.Integer(), server_default="1")
        batch.alter_column("brawl_maximum_buy_in", existing_type=sa.Integer(), server_default="100")
        batch.alter_column("brawl_blind_increase_hands", existing_type=sa.Integer(), server_default="3")
    bind = op.get_bind()
    metadata = sa.MetaData()
    texas = sa.Table("texas_holdem_settings", metadata, autoload_with=bind)
    bind.execute(texas.update().values(brawl_minimum_buy_in=1, brawl_maximum_buy_in=100, brawl_blind_increase_hands=3))
    relationship = sa.Table("relationship_control", metadata, autoload_with=bind)
    for row in bind.execute(sa.select(relationship.c.id, relationship.c.settings)).mappings():
        settings = {**(row["settings"] or {}), "daily_decay": 10, "bound_daily_decay": 5}
        bind.execute(relationship.update().where(relationship.c.id==row["id"]).values(settings=settings))
    blackjack = sa.Table("blackjack_settings", metadata, autoload_with=bind)
    for row in bind.execute(sa.select(blackjack.c.id, blackjack.c.rules)).mappings():
        rules = dict(row["rules"] or {})
        rules["public_v3"] = {**rules.get("public_v3", {}), "maximum_buy_in": 100}
        bind.execute(blackjack.update().where(blackjack.c.id==row["id"]).values(rules=rules))
    events = sa.Table("random_event_settings", metadata, autoload_with=bind)
    bind.execute(events.update().values(vote_random_candidates=3, vote_ad_slot_limit=1, global_completion_reward=50, submission_default_event_reward=50))
    scenes = sa.Table("random_event_scenes", metadata, autoload_with=bind)
    bind.execute(scenes.update().values(reward=50))
    newcomers = sa.Table("newcomer_settings", metadata, autoload_with=bind)
    for row in bind.execute(sa.select(newcomers)).mappings():
        config = dict(row["config"] or {})
        welcome = config.get("welcome_text", "")
        if welcome and "{name}" not in welcome:
            if welcome.startswith("欢迎来到摸鱼公司！"):
                welcome = welcome.replace("欢迎来到摸鱼公司！", "欢迎{name}加入摸鱼公司！", 1)
            else:
                welcome = "欢迎{name}加入摸鱼公司！\n" + welcome
            config["welcome_text"] = welcome
            bind.execute(newcomers.update().where(newcomers.c.id==row["id"]).values(config=config, version=row["version"]+1))


def downgrade():
    bind = op.get_bind()
    metadata = sa.MetaData()
    inspector = sa.inspect(bind)
    if inspector.has_table("texas_holdem_games"):
        games = sa.Table("texas_holdem_games", metadata, autoload_with=bind)
        if bind.scalar(sa.select(sa.func.count()).select_from(games).where(
            games.c.brawl_rules_version >= 2, games.c.active_key.is_not(None))):
            raise RuntimeError("Finish escalating-blind games before downgrade")
    # Previous settings validators reject new JSON keys and require reward 30.
    # Restore only the old configuration contract, never rewrite game/ledger history.
    relationship = sa.Table("relationship_control", metadata, autoload_with=bind)
    for row in bind.execute(sa.select(relationship)).mappings():
        settings = dict(row["settings"] or {}); settings.pop("bound_daily_decay", None)
        bind.execute(relationship.update().where(relationship.c.id==row["id"]).values(settings=settings))
    blackjack = sa.Table("blackjack_settings", metadata, autoload_with=bind)
    for row in bind.execute(sa.select(blackjack)).mappings():
        rules = dict(row["rules"] or {})
        public = dict(rules.get("public_v3", {})); public.pop("maximum_buy_in", None)
        rules["public_v3"] = public
        bind.execute(blackjack.update().where(blackjack.c.id==row["id"]).values(rules=rules))
    events = sa.Table("random_event_settings", metadata, autoload_with=bind)
    bind.execute(events.update().values(global_completion_reward=30, submission_default_event_reward=30))
    with op.batch_alter_table("texas_holdem_settings") as batch:
        batch.drop_constraint("ck_texas_deathmatch_buy_in", type_="check")
        batch.drop_constraint("ck_texas_deathmatch_blind_hands", type_="check")
        batch.drop_column("deathmatch_blind_increase_hands")
        batch.drop_column("deathmatch_maximum_buy_in")
