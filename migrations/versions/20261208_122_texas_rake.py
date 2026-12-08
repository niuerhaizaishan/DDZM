"""Set Texas Hold'em rake to 13 percent for new games."""
from alembic import op
import sqlalchemy as sa

revision = "20261208_122_texas_rake"
down_revision = "20261208_121_merge_bot_features"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("UPDATE club_game_economy_settings SET rake_percent = 13 WHERE game = 'texas'")
    templates = {'created_brawl': ('【德州扑克报名】{昵称} 发起了一局乱斗局，统一带入 {带入} {货币}。当前 1 人，请发送 /加入；至少 {最少人数} 人后任一参与者发送 /开始。\n【乱斗】{手数规则}。自由加注。行动限时{行动限时}秒{踢出提示}。\n/弃牌 放弃本手；/退出 离桌，中途退出扣除带入筹码的{退赛比例}%！', '【德州扑克乱斗】{昵称} 发起了一局乱斗，统一带入 {带入} {货币}。\n\n当前人数：1人\n发送 /加入 报名；至少{最少人数}人后，参与者可发送 /开始。\n\n【乱斗】{手数规则}。行动限时{行动限时}秒{踢出提示}。\n/弃牌 放弃本手；/退出 中途退赛。\n中途退赛扣原始带入的{退赛比例}%，不足时扣完剩余筹码。'), 'created_deathmatch': ('【德州扑克报名】{昵称} 发起了一局赌命局，统一带入 {带入} {货币}。当前 1 人，请发送 /加入；至少 {最少人数} 人后任一参与者发送 /开始。\n【赌命】不限手数，决出最后胜者，赢家通吃。自由加注。行动限时{行动限时}秒{踢出提示}。\n/弃牌 放弃本手；/退出 离桌，中途退出扣除带入筹码的{退赛比例}%！', '【德州扑克赌命】{昵称} 发起了一局赌命，统一带入 {带入} {货币}。\n\n当前人数：1人\n发送 /加入 报名；至少{最少人数}人后，参与者可发送 /开始。\n\n不限手数，直到剩下最后一人。行动限时{行动限时}秒{踢出提示}。\n/弃牌 放弃本手；/退出 中途退赛。\n中途退赛扣原始带入的{退赛比例}%，不足时扣完剩余筹码。')}
    for scenario, (previous, replacement) in templates.items():
        op.get_bind().execute(sa.text("UPDATE command_reply_templates SET template = :replacement WHERE command = :command AND scenario = :scenario AND template = :previous"), {"replacement": replacement, "command": "/德州扑克", "scenario": scenario, "previous": previous})


def downgrade():
    pass
