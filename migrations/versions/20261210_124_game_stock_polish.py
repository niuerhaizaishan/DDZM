"""Keep existing poker rules and star-disk seats across the rules upgrade."""
import sqlalchemy as sa
from alembic import op

revision = "20261210_124_game_stock_polish"
down_revision = "20261208_123_blackjack_rake"
branch_labels = None
depends_on = None


TEMPLATE_UPDATES = [('/德州扑克', 'usage', '请发送 /德州扑克 带入金额、/德州扑克 乱斗 [金额] [手数] 或 /德州扑克 赌命 [金额]（默认带入100；乱斗局、读命、赌命局、读命局均可）。乱斗可指定 1–100 手，例如 /德州扑克 乱斗 200 10，省略时默认20手。乱斗/赌命默认盲注按带入5%/10%向上取整，不涨盲、无前注、自由加注。', '请发送 /德州扑克 带入金额、/德州扑克 乱斗 [金额] [手数] 或 /德州扑克 赌命 [金额]（默认带入100；乱斗局、读命、赌命局、读命局均可）。乱斗可指定 1–100 手，例如 /德州扑克 乱斗 200 10，省略时默认20手。乱斗/赌命每手固定小盲5、大盲10，无前注；每次加注增量至少10。开桌金额为本桌带入上限，最高200；支持 /加入 50。'), ('/德州扑克', 'created_brawl', '【德州扑克乱斗】{昵称} 发起了一局乱斗，统一带入 {带入} {货币}。\n\n当前人数：1人\n发送 /加入 报名；至少{最少人数}人后，参与者可发送 /开始。\n\n【乱斗】{手数规则}。行动限时{行动限时}秒{踢出提示}。\n/弃牌 放弃本手；/退出 中途退赛。\n中途退赛扣原始带入的{退赛比例}%，不足时扣完剩余筹码。', '【德州扑克乱斗】{昵称} 发起了一局乱斗，本人带入及本桌上限 {带入} {货币}。\n\n当前人数：1人\n发送 /加入 金额 自选带入，省略按本桌上限；至少{最少人数}人后可 /开始。每手盲注5/10，加注增量至少10。\n\n【乱斗】{手数规则}。行动限时{行动限时}秒{踢出提示}。\n/弃牌 放弃本手；/退出 中途退赛。\n中途退赛扣原始带入的{退赛比例}%，不足时扣完剩余筹码。'), ('/德州扑克', 'created_deathmatch', '【德州扑克赌命】{昵称} 发起了一局赌命，统一带入 {带入} {货币}。\n\n当前人数：1人\n发送 /加入 报名；至少{最少人数}人后，参与者可发送 /开始。\n\n不限手数，直到剩下最后一人。行动限时{行动限时}秒{踢出提示}。\n/弃牌 放弃本手；/退出 中途退赛。\n中途退赛扣原始带入的{退赛比例}%，不足时扣完剩余筹码。', '【德州扑克赌命】{昵称} 发起了一局赌命，本人带入及本桌上限 {带入} {货币}。\n\n当前人数：1人\n发送 /加入 金额 自选带入，省略按本桌上限；至少{最少人数}人后可 /开始。每手盲注5/10，加注增量至少10。\n\n不限手数，直到剩下最后一人。行动限时{行动限时}秒{踢出提示}。\n/弃牌 放弃本手；/退出 中途退赛。\n中途退赛扣原始带入的{退赛比例}%，不足时扣完剩余筹码。'), ('/加入', 'texas_insufficient_balance', '余额不足，无法支付统一带入。', '余额不足，无法支付带入金额。')]

LEGACY_USAGE = '请发送 /德州扑克 带入金额，或 /德州扑克 乱斗 [金额] /德州扑克 赌命 [金额]（默认100；乱斗局、读命、赌命局、读命局均可）。乱斗/赌命默认盲注按带入5%/10%向上取整，不涨盲、无前注、自由加注。'
TEMPLATE_UPDATES.append(("/德州扑克", "usage", LEGACY_USAGE, next(row[3] for row in TEMPLATE_UPDATES if row[:2] == ("/德州扑克", "usage"))))

def upgrade():
    op.add_column("texas_holdem_games", sa.Column("brawl_rules_version", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("star_disk_players", sa.Column("left_at", sa.DateTime(timezone=True)))
    op.add_column("star_disk_rounds", sa.Column("circle", sa.Integer()))
    op.add_column("star_disk_rounds", sa.Column("cancelled_reason", sa.String(64)))

    templates = sa.table("command_reply_templates", sa.column("command"), sa.column("scenario"), sa.column("template"))
    for command, scenario, before, after in TEMPLATE_UPDATES:
        op.execute(templates.update().where(templates.c.command == command, templates.c.scenario == scenario,
                                          templates.c.template == before).values(template=after))


def downgrade():
    templates = sa.table("command_reply_templates", sa.column("command"), sa.column("scenario"), sa.column("template"))
    for command, scenario, before, after in TEMPLATE_UPDATES:
        op.execute(templates.update().where(templates.c.command == command, templates.c.scenario == scenario,
                                          templates.c.template == after).values(template=before))
    op.drop_column("star_disk_rounds", "cancelled_reason")
    op.drop_column("star_disk_rounds", "circle")
    op.drop_column("star_disk_players", "left_at")
    op.drop_column("texas_holdem_games", "brawl_rules_version")
