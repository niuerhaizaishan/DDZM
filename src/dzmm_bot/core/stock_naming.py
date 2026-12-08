"""One-command stock naming with atomic card consumption and replay receipts."""

from copy import deepcopy
import re
import unicodedata
from uuid import UUID, uuid4

from sqlalchemy import select

from .schema import ItemRecord, ShopItemUseRecord, StockExchangeRecord, UserItemRecord, UserRecord, InboundRecord, beijing_now
from .shop_effects import item_effect_snapshot
from .stock_catalog import PUBLIC_CODES


CARD_KEY = "stock_naming"
OWNER_UNCHANGED = object()
CARD_NAME = "股票冠名卡"
CARD_NUMBER = 3  # Preferred for a new catalog; installed numbers are preserved.
CARD_DESCRIPTION = "持有后在开放股市群发送 /股票冠名 编号 名称 收藏品。成功后立即生效并消耗1张卡。"
LEGACY_CARD_DESCRIPTIONS = (
    "使用后进入冠名引导，为一支待冠名股票取名并设计最大股东专属收藏品。审核通过后扣除一张。",
    "使用后进入冠名引导，为一支待冠名股票取名并设计最大股东专属收藏品。确认后立即生效并扣除一张。",
)
OPEN_NAME = "未冠名"
RESERVED_NAMES = {OPEN_NAME, "待冠名"}
STOCK_CODES = tuple(PUBLIC_CODES.values())
FOUNDERS = {
    "001": ("彻", "彻夜长硬", "原版是长红，这个更直白——夜盘走势，一直硬挺挺地不回调"),
    "002": ("苏二", "深V反弹", "深V本来就是股市术语，但挂在苏二身上怎么念怎么不对劲"),
    "003": ("紫苑", "紫薇盛开", "自己的股必须色得含蓄又露骨，懂的股民看到自然会心一笑"),
    "004": ("G", "G点熔断", "涨到G点直接熔断停牌，十分钟不许交易——像不像被念白白玩到腿软的样子"),
}


def stock_profile(state, code):
    owner, name, description = FOUNDERS.get(code, ("", OPEN_NAME, ""))
    profile = {
        "code": code, "name": name, "owner_name": owner, "owner_user_id": None,
        "gift": f"{owner}的大股东纪念章" if owner else "", "description": description,
        **state.get("stock_profiles", {}).get(code, {}),
    }
    if code not in FOUNDERS and profile["name"] in RESERVED_NAMES:
        profile["name"] = OPEN_NAME
    return profile


def bind_founders(session, state):
    # Explicit administrator clears must survive future name-based matching.
    missing = {owner: code for code, (owner, _, _) in FOUNDERS.items()
               if not stock_profile(state, code)["owner_user_id"]
               and not stock_profile(state, code).get("owner_binding_manual", False)}
    if missing:
        for uid, name in session.execute(select(UserRecord.id, UserRecord.display_name)
                                          .where(UserRecord.display_name.in_(missing))):
            state.setdefault("stock_profiles", {}).setdefault(missing[name], {})["owner_user_id"] = str(uid)


def available_codes(state):
    return [code for code in STOCK_CODES if code not in FOUNDERS
            and stock_profile(state, code)["name"] == OPEN_NAME]


def retire_naming_drafts(state):
    """Retain old applications as history; unfinished drafts never spend cards."""
    state.pop("naming_drafts", None)
    for application in state.get("naming_applications", {}).values():
        if application.get("status") in {"pending", "awaiting_confirmation"}:
            application.update(status="cancelled", completed_at=beijing_now().isoformat(),
                reason="已改为一步冠名，请发送 /股票冠名 编号 名称 收藏品；卡片已保留。")


def checked_text(value, label, limit, *, optional=False):
    value = value.strip()
    if not value and optional:
        return ""
    if not value or len(value) > limit or any(unicodedata.category(c).startswith("C") for c in value):
        raise ValueError(f"{label}须为1–{limit}个可见字符，限一行。")
    return value


def validate_name(state, value, code):
    value = checked_text(value, "股名", 7)
    if value in RESERVED_NAMES or any(stock_profile(state, other)["name"].casefold() == value.casefold()
                                 for other in STOCK_CODES if other != code):
        raise ValueError("这个股名已被使用，请另取一个。")
    return value


def naming_help(state):
    codes = "、".join(available_codes(state)) or "暂无"
    return ("用法：/股票冠名 编号 名称 收藏品\n"
            "例如：/股票冠名 005 猫猫科技 独家纪念章\n"
            "股名最多7字且不含空格，收藏品最多32字。成功后消耗1张股票冠名卡。\n"
            f"可冠名编号：{codes}。")


def card_inventory(session, uid, item_id):
    return session.scalar(select(UserItemRecord).where(UserItemRecord.user_id == uid,
                                                      UserItemRecord.item_id == item_id).with_for_update())


def application_order(application):
    return application["submitted_at"], application.get("sequence", 0)


class StockNamingMixin:
    def stock_naming_available_count(self, group_id):
        # Read without catalog/market lock inversion; the assignment locks the market.
        with self._session() as session:
            row = session.execute(select(StockExchangeRecord.settings, StockExchangeRecord.state)
                                  .where(StockExchangeRecord.id == 1)).first()
            if row is None or not row.settings.get("enabled") or str(group_id) not in row.settings["group_ids"]:
                return 0
            return len(available_codes(row.state))

    def _stock_naming_instructions(self, row, group_chat_id):
        if not row.settings.get("enabled") or str(group_chat_id) not in row.settings["group_ids"]:
            return "本群尚未开放摸鱼交易所，冠名卡已保留。"
        return naming_help(row.state)

    def define_shareholder_collectible(self, platform_id, value, group_id, now):
        usage = "用法：/定义股东收藏品 收藏品名称；冠名多支时用 /定义股东收藏品 股票编号 收藏品名称。"
        if not value:
            return usage
        with self.transaction(), self._session() as session:
            self._lock_gameplay_gate(session)
            row = self._stock_record(session)
            if str(group_id) not in row.settings["group_ids"] or not row.settings["enabled"]:
                return "请在开放股市的群内设置最大股东收藏品。"
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id))
            if user is None:
                return "请先 /入职。"
            state = deepcopy(row.state)
            owned = {code: stock_profile(state, code) for code in STOCK_CODES}
            owned = {code: profile for code, profile in owned.items()
                     if profile["owner_user_id"] == str(user.id)}
            if not owned:
                return "只有股票冠名者可以修改该股票的最大股东收藏品。"
            parts = value.split(maxsplit=1)
            if len(parts) == 2 and re.fullmatch(r"[0-9]{1,3}", parts[0]):
                code, gift = f"{int(parts[0]):03d}", parts[1]
                if code not in owned:
                    return "请选择你冠名的股票。可用编号：" + "、".join(owned) + "。"
            elif len(owned) == 1:
                code, gift = next(iter(owned)), value
            else:
                return usage + "\n你冠名的股票：" + "、".join(f"{code} {profile['name']}" for code, profile in owned.items())
            try:
                gift = checked_text(gift, "收藏品名称", 32)
            except ValueError as error:
                return str(error)
            profile = owned[code]
            if gift != profile["gift"]:
                state.setdefault("stock_profiles", {}).setdefault(code, {})["gift"] = gift
                state.setdefault("admin_log", []).append({
                    "time": now.isoformat(), "action": "修改最大股东收藏品", "operator": user.display_name,
                    "before": profile, "after": {**profile, "gift": gift},
                })
                row.state = state
            return f"✅ {code} {profile['name']} 的最大股东收藏品已设为「{gift}」。"

    def stock_naming_command(self, platform_id, value, group_id, now, message_id=None):
        with self.transaction(), self._session() as session:
            self._lock_gameplay_gate(session)
            row = self._stock_record(session)
            self._ensure_shop_catalog(session)
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id)
                                  .with_for_update().execution_options(populate_existing=True))
            if user is None:
                return "请先 /入职，再使用股票冠名卡。"
            state = deepcopy(row.state)
            inbound_id = session.scalar(select(InboundRecord.id).where(
                InboundRecord.platform_message_id == str(message_id),
                InboundRecord.sender_platform_id == platform_id,
                InboundRecord.group_chat_id == group_id, InboundRecord.content_type == "text",
            )) if message_id is not None else None
            receipt = session.scalar(select(ShopItemUseRecord).where(
                ShopItemUseRecord.inbound_message_id == inbound_id,
            )) if inbound_id else None
            if receipt:
                if (receipt.item_snapshot or {}).get("effect_type") == CARD_KEY:
                    result = receipt.result or {}
                    return result.get("public_message") or f"{result['stock_code']} 已冠名，已使用1张股票冠名卡。"
                return "该消息已用于其他道具操作，请重新发送冠名指令。"
            if str(group_id) not in row.settings["group_ids"]:
                return "请在开放股市的群内操作。"
            if not row.settings.get("enabled"):
                return "摸鱼交易所已暂停，请恢复后再冠名，卡片已保留。"
            parts = value.split(maxsplit=2)
            if len(parts) != 3 or "\n" in value or "\r" in value:
                return naming_help(state)
            raw_code, raw_name, raw_gift = parts
            if not re.fullmatch(r"[0-9]{1,3}", raw_code) or not 1 <= int(raw_code) <= len(STOCK_CODES):
                return f"股票编号须为1至{len(STOCK_CODES)}的半角数字。\n" + naming_help(state)
            code = f"{int(raw_code):03d}"
            codes = available_codes(state)
            if not codes:
                return "本期冠名名额已满，卡片已保留。"
            if code not in codes:
                return "该编号已冠名或属于固定股票，卡片已保留。"
            try:
                name = validate_name(state, raw_name, code)
                gift = checked_text(raw_gift, "收藏品名称", 32)
            except ValueError as error:
                return str(error) + "卡片已保留。"
            item = session.scalar(select(ItemRecord).where(ItemRecord.system_key == CARD_KEY,
                                                          ItemRecord.deleted_at.is_(None)))
            inventory = card_inventory(session, user.id, item.id) if item else None
            if inventory is None or inventory.quantity < 1:
                return f"背包中没有股票冠名卡，请先 /购买 {item.public_number}。" if item else "背包中没有股票冠名卡，请先在 /商店 查看购买编号。"
            if inbound_id is None:
                return "无法确认冠名消息，请重新发送指令；卡片已保留。"

            app_id = str(uuid4())
            result = (f"✅ 冠名成功｜{code} {name}\n冠名者：{user.display_name}\n"
                      f"专属收藏品：{gift}\n已消耗1张股票冠名卡，股票名称已生效。")
            applications = state.setdefault("naming_applications", {})
            applications[app_id] = {
                "id": app_id, "code": code, "name": name, "gift": gift, "description": "",
                "group_id": str(group_id), "use_inbound_id": str(inbound_id),
                "owner_user_id": str(user.id), "owner_name": user.display_name,
                "submitted_at": now.isoformat(), "completed_at": now.isoformat(),
                "sequence": len(applications), "status": "completed", "reason": "",
                "message_id": str(message_id),
            }
            state.setdefault("stock_profiles", {})[code] = {key: applications[app_id][key] for key in
                ("name", "owner_name", "owner_user_id", "gift", "description")}
            inventory.quantity -= 1
            session.add(ShopItemUseRecord(inbound_message_id=inbound_id, user_id=user.id, item_id=item.id,
                group_chat_id=group_id, state="completed", item_snapshot=item_effect_snapshot(item),
                result={"stock_code": code, "application_id": app_id, "public_message": result},
                created_at=now, completed_at=now))
            row.state = state
            return result

    def stock_naming_admin(self):
        with self._session() as session:
            row = self._stock_record(session)
            state = row.state
            return {"profiles": [stock_profile(state, code) for code in STOCK_CODES],
                    "applications": sorted(state.get("naming_applications", {}).values(),
                                           key=application_order, reverse=True),
                    "available_count": len(available_codes(state))}

    def edit_stock_naming(self, code, gift, description, owner_user_id, actor, now, name=None):
        """None unbinds ownership; OWNER_UNCHANGED preserves the current owner."""
        with self.transaction(), self._session() as session:
            row = self._stock_record(session)
            state = deepcopy(row.state)
            profile = stock_profile(state, code)
            if code not in STOCK_CODES or profile["name"] == OPEN_NAME:
                raise ValueError("未冠名股票须由玩家使用冠名卡完成冠名。")
            edited = dict(profile)
            if name is not None and name != profile["name"]:
                if code in FOUNDERS:
                    raise ValueError("001–004的股名已确定。")
                edited["name"] = validate_name(state, name, code)
            if owner_user_id is None:
                edited.update(owner_user_id=None, owner_name="", owner_binding_manual=True)
            elif owner_user_id is not OWNER_UNCHANGED:
                owner = session.get(UserRecord, UUID(str(owner_user_id)))
                if owner is None:
                    raise ValueError("找不到该冠名者账号。")
                edited.update(owner_user_id=str(owner.id), owner_name=owner.display_name,
                              owner_binding_manual=True)
            edited.update(gift=checked_text(gift, "收藏品名称", 32),
                          description=checked_text(description, "介绍", 120, optional=True))
            if edited != profile:
                state.setdefault("stock_profiles", {})[code] = edited
                state.setdefault("admin_log", []).append({"time": now.isoformat(), "action": "编辑股票冠名",
                                                          "operator": actor, "before": profile, "after": edited})
                row.state = state
            return edited
