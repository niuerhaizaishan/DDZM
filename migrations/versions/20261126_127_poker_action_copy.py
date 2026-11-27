"""Move the pot and next player out of the default action template."""

from alembic import op
import sqlalchemy as sa


revision = "20261126_127_poker_action_copy"
down_revision = "20261125_126_merge_local_features"
branch_labels = None
depends_on = None


_OLD_SUFFIX = "，剩余筹码 {剩余筹码}。当前底池 {底池} {货币}；下一位：{下一位}。"
_NEW_SUFFIX = "，剩余筹码 {剩余筹码}。"
_ACTION_COPY = (
    ("/过牌", "过牌，投入 {投入}", "过牌"),
    ("/跟注", "跟注 {投入}", "跟注 {投入}"),
    ("/加注", "加注并投入 {投入}", "加注并投入 {投入}"),
    ("/全下", "全下并投入 {投入}", "全下并投入 {投入}"),
    ("/弃牌", "弃牌，投入 {投入}", "弃牌"),
)


def _update_templates(*, downgrade: bool) -> None:
    templates = sa.table(
        "command_reply_templates",
        sa.column("command", sa.String()),
        sa.column("scenario", sa.String()),
        sa.column("template", sa.Text()),
    )
    for command, old_action, new_action in _ACTION_COPY:
        old = "{座位}号 {昵称} " + old_action + _OLD_SUFFIX
        new = "{座位}号 {昵称} " + new_action + _NEW_SUFFIX
        source, target = (new, old) if downgrade else (old, new)
        op.execute(
            templates.update()
            .where(
                templates.c.command == command,
                templates.c.scenario == "acted",
                templates.c.template == source,
            )
            .values(template=target)
        )


def upgrade() -> None:
    _update_templates(downgrade=False)


def downgrade() -> None:
    _update_templates(downgrade=True)
