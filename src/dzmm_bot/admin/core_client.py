from typing import Callable, Protocol

import httpx
import websockets


class AdminCorePort(Protocol):
    def get_blackjack_settings(self) -> dict: ...
    def set_blackjack_settings(self, settings: dict) -> dict: ...
    def blackjack_history(self, page: int, game_id: str | None = None, hand_page: int = 1, active_only: bool = False) -> dict: ...
    def void_blackjack_hand(self, game_id: str, payload: dict) -> dict: ...

    def star_disk_config(self) -> dict: ...
    def star_disk_write(self, operation: str, payload: dict) -> dict: ...
    def star_disk_workbook(self, template: bool) -> bytes: ...
    def star_disk_import_preview(self, data: bytes, actor: str) -> dict: ...

    def workstation_admin_get(self, resource: str, params: dict | None = None) -> dict: ...
    def workstation_admin_write(self, resource: str, payload: dict) -> dict: ...

    def list_gamefy_workstations(self, token: str, query: str, page: int) -> dict: ...

    def get_gamefy_employee_workstation(self, token: str, employee_number: int) -> dict: ...

    def get_gamefy_workstation(self, token: str) -> dict: ...
    def get_gamefy_workstation_shop(self, token: str) -> dict: ...
    def gamefy_workstation_action(self, token: str, payload: dict, *, quote: bool = False) -> dict: ...

    def share_gamefy_workstation(self, token: str, payload: dict) -> dict: ...

    def gamefy_workstation_share_status(self, token: str, request_id: str) -> dict: ...

    def get_workstation(self, token: str) -> dict: ...

    def honor_get(self, resource: str, params: dict | None = None) -> dict: ...

    def honor_mutate(self, resource: str, payload: dict, method: str = "POST") -> dict: ...

    def employee_honors(self, platform_id: str) -> dict: ...

    def status(self) -> dict: ...

    def operations_report(self, days: str, group_chat_id: str | None) -> dict: ...

    def qq_bridge_settings(self) -> dict: ...

    def update_qq_bridge_settings(self, settings: dict) -> dict: ...

    def list_group_chats(self, include_deleted: bool = False) -> list[dict]: ...

    def create_group_chat(self, group: dict) -> dict: ...

    def update_group_chat(self, group_id: str, group: dict) -> dict: ...

    def delete_group_chat(self, group_id: str, now: str) -> dict: ...

    def add_bot_to_group(self, group_id: str) -> dict: ...

    def login_state(self) -> str | None: ...

    def get_manual_login_lease(self) -> dict | None: ...

    def start_manual_login(self, operator_id: str, operator_name: str) -> dict: ...

    def finish_manual_login(self, operator_id: str, operator_name: str) -> dict: ...

    def cancel_manual_login(self) -> dict: ...

    def enqueue_command(self, command: str) -> dict: ...

    def list_game_commands(self) -> list[dict]: ...

    def set_game_command_enabled(self, command: str, enabled: bool) -> dict: ...

    def set_game_command_push_groups(self, command: str, push_group_ids: list[str]) -> dict: ...

    def create_custom_command(self, payload: dict) -> dict: ...

    def update_custom_command(self, payload: dict) -> dict: ...

    def delete_custom_command(self, old_command: str) -> dict: ...

    def create_custom_command_image_upload(self, upload: dict) -> dict: ...

    def get_custom_command_image_upload(self, task_id: str) -> dict: ...

    def set_game_command_template(
        self, command: str, scenario: str, template: str
    ) -> dict: ...

    def list_game_users(
        self, page: int, page_size: int, query: str = "", platform_ids: list[str] | None = None
    ) -> dict: ...

    def request_platform_nickname_refresh_all(self) -> dict: ...

    def list_balance_transactions(
        self, platform_id: str, page: int, page_size: int
    ) -> dict: ...

    def list_employee_group_messages(
        self,
        platform_id: str,
        page: int,
        page_size: int,
        group_chat_id: str | None = None,
    ) -> dict: ...

    def list_game_items(self, page: int, page_size: int) -> dict: ...

    def create_game_item(self, item: dict) -> dict: ...

    def update_game_item(self, public_number: int, item: dict) -> dict: ...

    def get_shop_catalog(self, include_deleted: bool = False) -> dict: ...

    def preview_shop_changes(self, payload: dict) -> dict: ...

    def confirm_shop_changes(self, batch_id: str, payload: dict) -> dict: ...

    def get_shop_activity(self, limit: int = 100) -> dict: ...

    def retry_shop_scene_job(self, job_id: str) -> dict: ...

    def end_shop_common_state(self, state_id: str) -> dict: ...

    def list_ranks(self) -> list[dict]: ...

    def update_rank(self, rank_id: str, rank: dict) -> dict: ...

    def list_departments(self, page: int, page_size: int) -> dict: ...

    def create_department(self, department: dict) -> dict: ...

    def update_department(self, department_id: str, department: dict) -> dict: ...

    def delete_department(self, department_id: str) -> dict: ...

    def list_promotions(self, state: str | None, page: int, page_size: int) -> dict: ...

    def list_department_requests(
        self, state: str | None, page: int, page_size: int
    ) -> dict: ...

    def set_board_membership(self, platform_id: str, member: bool) -> dict: ...

    def get_game_settings(self) -> dict: ...
    def get_stock_settings(self) -> dict: ...
    def set_stock_settings(self, settings: dict) -> dict: ...
    def get_stock_naming(self) -> dict: ...
    def edit_stock_naming(self, code: str, request: dict) -> dict: ...
    def fund_stock_pool(self, request: dict) -> dict: ...

    def set_game_settings(self, settings: dict) -> dict: ...

    def get_profile_settings(self) -> dict: ...

    def set_profile_settings(self, settings: dict) -> dict: ...

    def get_personal_profile(self, platform_id: str) -> dict: ...

    def set_personal_profile(self, platform_id: str, profile_text: str) -> dict: ...

    def create_profile_image_upload(self, platform_id: str, upload: dict) -> dict: ...

    def get_profile_image_upload(self, task_id: str) -> dict: ...

    def clear_profile_image(self, platform_id: str) -> dict: ...

    def get_ai_assistant_settings(self) -> dict: ...

    def set_ai_assistant_settings(self, settings: dict) -> dict: ...

    def list_ai_knowledge_cards(self) -> list[dict]: ...

    def create_ai_knowledge_card(self, card: dict) -> dict: ...

    def update_ai_knowledge_card(self, card_id: str, card: dict) -> dict: ...

    def delete_ai_knowledge_card(self, card_id: str) -> dict: ...

    def get_ai_player_memory(self, platform_id: str) -> dict: ...

    def create_ai_player_impression(self, platform_id: str, impression: dict) -> dict: ...

    def update_ai_player_impression(
        self, platform_id: str, entry_id: str, impression: dict
    ) -> dict: ...

    def delete_ai_player_impression(self, platform_id: str, entry_id: str) -> dict: ...

    def clear_ai_player_memory(self, platform_id: str) -> dict: ...

    def get_activity_settings(self) -> dict: ...

    def set_activity_settings(self, settings: dict) -> dict: ...

    def get_number_bomb_settings(self) -> dict: ...

    def set_number_bomb_settings(self, settings: dict) -> dict: ...

    def get_never_have_i_ever_settings(self) -> dict: ...

    def set_never_have_i_ever_settings(self, settings: dict) -> dict: ...

    def get_king_game_settings(self) -> dict: ...

    def set_king_game_settings(self, settings: dict) -> dict: ...

    def list_never_have_i_ever_history(self, page: int, page_size: int) -> dict: ...

    def get_texas_holdem_settings(self) -> dict: ...

    def set_texas_holdem_settings(self, settings: dict) -> dict: ...



    def get_club_economy_settings(self) -> dict: ...

    def set_club_economy_settings(self, settings: dict) -> dict: ...

    def get_dark_market_settings(self) -> dict: ...

    def set_dark_market_settings(self, settings: dict) -> dict: ...

    def list_dark_market_listings(
        self, status_filter: str | None, page: int, page_size: int
    ) -> dict: ...

    def get_dark_market_listing(self, listing_id: str) -> dict: ...

    def force_delist_dark_market_listing(self, listing_id: str) -> dict: ...

    def review_dark_market_complaint(
        self, listing_id: str, approve: bool, actor: str, now: str
    ) -> dict: ...

    def get_company_lottery_settings(self) -> dict: ...

    def set_company_lottery_settings(self, settings: dict) -> dict: ...

    def get_company_lottery_overview(self) -> dict: ...

    def draw_company_lottery_round(self, actor: str, now: str) -> dict: ...

    def deposit_company_lottery_pool(
        self, account: str, amount: int, actor: str, now: str
    ) -> dict: ...

    def get_performance_settings(self) -> dict: ...

    def set_performance_settings(self, settings: dict) -> dict: ...

    def list_performances(self, state_filter: str | None = None) -> list[dict]: ...

    def list_performance_messages(
        self, performance_id: str, page: int, page_size: int
    ) -> dict: ...

    def approve_performance(
        self, performance_id: str, actor: str, now: str
    ) -> dict: ...

    def reject_performance(
        self, performance_id: str, actor: str, reason: str, now: str
    ) -> dict: ...

    def cancel_performance(
        self,
        performance_id: str,
        actor: str,
        reason: str,
        now: str,
        force: bool = False,
    ) -> dict: ...

    def review_performance_extension(
        self,
        request_id: str,
        approve: bool,
        actor: str,
        reason: str | None,
        now: str,
        allow_post_preview: bool,
    ) -> dict: ...

    def get_red_packet_settings(self) -> dict: ...

    def set_red_packet_settings(self, settings: dict) -> dict: ...

    def get_current_gameplay(self) -> dict: ...

    def force_end_gameplay(
        self, group_chat_id: str, game_type: str, game_id: str
    ) -> dict: ...

    def get_memory_guild_current(self) -> dict: ...

    def list_memory_guild_history(self, page: int, page_size: int) -> dict: ...

    def get_memory_guild_detail(self, match_id: str) -> dict: ...

    def get_random_event_settings(self) -> dict: ...

    def set_random_event_settings(self, settings: dict) -> dict: ...

    def list_random_event_submissions(
        self, status: str | None, page: int, page_size: int
    ) -> dict: ...

    def random_event_submission(self, submission_id: str) -> dict: ...

    def update_random_event_submission(
        self, submission_id: str, content: dict, now: str
    ) -> dict: ...

    def approve_random_event_submission(
        self, submission_id: str, reviewer: str, now: str
    ) -> dict: ...

    def reject_random_event_submission(
        self, submission_id: str, reviewer: str, reason: str, now: str
    ) -> dict: ...

    def get_hide_and_seek_settings(self) -> dict: ...

    def set_hide_and_seek_settings(self, settings: dict) -> dict: ...
    def get_birthday_settings(self) -> dict: ...
    def set_birthday_settings(self, settings: dict) -> dict: ...
    def list_birthday_members(self) -> list[dict]: ...
    def greet_birthday(self, payload: dict) -> dict: ...
    def set_group_birthdays(self, group_id: str, payload: dict) -> dict: ...

    def integration_match(self, payload: dict) -> dict: ...

    def integration_balance(self, platform_id: str) -> dict: ...
    def integration_intimacy(self, platform_id_a: str, platform_id_b: str) -> dict: ...
    def integration_award_intimacy(self, payload: dict) -> dict: ...

    def integration_game_quota(self, platform_id: str) -> dict: ...

    def integration_complete_game_round(self, payload: dict) -> dict: ...

    def integration_grant(self, payload: dict) -> dict: ...

    def integration_deduct(self, payload: dict) -> dict: ...

    def get_discipline_fine_settings(self) -> dict: ...

    def set_discipline_fine_settings(self, settings: dict) -> dict: ...

    def get_department_allowance_settings(self) -> dict: ...

    def set_department_allowance_settings(self, settings: dict) -> dict: ...

    def get_liar_dice_settings(self) -> dict: ...

    def set_liar_dice_settings(self, settings: dict) -> dict: ...

    def get_truth_trade_settings(self) -> dict: ...

    def set_truth_trade_settings(self, settings: dict) -> dict: ...

    def get_estrus_settings(self) -> dict: ...

    def set_estrus_settings(self, settings: dict) -> dict: ...

    def list_discipline_fine_records(self, page: int, page_size: int) -> dict: ...

    def revoke_discipline_fine(self, record_id: str) -> dict: ...

    def get_memory_assessment_settings(self) -> dict: ...

    def set_memory_assessment_settings(self, settings: dict) -> dict: ...

    def get_undercover_settings(self) -> dict: ...

    def set_undercover_settings(self, settings: dict) -> dict: ...

    def get_undercover_session(self) -> dict: ...

    def get_blame_bomb_settings(self) -> dict: ...

    def set_blame_bomb_settings(self, settings: dict) -> dict: ...

    def list_blame_incidents(self, page: int, page_size: int) -> dict: ...

    def create_blame_incident(self, incident: dict) -> dict: ...

    def update_blame_incident(self, incident_id: str, incident: dict) -> dict: ...

    def delete_blame_incident(self, incident_id: str) -> dict: ...

    def get_blame_bomb_session(self) -> dict: ...

    def end_blame_bomb_session(self) -> dict: ...

    def list_hide_and_seek_scenes(self, page: int, page_size: int) -> dict: ...

    def create_hide_and_seek_scene(self, scene: dict) -> dict: ...

    def update_hide_and_seek_scene(self, scene_id: str, scene: dict) -> dict: ...

    def delete_hide_and_seek_scene(self, scene_id: str) -> dict: ...

    def list_random_event_scenes(self, page: int, page_size: int) -> dict: ...

    def create_random_event_scene(self, scene: dict) -> dict: ...

    def update_random_event_scene(self, scene_id: str, scene: dict) -> dict: ...

    def delete_random_event_scene(self, scene_id: str) -> dict: ...

    def list_today_random_events(self) -> list[dict]: ...

    def list_random_event_history(
        self,
        status_filter: str | None,
        group_chat_id: str | None,
        start_date: str | None,
        end_date: str | None,
        page: int,
        page_size: int,
    ) -> dict: ...

    def list_random_event_submissions(
        self, status: str | None, page: int, page_size: int
    ) -> dict: ...

    def random_event_submission(self, submission_id: str) -> dict: ...

    def update_random_event_submission(
        self, submission_id: str, content: dict, now: str
    ) -> dict: ...

    def approve_random_event_submission(
        self, submission_id: str, reviewer: str, now: str
    ) -> dict: ...

    def reject_random_event_submission(
        self, submission_id: str, reviewer: str, reason: str, now: str
    ) -> dict: ...

    def reschedule_random_event(self, schedule_id: str, scheduled_at: str) -> dict: ...

    def create_today_random_event(self, event: dict) -> dict: ...

    def delete_today_random_event(self, schedule_id: str) -> dict: ...


class CoreClient:
    def star_disk_config(self) -> dict:
        return self._get("/internal/admin/star-disk/config")

    def star_disk_write(self, operation: str, payload: dict) -> dict:
        method = {"settings": "PUT", "preview": "POST", "confirm": "POST"}[operation]
        response = self._client.request(method, f"/internal/admin/star-disk/{operation}", json=payload)
        response.raise_for_status()
        return response.json()

    def star_disk_workbook(self, template: bool) -> bytes:
        response = self._client.get("/internal/admin/star-disk/workbook", params={"template": template})
        response.raise_for_status()
        return response.content

    def star_disk_import_preview(self, data: bytes, actor: str) -> dict:
        response = self._client.post("/internal/admin/star-disk/workbook/preview",
            params={"actor": actor}, content=data, headers={"Content-Type": "application/octet-stream"})
        response.raise_for_status()
        return response.json()

    def newcomer_get(self, resource: str, params: dict | None = None) -> dict:
        response = self._client.get(f"/internal/game/newcomer/{resource}", params=params)
        response.raise_for_status()
        return response.json()

    def newcomer_write(self, resource: str, payload: dict) -> dict:
        response = self._client.post(f"/internal/game/newcomer/{resource}", json=payload)
        response.raise_for_status()
        return response.json()

    def gamefy_workstation_action(self, authorization: str, payload: dict, *, quote=False) -> dict:
        response = self._client.post('/internal/gamefy/workstation/' + ('quote' if quote else 'actions'),
            headers={"Authorization": authorization}, json=payload)
        response.raise_for_status()
        return response.json()

    def list_gamefy_workstations(self, authorization: str, query: str, page: int) -> dict:
        response = self._client.get(
            "/internal/gamefy/workstation/lobby", params={"query": query, "page": page},
            headers={"Authorization": authorization},
        )
        response.raise_for_status()
        return response.json()

    def get_gamefy_employee_workstation(self, authorization: str, employee_number: int) -> dict:
        response = self._client.get(
            f"/internal/gamefy/workstation/employees/{employee_number}",
            headers={"Authorization": authorization},
        )
        response.raise_for_status()
        return response.json()

    def share_gamefy_workstation(self, authorization: str, payload: dict) -> dict:
        response = self._client.post(
            "/internal/gamefy/workstation/share", headers={"Authorization": authorization}, json=payload,
        )
        response.raise_for_status()
        return response.json()

    def gamefy_workstation_share_status(self, authorization: str, request_id: str) -> dict:
        response = self._client.get(
            f"/internal/gamefy/workstation/shares/{request_id}", headers={"Authorization": authorization},
        )
        response.raise_for_status()
        return response.json()

    def get_gamefy_workstation(self, authorization: str) -> dict:
        response = self._client.get(
            "/internal/gamefy/workstation", headers={"Authorization": authorization},
        )
        response.raise_for_status()
        return response.json()

    def get_gamefy_workstation_shop(self, authorization: str) -> dict:
        response = self._client.get("/internal/gamefy/workstation/shop", headers={"Authorization": authorization})
        response.raise_for_status()
        return response.json()

    def get_workstation(self, token: str) -> dict:
        from urllib.parse import quote

        return self._get(f"/internal/workstations/{quote(token, safe='')}")

    def workstation_admin_get(self, resource: str, params: dict | None = None) -> dict:
        response = self._client.get(f"/internal/game/workstation/{resource}", params=params)
        response.raise_for_status()
        return response.json()

    def workstation_admin_write(self, resource: str, payload: dict) -> dict:
        response = self._client.post(f"/internal/game/workstation/{resource}", json=payload)
        response.raise_for_status()
        return response.json()

    def honor_get(self, resource: str, params: dict | None = None) -> dict:
        response = self._client.get(f"/internal/game/honors/{resource}", params=params)
        response.raise_for_status()
        return response.json()

    def honor_mutate(self, resource: str, payload: dict, method: str = "POST") -> dict:
        response = self._client.request(method, f"/internal/game/honors/{resource}", json=payload)
        response.raise_for_status()
        return response.json()

    def employee_honors(self, platform_id: str) -> dict:
        from urllib.parse import quote

        return self._get(f"/internal/game/users/{quote(platform_id, safe='')}/honors")

    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        self._client = client or httpx.Client(
            base_url=base_url,
            headers={"X-Core-Token": token},
            timeout=10,
        )

    def status(self) -> dict:
        return self._get("/internal/status")

    def operations_report(self, days: str, group_chat_id: str | None) -> dict:
        params = {"days": days}
        if group_chat_id is not None:
            params["group_chat_id"] = group_chat_id
        return self._get("/internal/reports/operations", params=params)

    def qq_bridge_settings(self) -> dict:
        response = self._client.get("/internal/qq/settings")
        if response.status_code == 404:
            return {"available": False}
        response.raise_for_status()
        return response.json()

    def update_qq_bridge_settings(self, settings: dict) -> dict:
        response = self._client.put("/internal/qq/settings", json=settings)
        response.raise_for_status()
        return response.json()

    def list_group_chats(self, include_deleted: bool = False) -> list[dict]:
        return self._get(
            "/internal/group-chats",
            params={"include_deleted": str(include_deleted).lower()},
        )

    def create_group_chat(self, group: dict) -> dict:
        response = self._client.post("/internal/group-chats", json=group)
        response.raise_for_status()
        return response.json()

    def update_group_chat(self, group_id: str, group: dict) -> dict:
        response = self._client.patch(
            f"/internal/group-chats/{group_id}", json=group
        )
        response.raise_for_status()
        return response.json()

    def delete_group_chat(self, group_id: str, now: str) -> dict:
        response = self._client.request(
            "DELETE", f"/internal/group-chats/{group_id}", json={"now": now}
        )
        response.raise_for_status()
        return response.json()

    def add_bot_to_group(self, group_id: str) -> dict:
        response = self._client.post(f"/internal/group-chats/{group_id}/add-bot")
        response.raise_for_status()
        return response.json()

    def login_state(self) -> str | None:
        heartbeat = self._get("/internal/login-state")
        return None if heartbeat is None else heartbeat["login_state"]

    def get_manual_login_lease(self) -> dict | None:
        return self._get("/internal/admin/login/lease")

    def start_manual_login(self, operator_id: str, operator_name: str) -> dict:
        return self._post_manual_login("start", operator_id, operator_name)

    def finish_manual_login(self, operator_id: str, operator_name: str) -> dict:
        return self._post_manual_login("finish", operator_id, operator_name)

    def cancel_manual_login(self) -> dict:
        response = self._client.post("/internal/admin/login/cancel")
        response.raise_for_status()
        return response.json()

    def enqueue_command(self, command: str) -> dict:
        response = self._client.post(
            "/internal/worker-commands", json={"command": command}
        )
        response.raise_for_status()
        return response.json()

    def list_game_commands(self) -> list[dict]:
        return self._get("/internal/game/commands")

    def set_game_command_enabled(self, command: str, enabled: bool) -> dict:
        response = self._client.patch(
            "/internal/game/commands", json={"command": command, "enabled": enabled}
        )
        response.raise_for_status()
        return response.json()

    def set_game_command_push_groups(self, command: str, push_group_ids: list[str]) -> dict:
        response = self._client.patch(
            "/internal/game/command-push-groups",
            json={"command": command, "push_group_ids": push_group_ids},
        )
        response.raise_for_status()
        return response.json()

    def create_custom_command(self, payload: dict) -> dict:
        response = self._client.post("/internal/game/custom-commands", json=payload)
        response.raise_for_status()
        return response.json()

    def update_custom_command(self, payload: dict) -> dict:
        response = self._client.put("/internal/game/custom-commands", json=payload)
        response.raise_for_status()
        return response.json()

    def delete_custom_command(self, old_command: str) -> dict:
        response = self._client.request(
            "DELETE", "/internal/game/custom-commands",
            json={"old_command": old_command},
        )
        response.raise_for_status()
        return response.json()

    def create_custom_command_image_upload(self, upload: dict) -> dict:
        response = self._client.post("/internal/game/custom-command-images", json=upload)
        response.raise_for_status()
        return response.json()

    def get_custom_command_image_upload(self, task_id: str) -> dict:
        return self._get(f"/internal/custom-command-images/{task_id}")

    def set_game_command_template(
        self, command: str, scenario: str, template: str
    ) -> dict:
        response = self._client.patch(
            "/internal/game/command-templates",
            json={"command": command, "scenario": scenario, "template": template},
        )
        response.raise_for_status()
        return response.json()

    def list_game_users(
        self, page: int, page_size: int, query: str = "", platform_ids: list[str] | None = None
    ) -> dict:
        params = {"page": page, "page_size": page_size, "query": query}
        if platform_ids is not None:
            params["platform_ids"] = platform_ids
        return self._get("/internal/game/users", params=params)

    def request_platform_nickname_refresh_all(self) -> dict:
        response = self._client.post("/internal/game/users/platform-nickname-refreshes")
        response.raise_for_status()
        return response.json()

    def list_balance_transactions(
        self, platform_id: str, page: int, page_size: int
    ) -> dict:
        return self._get(
            f"/internal/game/users/{platform_id}/balance-transactions",
            params={"page": page, "page_size": page_size},
        )

    def list_employee_group_messages(
        self,
        platform_id: str,
        page: int,
        page_size: int,
        group_chat_id: str | None = None,
    ) -> dict:
        params: dict[str, int | str] = {"page": page, "page_size": page_size}
        if group_chat_id is not None:
            params["group_chat_id"] = group_chat_id
        return self._get(
            f"/internal/game/users/{platform_id}/group-messages",
            params=params,
        )

    def list_game_items(self, page: int, page_size: int) -> dict:
        return self._get(
            "/internal/game/items", params={"page": page, "page_size": page_size}
        )

    def create_game_item(self, item: dict) -> dict:
        response = self._client.post("/internal/game/items", json=item)
        response.raise_for_status()
        return response.json()

    def update_game_item(self, public_number: int, item: dict) -> dict:
        response = self._client.patch(
            f"/internal/game/items/{public_number}", json=item
        )
        response.raise_for_status()
        return response.json()

    def get_shop_catalog(self, include_deleted: bool = False) -> dict:
        return self._get("/internal/game/shop/catalog", params={"include_deleted": include_deleted})

    def preview_shop_changes(self, payload: dict) -> dict:
        response = self._client.post("/internal/game/shop/changes/preview", json=payload)
        response.raise_for_status()
        return response.json()

    def confirm_shop_changes(self, batch_id: str, payload: dict) -> dict:
        response = self._client.post(f"/internal/game/shop/changes/{batch_id}/confirm", json=payload)
        response.raise_for_status()
        return response.json()

    def get_shop_activity(self, limit: int = 100) -> dict:
        return self._get(
            "/internal/game/shop/activity", params={"limit": limit}
        )

    def retry_shop_scene_job(self, job_id: str) -> dict:
        response = self._client.post(
            f"/internal/game/shop/scene-jobs/{job_id}/retry"
        )
        response.raise_for_status()
        return response.json()

    def end_shop_common_state(self, state_id: str) -> dict:
        response = self._client.post(
            f"/internal/game/shop/common-states/{state_id}/end"
        )
        response.raise_for_status()
        return response.json()

    def list_ranks(self) -> list[dict]:
        return self._get("/internal/game/ranks")

    def update_rank(self, rank_id: str, rank: dict) -> dict:
        response = self._client.patch(f"/internal/game/ranks/{rank_id}", json=rank)
        response.raise_for_status()
        return response.json()

    def list_departments(self, page: int, page_size: int) -> dict:
        return self._get(
            "/internal/game/departments", params={"page": page, "page_size": page_size}
        )

    def create_department(self, department: dict) -> dict:
        response = self._client.post("/internal/game/departments", json=department)
        response.raise_for_status()
        return response.json()

    def update_department(self, department_id: str, department: dict) -> dict:
        response = self._client.put(
            f"/internal/game/departments/{department_id}", json=department
        )
        response.raise_for_status()
        return response.json()

    def delete_department(self, department_id: str) -> dict:
        response = self._client.delete(f"/internal/game/departments/{department_id}")
        response.raise_for_status()
        return response.json()

    def list_promotions(self, state: str | None, page: int, page_size: int) -> dict:
        params = {"page": page, "page_size": page_size}
        if state is not None:
            params["state"] = state
        return self._get("/internal/game/promotions", params=params)

    def list_department_requests(
        self, state: str | None, page: int, page_size: int
    ) -> dict:
        params = {"page": page, "page_size": page_size}
        if state is not None:
            params["state"] = state
        return self._get("/internal/game/department-requests", params=params)

    def set_board_membership(self, platform_id: str, member: bool) -> dict:
        response = self._client.post(
            f"/internal/game/users/{platform_id}/board-membership", json={"member": member}
        )
        response.raise_for_status()
        return response.json()

    def get_game_settings(self) -> dict:
        return self._get("/internal/game/settings")

    def lookup_stock(self, symbol: str) -> dict:
        response = self._client.get("/internal/stocks/lookup", params={"symbol": symbol})
        response.raise_for_status()
        return response.json()

    def get_stock_dashboard(self) -> dict:
        return self._get("/internal/stocks/dashboard")

    def get_stock_naming(self) -> dict:
        return self._get("/internal/stocks/naming")

    def edit_stock_naming(self, code: str, request: dict) -> dict:
        return self._patch(f"/internal/stocks/naming/profiles/{code}", request)

    def send_stock_report(self, request: dict) -> dict:
        response = self._client.post("/internal/stocks/reports/send", json=request)
        response.raise_for_status()
        return response.json()

    def get_relationship_dashboard(self) -> dict:
        return self._get("/internal/relationships/dashboard")

    def set_relationship_settings(self, request: dict) -> dict:
        response = self._client.patch("/internal/relationships/settings", json=request)
        response.raise_for_status()
        return response.json()

    def relationship_action(self, request: dict) -> dict:
        response = self._client.post("/internal/relationships/actions", json=request)
        response.raise_for_status()
        return response.json()

    def get_stock_settings(self) -> dict:
        return self._get("/internal/stocks/settings")

    def set_stock_settings(self, settings: dict) -> dict:
        response = self._client.patch("/internal/stocks/settings", json=settings)
        response.raise_for_status()
        return response.json()

    def fund_stock_pool(self, request: dict) -> dict:
        response = self._client.post("/internal/stocks/fund", json=request)
        response.raise_for_status()
        return response.json()

    def set_game_settings(self, settings: dict) -> dict:
        response = self._client.patch("/internal/game/settings", json=settings)
        response.raise_for_status()
        return response.json()

    def get_profile_settings(self) -> dict:
        return self._get("/internal/game/profile-settings")

    def set_profile_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/profile-settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_personal_profile(self, platform_id: str) -> dict:
        return self._get(f"/internal/game/users/{platform_id}/profile")

    def set_personal_profile(self, platform_id: str, profile_text: str) -> dict:
        response = self._client.put(
            f"/internal/game/users/{platform_id}/profile",
            json={"profile_text": profile_text},
        )
        response.raise_for_status()
        return response.json()

    def create_profile_image_upload(self, platform_id: str, upload: dict) -> dict:
        response = self._client.post(
            f"/internal/game/users/{platform_id}/profile-image-uploads",
            json=upload,
        )
        response.raise_for_status()
        return response.json()

    def get_profile_image_upload(self, task_id: str) -> dict:
        return self._get(f"/internal/profile-image-uploads/{task_id}")

    def clear_profile_image(self, platform_id: str) -> dict:
        response = self._client.delete(
            f"/internal/game/users/{platform_id}/profile-image"
        )
        response.raise_for_status()
        return response.json()

    def get_number_bomb_settings(self) -> dict:
        return self._get("/internal/game/number-bomb/settings")

    def set_number_bomb_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/number-bomb/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_never_have_i_ever_settings(self) -> dict:
        return self._get("/internal/game/never-have-i-ever/settings")

    def set_never_have_i_ever_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/never-have-i-ever/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_king_game_settings(self) -> dict:
        return self._get("/internal/game/king-game/settings")

    def set_king_game_settings(self, settings: dict) -> dict:
        response = self._client.patch("/internal/game/king-game/settings", json=settings)
        response.raise_for_status()
        return response.json()

    def list_never_have_i_ever_history(self, page: int, page_size: int) -> dict:
        return self._get(
            "/internal/game/never-have-i-ever/history",
            params={"page": page, "page_size": page_size},
        )

    def get_blackjack_settings(self) -> dict:
        return self._get("/internal/game/blackjack/settings")

    def set_blackjack_settings(self, settings: dict) -> dict:
        response = self._client.patch("/internal/game/blackjack/settings", json=settings)
        response.raise_for_status()
        return response.json()

    def blackjack_history(self, page: int, game_id: str | None = None, hand_page: int = 1, active_only: bool = False) -> dict:
        return self._get("/internal/game/blackjack/history", params={"page": page, "hand_page": hand_page, "active_only": active_only, **({"game_id": game_id} if game_id else {})})

    def void_blackjack_hand(self, game_id: str, payload: dict) -> dict:
        return self._post(f"/internal/game/blackjack/{game_id}/void-hand", payload)

    def get_texas_holdem_settings(self) -> dict:
        return self._get("/internal/game/texas-holdem/settings")

    def set_texas_holdem_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/texas-holdem/settings", json=settings
        )
        response.raise_for_status()
        return response.json()



    def get_club_economy_settings(self) -> dict:
        return self._get("/internal/game/club/economy-settings")

    def set_club_economy_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/club/economy-settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_dark_market_settings(self) -> dict:
        return self._get("/internal/game/dark-market/settings")

    def set_dark_market_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/dark-market/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def list_dark_market_listings(
        self, status_filter: str | None, page: int, page_size: int
    ) -> dict:
        params = {"page": page, "page_size": page_size}
        if status_filter is not None:
            params["status"] = status_filter
        return self._get("/internal/game/dark-market/listings", params=params)

    def get_dark_market_listing(self, listing_id: str) -> dict:
        return self._get(f"/internal/game/dark-market/listings/{listing_id}")

    def force_delist_dark_market_listing(self, listing_id: str) -> dict:
        response = self._client.post(
            f"/internal/game/dark-market/listings/{listing_id}/force-delist"
        )
        response.raise_for_status()
        return response.json()

    def review_dark_market_complaint(
        self, listing_id: str, approve: bool, actor: str, now: str
    ) -> dict:
        decision = "approve" if approve else "reject"
        response = self._client.post(
            f"/internal/game/dark-market/listings/{listing_id}/complaint/{decision}",
            json={"actor": actor, "now": now},
        )
        response.raise_for_status()
        return response.json()

    def get_company_lottery_settings(self) -> dict:
        return self._get("/internal/game/company-lottery/settings")

    def set_company_lottery_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/company-lottery/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_company_lottery_overview(self) -> dict:
        return self._get("/internal/game/company-lottery/overview")

    def draw_company_lottery_round(self, actor: str, now: str) -> dict:
        response = self._client.post(
            "/internal/game/company-lottery/draw",
            json={"actor": actor, "now": now},
        )
        response.raise_for_status()
        return response.json()

    def deposit_company_lottery_pool(
        self, account: str, amount: int, actor: str, now: str
    ) -> dict:
        response = self._client.post(
            "/internal/game/company-lottery/pool",
            json={
                "actor": actor,
                "now": now,
                "account": account,
                "amount": amount,
            },
        )
        response.raise_for_status()
        return response.json()

    def get_performance_settings(self) -> dict:
        return self._get("/internal/game/performances/settings")

    def set_performance_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/performances/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def list_performances(self, state_filter: str | None = None) -> list[dict]:
        params = {} if state_filter is None else {"state": state_filter}
        return self._get("/internal/game/performances", params=params)

    def list_performance_messages(
        self, performance_id: str, page: int, page_size: int
    ) -> dict:
        return self._get(
            f"/internal/game/performances/{performance_id}/messages",
            params={"page": page, "page_size": page_size},
        )

    def approve_performance(
        self, performance_id: str, actor: str, now: str
    ) -> dict:
        response = self._client.post(
            f"/internal/game/performances/{performance_id}/approve",
            json={"actor": actor, "now": now},
        )
        response.raise_for_status()
        return response.json()

    def reject_performance(
        self, performance_id: str, actor: str, reason: str, now: str
    ) -> dict:
        response = self._client.post(
            f"/internal/game/performances/{performance_id}/reject",
            json={"actor": actor, "reason": reason, "now": now},
        )
        response.raise_for_status()
        return response.json()

    def cancel_performance(
        self,
        performance_id: str,
        actor: str,
        reason: str,
        now: str,
        force: bool = False,
    ) -> dict:
        response = self._client.post(
            f"/internal/game/performances/{performance_id}/cancel",
            params={"force": str(force).lower()},
            json={"actor": actor, "reason": reason, "now": now},
        )
        response.raise_for_status()
        return response.json()

    def review_performance_extension(
        self,
        request_id: str,
        approve: bool,
        actor: str,
        reason: str | None,
        now: str,
        allow_post_preview: bool,
    ) -> dict:
        response = self._client.post(
            f"/internal/game/performance-extensions/{request_id}/"
            f"{'approve' if approve else 'reject'}",
            json={
                "actor": actor,
                "reason": reason,
                "now": now,
                "allow_post_preview": allow_post_preview,
            },
        )
        response.raise_for_status()
        return response.json()

    def get_red_packet_settings(self) -> dict:
        return self._get("/internal/game/red-packet/settings")

    def set_red_packet_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/red-packet/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_current_gameplay(self) -> dict:
        return self._get("/internal/gameplay/current")

    def force_end_gameplay(
        self, group_chat_id: str, game_type: str, game_id: str
    ) -> dict:
        response = self._client.post(
            f"/internal/gameplay/{group_chat_id}/{game_type}/{game_id}/force-end"
        )
        response.raise_for_status()
        return response.json()

    def get_memory_guild_current(self) -> dict:
        return self._get("/internal/game/memory-assessment/guild/current")

    def list_memory_guild_history(self, page: int, page_size: int) -> dict:
        return self._get(
            "/internal/game/memory-assessment/guild/history",
            params={"page": page, "page_size": page_size},
        )

    def get_memory_guild_detail(self, match_id: str) -> dict:
        return self._get(
            f"/internal/game/memory-assessment/guild/history/{match_id}"
        )

    def get_ai_assistant_settings(self) -> dict:
        return self._get("/internal/game/ai-assistant/settings")

    def set_ai_assistant_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/ai-assistant/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def list_ai_knowledge_cards(self) -> list[dict]:
        return self._get("/internal/game/ai-knowledge-cards")

    def create_ai_knowledge_card(self, card: dict) -> dict:
        response = self._client.post("/internal/game/ai-knowledge-cards", json=card)
        response.raise_for_status()
        return response.json()

    def update_ai_knowledge_card(self, card_id: str, card: dict) -> dict:
        response = self._client.put(
            f"/internal/game/ai-knowledge-cards/{card_id}", json=card
        )
        response.raise_for_status()
        return response.json()

    def delete_ai_knowledge_card(self, card_id: str) -> dict:
        response = self._client.delete(f"/internal/game/ai-knowledge-cards/{card_id}")
        response.raise_for_status()
        return response.json()

    def get_ai_player_memory(self, platform_id: str) -> dict:
        return self._get(f"/internal/game/users/{platform_id}/ai-memory")

    def create_ai_player_impression(self, platform_id: str, impression: dict) -> dict:
        response = self._client.post(
            f"/internal/game/users/{platform_id}/ai-impressions",
            json=impression,
        )
        response.raise_for_status()
        return response.json()

    def update_ai_player_impression(
        self, platform_id: str, entry_id: str, impression: dict
    ) -> dict:
        response = self._client.put(
            f"/internal/game/users/{platform_id}/ai-impressions/{entry_id}",
            json=impression,
        )
        response.raise_for_status()
        return response.json()

    def delete_ai_player_impression(self, platform_id: str, entry_id: str) -> dict:
        response = self._client.delete(
            f"/internal/game/users/{platform_id}/ai-impressions/{entry_id}"
        )
        response.raise_for_status()
        return response.json()

    def clear_ai_player_memory(self, platform_id: str) -> dict:
        response = self._client.delete(f"/internal/game/users/{platform_id}/ai-memory")
        response.raise_for_status()
        return response.json()

    def get_activity_settings(self) -> dict:
        return self._get("/internal/game/activity-settings")

    def set_activity_settings(self, settings: dict) -> dict:
        response = self._client.patch("/internal/game/activity-settings", json=settings)
        response.raise_for_status()
        return response.json()

    def get_random_event_settings(self) -> dict:
        return self._get("/internal/game/random-events/settings")

    def set_random_event_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/random-events/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_birthday_settings(self) -> dict:
        return self._get("/internal/game/birthday/settings")

    def set_birthday_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/birthday/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def list_birthday_members(self) -> list[dict]:
        return self._get("/internal/game/birthday/members")

    def greet_birthday(self, payload: dict) -> dict:
        response = self._client.post("/internal/game/birthday/greet", json=payload)
        response.raise_for_status()
        return response.json()

    def set_group_birthdays(self, group_id: str, payload: dict) -> dict:
        response = self._client.patch(
            f"/internal/group-chats/{group_id}", json=payload
        )
        response.raise_for_status()
        return response.json()

    def integration_match(self, payload: dict) -> dict:
        return self._post("/internal/integration/users/match", payload)

    def integration_intimacy(self, platform_id_a: str, platform_id_b: str) -> dict:
        return self._get('/internal/integration/intimacy', {'platform_id_a': platform_id_a, 'platform_id_b': platform_id_b})

    def integration_award_intimacy(self, payload: dict) -> dict:
        return self._post('/internal/integration/intimacy/add', payload)

    def integration_balance(self, platform_id: str) -> dict:
        return self._get(
            f"/internal/integration/users/{platform_id}/balance"
        )

    def integration_game_quota(self, platform_id: str) -> dict:
        return self._get(
            f"/internal/integration/users/{platform_id}/game-quota"
        )

    def integration_complete_game_round(self, payload: dict) -> dict:
        return self._post("/internal/integration/games/rounds", payload)

    def integration_grant(self, payload: dict) -> dict:
        return self._post("/internal/integration/coins/grant", payload)

    def integration_deduct(self, payload: dict) -> dict:
        return self._post("/internal/integration/coins/deduct", payload)

    def get_discipline_fine_settings(self) -> dict:
        return self._get("/internal/game/discipline-fine/settings")

    def set_discipline_fine_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/discipline-fine/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def list_discipline_fine_records(
        self, page: int, page_size: int
    ) -> dict:
        return self._get(
            f"/internal/game/discipline-fine/records?page={page}&page_size={page_size}"
        )

    def revoke_discipline_fine(self, record_id: str) -> dict:
        response = self._client.post(
            f"/internal/game/discipline-fine/records/{record_id}/revoke"
        )
        response.raise_for_status()
        return response.json()

    def get_department_allowance_settings(self) -> dict:
        return self._get("/internal/game/department-allowances/settings")

    def set_department_allowance_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/department-allowances/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_liar_dice_settings(self) -> dict:
        return self._get("/internal/game/liar-dice/settings")

    def set_liar_dice_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/liar-dice/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_truth_trade_settings(self) -> dict:
        return self._get("/internal/game/truth-trade/settings")

    def set_truth_trade_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/truth-trade/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_estrus_settings(self) -> dict:
        return self._get("/internal/game/estrus/settings")

    def set_estrus_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/estrus/settings", json=settings
        )
        response.raise_for_status()
        return response.json()


    def get_hide_and_seek_settings(self) -> dict:
        return self._get("/internal/game/hide-and-seek/settings")

    def set_hide_and_seek_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/hide-and-seek/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_memory_assessment_settings(self) -> dict:
        return self._get("/internal/game/memory-assessment/settings")

    def set_memory_assessment_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/memory-assessment/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def get_undercover_settings(self) -> dict:
        return self._get("/internal/game/undercover/settings")

    def set_undercover_settings(self, settings: dict) -> dict:
        response = self._client.patch("/internal/game/undercover/settings", json=settings)
        response.raise_for_status()
        return response.json()

    def get_undercover_session(self) -> dict:
        return self._get("/internal/game/undercover/session")

    def get_blame_bomb_settings(self) -> dict:
        return self._get("/internal/game/blame-bomb/settings")

    def set_blame_bomb_settings(self, settings: dict) -> dict:
        response = self._client.patch(
            "/internal/game/blame-bomb/settings", json=settings
        )
        response.raise_for_status()
        return response.json()

    def list_blame_incidents(self, page: int, page_size: int) -> dict:
        return self._get(
            "/internal/game/blame-bomb/incidents",
            params={"page": page, "page_size": page_size},
        )

    def create_blame_incident(self, incident: dict) -> dict:
        response = self._client.post(
            "/internal/game/blame-bomb/incidents", json=incident
        )
        response.raise_for_status()
        return response.json()

    def update_blame_incident(self, incident_id: str, incident: dict) -> dict:
        response = self._client.put(
            f"/internal/game/blame-bomb/incidents/{incident_id}", json=incident
        )
        response.raise_for_status()
        return response.json()

    def delete_blame_incident(self, incident_id: str) -> dict:
        response = self._client.delete(
            f"/internal/game/blame-bomb/incidents/{incident_id}"
        )
        response.raise_for_status()
        return response.json()

    def get_blame_bomb_session(self) -> dict:
        return self._get("/internal/game/blame-bomb/session")

    def end_blame_bomb_session(self) -> dict:
        response = self._client.post("/internal/game/blame-bomb/end")
        response.raise_for_status()
        return response.json()

    def list_hide_and_seek_scenes(self, page: int, page_size: int) -> dict:
        return self._get(
            "/internal/game/hide-and-seek/scenes",
            params={"page": page, "page_size": page_size},
        )

    def create_hide_and_seek_scene(self, scene: dict) -> dict:
        response = self._client.post("/internal/game/hide-and-seek/scenes", json=scene)
        response.raise_for_status()
        return response.json()

    def update_hide_and_seek_scene(self, scene_id: str, scene: dict) -> dict:
        response = self._client.put(
            f"/internal/game/hide-and-seek/scenes/{scene_id}", json=scene
        )
        response.raise_for_status()
        return response.json()

    def delete_hide_and_seek_scene(self, scene_id: str) -> dict:
        response = self._client.delete(f"/internal/game/hide-and-seek/scenes/{scene_id}")
        response.raise_for_status()
        return response.json()

    def list_random_event_scenes(self, page: int, page_size: int) -> dict:
        return self._get(
            "/internal/game/random-events/scenes",
            params={"page": page, "page_size": page_size},
        )

    def create_random_event_scene(self, scene: dict) -> dict:
        response = self._client.post(
            "/internal/game/random-events/scenes", json=scene
        )
        response.raise_for_status()
        return response.json()

    def update_random_event_scene(self, scene_id: str, scene: dict) -> dict:
        response = self._client.put(
            f"/internal/game/random-events/scenes/{scene_id}", json=scene
        )
        response.raise_for_status()
        return response.json()

    def delete_random_event_scene(self, scene_id: str) -> dict:
        response = self._client.delete(
            f"/internal/game/random-events/scenes/{scene_id}"
        )
        response.raise_for_status()
        return response.json()

    def list_today_random_events(self) -> list[dict]:
        return self._get("/internal/game/random-events/today")

    def list_random_event_history(
        self,
        status_filter: str | None,
        group_chat_id: str | None,
        start_date: str | None,
        end_date: str | None,
        page: int,
        page_size: int,
    ) -> dict:
        params = {"page": page, "page_size": page_size}
        for key, value in (
            ("status", status_filter),
            ("group_chat_id", group_chat_id),
            ("start_date", start_date),
            ("end_date", end_date),
        ):
            if value is not None:
                params[key] = value
        return self._get("/internal/game/random-events/history", params=params)

    def list_random_event_submissions(
        self, status: str | None, page: int, page_size: int
    ) -> dict:
        params = {"page": page, "page_size": page_size}
        if status is not None:
            params["status"] = status
        return self._get("/internal/random-event-submissions", params=params)

    def random_event_submission(self, submission_id: str) -> dict:
        return self._get(f"/internal/random-event-submissions/{submission_id}")

    def update_random_event_submission(
        self, submission_id: str, content: dict, now: str
    ) -> dict:
        return self._patch(
            f"/internal/random-event-submissions/{submission_id}",
            {"content": content, "now": now},
        )

    def approve_random_event_submission(
        self, submission_id: str, reviewer: str, now: str
    ) -> dict:
        return self._post(
            f"/internal/random-event-submissions/{submission_id}/approve",
            {"reviewer": reviewer, "now": now},
        )

    def reject_random_event_submission(
        self, submission_id: str, reviewer: str, reason: str, now: str
    ) -> dict:
        return self._post(
            f"/internal/random-event-submissions/{submission_id}/reject",
            {"reviewer": reviewer, "reason": reason, "now": now},
        )

    def reschedule_random_event(self, schedule_id: str, scheduled_at: str) -> dict:
        response = self._client.patch(
            f"/internal/game/random-events/today/{schedule_id}",
            json={"scheduled_at": scheduled_at},
        )
        response.raise_for_status()
        return response.json()

    def create_today_random_event(self, event: dict) -> dict:
        response = self._client.post("/internal/game/random-events/today", json=event)
        response.raise_for_status()
        return response.json()

    def delete_today_random_event(self, schedule_id: str) -> dict:
        response = self._client.delete(f"/internal/game/random-events/today/{schedule_id}")
        response.raise_for_status()
        return response.json()

    def trigger_random_event(self, schedule_id: str) -> dict:
        response = self._client.post(
            f"/internal/game/random-events/today/{schedule_id}/trigger"
        )
        response.raise_for_status()
        return response.json()

    def random_event_details(self, schedule_id: str) -> dict:
        return self._get(f"/internal/game/random-events/today/{schedule_id}/details")

    def random_event_vote(self) -> dict:
        return self._get("/internal/game/random-events/vote")

    def close_random_event_vote(self, winner_position: int | None = None) -> dict:
        response = self._client.post(
            "/internal/game/random-events/vote/close",
            json={"winner_position": winner_position},
        )
        response.raise_for_status()
        return response.json()

    def cancel_random_event_vote(self) -> dict:
        response = self._client.post("/internal/game/random-events/vote/cancel")
        response.raise_for_status()
        return response.json()

    def _get(self, path: str, params: dict | None = None):
        response = self._client.get(path, params=params)
        response.raise_for_status()
        return response.json()

    def _post(self, path: str, payload: dict):
        response = self._client.post(path, json=payload)
        response.raise_for_status()
        return response.json()

    def _patch(self, path: str, payload: dict):
        response = self._client.patch(path, json=payload)
        response.raise_for_status()
        return response.json()

    def _post_manual_login(
        self, action: str, operator_id: str, operator_name: str
    ) -> dict:
        response = self._client.post(
            f"/internal/admin/login/{action}",
            json={"operator_id": operator_id, "operator_name": operator_name},
        )
        response.raise_for_status()
        return response.json()


class NoVNCClient:
    def __init__(
        self,
        port: int = 16080,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        self._client = client or httpx.Client(
            base_url=f"http://127.0.0.1:{port}", timeout=10
        )

    def get(self, path: str) -> httpx.Response:
        return self._client.get(path)


class NoVNCWebSocketConnector:
    def __init__(
        self,
        port: int = 16080,
        *,
        connect: Callable = websockets.connect,
    ) -> None:
        self._base_url = f"ws://127.0.0.1:{port}"
        self._connect = connect

    def __call__(self, path: str, *, subprotocols: list[str] | None = None):
        return self._connect(
            f"{self._base_url}{path}", subprotocols=subprotocols
        )
