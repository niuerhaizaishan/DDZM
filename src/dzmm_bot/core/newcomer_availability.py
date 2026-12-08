"""Player-facing availability for newcomer practical routes and their fallback lessons."""

from datetime import timedelta

from sqlalchemy import func, select

from .group_games import GROUP_GAME_COMMANDS
from .schema import (
    BEIJING, PRIMARY_GROUP_CHAT_ID, CommandDefinitionRecord, EstrusChopRecord,
    GroupChatRecord, HideAndSeekDailyPlayRecord, HideAndSeekGameRecord,
    MemoryAssessmentDailyPlayRecord, MemoryAssessmentGameRecord,
    MemoryAssessmentParticipantRecord,
)


# These games have participant/host settlement evidence in newcomer_games.
SOCIAL_GAMES = {
    "/21点": None,
    "/国王游戏": "get_king_game_settings",
    "/大话骰子": "get_liar_dice_settings",
    "/真心换真心": "get_truth_trade_settings",
    "/谁是卧底": "get_undercover_settings",
    "/我有你没有": "get_never_have_i_ever_settings",
    "/甩锅游戏": "get_blame_game_settings",
    "/蹦蹦数字炸弹": "get_number_bomb_settings",
}


class Availability:
    def __init__(self, repo, session, user, at, group_id):
        self.repo, self.session, self.user, self.at = repo, session, user, at
        self.today = at.astimezone(BEIJING).date()
        self.group_id = group_id
        query = select(GroupChatRecord).where(
            GroupChatRecord.deleted_at.is_(None), GroupChatRecord.listening_enabled.is_(True)
        )
        if group_id is not None:
            query = query.where(GroupChatRecord.id == group_id)
        self.groups = list(session.scalars(query))
        self.enabled = set(session.scalars(select(CommandDefinitionRecord.command).where(
            CommandDefinitionRecord.enabled.is_(True))))

    def group_allows(self, command):
        return command in self.enabled and any(
            g.games_enabled and GROUP_GAME_COMMANDS[command] in (g.enabled_game_types or ())
            for g in self.groups
        )

    def social_games(self, *, host=False):
        allowed = [cmd for cmd, getter in SOCIAL_GAMES.items()
                   if self.group_allows(cmd) and (getter is None or getattr(self.repo, getter)().enabled)]
        if not host:
            return allowed
        quota = self.repo.integration_game_quota(self.user.platform_id, self.at)
        capped = {"/我有你没有": "never_have_i_ever", "/谁是卧底": "undercover",
                  "/甩锅游戏": "blame_game", "/蹦蹦数字炸弹": "number_bomb"}
        if quota is None or quota["unlimited"] or quota["bonus_remaining"]:
            return allowed
        return [cmd for cmd in allowed if cmd not in capped or
                quota["used_today"].get(capped[cmd], 0) < quota["rank_limit"]]

    def texas(self, *, host=False):
        if not self.group_allows("/德州扑克"):
            return False
        settings = self.repo.get_texas_holdem_settings()
        if not settings.enabled or not host:
            return settings.enabled
        q = self.repo.integration_game_quota(self.user.platform_id, self.at)
        return bool(q and (q["used_today"].get("texas_holdem", 0) < settings.daily_start_limit
                           or q["bonus_remaining"]))

    def solo_games(self):
        result = []
        for cmd, daily, live, limit, actual_cmd in (
            ("/摸鱼躲猫猫", HideAndSeekDailyPlayRecord, HideAndSeekGameRecord,
             "daily_limit", "/开始摸鱼躲藏"),
            ("/记忆考核", MemoryAssessmentDailyPlayRecord, MemoryAssessmentGameRecord,
             "single_daily_limit", "/记忆考核"),
        ):
            if not self.group_allows(cmd):
                continue
            settings = (self.repo.get_hide_and_seek_settings() if cmd == "/摸鱼躲猫猫"
                        else self.repo.get_memory_assessment_settings())
            if not settings.enabled:
                continue
            count = self.session.scalar(select(daily.count).where(
                daily.user_id == self.user.id, daily.play_date == self.today)) or 0
            if count >= getattr(settings, limit):
                # Starting the last available game already used the player's quota.
                # If it is still live the player can finish it.
                query = select(live.id).where(live.group_chat_id.in_([g.id for g in self.groups]))
                if live is HideAndSeekGameRecord:
                    query = query.where(live.state == "selecting", live.user_id == self.user.id,
                                        live.choice_deadline > self.at)
                else:
                    query = query.join(MemoryAssessmentParticipantRecord).where(
                        live.mode == "single", live.active_key.is_not(None),
                        live.play_date == self.today,
                        MemoryAssessmentParticipantRecord.user_id == self.user.id)
                if self.session.scalar(query.limit(1)) is None:
                    continue
            result.append(actual_cmd)
        return result

    def chop(self):
        if "/凿" not in self.enabled or not self.groups:
            return False
        settings = self.repo._estrus_settings_row(self.session)
        quota = self.repo._estrus_chopper_daily_quota(self.session, self.user, settings)
        if not settings.enabled or quota is None:
            return settings.enabled
        start = self.at.astimezone(BEIJING).replace(hour=0, minute=0, second=0, microsecond=0)
        used = self.session.scalar(select(func.count()).select_from(EstrusChopRecord).where(
            EstrusChopRecord.chopper_user_id == self.user.id,
            EstrusChopRecord.created_at >= start, EstrusChopRecord.created_at < start + timedelta(days=1),
            EstrusChopRecord.potion_used.is_(False))) or 0
        return used < quota or self.repo._chop_bonus_remaining(self.session, self.user, self.at) > 0

    def market_group(self):
        setting = self.repo.get_dark_market_settings()
        if setting.announcement_group_id:
            group = self.session.get(GroupChatRecord, setting.announcement_group_id)
            if group and group.listening_enabled and not group.deleted_at:
                return group
        return None

    def market_location(self):
        g = self.market_group()
        return f"{g.name}（吸烟室）{g.chat_url or ''}" if g else "吸烟室（入口暂未开放）"

    def lesson_available(self, task, routes):
        if "teaching" not in routes:
            return False
        if task.startswith("3-"):
            return not self.repo.get_dark_market_settings().enabled or self.market_group() is None
        if not self.groups:
            return True
        primary = "primary" in routes
        if task == "2-1":
            return not primary or "/我的凿" not in self.enabled
        if task == "2-2" and primary:
            poll = self.repo.random_event_poll_view(self.at) if "/事件投票" in self.enabled else None
            vote = poll is not None and poll.status == "open"
            if self.chop() or vote:
                return False
        if task == "2-4" and primary and self.social_games():
            return False
        if task == "2-5" and primary and self.texas():
            return False
        if task == "4-1" and primary and (self.social_games(host=True) or self.texas(host=True)):
            return False
        solo_route = (primary and task in {"2-3", "4-1"}) or "alternative" in routes
        if task == "2-5" and "/帮助" not in self.enabled:
            solo_route = False
        return not solo_route or not self.solo_games()

    def growth_offers(self):
        suggestions = []
        shop = self.repo.get_workstation_shop(self.user.platform_id)
        if shop:
            # Any tool in the current environment is a valid upgrade.
            tool = next((i for i in shop["items"] if not i["bundled"] and i["next_level"]), None)
            if tool:
                suggestions.append(f"设备升级价 {tool['price']} 币，要求{tool['required_rank']}。"
                                   "发送 /工位收益表 查看各档费用。")
        for item in self.repo.list_shop_items(self.group_id or PRIMARY_GROUP_CHAT_ID):
            if item.effect_type == "ai_quota" and (item.unlimited_stock or item.stock > 0):
                price = self.repo.shop_price_for(item.price, self.user.id, self.at)
                suggestions.append(f"{item.name} {price} 币，可发送 /购买 {item.public_number}。")
                break
        return " ".join(suggestions)
