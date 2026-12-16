from datetime import date, datetime
import os
from secrets import compare_digest
from typing import Annotated, Callable, Literal
from zoneinfo import ZoneInfo
from uuid import UUID

import httpx
import logging
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import Field, StrictInt
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from uvicorn import Config, Server

logger = logging.getLogger(__name__)

from dzmm_bot.runtime.contracts import (
    InboundMessage,
    MessageReference,
    WorkerHeartbeat,
)
from dzmm_bot.runtime.settings import Settings
from dzmm_bot.ai.client import DeepSeekChatClient
from dzmm_bot.ai.impressions import AIImpressionOperation

from .api_models import (
    AcceptedResponse,
    AIClaimResponse,
    AIConversationMessageResponse,
    AIKnowledgeCardResponse,
    AIActivityFactResponse,
    AIPlayerImpressionResponse,
    AIMemoryClaimResponse,
    AIMemoryCompleteRequest,
    AIMemoryFailedRequest,
    AIImpressionCandidateResponse,
    AIImpressionEntryResponse,
    AICompleteRequest,
    AIFailedRequest,
    AIAssistantSettingsResponse,
    AIPlayerMemoryResponse,
    AIRankQuotaResponse,
    ActivityLevelRuleModel,
    ActivitySettingsResponse,
    AdminStatusResponse,
    ClaimRequest,
    CompleteWorkerCommandRequest,
    CompleteProfileImageUploadRequest,
    CommandDefinitionResponse,
    CommandTemplateResponse,
    CustomCommandRequest,
    UpdateCustomCommandRequest,
    DeleteCustomCommandRequest,
    CustomCommandImageUploadClaimResponse,
    CustomCommandImageUploadStatusResponse,
    CreateGroupChatRequest,
    CreateDepartmentRequest,
    CreateAIPlayerImpressionRequest,
    CreateItemRequest,
    UpdateItemRequest,
    CreateProfileImageUploadRequest,
    DailyJobsRequest,
    DirectChatSyncRequest,
    DirectInboundRoomsResponse,
    DeleteGroupChatRequest,
    FailedRequest,
    FailProfileImageUploadRequest,
    GameSettingsResponse,
    GroupChatResponse,
    GroupBanBeginRequest,
    GroupBanCompleteRequest,
    GroupBanExecutionResponse,
    GroupChatRuntimeResponse,
    GroupChatTargetResponse,
    IntegrationMatchRequest,
    IntegrationCoinRequest,
    IntegrationGameRoundRequest,
    PersonalProfileResponse,
    PlatformGenderSyncRequest,
    ProfileImageCleanupClaimResponse,
    ProfileImageUploadClaimResponse,
    ProfileImageUploadStatusResponse,
    PlatformNicknameRefreshClaimRequest,
    PlatformNicknameRefreshClaimResponse,
    PlatformNicknameRefreshQueueResponse,
    CompletePlatformNicknameRefreshRequest,
    ProfileSettingsResponse,
    PerformanceExtensionResponse,
    PerformanceAuditResponse,
    PerformanceResponse,
    PerformanceMessageResponse,
    PaginatedPerformanceMessagesResponse,
    PerformanceSettingsResponse,
    PerformanceTipResponse,
    RetryRequest,
    ReviewPerformanceExtensionRequest,
    ReviewPerformanceRequest,
    UpdatePerformanceSettingsRequest,
    HealthResponse,
    HeartbeatRequest,
    HeartbeatResponse,
    InboundRequest,
    InboundResponse,
    ManualLoginActorRequest,
    ManualLoginLeaseResponse,
    OutboundClaimResponse,
    OutboundRecallClaimResponse,
    NumberBombSettingsResponse,
    NeverHaveIEverSettingsResponse,
    KingGameSettingsResponse,
    TexasHoldemSettingsResponse as BaseTexasHoldemSettingsResponse,
    ClubGameEconomySettingResponse,
    ClubGameEconomySettingsResponse,
    DarkMarketSettingsResponse,
    DarkMarketRankLimitResponse,
    SetDarkMarketSettingsRequest,
    ReviewDarkMarketComplaintRequest,
    CompanyLotterySettingsResponse,
    SetCompanyLotterySettingsRequest,
    CompanyLotteryRoundSummaryResponse,
    CompanyLotteryLedgerEntryResponse,
    CompanyLotteryPrizeResponse,
    CompanyLotteryEmployeeTotalResponse,
    CompanyLotteryOverviewResponse,
    CompanyLotteryDrawResponse,
    CompanyLotteryPoolBalancesResponse,
    DrawCompanyLotteryRoundRequest,
    DepositCompanyLotteryPoolRequest,
    ShopAdminActivityResponse,
    ShopSceneClaimResponse,
    DarkMarketListingResponse,
    DarkMarketBidResponse,
    DarkMarketBalanceTransactionResponse,
    PaginatedDarkMarketListingsResponse,
    DarkMarketForceDelistResponse,
    RedPacketSettingsResponse,
    GameplayParticipantResponse,
    GameplaySummariesResponse as BaseGameplaySummariesResponse,
    GameplaySummaryResponse as BaseGameplaySummaryResponse,
    QueueCountsResponse,
    RecalledRequest,
    SentRequest,
    SetCommandEnabledRequest,
    SetCommandTemplateRequest,
    SetActivitySettingsRequest,
    SetNumberBombSettingsRequest,
    SetNeverHaveIEverSettingsRequest,
    SetKingGameSettingsRequest,
    SetTexasHoldemSettingsRequest as BaseSetTexasHoldemSettingsRequest,
    SetClubGameEconomySettingRequest,
    SetRedPacketSettingsRequest,
    SetAIAssistantSettingsRequest,
    SetAIKnowledgeCardRequest,
    UpdateAIPlayerImpressionRequest,
    SetGameSettingsRequest,
    SyncGroupChatRuntimeRequest,
    SetPersonalProfileRequest,
    SetProfileSettingsRequest,
    RandomEventSettingsResponse,
    SetRandomEventSettingsRequest,
    RandomEventSceneResponse,
    PaginatedRandomEventScenesResponse,
    PaginatedRandomEventSchedulesResponse,
    CreateRandomEventSceneRequest,
    CreateTodayRandomEventRequest,
    UpdateRandomEventSceneRequest,
    RandomEventPollCandidateResponse,
    RandomEventPollReportResponse,
    RandomEventVoteCloseRequest,
    RandomEventVoteResponse,
    RandomEventScheduleResponse,
    RandomEventDetailsResponse,
    RescheduleRandomEventRequest,
    HideAndSeekSettingsResponse,
    SetHideAndSeekSettingsRequest,
    BirthdaySettingsResponse,
    BirthdayGreetRequest,
    BirthdayGreetResponse,
    BirthdayMemberResponse,
    SetBirthdaySettingsRequest,
    DisciplineFineSettingsResponse,
    DisciplineFineRecordResponse,
    DisciplineFineRevokeResponse,
    PaginatedDisciplineFineRecordsResponse,
    SetDisciplineFineSettingsRequest,
    DepartmentAllowanceSettingsResponse,
    SetDepartmentAllowanceSettingsRequest,
    LiarDiceSettingsResponse,
    SetLiarDiceSettingsRequest,
    TruthTradeSettingsResponse,
    SetTruthTradeSettingsRequest,
    EstrusSettingsResponse,
    SetEstrusSettingsRequest,
    MemoryAssessmentSettingsResponse,
    SetMemoryAssessmentSettingsRequest,
    MemoryAssessmentLevelRuleModel,
    UndercoverRoleRuleModel,
    UndercoverSettingsResponse,
    SetUndercoverSettingsRequest,
    UndercoverSessionResponse,
    BlameGameDurationRuleModel,
    BlameGameSettingsResponse,
    SetBlameGameSettingsRequest,
    BlameIncidentCardResponse,
    PaginatedBlameIncidentCardsResponse,
    PaginatedBalanceTransactionsResponse,
    EmployeeGroupMessageResponse,
    PaginatedEmployeeGroupMessagesResponse,
    CreateBlameIncidentCardRequest,
    UpdateBlameIncidentCardRequest,
    BlameGameSessionResponse,
    BlameGamePlayerResponse,
    BlameGameIncidentResponse,
    BlameGameHolderResponse,
    BalanceTransactionResponse,
    HideAndSeekSceneResponse,
    PaginatedHideAndSeekScenesResponse,
    CreateHideAndSeekSceneRequest,
    UpdateHideAndSeekSceneRequest,
    ItemResponse,
    PaginatedItemsResponse,
    PaginatedDepartmentsResponse,
    PaginatedDepartmentRequestsResponse,
    PaginatedPromotionRequestsResponse,
    PaginatedUsersResponse,
    PromotionRequestResponse,
    DepartmentRequestResponse,
    RankResponse,
    DepartmentResponse,
    SetBoardMembershipRequest,
    UpdateDepartmentRequest,
    UpdateGroupChatRequest,
    UpdateRankRequest,
    UserProfileResponse,
    UserResponse,
    WorkerCommandRequest,
    WorkerCommandResponse,
)
from .database import create_session_factory
from .group_games import GROUP_GAME_TYPES
from .honors import (
    HonorBackfillRequest,
    HonorConfigRequest,
    HonorConflict,
    HonorCorrectionRequest,
    HonorGrantRequest,
    HonorRevokeRequest,
    HonorSettleRequest,
)
from .commands import GroupCommandHandler, is_reserved_command_name
from .api_models import SetCommandPushGroupsRequest
from .query_push import QUERY_PUSH_LABELS, set_query_push_groups
from .company_lottery import PrizeTier
from .operations_reports import build_operations_report
from .qq_bridge import QQBridge
from .repository import (
    ActivityLevelRule,
    CoreRepository,
    GroupChatConflict,
    GroupChatRuntimeUpdate,
    ManualLoginBusyError,
    ManualLoginLease,
    ManualLoginOwnerError,
    MemoryAssessmentLevelRule,
    UndercoverRoleRule,
    format_employee_number,
)
from .reply_templates import definitions_for_command, template_definition
from .performance import HttpCoverImageValidator
from .shop_management import ShopChangesConfirmRequest, ShopChangesPreviewRequest
from .schema import WorkerCommandRecord, WorkerInstanceRecord, beijing_now
from .service import CommandReply, CoreService
from .chess_api import chess_router
from .doudizhu_api import doudizhu_router
from .drawguess_api import drawguess_router
from .mistrealm_api import mistrealm_router
from .club_api import club_router
from .workstation import WorkstationLinks
from .gamefy import install_gamefy_routes
from .workstation_admin import install_workstation_admin_routes


def create_server(repository: CoreRepository, settings: Settings) -> Server:
    _ensure_primary_group(repository, settings.chat_url)
    config = Config(
        create_app(
            repository,
            settings.core_token,
            require_group_chat_bootstrap=True,
            chess_game_id=settings.chess_game_id,
            chess_game_url=settings.chess_game_url,
            chess_public_api_url=settings.chess_public_api_url,
            chess_test_chatroom_id=settings.chess_test_chatroom_id,
            doudizhu_game_id=settings.doudizhu_game_id,
            doudizhu_game_url=settings.doudizhu_game_url,
            doudizhu_public_api_url=settings.doudizhu_public_api_url,
            doudizhu_chatroom_id=settings.doudizhu_chatroom_id,
            mistrealm_enabled=settings.mistrealm_enabled,
            drawguess_game_id=settings.drawguess_game_id,
            drawguess_game_url=settings.drawguess_game_url,
            drawguess_public_api_url=settings.drawguess_public_api_url,
            drawguess_chatroom_id=settings.drawguess_chatroom_id,
            club_game_id=settings.club_game_id,
            club_game_url=settings.club_game_url,
            club_public_api_url=settings.club_public_api_url,
            club_chatroom_id=settings.club_chatroom_id,
            workstation_public_url=settings.workstation_public_url,
            workstation_game_url=settings.workstation_game_url,
            gamefy_game_id=settings.gamefy_game_id,
        ),
        host="127.0.0.1",
        port=settings.core_api_port,
    )
    return Server(config)


# Keep the brawl API extension local to the Texas routes' allowed module.
class TexasHoldemSettingsResponse(BaseTexasHoldemSettingsResponse):
    brawl_minimum_buy_in: int = 1
    brawl_maximum_buy_in: int = 100
    brawl_daily_start_limit: int = 1
    brawl_blind_increase_hands: int = 3
    deathmatch_maximum_buy_in: int = 100
    deathmatch_blind_increase_hands: int = 3
    deathmatch_daily_start_limit: int = 1
    brawl_max_hands: int = 20
    brawl_small_blind_percent: int = 5
    brawl_big_blind_percent: int = 10
    brawl_action_timeout_seconds: int = 60
    brawl_timeout_kick_threshold: int = 3
    brawl_exit_penalty_percent: int = 50



class SetTexasHoldemSettingsRequest(BaseSetTexasHoldemSettingsRequest):
    brawl_minimum_buy_in: StrictInt | None = Field(default=None, ge=1, le=99999)
    brawl_maximum_buy_in: StrictInt | None = Field(default=None, ge=1, le=99999)
    brawl_daily_start_limit: StrictInt | None = Field(default=None, ge=1, le=100)
    deathmatch_maximum_buy_in: StrictInt | None = Field(default=None, ge=1, le=99999)
    deathmatch_blind_increase_hands: StrictInt | None = Field(default=None, ge=1, le=100)
    brawl_blind_increase_hands: StrictInt | None = Field(default=None, ge=1, le=100)
    deathmatch_daily_start_limit: StrictInt | None = Field(default=None, ge=1, le=100)
    brawl_max_hands: StrictInt | None = Field(default=None, ge=0, le=100)
    brawl_small_blind_percent: StrictInt | None = Field(default=None, ge=1, le=99)
    brawl_big_blind_percent: StrictInt | None = Field(default=None, ge=2, le=100)
    brawl_action_timeout_seconds: StrictInt | None = Field(default=None, ge=10, le=3600)
    brawl_timeout_kick_threshold: StrictInt | None = Field(default=None, ge=0, le=10)
    brawl_exit_penalty_percent: StrictInt | None = Field(default=None, ge=0, le=100)



class GameplaySummaryResponse(BaseGameplaySummaryResponse):
    hand_number: int = 1
    forfeit_pool: int = 0
    brawl_max_hands: int = 20
    small_blind: int = 0
    big_blind: int = 0


class GameplaySummariesResponse(BaseGameplaySummariesResponse):
    items: list[GameplaySummaryResponse] = Field(default_factory=list)


def create_app_from_environment() -> FastAPI:
    settings = Settings.from_environment()
    estrus_text_client = None
    if settings.deepseek_api_key:
        estrus_text_client = DeepSeekChatClient(
            settings.deepseek_api_key,
            settings.deepseek_model,
            base_url=settings.deepseek_base_url,
        )
    repository = CoreRepository(
        create_session_factory(settings.database_url),
        preserve_long_group_messages=settings.bot_api_token is not None,
        estrus_text_client=estrus_text_client,
    )
    _ensure_primary_group(repository, settings.chat_url)
    return create_app(
        repository,
        settings.core_token,
        require_group_chat_bootstrap=True,
        chess_game_id=settings.chess_game_id,
        chess_token_audience=settings.chess_token_audience,
        chess_allow_uid=settings.chess_allow_uid,
        chess_game_url=settings.chess_game_url,
        chess_public_api_url=settings.chess_public_api_url,
        chess_test_chatroom_id=settings.chess_test_chatroom_id,
        doudizhu_game_id=settings.doudizhu_game_id,
        doudizhu_game_url=settings.doudizhu_game_url,
        doudizhu_public_api_url=settings.doudizhu_public_api_url,
        doudizhu_chatroom_id=settings.doudizhu_chatroom_id,
        mistrealm_enabled=settings.mistrealm_enabled,
        drawguess_game_id=settings.drawguess_game_id,
        drawguess_game_url=settings.drawguess_game_url,
        drawguess_public_api_url=settings.drawguess_public_api_url,
        drawguess_chatroom_id=settings.drawguess_chatroom_id,
        club_game_id=settings.club_game_id,
        club_game_url=settings.club_game_url,
        club_public_api_url=settings.club_public_api_url,
        club_chatroom_id=settings.club_chatroom_id,
        workstation_public_url=settings.workstation_public_url,
        workstation_game_url=settings.workstation_game_url,
        gamefy_game_id=settings.gamefy_game_id,
        qq_app_id=os.environ.get("DZMM_QQ_APP_ID"),
    )


def _estrus_settings_response(settings) -> EstrusSettingsResponse:
    return EstrusSettingsResponse(
        enabled=settings.enabled,
        climax_threshold=settings.climax_threshold,
        heat_p0=settings.heat_p0,
        heat_p1=settings.heat_p1,
        heat_p2=settings.heat_p2,
        coin_p0=settings.coin_p0,
        coin_p1=settings.coin_p1,
        coin_p2=settings.coin_p2,
        chop_cooldown_seconds=settings.chop_cooldown_seconds,
        chopper_rank_quotas=(
            dict(settings.chopper_rank_quotas)
            if settings.chopper_rank_quotas is not None
            else {}
        ),
        combo_chop_enabled=settings.combo_chop_enabled,
        g_spot_percent=settings.g_spot_percent,
        g_spot_heat_bonus=settings.g_spot_heat_bonus,
        heat_value_0=settings.heat_value_0,
        heat_value_1=settings.heat_value_1,
        heat_value_2=settings.heat_value_2,
        chopper_coin_p0=settings.chopper_coin_p0,
        chopper_coin_p1=settings.chopper_coin_p1,
        chopper_coin_p2=settings.chopper_coin_p2,
        coins_linked=settings.coins_linked,
        target_daily_limit=settings.target_daily_limit,
        chopper_fixed_coins=settings.chopper_fixed_coins,
        target_fixed_coins=settings.target_fixed_coins,
    )


def create_app(
    repository: CoreRepository,
    core_token: str,
    *,
    clock: Callable[[], datetime] = beijing_now,
    require_group_chat_bootstrap: bool = False,
    cover_image_validator=None,
    chess_game_id: str | None = None,
    chess_token_audience: str | None = None,
    chess_allow_uid: bool = False,
    chess_game_url: str | None = None,
    chess_public_api_url: str | None = None,
    chess_test_chatroom_id: str | None = None,
    doudizhu_game_id: str | None = None,
    doudizhu_game_url: str | None = None,
    doudizhu_public_api_url: str | None = None,
    doudizhu_chatroom_id: str | None = None,
    mistrealm_enabled: bool = False,
    drawguess_game_id: str | None = None,
    drawguess_game_url: str | None = None,
    drawguess_public_api_url: str | None = None,
    drawguess_chatroom_id: str | None = None,
    club_game_id: str | None = None,
    club_game_url: str | None = None,
    club_public_api_url: str | None = None,
    club_chatroom_id: str | None = None,
    workstation_public_url: str | None = None,
    workstation_game_url: str | None = None,
    gamefy_game_id: str | None = None,
    qq_app_id: str | None = None,
) -> FastAPI:
    app = FastAPI()
    workstation_links = WorkstationLinks(core_token, workstation_public_url, game_url=workstation_game_url)
    if chess_game_id or doudizhu_game_id or drawguess_game_id or mistrealm_enabled or club_game_id:
        app.add_middleware(
            CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
        )
    if chess_game_id:
        app.include_router(chess_router(repository, chess_token_audience or chess_game_id, clock, allow_uid=chess_allow_uid))
    if doudizhu_game_id:
        app.include_router(doudizhu_router(repository, clock))

        @app.middleware('http')
        async def doudizhu_no_cache(request, call_next):
            response = await call_next(request)
            if request.url.path.startswith('/api/doudizhu/'):
                response.headers['Cache-Control'] = 'no-store'
            return response
    if drawguess_game_id:
        app.include_router(drawguess_router(repository, clock))

        @app.middleware("http")
        async def drawguess_no_cache(request, call_next):
            response = await call_next(request)
            if request.url.path.startswith("/api/drawguess/"):
                response.headers["Cache-Control"] = "no-store"
            return response
    if mistrealm_enabled:
        app.include_router(mistrealm_router(repository, clock))

        @app.middleware("http")
        async def mistrealm_no_cache(request, call_next):
            response = await call_next(request)
            if request.url.path.startswith("/api/mistrealm/"):
                response.headers["Cache-Control"] = "no-store"
            return response
    if club_game_id:
        app.include_router(club_router(repository, clock))

        @app.middleware("http")
        async def club_no_cache(request, call_next):
            response = await call_next(request)
            if request.url.path.startswith("/api/club/"):
                response.headers["Cache-Control"] = "no-store"
            return response
    if cover_image_validator is None:
        cover_image_validator = HttpCoverImageValidator(httpx.Client(timeout=5))
    command_handler = GroupCommandHandler(
        repository, workstation_links=workstation_links, chess_game_id=chess_game_id,
        chess_game_url=chess_game_url, chess_public_api_url=chess_public_api_url,
        chess_test_chatroom_id=chess_test_chatroom_id,
        doudizhu_game_id=doudizhu_game_id, doudizhu_game_url=doudizhu_game_url,
        doudizhu_public_api_url=doudizhu_public_api_url, doudizhu_chatroom_id=doudizhu_chatroom_id,
        drawguess_game_id=drawguess_game_id, drawguess_game_url=drawguess_game_url,
        drawguess_public_api_url=drawguess_public_api_url, drawguess_chatroom_id=drawguess_chatroom_id,
        club_game_id=club_game_id, club_game_url=club_game_url,
        club_public_api_url=club_public_api_url, club_chatroom_id=club_chatroom_id,
    )
    def qq_command_text(message: InboundMessage) -> str:
        result = command_handler.handle(message)
        replies = result if isinstance(result, list) else [result]
        return "\n".join(
            reply if isinstance(reply, str) else reply.text
            for reply in replies
            if isinstance(reply, str) or (
                isinstance(reply, CommandReply)
                and reply.content_type == "text"
                and reply.destination_chatroom_id is None
                and not reply.force_group_destination
            )
        )

    bridge = QQBridge(repository, qq_app_id, core_token, clock, qq_command_text) if qq_app_id else None
    repository.qq_notice = None if bridge is None else bridge.queue_notice
    service = CoreService(repository, command_handler, cover_image_validator=cover_image_validator, qq_bridge=bridge)

    def authorize(x_core_token: Annotated[str | None, Header()] = None) -> None:
        if x_core_token is None or not compare_digest(x_core_token, core_token):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unauthorized")

    if bridge is not None:
        app.include_router(bridge.router(authorize, service.receive_inbound))
    install_gamefy_routes(app, repository, authorize, gamefy_game_id)
    install_workstation_admin_routes(app, repository, authorize, clock)
    from .newcomer_admin import install_newcomer_admin_routes
    install_newcomer_admin_routes(app, repository, authorize, clock)
    from .intimacy_integration import install_intimacy_integration
    install_intimacy_integration(app, repository, authorize, clock)
    from .star_disk_admin import install_star_disk_admin_routes
    install_star_disk_admin_routes(app, repository, authorize, clock)

    @app.get("/internal/workstations/{token}")
    def get_workstation(token: str, _: Annotated[None, Depends(authorize)]):
        user_id = workstation_links.user_id_for(token)
        workstation = None if user_id is None else repository.get_workstation(user_id)
        if workstation is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "工位链接无效或已失效，请在群里重新发送 /工位游戏。")
        return JSONResponse(
            {**workstation, "currency_name": repository.get_game_settings().currency_name},
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/internal/inbound", response_model=InboundResponse)
    def receive_inbound(
        request: InboundRequest, _: Annotated[None, Depends(authorize)]
    ) -> InboundResponse:
        reference = request.reference
        if reference is not None:
            # 引用凿未知账号时可观测：记录被引用消息的发送者平台 ID
            logger.info(
                "inbound reference: sender=%s ref_sender=%s ref_message=%s",
                request.sender_platform_id,
                reference.sender_platform_id,
                reference.message_id,
            )
        result = service.receive_inbound(
            InboundMessage(
                platform_message_id=request.platform_message_id,
                sender_platform_id=request.sender_platform_id,
                content=request.content,
                received_at=request.received_at,
                source_type=request.source_type,
                chatroom_id=request.chatroom_id,
                reference=None
                if reference is None
                else MessageReference(
                    message_id=reference.message_id,
                    sender_platform_id=reference.sender_platform_id,
                    content_type=reference.content_type,
                    image_url=reference.image_url,
                    alt=reference.alt,
                    width=reference.width,
                    height=reference.height,
                    blurhash=reference.blurhash,
                    text=reference.text,
                ),
                content_type=request.content_type,
                metadata=request.metadata,
                image_url=request.image_url,
                image_alt=request.image_alt,
                image_width=request.image_width,
                image_height=request.image_height,
            )
        )
        return InboundResponse(
            message_id=result.message_id, accepted=result.inserted
        )

    @app.get("/internal/group-chats", response_model=list[GroupChatResponse])
    def group_chats(
        _: Annotated[None, Depends(authorize)],
        include_deleted: bool = False,
    ) -> list[GroupChatResponse]:
        runtime = {
            item.group_chat_id: item
            for item in repository.group_chat_runtime_states()
        }
        return [
            _group_chat_response(group, runtime.get(group.id))
            for group in repository.list_group_chats(include_deleted)
        ]

    @app.post(
        "/internal/group-chats",
        response_model=GroupChatResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_group_chat(
        request: CreateGroupChatRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> GroupChatResponse:
        try:
            group = repository.create_group_chat(
                request.name,
                request.chat_url,
                request.listening_enabled,
                request.games_enabled,
                request.random_events_enabled,
                request.announcements_enabled,
                request.now,
                enabled_game_types=request.enabled_game_types,
                ban_operator_platform_ids=request.ban_operator_platform_ids,
                adult_shop_enabled=request.adult_shop_enabled,
                performances_enabled=request.performances_enabled,
                birthdays_enabled=request.birthdays_enabled,
            )
        except (ValueError, GroupChatConflict) as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        runtime = {
            item.group_chat_id: item
            for item in repository.group_chat_runtime_states()
        }.get(group.id)
        return _group_chat_response(group, runtime)

    @app.get(
        "/internal/group-chats/targets",
        response_model=list[GroupChatTargetResponse],
    )
    def group_chat_targets(
        _: Annotated[None, Depends(authorize)],
    ) -> list[GroupChatTargetResponse]:
        return [
            GroupChatTargetResponse(
                group_chat_id=target.group_chat_id,
                chatroom_id=target.chatroom_id,
                chat_url=target.chat_url,
            )
            for target in repository.enabled_group_targets()
        ]

    @app.post(
        "/internal/group-chats/{group_id}/add-bot",
        response_model=WorkerCommandResponse,
    )
    def add_bot_to_group_chat(
        group_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> WorkerCommandResponse:
        try:
            command = repository.enqueue_group_chat_bot_add(group_id)
        except LookupError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error))
        except ValueError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        return _worker_command_response(command)

    @app.post("/internal/group-chats/runtime", response_model=AcceptedResponse)
    def sync_group_chat_runtime(
        request: SyncGroupChatRuntimeRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        try:
            repository.record_group_chat_runtime(
                request.worker_id,
                tuple(
                    GroupChatRuntimeUpdate(
                        group_chat_id=item.group_chat_id,
                        connection_state=item.connection_state,
                        last_connected_at=item.last_connected_at,
                        last_inbound_at=item.last_inbound_at,
                        last_outbound_at=item.last_outbound_at,
                        last_error_summary=item.last_error_summary,
                    )
                    for item in request.statuses
                ),
                request.now,
            )
        except LookupError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error))
        return AcceptedResponse(accepted=True)

    @app.patch(
        "/internal/group-chats/{group_id}", response_model=GroupChatResponse
    )
    def update_group_chat(
        group_id: UUID,
        request: UpdateGroupChatRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> GroupChatResponse:
        try:
            group = repository.update_group_chat(
                group_id,
                name=request.name,
                chat_url=request.chat_url,
                listening_enabled=request.listening_enabled,
                games_enabled=request.games_enabled,
                enabled_game_types=request.enabled_game_types,
                ban_operator_platform_ids=request.ban_operator_platform_ids,
                random_events_enabled=request.random_events_enabled,
                announcements_enabled=request.announcements_enabled,
                adult_shop_enabled=request.adult_shop_enabled,
                performances_enabled=request.performances_enabled,
                birthdays_enabled=request.birthdays_enabled,
                now=request.now,
            )
        except LookupError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error))
        except (ValueError, GroupChatConflict) as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        runtime = {
            item.group_chat_id: item
            for item in repository.group_chat_runtime_states()
        }.get(group.id)
        return _group_chat_response(group, runtime)

    @app.get(
        "/internal/game/performances/settings",
        response_model=PerformanceSettingsResponse,
    )
    def performance_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> PerformanceSettingsResponse:
        current = repository.get_performance_settings()
        return PerformanceSettingsResponse(
            maximum_duration_minutes=current.maximum_duration_minutes,
            version=current.version,
        )

    @app.patch(
        "/internal/game/performances/settings",
        response_model=PerformanceSettingsResponse,
    )
    def update_performance_settings(
        request: UpdatePerformanceSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> PerformanceSettingsResponse:
        current = repository.update_performance_settings(
            request.maximum_duration_minutes
        )
        return PerformanceSettingsResponse(
            maximum_duration_minutes=current.maximum_duration_minutes,
            version=current.version,
        )

    @app.get(
        "/internal/game/performances", response_model=list[PerformanceResponse]
    )
    def list_performances(
        _: Annotated[None, Depends(authorize)], state: str | None = None
    ) -> list[PerformanceResponse]:
        return [
            _performance_response(view)
            for view in repository.list_performances(state)
        ]

    @app.get(
        "/internal/game/performances/{performance_id}",
        response_model=PerformanceResponse,
    )
    def performance_detail(
        performance_id: UUID, _: Annotated[None, Depends(authorize)]
    ) -> PerformanceResponse:
        view = repository.performance_details(performance_id)
        if view is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "performance_not_found")
        return _performance_response(view)

    @app.get(
        "/internal/game/performances/{performance_id}/messages",
        response_model=PaginatedPerformanceMessagesResponse,
    )
    def performance_messages(
        performance_id: UUID,
        _: Annotated[None, Depends(authorize)],
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> PaginatedPerformanceMessagesResponse:
        history = repository.list_performance_messages_page(
            performance_id, page=page, page_size=page_size
        )
        if history is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "performance_not_found")
        return PaginatedPerformanceMessagesResponse(
            reservation_id=history.reservation_id,
            title=history.title,
            started_at=history.started_at,
            ended_at=history.ended_at,
            items=[
                PerformanceMessageResponse(
                    id=item.id,
                    display_name=item.display_name,
                    employee_number=item.employee_number,
                    content=item.content,
                    content_type=item.content_type,
                    image_url=item.image_url,
                    image_alt=item.image_alt,
                    image_width=item.image_width,
                    image_height=item.image_height,
                    created_at=item.created_at,
                )
                for item in history.items
            ],
            page=history.page,
            page_size=history.page_size,
            total=history.total,
            pages=history.pages,
        )

    @app.post(
        "/internal/game/performances/{performance_id}/approve",
        response_model=PerformanceResponse,
    )
    def approve_performance(
        performance_id: UUID,
        request: ReviewPerformanceRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> PerformanceResponse:
        try:
            view = repository.review_performance(
                performance_id, True, request.actor, request.now
            )
        except LookupError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error))
        except ValueError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        return _performance_response(view)

    @app.post(
        "/internal/game/performances/{performance_id}/reject",
        response_model=PerformanceResponse,
    )
    def reject_performance(
        performance_id: UUID,
        request: ReviewPerformanceRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> PerformanceResponse:
        try:
            view = repository.review_performance(
                performance_id, False, request.actor, request.now, request.reason
            )
        except LookupError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error))
        except ValueError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        return _performance_response(view)

    @app.post(
        "/internal/game/performances/{performance_id}/cancel",
        response_model=PerformanceResponse,
    )
    def cancel_performance(
        performance_id: UUID,
        request: ReviewPerformanceRequest,
        _: Annotated[None, Depends(authorize)],
        force: bool = False,
    ) -> PerformanceResponse:
        try:
            view = repository.cancel_performance_by_admin(
                performance_id,
                request.actor,
                request.reason or "",
                request.now,
                force=force,
            )
        except LookupError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error))
        except PermissionError as error:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(error))
        except ValueError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        return _performance_response(view)

    @app.post(
        "/internal/game/performance-extensions/{request_id}/approve",
        response_model=PerformanceResponse,
    )
    def approve_performance_extension(
        request_id: UUID,
        request: ReviewPerformanceExtensionRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> PerformanceResponse:
        try:
            result = repository.review_performance_postponement(
                request_id,
                True,
                request.actor,
                request.now,
                allow_post_preview=request.allow_post_preview,
            )
        except LookupError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error))
        except PermissionError as error:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(error))
        except ValueError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        if result.reservation is None:
            raise HTTPException(status.HTTP_409_CONFLICT, result.status)
        return _performance_response(result.reservation)

    @app.post(
        "/internal/game/performance-extensions/{request_id}/reject",
        response_model=PerformanceResponse,
    )
    def reject_performance_extension(
        request_id: UUID,
        request: ReviewPerformanceExtensionRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> PerformanceResponse:
        try:
            result = repository.review_performance_postponement(
                request_id,
                False,
                request.actor,
                request.now,
                request.reason,
                allow_post_preview=request.allow_post_preview,
            )
        except LookupError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error))
        except PermissionError as error:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(error))
        except ValueError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        if result.reservation is None:
            raise HTTPException(status.HTTP_409_CONFLICT, result.status)
        return _performance_response(result.reservation)

    @app.delete(
        "/internal/group-chats/{group_id}", response_model=GroupChatResponse
    )
    def delete_group_chat(
        group_id: UUID,
        request: DeleteGroupChatRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> GroupChatResponse:
        try:
            group = repository.soft_delete_group_chat(group_id, request.now)
        except LookupError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error))
        except GroupChatConflict as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        runtime = {
            item.group_chat_id: item
            for item in repository.group_chat_runtime_states()
        }.get(group.id)
        return _group_chat_response(group, runtime)

    @app.post("/internal/direct-chats/sync", response_model=AcceptedResponse)
    def sync_direct_chats(
        request: DirectChatSyncRequest, _: Annotated[None, Depends(authorize)]
    ) -> AcceptedResponse:
        repository.upsert_direct_chats(
            [(room.platform_user_id, room.chatroom_id) for room in request.rooms],
            request.now,
        )
        return AcceptedResponse(accepted=True)

    @app.post(
        "/internal/users/platform-gender-sync",
        response_model=AcceptedResponse,
    )
    def sync_platform_genders(
        request: PlatformGenderSyncRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        repository.sync_platform_genders(request.genders)
        return AcceptedResponse(accepted=True)

    @app.get(
        "/internal/direct-inbound/rooms",
        response_model=DirectInboundRoomsResponse,
    )
    def direct_inbound_rooms(
        _: Annotated[None, Depends(authorize)],
    ) -> DirectInboundRoomsResponse:
        return DirectInboundRoomsResponse(
            chatroom_ids=list(repository.direct_inbound_chatroom_ids(clock()))
        )

    @app.post(
        "/internal/outbound/claim",
        response_model=OutboundClaimResponse | None,
    )
    def claim_outbound(
        request: ClaimRequest, _: Annotated[None, Depends(authorize)]
    ) -> OutboundClaimResponse | None:
        record = repository.claim_outbound(
            request.worker_id,
            request.now,
            request.lease_seconds,
            tuple(request.excluded_delivery_keys),
            request.required_delivery_key,
        )
        if record is None:
            return None
        is_dark_market_list, sender_name = (
            repository.dark_market_list_outbound_context(record.id)
        )
        return OutboundClaimResponse(
            id=record.id,
            inbound_message_id=record.inbound_message_id,
            group_chat_id=record.group_chat_id,
            text=record.text,
            content_type=record.content_type,
            image_url=record.image_url,
            image_alt=record.image_alt,
            lease_token=record.lease_token,
            lease_expires_at=record.lease_expires_at,
            attempt_count=record.attempt_count,
            destination_chatroom_id=record.destination_chatroom_id,
            delivery_key=record.delivery_key,
            delivery_kind=record.delivery_kind,
            reference_message_id=record.reference_message_id,
            reference_sender_platform_id=record.reference_sender_platform_id,
            reference_content_type=record.reference_content_type,
            reference_text=record.reference_text,
            recall_after_seconds=record.recall_after_seconds,
            is_dark_market_list=is_dark_market_list,
            dark_market_list_query_sender_name=sender_name,
        )

    @app.post(
        "/internal/outbound/{message_id}/sent", response_model=AcceptedResponse
    )
    def confirm_sent(
        message_id: UUID,
        request: SentRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        accepted = repository.confirm_sent(
            message_id,
            request.worker_id,
            request.lease_token,
            request.platform_sent_id,
            request.now,
        )
        return AcceptedResponse(accepted=accepted)

    @app.post(
        "/internal/profile-image-uploads/claim",
        response_model=ProfileImageUploadClaimResponse | None,
    )
    def claim_profile_image_upload(
        request: ClaimRequest, _: Annotated[None, Depends(authorize)]
    ) -> ProfileImageUploadClaimResponse | None:
        claim = repository.claim_profile_image_upload(
            request.worker_id, request.now, request.lease_seconds
        )
        if claim is None:
            return None
        return ProfileImageUploadClaimResponse(
            id=claim.id,
            temp_path=claim.temp_path,
            original_filename=claim.original_filename,
            mime_type=claim.mime_type,
            expected_profile_version=claim.expected_profile_version,
            lease_token=claim.lease_token,
            attempt_count=claim.attempt_count,
        )

    @app.post(
        "/internal/platform-nickname-refreshes/claim",
        response_model=PlatformNicknameRefreshClaimResponse | None,
    )
    def claim_platform_nickname_refresh(
        request: PlatformNicknameRefreshClaimRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> PlatformNicknameRefreshClaimResponse | None:
        claim = repository.claim_platform_nickname_refresh(request.now)
        if claim is None:
            return None
        return PlatformNicknameRefreshClaimResponse(
            platform_id=claim.platform_id, chatroom_id=claim.chatroom_id
        )

    @app.post(
        "/internal/platform-nickname-refreshes/{platform_id}/completed",
        response_model=AcceptedResponse,
    )
    def complete_platform_nickname_refresh(
        platform_id: str,
        request: CompletePlatformNicknameRefreshRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(
            accepted=repository.complete_platform_nickname_refresh(
                platform_id, request.nickname, request.now
            )
        )

    @app.post(
        "/internal/game/users/{platform_id}/profile-image-uploads",
        response_model=ProfileImageUploadStatusResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_profile_image_upload(
        platform_id: str,
        request: CreateProfileImageUploadRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> ProfileImageUploadStatusResponse:
        try:
            record = repository.create_profile_image_upload(
                platform_id,
                request.temp_path,
                request.original_filename,
                request.mime_type,
                request.now,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return ProfileImageUploadStatusResponse(
            id=record.id,
            platform_id=platform_id,
            status=record.status,
            result_url=record.result_url,
            failure_summary=record.failure_summary,
            expected_profile_version=record.expected_profile_version,
        )

    @app.get(
        "/internal/profile-image-uploads/{task_id}",
        response_model=ProfileImageUploadStatusResponse,
    )
    def profile_image_upload_status(
        task_id: UUID, _: Annotated[None, Depends(authorize)]
    ) -> ProfileImageUploadStatusResponse:
        record = repository.get_profile_image_upload(task_id)
        if record is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "upload not found")
        user = repository.find_user_by_id(record.user_id)
        if user is None:
            raise RuntimeError("upload user disappeared")
        return ProfileImageUploadStatusResponse(
            id=record.id,
            platform_id=user.platform_id,
            status=record.status,
            result_url=record.result_url,
            failure_summary=record.failure_summary,
            expected_profile_version=record.expected_profile_version,
        )

    @app.post(
        "/internal/profile-image-uploads/{task_id}/completed",
        response_model=AcceptedResponse,
    )
    def complete_profile_image_upload(
        task_id: UUID,
        request: CompleteProfileImageUploadRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(accepted=repository.complete_profile_image_upload(
            task_id, request.worker_id, request.lease_token,
            request.result_url, request.now,
        ))

    @app.post(
        "/internal/profile-image-uploads/{task_id}/failed",
        response_model=AcceptedResponse,
    )
    def fail_profile_image_upload(
        task_id: UUID,
        request: FailProfileImageUploadRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(accepted=repository.fail_profile_image_upload(
            task_id, request.worker_id, request.lease_token,
            request.failure_summary, request.now,
        ))

    @app.post(
        "/internal/profile-image-cleanups/claim",
        response_model=ProfileImageCleanupClaimResponse | None,
    )
    def claim_profile_image_cleanup(
        request: ClaimRequest, _: Annotated[None, Depends(authorize)]
    ) -> ProfileImageCleanupClaimResponse | None:
        claim = repository.claim_profile_image_cleanup(
            request.worker_id, request.now, request.lease_seconds
        )
        if claim is None:
            return None
        return ProfileImageCleanupClaimResponse(
            id=claim.id, temp_path=claim.temp_path, lease_token=claim.lease_token
        )

    @app.post(
        "/internal/profile-image-cleanups/{task_id}/completed",
        response_model=AcceptedResponse,
    )
    def complete_profile_image_cleanup(
        task_id: UUID,
        request: RecalledRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(accepted=repository.complete_profile_image_cleanup(
            task_id, request.worker_id, request.lease_token, request.now
        ))

    @app.post(
        "/internal/game/custom-command-images",
        response_model=CustomCommandImageUploadStatusResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_custom_command_image_upload(
        request: CreateProfileImageUploadRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> CustomCommandImageUploadStatusResponse:
        record = repository.create_custom_command_image_upload(
            request.temp_path, request.original_filename, request.mime_type, request.now,
        )
        return CustomCommandImageUploadStatusResponse(
            id=record.id, status=record.status,
            result_url=record.result_url, failure_summary=record.failure_summary,
        )

    @app.get(
        "/internal/custom-command-images/{task_id}",
        response_model=CustomCommandImageUploadStatusResponse,
    )
    def custom_command_image_upload_status(
        task_id: UUID, _: Annotated[None, Depends(authorize)],
    ) -> CustomCommandImageUploadStatusResponse:
        record = repository.get_custom_command_image_upload(task_id)
        if record is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "upload not found")
        return CustomCommandImageUploadStatusResponse(
            id=record.id, status=record.status,
            result_url=record.result_url, failure_summary=record.failure_summary,
        )

    @app.post(
        "/internal/custom-command-images/claim",
        response_model=CustomCommandImageUploadClaimResponse | None,
    )
    def claim_custom_command_image_upload(
        request: ClaimRequest, _: Annotated[None, Depends(authorize)],
    ) -> CustomCommandImageUploadClaimResponse | None:
        record = repository.claim_custom_command_image_upload(
            request.worker_id, request.now, request.lease_seconds,
        )
        if record is None:
            return None
        return CustomCommandImageUploadClaimResponse(
            id=record.id, temp_path=record.temp_path,
            original_filename=record.original_filename, mime_type=record.mime_type,
            lease_token=record.lease_token, attempt_count=record.attempt_count,
        )

    @app.post(
        "/internal/custom-command-images/{task_id}/completed",
        response_model=AcceptedResponse,
    )
    def complete_custom_command_image_upload(
        task_id: UUID, request: CompleteProfileImageUploadRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(accepted=repository.complete_custom_command_image_upload(
            task_id, request.worker_id, request.lease_token, request.result_url, request.now,
        ))

    @app.post(
        "/internal/custom-command-images/{task_id}/failed",
        response_model=AcceptedResponse,
    )
    def fail_custom_command_image_upload(
        task_id: UUID, request: FailProfileImageUploadRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(accepted=repository.fail_custom_command_image_upload(
            task_id, request.worker_id, request.lease_token, request.failure_summary, request.now,
        ))

    @app.post(
        "/internal/custom-command-image-cleanups/claim",
        response_model=ProfileImageCleanupClaimResponse | None,
    )
    def claim_custom_command_image_cleanup(
        request: ClaimRequest, _: Annotated[None, Depends(authorize)],
    ) -> ProfileImageCleanupClaimResponse | None:
        record = repository.claim_custom_command_image_cleanup(
            request.worker_id, request.now, request.lease_seconds,
        )
        if record is None:
            return None
        return ProfileImageCleanupClaimResponse(
            id=record.id, temp_path=record.temp_path, lease_token=record.lease_token,
        )

    @app.post(
        "/internal/custom-command-image-cleanups/{task_id}/completed",
        response_model=AcceptedResponse,
    )
    def complete_custom_command_image_cleanup(
        task_id: UUID, request: RecalledRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(accepted=repository.complete_custom_command_image_cleanup(
            task_id, request.worker_id, request.lease_token, request.now,
        ))

    @app.post(
        "/internal/outbound/{message_id}/failed", response_model=AcceptedResponse
    )
    def mark_outbound_failed(
        message_id: UUID,
        request: FailedRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        accepted = repository.mark_outbound_failed(
            message_id,
            request.worker_id,
            request.lease_token,
            request.now,
        )
        return AcceptedResponse(accepted=accepted)

    @app.post(
        "/internal/outbound/{message_id}/retry", response_model=AcceptedResponse
    )
    def release_outbound(
        message_id: UUID,
        request: RetryRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        accepted = repository.release_outbound(
            message_id,
            request.worker_id,
            request.lease_token,
            request.now,
            request.retry_delay_seconds,
        )
        return AcceptedResponse(accepted=accepted)

    @app.post(
        "/internal/outbound/recall/claim",
        response_model=OutboundRecallClaimResponse | None,
    )
    def claim_outbound_recall(
        request: ClaimRequest, _: Annotated[None, Depends(authorize)]
    ) -> OutboundRecallClaimResponse | None:
        record = repository.claim_outbound_recall(
            request.worker_id, request.now, request.lease_seconds
        )
        if record is None:
            return None
        if record.platform_sent_id is None:
            raise RuntimeError("待撤回消息缺少平台消息 ID")
        return OutboundRecallClaimResponse(
            id=record.id,
            platform_sent_id=record.platform_sent_id,
            lease_token=record.recall_lease_token,
            lease_expires_at=record.recall_lease_expires_at,
            attempt_count=record.recall_attempt_count,
            destination_chatroom_id=record.destination_chatroom_id,
        )

    @app.post(
        "/internal/outbound/{message_id}/recalled", response_model=AcceptedResponse
    )
    def confirm_outbound_recalled(
        message_id: UUID,
        request: RecalledRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        accepted = repository.confirm_outbound_recalled(
            message_id, request.worker_id, request.lease_token, request.now
        )
        return AcceptedResponse(accepted=accepted)

    @app.post(
        "/internal/outbound/{message_id}/recall-failed",
        response_model=AcceptedResponse,
    )
    def fail_outbound_recall(
        message_id: UUID,
        request: RecalledRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        accepted = repository.fail_outbound_recall(
            message_id, request.worker_id, request.lease_token, request.now
        )
        return AcceptedResponse(accepted=accepted)

    @app.post("/internal/heartbeat", response_model=HeartbeatResponse)
    def record_heartbeat(
        request: HeartbeatRequest, _: Annotated[None, Depends(authorize)]
    ) -> HeartbeatResponse:
        record = repository.record_worker_heartbeat(
            WorkerHeartbeat(
                request.worker_id,
                request.login_state,
                request.recorded_at,
                listening=request.listening,
                account_display_name=request.account_display_name,
                bot_delivery_state=request.bot_delivery_state,
                bot_delivery_error=request.bot_delivery_error,
            )
        )
        return _heartbeat_response(record)

    @app.get("/internal/login-state", response_model=HeartbeatResponse | None)
    def login_state(
        _: Annotated[None, Depends(authorize)],
    ) -> HeartbeatResponse | None:
        record = _latest_heartbeat(repository)
        return None if record is None else _heartbeat_response(record)

    @app.get("/internal/status", response_model=AdminStatusResponse)
    def admin_status(
        _: Annotated[None, Depends(authorize)],
    ) -> AdminStatusResponse:
        record = _latest_heartbeat(repository)
        return AdminStatusResponse(
            state="unknown" if record is None else record.login_state,
            last_heartbeat=None if record is None else record.recorded_at,
            listening=None if record is None else record.listening,
            listening_desired=None if record is None else record.listening_desired,
            bot_delivery_state=(
                "unknown" if record is None else record.bot_delivery_state
            ),
            bot_delivery_error=None if record is None else record.bot_delivery_error,
            queue_counts=QueueCountsResponse(**repository.queue_counts()),
        )

    @app.get("/internal/reports/operations")
    def operations_report(
        _: Annotated[None, Depends(authorize)],
        days: Literal["7", "30"] = "30",
        group_chat_id: UUID | None = None,
    ) -> dict:
        with repository._session() as session:
            report = build_operations_report(session, clock(), int(days), group_chat_id)
        if report is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "group chat not found")
        return report

    @app.get(
        "/internal/game/commands", response_model=list[CommandDefinitionResponse]
    )
    def game_commands(
        _: Annotated[None, Depends(authorize)],
    ) -> list[CommandDefinitionResponse]:
        return [
            CommandDefinitionResponse(
                command=record.command,
                description=record.description,
                enabled=record.enabled,
                is_custom=record.is_custom,
                reply_type=record.reply_type,
                reply_value=record.reply_value,
                push_group_ids=record.push_group_ids,
                push_routing_supported=record.command in QUERY_PUSH_LABELS,
                templates=[
                    _template_response(
                        definition,
                        repository.get_reply_template(
                            definition.command, definition.scenario
                        ),
                    )
                    for definition in definitions_for_command(record.command)
                ],
            )
            for record in repository.list_command_definitions()
        ]

    @app.patch("/internal/game/command-push-groups")
    def set_game_command_push_groups(
        request: SetCommandPushGroupsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> dict:
        try:
            return set_query_push_groups(repository, request.command, request.push_group_ids)
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    @app.post(
        "/internal/game/custom-commands",
        response_model=CommandDefinitionResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_custom_command(
        request: CustomCommandRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> CommandDefinitionResponse:
        if is_reserved_command_name(request.command):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "指令名称已被占用")
        try:
            record = repository.create_custom_command(**request.model_dump())
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error))
        return CommandDefinitionResponse(
            command=record.command, description=record.description,
            enabled=record.enabled, templates=[], is_custom=True,
            reply_type=record.reply_type, reply_value=record.reply_value,
        )

    @app.put(
        "/internal/game/custom-commands", response_model=CommandDefinitionResponse
    )
    def update_custom_command(
        request: UpdateCustomCommandRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> CommandDefinitionResponse:
        if not any(
            row.command == request.old_command and row.is_custom
            for row in repository.list_command_definitions()
        ):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown custom command")
        if is_reserved_command_name(request.command):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "指令名称已被占用")
        try:
            record = repository.update_custom_command(**request.model_dump())
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error))
        return CommandDefinitionResponse(
            command=record.command, description=record.description,
            enabled=record.enabled, templates=[], is_custom=True,
            reply_type=record.reply_type, reply_value=record.reply_value,
        )

    @app.delete("/internal/game/custom-commands")
    def delete_custom_command(
        request: DeleteCustomCommandRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> dict:
        if not repository.delete_custom_command(request.old_command):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown custom command")
        return {"deleted": True}

    @app.patch(
        "/internal/game/commands", response_model=CommandDefinitionResponse
    )
    def set_game_command_enabled(
        request: SetCommandEnabledRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> CommandDefinitionResponse:
        if not repository.set_command_enabled(request.command, request.enabled):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown command")
        record = next(
            record
            for record in repository.list_command_definitions()
            if record.command == request.command
        )
        return CommandDefinitionResponse(
            command=record.command,
            description=record.description,
            enabled=record.enabled,
            is_custom=record.is_custom,
            reply_type=record.reply_type,
            reply_value=record.reply_value,
            push_group_ids=record.push_group_ids,
            push_routing_supported=record.command in QUERY_PUSH_LABELS,
            templates=[
                _template_response(
                    definition,
                    repository.get_reply_template(
                        definition.command, definition.scenario
                    ),
                )
                for definition in definitions_for_command(record.command)
            ],
        )

    @app.patch(
        "/internal/game/command-templates", response_model=CommandTemplateResponse
    )
    def set_game_command_template(
        request: SetCommandTemplateRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> CommandTemplateResponse:
        try:
            record = repository.set_reply_template(
                request.command, request.scenario, request.template
            )
            definition = template_definition(request.command, request.scenario)
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _template_response(definition, record)

    @app.get("/internal/game/ranks", response_model=list[RankResponse])
    def game_ranks(
        _: Annotated[None, Depends(authorize)],
    ) -> list[RankResponse]:
        return [_rank_response(rank) for rank in repository.list_ranks()]

    @app.patch("/internal/game/ranks/{rank_id}", response_model=RankResponse)
    def update_game_rank(
        rank_id: UUID,
        request: UpdateRankRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> RankResponse:
        try:
            rank = repository.update_rank(rank_id, **request.model_dump())
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        if rank is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "rank not found")
        return _rank_response(rank)

    @app.get(
        "/internal/game/departments", response_model=PaginatedDepartmentsResponse
    )
    def game_departments(
        _: Annotated[None, Depends(authorize)],
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ) -> PaginatedDepartmentsResponse:
        departments, total = repository.list_departments_page(page, page_size)
        return PaginatedDepartmentsResponse(
            items=[_department_response(department) for department in departments],
            page=page,
            page_size=page_size,
            total=total,
            pages=(total + page_size - 1) // page_size,
        )

    @app.post(
        "/internal/game/departments",
        response_model=DepartmentResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_game_department(
        request: CreateDepartmentRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> DepartmentResponse:
        try:
            department = repository.create_department(
                request.name,
                request.description,
                allowance_kind=request.allowance_kind,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _department_response(department)

    @app.put(
        "/internal/game/departments/{department_id}", response_model=DepartmentResponse
    )
    def update_game_department(
        department_id: UUID,
        request: UpdateDepartmentRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> DepartmentResponse:
        try:
            department = repository.update_department(
                department_id, **request.model_dump()
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        if department is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "department not found")
        return _department_response(department)

    @app.delete(
        "/internal/game/departments/{department_id}", response_model=AcceptedResponse
    )
    def delete_game_department(
        department_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        try:
            deleted = repository.delete_department(department_id)
        except ValueError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        if not deleted:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "department not found")
        return AcceptedResponse(accepted=True)

    @app.get(
        "/internal/game/promotions",
        response_model=PaginatedPromotionRequestsResponse,
    )
    def game_promotions(
        _: Annotated[None, Depends(authorize)],
        state: str | None = Query(None, pattern="^(pending|approved|rejected|expired)$"),
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ) -> PaginatedPromotionRequestsResponse:
        records, total = repository.list_promotion_requests_page(
            state, page, page_size, clock()
        )
        return PaginatedPromotionRequestsResponse(
            items=[_promotion_request_response(record) for record in records],
            page=page,
            page_size=page_size,
            total=total,
            pages=(total + page_size - 1) // page_size,
        )

    @app.get(
        "/internal/game/department-requests",
        response_model=PaginatedDepartmentRequestsResponse,
    )
    def game_department_requests(
        _: Annotated[None, Depends(authorize)],
        state: str | None = Query(None, pattern="^(pending|approved|rejected|expired)$"),
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ) -> PaginatedDepartmentRequestsResponse:
        records, total = repository.list_department_requests_page(
            state, page, page_size, clock()
        )
        return PaginatedDepartmentRequestsResponse(
            items=[_department_request_response(record) for record in records],
            page=page,
            page_size=page_size,
            total=total,
            pages=(total + page_size - 1) // page_size,
        )

    @app.post(
        "/internal/game/users/{platform_id}/board-membership",
        response_model=UserProfileResponse,
    )
    def set_board_membership(
        platform_id: str,
        request: SetBoardMembershipRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> UserProfileResponse:
        profile = repository.set_board_membership(platform_id, request.member)
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
        return _user_profile_response(profile)

    @app.get(
        "/internal/game/users/{platform_id}/balance-transactions",
        response_model=PaginatedBalanceTransactionsResponse,
    )
    def balance_transactions(
        platform_id: str,
        _: Annotated[None, Depends(authorize)],
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ) -> PaginatedBalanceTransactionsResponse:
        ledger = repository.list_balance_transactions_page(platform_id, page, page_size)
        if ledger is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
        return PaginatedBalanceTransactionsResponse(
            platform_id=ledger.platform_id,
            display_name=ledger.display_name,
            current_balance=ledger.current_balance,
            items=[
                BalanceTransactionResponse(
                    id=item.id,
                    amount=item.amount,
                    source=item.source,
                    source_label=item.source_label,
                    occurred_at=item.occurred_at,
                    balance_after=item.balance_after,
                )
                for item in ledger.items
            ],
            page=page,
            page_size=page_size,
            total=ledger.total,
            pages=(ledger.total + page_size - 1) // page_size,
        )

    @app.get("/internal/game/users", response_model=PaginatedUsersResponse)
    def game_users(
        _: Annotated[None, Depends(authorize)],
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        query: str = Query("", max_length=128),
        platform_ids: list[str] | None = Query(None, max_length=100),
    ) -> PaginatedUsersResponse:
        now = clock()
        records, total = repository.list_users_page(page, page_size, query, platform_ids, now=now)
        return PaginatedUsersResponse(
            items=[
                _user_response(repository.get_user_profile(record.platform_id),
                               repository.get_equipped_honor(record.platform_id, now))
                for record in records
            ],
            page=page,
            page_size=page_size,
            total=total,
            pages=(total + page_size - 1) // page_size,
        )

    @app.post(
        "/internal/game/users/platform-nickname-refreshes",
        response_model=PlatformNicknameRefreshQueueResponse,
    )
    def request_platform_nickname_refresh_all(
        _: Annotated[None, Depends(authorize)],
    ) -> PlatformNicknameRefreshQueueResponse:
        return PlatformNicknameRefreshQueueResponse(
            queued=repository.request_platform_nickname_refresh_all()
        )

    @app.get(
        "/internal/game/users/{platform_id}/group-messages",
        response_model=PaginatedEmployeeGroupMessagesResponse,
    )
    def employee_group_messages(
        platform_id: str,
        _: Annotated[None, Depends(authorize)],
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        group_chat_id: UUID | None = Query(None),
    ) -> PaginatedEmployeeGroupMessagesResponse:
        history = repository.list_employee_group_messages_page(
            platform_id, page, page_size, group_chat_id
        )
        if history is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
        return PaginatedEmployeeGroupMessagesResponse(
            platform_id=history.platform_id,
            display_name=history.display_name,
            items=[
                EmployeeGroupMessageResponse(
                    id=item.id,
                    group_chat_id=item.group_chat_id,
                    group_name=item.group_name,
                    content=item.content,
                    received_at=item.received_at,
                )
                for item in history.items
            ],
            page=page,
            page_size=page_size,
            total=history.total,
            pages=(history.total + page_size - 1) // page_size,
        )

    def honor_call(operation):
        try:
            return operation()
        except HonorConflict as error:
            raise HTTPException(409, str(error)) from error
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/internal/game/honors/config")
    def honor_config(_: Annotated[None, Depends(authorize)]) -> dict:
        return repository.get_honor_config(clock())

    @app.patch("/internal/game/honors/config")
    def update_honor_config(request: HonorConfigRequest, _: Annotated[None, Depends(authorize)]) -> dict:
        return honor_call(lambda: repository.update_honor_config(request.model_dump(exclude={"actor"}), request.actor, clock()))

    @app.get("/internal/game/honors/preview")
    def honor_preview(week_start: date, _: Annotated[None, Depends(authorize)]) -> dict:
        return honor_call(lambda: repository.preview_honors(week_start, clock()))

    @app.post("/internal/game/honors/settle")
    def honor_settle(request: HonorSettleRequest, _: Annotated[None, Depends(authorize)]) -> dict:
        return honor_call(lambda: repository.settle_honors(request.week_start, request.actor, clock(), request.preview_digest))

    @app.get("/internal/game/honors/backfill/preview")
    def honor_backfill_preview(week_start: date, _: Annotated[None, Depends(authorize)]) -> dict:
        return honor_call(lambda: repository.preview_honor_backfill(week_start, clock()))

    @app.post("/internal/game/honors/backfill")
    def honor_backfill(request: HonorBackfillRequest, _: Annotated[None, Depends(authorize)]) -> dict:
        return honor_call(lambda: repository.backfill_honors(
            request.week_start, request.actor, clock(), request.preview_digest,
            request.expected_revision, request.reason,
        ))

    @app.get("/internal/game/honors/periods")
    def honor_periods(_: Annotated[None, Depends(authorize)], page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)) -> dict:
        return repository.honor_periods(page, page_size)

    @app.get("/internal/game/honors/history")
    def honor_history(_: Annotated[None, Depends(authorize)], user_id: UUID | None = None,
                      title_key: str | None = None, week_start: date | None = None,
                      source: Literal["weekly", "season", "manual", "newcomer"] | None = None,
                      page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)) -> dict:
        return repository.honor_history(clock(), user_id, title_key, week_start, page, page_size, source)

    @app.get("/internal/game/honors/employees")
    def honor_employee_search(_: Annotated[None, Depends(authorize)], query: str = Query(min_length=1, max_length=64)) -> dict:
        return repository.find_honor_employees(query)

    @app.post("/internal/game/honors/permanent/grant")
    def honor_grant(request: HonorGrantRequest, _: Annotated[None, Depends(authorize)]) -> dict:
        return honor_call(lambda: repository.grant_permanent_honor(request, request.actor, clock()))

    @app.post("/internal/game/honors/permanent/{award_id}/revoke")
    def honor_revoke(award_id: UUID, request: HonorRevokeRequest, _: Annotated[None, Depends(authorize)]) -> dict:
        return honor_call(lambda: repository.revoke_permanent_honor(award_id, request.reason, request.actor, clock()))

    @app.get("/internal/game/users/{platform_id}/honors")
    def employee_honors(platform_id: str, _: Annotated[None, Depends(authorize)]) -> dict:
        result = repository.my_honors(platform_id, clock())
        if result is None:
            raise HTTPException(404, "员工不存在")
        return result

    @app.post("/internal/game/honors/awards/{award_id}/correct")
    def honor_correct(award_id: UUID, request: HonorCorrectionRequest, _: Annotated[None, Depends(authorize)]) -> dict:
        return honor_call(lambda: repository.correct_honor(award_id, request.winner_id, request.reason,
                                                         request.expected_revision, request.actor, clock()))

    @app.get("/internal/game/shop/catalog")
    def shop_catalog(
        _: Annotated[None, Depends(authorize)], include_deleted: bool = False,
    ) -> dict:
        return repository.get_shop_catalog(include_deleted)

    @app.post("/internal/game/shop/changes/preview")
    def preview_shop_changes(
        request: ShopChangesPreviewRequest, _: Annotated[None, Depends(authorize)],
    ) -> dict:
        return repository.preview_shop_changes(**request.model_dump(), now=clock())

    @app.post("/internal/game/shop/changes/{batch_id}/confirm")
    def confirm_shop_changes(
        batch_id: UUID, request: ShopChangesConfirmRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> dict:
        try:
            return repository.confirm_shop_changes(batch_id, **request.model_dump(), now=clock())
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        except PermissionError as error:
            raise HTTPException(403, str(error)) from error
        except (ValueError, SQLAlchemyError) as error:
            message = str(error) if isinstance(error, ValueError) else "商品发生并发冲突，请重新预览；本批次已回滚"
            raise HTTPException(409, message) from error

    @app.get("/internal/game/items", response_model=PaginatedItemsResponse)
    def game_items(
        _: Annotated[None, Depends(authorize)],
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ) -> PaginatedItemsResponse:
        records, total = repository.list_active_items_page(page, page_size)
        return PaginatedItemsResponse(
            items=[_item_response(record) for record in records],
            page=page,
            page_size=page_size,
            total=total,
            pages=(total + page_size - 1) // page_size,
        )

    @app.post(
        "/internal/game/items", response_model=ItemResponse, status_code=201
    )
    def create_game_item(
        request: CreateItemRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> ItemResponse:
        return _item_response(
            repository.add_item(
                request.name,
                request.description,
                request.price,
                request.stock,
                category=request.category,
                daily_purchase_limit=request.daily_purchase_limit,
            )
        )

    @app.patch(
        "/internal/game/items/{public_number}", response_model=ItemResponse
    )
    def update_game_item(
        public_number: int,
        request: UpdateItemRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> ItemResponse:
        try:
            record = repository.update_shop_item(
                public_number,
                description=request.description,
                enabled=request.enabled,
                minimum_rank_order=request.minimum_rank_order,
                unlimited_stock=request.unlimited_stock,
                stock=request.stock,
                **request.model_dump(
                    exclude_unset=True,
                    include={"scratch_reward_min", "scratch_reward_max", "price", "category", "daily_purchase_limit"},
                ),
            )
        except LookupError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error))
        except ValueError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
        return _item_response(record)

    @app.get(
        "/internal/game/shop/activity", response_model=ShopAdminActivityResponse
    )
    def shop_activity(
        _: Annotated[None, Depends(authorize)],
        limit: int = Query(100, ge=1, le=500),
    ) -> ShopAdminActivityResponse:
        return ShopAdminActivityResponse(
            **repository.list_shop_admin_activity(limit)
        )

    @app.post(
        "/internal/game/shop/scene-jobs/{job_id}/retry",
        response_model=AcceptedResponse,
    )
    def retry_shop_scene_job(
        job_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(accepted=repository.retry_shop_scene_job(job_id))

    @app.post(
        "/internal/game/shop/common-states/{state_id}/end",
        response_model=AcceptedResponse,
    )
    def end_shop_common_state(
        state_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(
            accepted=repository.force_end_shop_common_state(state_id, clock())
        )

    @app.get("/internal/relationships/dashboard")
    def relationship_dashboard(_: Annotated[None, Depends(authorize)]):
        return repository.relationship_dashboard()

    @app.patch("/internal/relationships/settings")
    def relationship_settings(request: dict, _: Annotated[None, Depends(authorize)]):
        actor = request.pop("_actor", "admin")
        try:
            return repository.set_relationship_settings(request, actor=actor)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/internal/relationships/actions")
    def relationship_action(request: dict, _: Annotated[None, Depends(authorize)]):
        actor = request.pop("_actor", "admin")
        try:
            return repository.relationship_admin_action(request, actor)
        except (ValueError, KeyError) as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/internal/stocks/lookup")
    def stock_lookup(symbol: str, _: Annotated[None, Depends(authorize)]):
        from .stocks import StockSettings, TencentStockFeed
        import httpx
        try:
            StockSettings(symbols=[symbol])
            quote = TencentStockFeed().quotes([symbol], clock()).get(symbol)
            if not quote:
                raise ValueError("未找到股票行情")
            return quote
        except (ValueError, httpx.HTTPError, UnicodeError) as error:
            raise HTTPException(422, "股票代码无效或行情暂不可用")

    @app.get("/internal/stocks/dashboard")
    def stock_dashboard(_: Annotated[None, Depends(authorize)]):
        return repository.stock_admin_snapshot(clock())

    @app.get("/internal/stocks/naming")
    def stock_naming(_: Annotated[None, Depends(authorize)]):
        return repository.stock_naming_admin()

    @app.patch("/internal/stocks/naming/profiles/{code}")
    def edit_stock_name(code: str, request: dict, _: Annotated[None, Depends(authorize)]):
        from .stock_naming import OWNER_UNCHANGED

        try:
            for field in ("name", "gift", "description"):
                if not isinstance(request.get(field), str):
                    raise ValueError("请填写有效的股名、收藏品和介绍")
            return repository.edit_stock_naming(
                code, name=request["name"], gift=request["gift"], description=request["description"],
                owner_user_id=request.get("owner_user_id", OWNER_UNCHANGED), actor=request.get("_actor", "系统"), now=clock(),
            )
        except (ValueError, KeyError) as error:
            raise HTTPException(422, str(error)) from error

    @app.post("/internal/stocks/reports/send")
    def stock_send_report(request: dict, _: Annotated[None, Depends(authorize)]):
        try:
            return repository.stock_admin_send_report(request, clock())
        except ValueError as error:
            raise HTTPException(422, str(error))

    @app.get("/internal/stocks/settings")
    def stock_settings(_: Annotated[None, Depends(authorize)]):
        return repository.get_stock_settings()

    @app.patch("/internal/stocks/settings")
    def update_stock_settings(request: dict, _: Annotated[None, Depends(authorize)]):
        try:
            actor = request.pop("_actor", "系统")
            return repository.set_stock_settings(request, actor=actor)
        except ValueError as error:
            raise HTTPException(422, str(error))

    @app.post("/internal/stocks/fund")
    def fund_stock_pool(request: dict, _: Annotated[None, Depends(authorize)]):
        try:
            return repository.fund_stock_pool(request.get("amount"), request.get("key"), clock(), actor=request.get("_actor", "系统"))
        except ValueError as error:
            raise HTTPException(422, str(error))

    @app.get("/internal/game/settings", response_model=GameSettingsResponse)
    def game_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> GameSettingsResponse:
        return _game_settings_response(repository.get_game_settings())

    @app.patch("/internal/game/settings", response_model=GameSettingsResponse)
    def set_game_settings(
        request: SetGameSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> GameSettingsResponse:
        try:
            record = repository.set_game_settings(
                request.currency_name,
                request.onboarding_bonus,
                request.checkin_reward,
                request.weekly_attendance_reward,
                season_title_minimum_rank_order=(
                    request.season_title_minimum_rank_order
                ),
                season_title_daily_reward=request.season_title_daily_reward,
                **(
                    {"company_story_novel_url": request.company_story_novel_url}
                    if "company_story_novel_url" in request.model_fields_set
                    else {}
                ),
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _game_settings_response(record)

    @app.get(
        "/internal/game/profile-settings", response_model=ProfileSettingsResponse
    )
    def profile_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> ProfileSettingsResponse:
        settings = repository.get_profile_settings()
        return ProfileSettingsResponse(
            edit_cost=settings.edit_cost,
            shared_labor=settings.shared_labor,
            version=settings.version,
        )

    @app.patch(
        "/internal/game/profile-settings", response_model=ProfileSettingsResponse
    )
    def set_profile_settings(
        request: SetProfileSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> ProfileSettingsResponse:
        try:
            settings = repository.set_profile_settings(
                request.edit_cost,
                request.shared_labor,
                expected_version=request.version,
            )
        except ValueError as error:
            code = (
                status.HTTP_409_CONFLICT
                if "其他管理员" in str(error)
                else status.HTTP_422_UNPROCESSABLE_CONTENT
            )
            raise HTTPException(code, str(error))
        return ProfileSettingsResponse(
            edit_cost=settings.edit_cost,
            shared_labor=settings.shared_labor,
            version=settings.version,
        )

    @app.get(
        "/internal/game/users/{platform_id}/profile",
        response_model=PersonalProfileResponse,
    )
    def personal_profile(
        platform_id: str, _: Annotated[None, Depends(authorize)]
    ) -> PersonalProfileResponse:
        user = repository.find_user(platform_id)
        if user is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
        latest_upload = repository.latest_profile_image_upload(platform_id)
        return PersonalProfileResponse(
            platform_id=user.platform_id,
            display_name=user.display_name,
            profile_text=user.profile_text,
            profile_image_url=user.profile_image_url,
            profile_version=user.profile_version,
            latest_upload=None if latest_upload is None else {
                "id": str(latest_upload.id),
                "status": latest_upload.status,
                "failure_summary": latest_upload.failure_summary,
            },
        )

    @app.put(
        "/internal/game/users/{platform_id}/profile",
        response_model=PersonalProfileResponse,
    )
    def set_personal_profile(
        platform_id: str,
        request: SetPersonalProfileRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> PersonalProfileResponse:
        try:
            saved = repository.set_personal_profile_by_admin(
                platform_id, request.profile_text
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        if not saved:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
        user = repository.find_user(platform_id)
        if user is None:
            raise RuntimeError("saved profile user disappeared")
        return PersonalProfileResponse(
            platform_id=user.platform_id,
            display_name=user.display_name,
            profile_text=user.profile_text,
            profile_image_url=user.profile_image_url,
            profile_version=user.profile_version,
            latest_upload=None,
        )

    @app.delete(
        "/internal/game/users/{platform_id}/profile-image",
        response_model=PersonalProfileResponse,
    )
    def clear_personal_profile_image(
        platform_id: str, _: Annotated[None, Depends(authorize)]
    ) -> PersonalProfileResponse:
        if not repository.set_profile_image_by_admin(platform_id, None):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
        user = repository.find_user(platform_id)
        if user is None:
            raise RuntimeError("profile user disappeared")
        return PersonalProfileResponse(
            platform_id=user.platform_id,
            display_name=user.display_name,
            profile_text=user.profile_text,
            profile_image_url=user.profile_image_url,
            profile_version=user.profile_version,
            latest_upload=None,
        )

    @app.get(
        "/internal/game/ai-assistant/settings",
        response_model=AIAssistantSettingsResponse,
    )
    def ai_assistant_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> AIAssistantSettingsResponse:
        return _ai_assistant_settings_response(repository)

    @app.patch(
        "/internal/game/ai-assistant/settings",
        response_model=AIAssistantSettingsResponse,
    )
    def set_ai_assistant_settings(
        request: SetAIAssistantSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AIAssistantSettingsResponse:
        try:
            repository.set_ai_assistant_configuration(
                enabled=request.enabled,
                trigger_prefixes=request.trigger_prefixes,
                persona=request.persona,
                system_prompt=request.system_prompt,
                over_limit_reply=request.over_limit_reply,
                failure_reply=request.failure_reply,
                max_response_chars=request.max_response_chars,
                timeout_seconds=request.timeout_seconds,
                quotas=[(quota.rank_id, quota.daily_limit) for quota in request.quotas],
            )
            repository.set_ai_memory_settings(
                enabled=request.memory_enabled,
                gameplay_guide=repository.get_ai_memory_settings().gameplay_guide,
                extraction_prompt=request.extraction_prompt,
                history_limit=request.history_limit,
                max_memory_chars=request.max_memory_chars,
                batch_message_threshold=request.batch_message_threshold,
                max_entries_per_category=request.max_entries_per_category,
                candidate_expiry_days=request.candidate_expiry_days,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _ai_assistant_settings_response(repository)

    @app.get(
        "/internal/game/users/{platform_id}/ai-memory",
        response_model=AIPlayerMemoryResponse,
    )
    def ai_player_memory(
        platform_id: str, _: Annotated[None, Depends(authorize)]
    ) -> AIPlayerMemoryResponse:
        return _ai_player_memory_response(repository, platform_id)

    @app.get(
        "/internal/game/ai-knowledge-cards",
        response_model=list[AIKnowledgeCardResponse],
    )
    def ai_knowledge_cards(
        _: Annotated[None, Depends(authorize)],
    ) -> list[AIKnowledgeCardResponse]:
        return [_ai_knowledge_card_response(card) for card in repository.list_ai_knowledge_cards()]

    @app.post(
        "/internal/game/ai-knowledge-cards",
        response_model=AIKnowledgeCardResponse,
    )
    def create_ai_knowledge_card(
        request: SetAIKnowledgeCardRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AIKnowledgeCardResponse:
        try:
            card = repository.create_ai_knowledge_card(
                request.topic, request.title, request.keywords, request.content,
                request.enabled, request.priority, beijing_now(),
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _ai_knowledge_card_response(card)

    @app.put(
        "/internal/game/ai-knowledge-cards/{card_id}",
        response_model=AIKnowledgeCardResponse,
    )
    def update_ai_knowledge_card(
        card_id: UUID,
        request: SetAIKnowledgeCardRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AIKnowledgeCardResponse:
        try:
            card = repository.update_ai_knowledge_card(
                card_id, request.topic, request.title, request.keywords,
                request.content, request.enabled, request.priority, beijing_now(),
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        if card is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "knowledge card not found")
        return _ai_knowledge_card_response(card)

    @app.delete(
        "/internal/game/ai-knowledge-cards/{card_id}",
        response_model=AcceptedResponse,
    )
    def delete_ai_knowledge_card(
        card_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        if not repository.delete_ai_knowledge_card(card_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "knowledge card not found")
        return AcceptedResponse(accepted=True)

    @app.post(
        "/internal/game/users/{platform_id}/ai-impressions",
        response_model=AIPlayerImpressionResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_ai_player_impression(
        platform_id: str,
        request: CreateAIPlayerImpressionRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AIPlayerImpressionResponse:
        try:
            record = repository.create_ai_player_impression(
                platform_id, request.category, request.content, beijing_now()
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        if record is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
        return _ai_player_impression_response(record)

    @app.put(
        "/internal/game/users/{platform_id}/ai-impressions/{entry_id}",
        response_model=AIPlayerImpressionResponse,
    )
    def update_ai_player_impression(
        platform_id: str,
        entry_id: UUID,
        request: UpdateAIPlayerImpressionRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AIPlayerImpressionResponse:
        try:
            record = repository.update_ai_player_impression(
                platform_id,
                entry_id,
                request.category,
                request.content,
                request.pinned,
                beijing_now(),
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        if record is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "impression not found")
        return _ai_player_impression_response(record)

    @app.delete(
        "/internal/game/users/{platform_id}/ai-impressions/{entry_id}",
        response_model=AcceptedResponse,
    )
    def delete_ai_player_impression(
        platform_id: str,
        entry_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        if not repository.delete_ai_player_impression(platform_id, entry_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "impression not found")
        return AcceptedResponse(accepted=True)

    @app.delete(
        "/internal/game/users/{platform_id}/ai-memory",
        response_model=AcceptedResponse,
    )
    def clear_ai_player_memory(
        platform_id: str, _: Annotated[None, Depends(authorize)]
    ) -> AcceptedResponse:
        if not repository.clear_ai_player_memory(platform_id, beijing_now()):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
        return AcceptedResponse(accepted=True)

    @app.post("/internal/ai/claim", response_model=AIClaimResponse | None)
    def claim_ai_request(
        request: ClaimRequest, _: Annotated[None, Depends(authorize)]
    ) -> AIClaimResponse | None:
        record = repository.claim_ai_request(
            request.worker_id, request.now, request.lease_seconds
        )
        if record is None:
            return None
        return AIClaimResponse(
            id=record.id,
            lease_token=record.lease_token,
            system_prompt=record.system_prompt,
            history_messages=[
                AIConversationMessageResponse(
                    role=message.role,
                    content=message.content,
                )
                for message in record.history_messages
            ],
            user_content=record.user_content,
            max_response_chars=record.max_response_chars,
            timeout_seconds=record.timeout_seconds,
        )

    @app.post(
        "/internal/ai/shop-scenes/claim", response_model=ShopSceneClaimResponse | None
    )
    def claim_shop_scene_job(
        request: ClaimRequest, _: Annotated[None, Depends(authorize)]
    ) -> ShopSceneClaimResponse | None:
        record = repository.claim_shop_scene_job(
            request.worker_id, request.now, request.lease_seconds
        )
        if record is None:
            return None
        return ShopSceneClaimResponse(
            id=record.id,
            lease_token=record.lease_token,
            system_prompt=record.system_prompt,
            user_content=record.user_content,
            max_response_chars=record.max_response_chars,
            timeout_seconds=record.timeout_seconds,
        )

    @app.post(
        "/internal/ai/shop-scenes/{job_id}/completed",
        response_model=AcceptedResponse,
    )
    def complete_shop_scene_job(
        job_id: UUID,
        request: AICompleteRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(
            accepted=repository.complete_shop_scene_job(
                job_id,
                request.worker_id,
                request.lease_token,
                request.text,
                request.now,
            )
        )

    @app.post(
        "/internal/ai/shop-scenes/{job_id}/failed",
        response_model=AcceptedResponse,
    )
    def fail_shop_scene_job(
        job_id: UUID,
        request: AIFailedRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(
            accepted=repository.fail_shop_scene_job(
                job_id,
                request.worker_id,
                request.lease_token,
                request.failure_summary,
                request.now,
            )
        )
    @app.post(
        "/internal/ai/{request_id}/completed", response_model=AcceptedResponse
    )
    def complete_ai_request(
        request_id: UUID,
        request: AICompleteRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(
            accepted=repository.complete_ai_request(
                request_id,
                request.worker_id,
                request.lease_token,
                request.text,
                request.now,
            )
        )

    @app.post("/internal/ai/{request_id}/failed", response_model=AcceptedResponse)
    def fail_ai_request(
        request_id: UUID,
        request: AIFailedRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(
            accepted=repository.fail_ai_request(
                request_id,
                request.worker_id,
                request.lease_token,
                request.failure_summary,
                request.now,
            )
        )

    @app.post("/internal/ai/memory/claim", response_model=AIMemoryClaimResponse | None)
    def claim_ai_memory_job(
        request: ClaimRequest, _: Annotated[None, Depends(authorize)]
    ) -> AIMemoryClaimResponse | None:
        record = repository.claim_ai_memory_job(
            request.worker_id, request.now, request.lease_seconds
        )
        if record is None:
            return None
        return AIMemoryClaimResponse(
            user_id=record.user_id,
            target_message_id=record.target_message_id,
            lease_token=record.lease_token,
            extraction_prompt=record.extraction_prompt,
            max_memory_chars=record.max_memory_chars,
            stable_entries=[
                AIImpressionEntryResponse(
                    id=entry.id,
                    category=entry.category,
                    content=entry.content,
                    pinned=entry.pinned,
                )
                for entry in record.stable_entries
            ],
            candidates=[
                AIImpressionCandidateResponse(
                    id=candidate.id,
                    category=candidate.category,
                    content=candidate.content,
                    support_batches=candidate.support_batches,
                    conflict_entry_id=candidate.conflict_entry_id,
                )
                for candidate in record.candidates
            ],
            source_messages=list(record.source_messages),
            source_message_count=record.source_message_count,
        )

    @app.post(
        "/internal/ai/memory/{user_id}/completed", response_model=AcceptedResponse
    )
    def complete_ai_memory_job(
        user_id: UUID,
        request: AIMemoryCompleteRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(
            accepted=repository.complete_ai_memory_job(
                user_id,
                request.worker_id,
                request.lease_token,
                request.target_message_id,
                [
                    AIImpressionOperation(
                        action=operation.action,
                        category=operation.category,
                        content=operation.content,
                        candidate_id=operation.candidate_id,
                        entry_id=operation.entry_id,
                    )
                    for operation in request.operations
                ],
                request.source_message_count,
                request.now,
            )
        )

    @app.post("/internal/ai/memory/{user_id}/failed", response_model=AcceptedResponse)
    def fail_ai_memory_job(
        user_id: UUID,
        request: AIMemoryFailedRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(
            accepted=repository.fail_ai_memory_job(
                user_id,
                request.worker_id,
                request.lease_token,
                request.failure_summary,
                request.now,
            )
        )

    @app.get(
        "/internal/game/activity-settings", response_model=ActivitySettingsResponse
    )
    def activity_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> ActivitySettingsResponse:
        return _activity_settings_response(repository.get_activity_settings())

    @app.get(
        "/internal/game/number-bomb/settings",
        response_model=NumberBombSettingsResponse,
    )
    def number_bomb_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> NumberBombSettingsResponse:
        settings = repository.get_number_bomb_settings()
        return NumberBombSettingsResponse(
            enabled=settings.enabled,
            signup_timeout_minutes=settings.signup_timeout_minutes,
            reminder_interval_seconds=settings.reminder_interval_seconds,
        )

    @app.get(
        "/internal/game/never-have-i-ever/settings",
        response_model=NeverHaveIEverSettingsResponse,
    )
    def never_have_i_ever_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> NeverHaveIEverSettingsResponse:
        return NeverHaveIEverSettingsResponse(
            **repository.get_never_have_i_ever_settings().__dict__
        )

    @app.get(
        "/internal/game/king-game/settings",
        response_model=KingGameSettingsResponse,
    )
    def king_game_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> KingGameSettingsResponse:
        return KingGameSettingsResponse(**repository.get_king_game_settings().__dict__)

    @app.get("/internal/game/never-have-i-ever/history")
    def never_have_i_ever_history(
        _: Annotated[None, Depends(authorize)],
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> dict:
        items, total = repository.list_never_have_i_ever_history(page, page_size)
        return {
            "items": [
                {
                    **item.__dict__,
                    "players": [player.__dict__ for player in item.players],
                    "rounds": [
                        {
                            **round_record.__dict__,
                            "responses": [
                                response.__dict__
                                for response in round_record.responses
                            ],
                        }
                        for round_record in item.rounds
                    ],
                }
                for item in items
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }



    @app.get(
        "/internal/game/club/economy-settings",
        response_model=ClubGameEconomySettingsResponse,
    )
    def club_game_economy_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> ClubGameEconomySettingsResponse:
        return ClubGameEconomySettingsResponse(
            items=[
                ClubGameEconomySettingResponse(
                    game=setting.game,
                    coin_stakes=list(setting.coin_stakes),
                    rake_percent=setting.rake_percent,
                )
                for setting in repository.list_club_game_economy_settings()
            ]
        )

    @app.patch(
        "/internal/game/club/economy-settings",
        response_model=ClubGameEconomySettingResponse,
    )
    def set_club_game_economy_settings(
        request: SetClubGameEconomySettingRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> ClubGameEconomySettingResponse:
        setting = repository.set_club_game_economy_settings(
            request.game,
            coin_stakes=request.coin_stakes,
            rake_percent=request.rake_percent,
        )
        return ClubGameEconomySettingResponse(
            game=setting.game,
            coin_stakes=list(setting.coin_stakes),
            rake_percent=setting.rake_percent,
        )

    @app.get("/internal/game/blackjack/settings")
    def blackjack_settings(_: Annotated[None, Depends(authorize)]) -> dict:
        return repository.get_blackjack_settings()

    @app.patch("/internal/game/blackjack/settings")
    def update_blackjack_settings(request: dict, _: Annotated[None, Depends(authorize)]) -> dict:
        try:
            return repository.set_blackjack_settings(request)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/internal/game/blackjack/history")
    def blackjack_history(_: Annotated[None, Depends(authorize)], page: int = 1, game_id: UUID | None = None, hand_page: int = 1, active_only: bool = False) -> dict:
        if not 1 <= page <= 100000 or not 1 <= hand_page <= 100000:
            raise HTTPException(status_code=422, detail="页码无效")
        return repository.blackjack_admin(page=page, game_id=str(game_id) if game_id else None, hand_page=hand_page, active_only=active_only)

    @app.post("/internal/game/blackjack/{game_id}/void-hand")
    def void_blackjack_hand(game_id: UUID, request: dict, _: Annotated[None, Depends(authorize)]) -> dict:
        if type(request.get("number")) is not int or type(request.get("end", False)) is not bool:
            raise HTTPException(status_code=422, detail="请提交当前手号和结束选项")
        try:
            actor, reason = request.get("actor", "管理员"), request.get("reason", "管理员手动作废")
            if not isinstance(actor,str) or not actor.strip() or len(actor)>200 or not isinstance(reason,str) or not reason.strip() or len(reason)>300:
                raise HTTPException(status_code=422, detail="操作人或原因格式无效")
            return repository.void_blackjack_hand(str(game_id), request["number"], clock(), end=request.get("end", False),actor=actor,reason=reason)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get(
        "/internal/game/texas-holdem/settings",
        response_model=TexasHoldemSettingsResponse,
    )
    def texas_holdem_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> TexasHoldemSettingsResponse:
        return TexasHoldemSettingsResponse(
            **repository.get_texas_holdem_settings().__dict__
        )

    @app.patch(
        "/internal/game/texas-holdem/settings",
        response_model=TexasHoldemSettingsResponse,
    )
    def set_texas_holdem_settings(
        request: SetTexasHoldemSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> TexasHoldemSettingsResponse:
        values = request.model_dump()
        current = repository.get_texas_holdem_settings()
        for key in ("rake_percent", "brawl_minimum_buy_in", "brawl_maximum_buy_in",
                    "brawl_daily_start_limit", "brawl_blind_increase_hands", "deathmatch_maximum_buy_in", "deathmatch_blind_increase_hands",
                    "deathmatch_daily_start_limit", "brawl_max_hands", "brawl_small_blind_percent", "brawl_big_blind_percent", "brawl_action_timeout_seconds", "brawl_timeout_kick_threshold", "brawl_exit_penalty_percent"):
            if values[key] is None:
                values[key] = getattr(current, key)
        if values["brawl_minimum_buy_in"] > min(values["brawl_maximum_buy_in"], values["deathmatch_maximum_buy_in"]):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid brawl buy-in range")
        if not (1 <= values["brawl_small_blind_percent"] < values["brawl_big_blind_percent"] <= 100):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid brawl blind percentages")
        settings = repository.set_texas_holdem_settings(**values)
        return TexasHoldemSettingsResponse(**settings.__dict__)

    @app.get(
        "/internal/game/dark-market/settings",
        response_model=DarkMarketSettingsResponse,
    )
    def dark_market_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> DarkMarketSettingsResponse:
        settings = repository.get_dark_market_settings()
        return DarkMarketSettingsResponse(
            enabled=settings.enabled,
            announcement_group_id=settings.announcement_group_id,
            duration_hours=settings.duration_hours,
            fee_percent=settings.fee_percent,
            disclosure_duration_value=settings.disclosure_duration_value,
            disclosure_duration_unit=settings.disclosure_duration_unit,
            push_enabled=settings.push_enabled,
            push_times=list(settings.push_times),
            version=settings.version,
            rank_limits=[
                DarkMarketRankLimitResponse(**item.__dict__)
                for item in settings.rank_limits
            ],
        )

    @app.patch(
        "/internal/game/dark-market/settings",
        response_model=DarkMarketSettingsResponse,
    )
    def set_dark_market_settings(
        request: SetDarkMarketSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> DarkMarketSettingsResponse:
        current = repository.get_dark_market_settings()
        if {item.rank_id for item in request.rank_limits} != {
            item.rank_id for item in current.rank_limits
        }:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "需要为每个职位配置上架次数",
            )
        try:
            settings = repository.set_dark_market_settings(
                enabled=request.enabled,
                announcement_group_id=request.announcement_group_id,
                duration_hours=request.duration_hours,
                fee_percent=request.fee_percent,
                disclosure_duration_value=request.disclosure_duration_value,
                disclosure_duration_unit=request.disclosure_duration_unit,
                push_enabled=request.push_enabled,
                push_times=request.push_times,
                rank_limits={
                    item.rank_id: item.daily_limit for item in request.rank_limits
                },
                expected_version=request.expected_version,
                now=clock(),
            )
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)
            ) from exc
        return DarkMarketSettingsResponse(
            enabled=settings.enabled,
            announcement_group_id=settings.announcement_group_id,
            duration_hours=settings.duration_hours,
            fee_percent=settings.fee_percent,
            disclosure_duration_value=settings.disclosure_duration_value,
            disclosure_duration_unit=settings.disclosure_duration_unit,
            push_enabled=settings.push_enabled,
            push_times=list(settings.push_times),
            version=settings.version,
            rank_limits=[
                DarkMarketRankLimitResponse(**item.__dict__)
                for item in settings.rank_limits
            ],
        )

    @app.get(
        "/internal/game/dark-market/listings",
        response_model=PaginatedDarkMarketListingsResponse,
    )
    def dark_market_listings(
        _: Annotated[None, Depends(authorize)],
        status_filter: Annotated[
            Literal[
                "active",
                "awaiting_receipt",
                "complaint_pending",
                "sold",
                "complained",
                "unsold",
                "force_delisted",
            ]
            | None,
            Query(alias="status"),
        ] = None,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> PaginatedDarkMarketListingsResponse:
        items, total = repository.list_dark_market_listings(
            status_filter, page, page_size
        )
        return PaginatedDarkMarketListingsResponse(
            items=[DarkMarketListingResponse(**item.__dict__) for item in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    @app.get(
        "/internal/game/dark-market/listings/{listing_id}",
        response_model=DarkMarketListingResponse,
    )
    def dark_market_listing(
        listing_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> DarkMarketListingResponse:
        item = repository.get_dark_market_listing(listing_id)
        if item is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "暗网商品不存在")
        return DarkMarketListingResponse(
            **{
                **item.__dict__,
                "bids": [DarkMarketBidResponse(**bid.__dict__) for bid in item.bids],
                "balance_transactions": [
                    DarkMarketBalanceTransactionResponse(**transaction.__dict__)
                    for transaction in item.balance_transactions
                ],
            }
        )

    @app.post(
        "/internal/game/dark-market/listings/{listing_id}/force-delist",
        response_model=DarkMarketForceDelistResponse,
    )
    def force_delist_dark_market_listing(
        listing_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> DarkMarketForceDelistResponse:
        result = repository.force_delist_dark_market_listing(
            listing_id, clock()
        )
        if result.status == "not_found":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "暗网商品不存在")
        return DarkMarketForceDelistResponse(status=result.status)

    @app.post(
        "/internal/game/dark-market/listings/{listing_id}/complaint/{decision}",
        response_model=DarkMarketForceDelistResponse,
    )
    def review_dark_market_complaint(
        listing_id: UUID,
        decision: Literal["approve", "reject"],
        request: ReviewDarkMarketComplaintRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> DarkMarketForceDelistResponse:
        result = repository.review_dark_market_complaint(
            listing_id, decision == "approve", request.actor, request.now
        )
        if result.status == "not_found":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "暗网商品不存在")
        if result.status == "already_reviewed":
            raise HTTPException(status.HTTP_409_CONFLICT, "暗网投诉已经处理")
        return DarkMarketForceDelistResponse(status=result.status)

    @app.get(
        "/internal/game/company-lottery/settings",
        response_model=CompanyLotterySettingsResponse,
    )
    def company_lottery_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> CompanyLotterySettingsResponse:
        return _company_lottery_settings_response(
            repository.get_company_lottery_settings()
        )

    @app.patch(
        "/internal/game/company-lottery/settings",
        response_model=CompanyLotterySettingsResponse,
    )
    def set_company_lottery_settings(
        request: SetCompanyLotterySettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> CompanyLotterySettingsResponse:
        settings = repository.update_company_lottery_settings(**request.model_dump())
        return _company_lottery_settings_response(settings)

    @app.get(
        "/internal/game/company-lottery/overview",
        response_model=CompanyLotteryOverviewResponse,
    )
    def company_lottery_overview(
        _: Annotated[None, Depends(authorize)],
        round_limit: Annotated[int, Query(ge=1, le=200)] = 20,
        ledger_limit: Annotated[int, Query(ge=1, le=200)] = 50,
        prize_limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> CompanyLotteryOverviewResponse:
        overview = repository.company_lottery_overview(
            round_limit=round_limit,
            ledger_limit=ledger_limit,
            prize_limit=prize_limit,
        )
        return _company_lottery_overview_response(overview)

    @app.post(
        "/internal/game/company-lottery/draw",
        response_model=CompanyLotteryDrawResponse,
    )
    def draw_company_lottery_round(
        request: DrawCompanyLotteryRoundRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> CompanyLotteryDrawResponse:
        view = repository.current_company_lottery_round()
        if view is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "当前没有可开奖的期次")
        if view.close_at > request.now:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "本期尚未到停售时刻，不能提前开奖"
            )
        drawn = repository.draw_company_lottery_round_manually(request.now)
        if drawn is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "开奖失败，请稍后重试")
        return CompanyLotteryDrawResponse(
            round_number=drawn.round_number,
            answer=drawn.answer.display(),
            winner_count=drawn.winner_count,
            paid_total=drawn.paid_total,
            pool_balance=drawn.pool_balance,
            adjustment_balance=drawn.adjustment_balance,
            next_round_number=drawn.next_round_number,
        )

    @app.post(
        "/internal/game/company-lottery/pool",
        response_model=CompanyLotteryPoolBalancesResponse,
    )
    def deposit_company_lottery_pool(
        request: DepositCompanyLotteryPoolRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> CompanyLotteryPoolBalancesResponse:
        pool, adjustment = repository.deposit_company_lottery_pool(
            request.amount,
            request.now,
            account=request.account,
        )
        return CompanyLotteryPoolBalancesResponse(
            pool_balance=pool, adjustment_balance=adjustment
        )

    @app.patch(
        "/internal/game/number-bomb/settings",
        response_model=NumberBombSettingsResponse,
    )
    def set_number_bomb_settings(
        request: SetNumberBombSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> NumberBombSettingsResponse:
        settings = repository.set_number_bomb_settings(
            request.enabled,
            request.signup_timeout_minutes,
            request.reminder_interval_seconds,
        )
        return NumberBombSettingsResponse(
            enabled=settings.enabled,
            signup_timeout_minutes=settings.signup_timeout_minutes,
            reminder_interval_seconds=settings.reminder_interval_seconds,
        )

    @app.patch(
        "/internal/game/never-have-i-ever/settings",
        response_model=NeverHaveIEverSettingsResponse,
    )
    def set_never_have_i_ever_settings(
        request: SetNeverHaveIEverSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> NeverHaveIEverSettingsResponse:
        return NeverHaveIEverSettingsResponse(
            **repository.set_never_have_i_ever_settings(
                enabled=request.enabled,
                signup_timeout_minutes=request.signup_timeout_minutes,
                statement_timeout_seconds=request.statement_timeout_seconds,
                response_timeout_seconds=request.response_timeout_seconds,
            ).__dict__
        )

    @app.patch(
        "/internal/game/king-game/settings",
        response_model=KingGameSettingsResponse,
    )
    def set_king_game_settings(
        request: SetKingGameSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> KingGameSettingsResponse:
        return KingGameSettingsResponse(
            **repository.set_king_game_settings(**request.model_dump()).__dict__
        )

    @app.get(
        "/internal/game/red-packet/settings",
        response_model=RedPacketSettingsResponse,
    )
    def red_packet_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> RedPacketSettingsResponse:
        settings = repository.get_red_packet_settings()
        return RedPacketSettingsResponse(
            expiry_minutes=settings.expiry_minutes,
            empty_probability_percent=settings.empty_probability_percent,
        )

    @app.patch(
        "/internal/game/red-packet/settings",
        response_model=RedPacketSettingsResponse,
    )
    def set_red_packet_settings(
        request: SetRedPacketSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> RedPacketSettingsResponse:
        settings = repository.set_red_packet_settings(
            request.expiry_minutes,
            request.empty_probability_percent,
        )
        return RedPacketSettingsResponse(
            expiry_minutes=settings.expiry_minutes,
            empty_probability_percent=settings.empty_probability_percent,
        )

    @app.get(
        "/internal/gameplay/current",
        response_model=GameplaySummariesResponse,
        response_model_exclude_unset=True,
    )
    def current_gameplay(
        _: Annotated[None, Depends(authorize)],
    ) -> GameplaySummariesResponse:
        items: list[GameplaySummaryResponse] = []
        for summary in repository.current_gameplay_admin_summaries(clock()):
            if summary.group_chat_id is None or summary.group_name is None:
                continue
            participants = []
            for participant in summary.participants:
                participant_values = {
                    "number": participant.number,
                    "display_name": participant.display_name,
                    "reported": participant.reported,
                }
                if summary.game_type == "texas_holdem":
                    participant_values.update(
                        state=participant.state,
                        stack=participant.stack,
                        street_contribution=participant.street_contribution,
                        total_contribution=participant.total_contribution,
                        consecutive_timeouts=participant.consecutive_timeouts,
                    )
                elif summary.game_type == "number_bomb":
                    participant_values.update(
                        state=participant.state,
                        total_points=participant.total_points,
                        retired_at_round=participant.retired_at_round,
                    )
                elif summary.game_type == "never_have_i_ever":
                    participant_values.update(
                        state=participant.state,
                        hearts=participant.hearts,
                    )
                elif summary.game_type in {"liar_dice", "truth_trade", "star_disk"}:
                    participant_values.update(state=participant.state)
                participants.append(GameplayParticipantResponse(**participant_values))
            values = {
                "group_chat_id": summary.group_chat_id,
                "group_name": summary.group_name,
                "game_type": summary.game_type,
                "game_id": summary.game_id,
                "state": summary.state,
                "participants": participants,
                "signup_deadline": summary.signup_deadline,
                "next_reminder_at": summary.next_reminder_at,
                "tipping_deadline": summary.tipping_deadline,
                "tip_total": summary.tip_total,
                "skip_enabled": summary.skip_enabled,
                "mode": summary.mode,
                "round_number": summary.round_number,
                "maximum_rounds": summary.maximum_rounds,
            }
            if summary.game_type == "texas_holdem":
                values.update(
                    hand_number=summary.hand_number,
                    forfeit_pool=summary.forfeit_pool,
                    brawl_max_hands=summary.brawl_max_hands,
                    small_blind=summary.small_blind,
                    big_blind=summary.big_blind,
                    button_seat=summary.button_seat,
                    current_seat=summary.current_seat,
                    board=list(summary.board),
                    pot=summary.pot,
                    action_deadline=summary.action_deadline,
                    to_call=summary.to_call,
                    legal_actions=list(summary.legal_actions),
                )
            elif summary.game_type == "star_disk":
                values.update(current_seat=summary.current_seat,
                              current_speaker_name=summary.current_speaker_name,
                              action_deadline=summary.action_deadline)
            elif summary.game_type in {"liar_dice", "truth_trade"}:
                values.update(
                    current_seat=summary.current_seat,
                    action_deadline=summary.action_deadline,
                    current_call=summary.current_call,
                    current_speaker_name=summary.current_speaker_name,
                    responded_count=summary.responded_count,
                    expected_response_count=summary.expected_response_count,
                )
            elif summary.game_type in {
                "memory_duel", "memory_single", "never_have_i_ever", "king_game", "blackjack"
            }:
                values.update(
                    action_deadline=summary.action_deadline,
                )
            items.append(GameplaySummaryResponse(**values))
        return GameplaySummariesResponse(items=items)

    @app.get("/internal/game/memory-assessment/guild/current")
    def memory_guild_current(
        _: Annotated[None, Depends(authorize)],
        group_chat_id: UUID | None = Query(default=None),
    ) -> dict:
        return {"item": repository.memory_guild_current_detail(group_chat_id)}

    @app.get("/internal/game/memory-assessment/guild/history")
    def memory_guild_history(
        _: Annotated[None, Depends(authorize)],
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> dict:
        items, total = repository.list_memory_guild_history(page, page_size)
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }

    @app.get("/internal/game/memory-assessment/guild/history/{match_id}")
    def memory_guild_history_detail(
        match_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> dict:
        detail = repository.memory_guild_history_detail(match_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="guild match not found")
        return detail

    @app.post(
        "/internal/gameplay/{group_chat_id}/{game_type}/{game_id}/force-end",
        response_model=AcceptedResponse,
    )
    def force_end_gameplay(
        group_chat_id: UUID,
        game_type: str,
        game_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        if not repository.force_end_gameplay(
            game_type, game_id, clock(), group_chat_id
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="gameplay identity is stale or mismatched",
            )
        return AcceptedResponse(accepted=True)

    @app.patch(
        "/internal/game/activity-settings", response_model=ActivitySettingsResponse
    )
    def set_activity_settings(
        request: SetActivitySettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> ActivitySettingsResponse:
        try:
            settings = repository.set_activity_settings(
                [
                    ActivityLevelRule(
                        rule.level, rule.character_threshold, rule.reward
                    )
                    for rule in request.rules
                ],
                request.report_times,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _activity_settings_response(settings)

    @app.get(
        "/internal/game/random-events/settings",
        response_model=RandomEventSettingsResponse,
    )
    def random_event_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> RandomEventSettingsResponse:
        return _random_event_settings_response(repository.get_random_event_settings())

    @app.patch(
        "/internal/game/random-events/settings",
        response_model=RandomEventSettingsResponse,
    )
    def set_random_event_settings(
        request: SetRandomEventSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> RandomEventSettingsResponse:
        try:
            settings = repository.set_random_event_settings(
                request.schedule_times,
                request.signup_notice_template,
                request.signup_timeout_minutes,
                request.reminder_interval_minutes,
                request.signup_allowed_commands,
                request.in_progress_allowed_commands,
                request.blocked_message,
                request.submission_enabled,
                request.submission_draft_timeout_minutes,
                request.submission_max_participants,
                request.submission_default_target_rounds,
                request.submission_default_event_reward,
                request.global_completion_reward,
                request.submission_approval_reward,
                request.tipping_duration_seconds,
                vote_enabled=request.vote_enabled,
                vote_close_offset_minutes=request.vote_close_offset_minutes,
                vote_broadcast_interval_minutes=request.vote_broadcast_interval_minutes,
                vote_random_candidates=request.vote_random_candidates,
                vote_ad_slot_limit=request.vote_ad_slot_limit,
                vote_fallback_minutes=request.vote_fallback_minutes,
                vote_allow_change=request.vote_allow_change,
                signup_notice_group_ids=request.signup_notice_group_ids,
                signup_invite_urls=request.signup_invite_urls,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _random_event_settings_response(settings)

    @app.get(
        "/internal/game/hide-and-seek/settings",
        response_model=HideAndSeekSettingsResponse,
    )
    def hide_and_seek_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> HideAndSeekSettingsResponse:
        return _hide_and_seek_settings_response(repository.get_hide_and_seek_settings())

    @app.patch(
        "/internal/game/hide-and-seek/settings",
        response_model=HideAndSeekSettingsResponse,
    )
    def set_hide_and_seek_settings(
        request: SetHideAndSeekSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> HideAndSeekSettingsResponse:
        try:
            settings = repository.set_hide_and_seek_settings(
                request.enabled,
                request.entry_fee,
                request.win_reward,
                request.daily_limit,
                request.selection_timeout_minutes,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _hide_and_seek_settings_response(settings)

    @app.get(
        "/internal/game/birthday/settings",
        response_model=BirthdaySettingsResponse,
    )
    def birthday_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> BirthdaySettingsResponse:
        return _birthday_settings_response(repository.get_birthday_settings())

    @app.patch(
        "/internal/game/birthday/settings",
        response_model=BirthdaySettingsResponse,
    )
    def set_birthday_settings(
        request: SetBirthdaySettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> BirthdaySettingsResponse:
        try:
            settings = repository.set_birthday_settings(
                request.enabled,
                request.greet_times,
                request.preview_enabled,
                request.preview_time,
                request.gift_amount,
                request.same_day_backfill,
                request.edit_limit_per_year,
                request.checkin_multiplier,
                request.shop_discount_percent,
                request.lottery_free_tickets,
                request.event_reward_bonus_percent,
                request.tips_enabled,
                request.tip_max_amount,
                request.tip_window_minutes,
                request.anniversary_enabled,
                request.greet_template,
                request.preview_template,
                request.tips_summary_template,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _birthday_settings_response(settings)

    @app.get(
        "/internal/game/discipline-fine/settings",
        response_model=DisciplineFineSettingsResponse,
    )
    def discipline_fine_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> DisciplineFineSettingsResponse:
        settings = repository.get_discipline_fine_settings()
        return DisciplineFineSettingsResponse(
            enabled=settings.enabled,
            amount=settings.amount,
            kickback_percent=settings.kickback_percent,
            rank_quotas=settings.rank_quotas,
            cooldown_minutes=settings.cooldown_minutes,
            target_daily_limit=settings.target_daily_limit,
        )

    @app.get(
        "/internal/game/department-allowances/settings",
        response_model=DepartmentAllowanceSettingsResponse,
    )
    def department_allowance_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> DepartmentAllowanceSettingsResponse:
        settings = repository.get_department_allowance_settings()
        return DepartmentAllowanceSettingsResponse(
            checkin_amount=settings.checkin_amount,
            event_amount=settings.event_amount,
            game_host_amount=settings.game_host_amount,
            game_play_amount=settings.game_play_amount,
            game_play_step=settings.game_play_step,
            submission_amount=settings.submission_amount,
            chat_drop_percent=settings.chat_drop_percent,
            chat_drop_amount=settings.chat_drop_amount,
            chat_drop_cooldown_seconds=settings.chat_drop_cooldown_seconds,
            referral_amount=settings.referral_amount,
            daily_cap=settings.daily_cap,
        )

    @app.patch(
        "/internal/game/department-allowances/settings",
        response_model=DepartmentAllowanceSettingsResponse,
    )
    def set_department_allowance_settings(
        request: SetDepartmentAllowanceSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> DepartmentAllowanceSettingsResponse:
        try:
            settings = repository.set_department_allowance_settings(
                checkin_amount=request.checkin_amount,
                event_amount=request.event_amount,
                game_host_amount=request.game_host_amount,
                game_play_amount=request.game_play_amount,
                game_play_step=request.game_play_step,
                submission_amount=request.submission_amount,
                chat_drop_percent=request.chat_drop_percent,
                chat_drop_amount=request.chat_drop_amount,
                chat_drop_cooldown_seconds=request.chat_drop_cooldown_seconds,
                referral_amount=request.referral_amount,
                daily_cap=request.daily_cap,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return DepartmentAllowanceSettingsResponse(
            checkin_amount=settings.checkin_amount,
            event_amount=settings.event_amount,
            game_host_amount=settings.game_host_amount,
            game_play_amount=settings.game_play_amount,
            game_play_step=settings.game_play_step,
            submission_amount=settings.submission_amount,
            chat_drop_percent=settings.chat_drop_percent,
            chat_drop_amount=settings.chat_drop_amount,
            chat_drop_cooldown_seconds=settings.chat_drop_cooldown_seconds,
            referral_amount=settings.referral_amount,
            daily_cap=settings.daily_cap,
        )

    @app.get(
        "/internal/game/liar-dice/settings",
        response_model=LiarDiceSettingsResponse,
    )
    def liar_dice_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> LiarDiceSettingsResponse:
        settings = repository.get_liar_dice_settings()
        return LiarDiceSettingsResponse(turn_seconds=settings.turn_seconds, enabled=settings.enabled, min_players=settings.min_players)

    @app.patch(
        "/internal/game/liar-dice/settings",
        response_model=LiarDiceSettingsResponse,
    )
    def set_liar_dice_settings(
        request: SetLiarDiceSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> LiarDiceSettingsResponse:
        try:
            settings = repository.set_liar_dice_settings(
                turn_seconds=request.turn_seconds,
                enabled=request.enabled,
                min_players=request.min_players,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return LiarDiceSettingsResponse(turn_seconds=settings.turn_seconds, enabled=settings.enabled, min_players=settings.min_players)

    @app.get(
        "/internal/game/truth-trade/settings",
        response_model=TruthTradeSettingsResponse,
    )
    def truth_trade_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> TruthTradeSettingsResponse:
        settings = repository.get_truth_trade_settings()
        return TruthTradeSettingsResponse(
            question_timeout_seconds=settings.question_timeout_seconds,
            answer_timeout_seconds=settings.answer_timeout_seconds,
            min_players=settings.min_players,
            enabled=settings.enabled,
        )

    @app.patch(
        "/internal/game/truth-trade/settings",
        response_model=TruthTradeSettingsResponse,
    )
    def set_truth_trade_settings(
        request: SetTruthTradeSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> TruthTradeSettingsResponse:
        try:
            settings = repository.set_truth_trade_settings(
                question_timeout_seconds=request.question_timeout_seconds,
                answer_timeout_seconds=request.answer_timeout_seconds,
                min_players=request.min_players,
                enabled=request.enabled,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return TruthTradeSettingsResponse(
            question_timeout_seconds=settings.question_timeout_seconds,
            answer_timeout_seconds=settings.answer_timeout_seconds,
            min_players=settings.min_players,
            enabled=settings.enabled,
        )

    @app.get(
        "/internal/game/estrus/settings",
        response_model=EstrusSettingsResponse,
    )
    def estrus_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> EstrusSettingsResponse:
        settings = repository.get_estrus_settings()
        return _estrus_settings_response(settings)

    @app.patch(
        "/internal/game/estrus/settings",
        response_model=EstrusSettingsResponse,
    )
    def set_estrus_settings(
        request: SetEstrusSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> EstrusSettingsResponse:
        try:
            settings = repository.set_estrus_settings(
                enabled=request.enabled,
                climax_threshold=request.climax_threshold,
                heat_p0=request.heat_p0,
                heat_p1=request.heat_p1,
                heat_p2=request.heat_p2,
                coin_p0=request.coin_p0,
                coin_p1=request.coin_p1,
                coin_p2=request.coin_p2,
                chop_cooldown_seconds=request.chop_cooldown_seconds,
                chopper_rank_quotas=(
                    dict(request.chopper_rank_quotas)
                    if request.chopper_rank_quotas
                    else None
                ),
                combo_chop_enabled=request.combo_chop_enabled,
                g_spot_percent=request.g_spot_percent,
                g_spot_heat_bonus=request.g_spot_heat_bonus,
                heat_value_0=request.heat_value_0,
                heat_value_1=request.heat_value_1,
                heat_value_2=request.heat_value_2,
                chopper_coin_p0=request.chopper_coin_p0,
                chopper_coin_p1=request.chopper_coin_p1,
                chopper_coin_p2=request.chopper_coin_p2,
                coins_linked=request.coins_linked,
                target_daily_limit=request.target_daily_limit,
                chopper_fixed_coins=request.chopper_fixed_coins,
                target_fixed_coins=request.target_fixed_coins,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _estrus_settings_response(settings)

    @app.post("/internal/integration/users/match")
    def integration_match_users(
        request: IntegrationMatchRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> dict:
        provided = [
            value
            for value in (
                request.name,
                request.platform_id,
                request.employee_number,
            )
            if value
        ]
        if len(provided) != 1:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "name / platform_id / employee_number 三选一",
            )
        match_status, matches = repository.integration_match_users(
            name=request.name,
            platform_id=request.platform_id,
            employee_number=request.employee_number,
        )
        return {"status": match_status, "matches": matches}

    @app.get("/internal/integration/users/{platform_id}/balance")
    def integration_get_balance(
        platform_id: str, _: Annotated[None, Depends(authorize)]
    ) -> dict:
        view = repository.integration_get_balance(platform_id)
        if view is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                f"没找到员工（platform_id={platform_id}）",
            )
        return view

    @app.get("/internal/integration/users/{platform_id}/game-quota")
    def integration_game_quota(
        platform_id: str, _: Annotated[None, Depends(authorize)]
    ) -> dict:
        quota = repository.integration_game_quota(platform_id, clock())
        if quota is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                f"没找到员工（platform_id={platform_id}）",
            )
        return quota

    @app.post("/internal/integration/games/rounds")
    def integration_complete_game_round(
        request: IntegrationGameRoundRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> dict:
        result = repository.integration_record_game_round(
            request.platform_id, request.game_id, request.round_id, clock()
        )
        if result is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "没找到员工")
        return result

    def _integration_coin(
        request: IntegrationCoinRequest, action: str
    ) -> JSONResponse:
        _, status_code, body = repository.integration_coin_adjust(
            platform_id=request.platform_id,
            amount=request.amount,
            action=action,
            reason=request.reason,
            idempotency_key=request.idempotency_key,
            allow_partial=request.allow_partial,
            now=clock(),
        )
        return JSONResponse(body, status_code=status_code)

    @app.post("/internal/integration/coins/grant")
    def integration_grant_coins(
        request: IntegrationCoinRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> JSONResponse:
        return _integration_coin(request, "grant")

    @app.post("/internal/integration/coins/deduct")
    def integration_deduct_coins(
        request: IntegrationCoinRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> JSONResponse:
        return _integration_coin(request, "deduct")

    @app.patch(
        "/internal/game/discipline-fine/settings",
        response_model=DisciplineFineSettingsResponse,
    )
    def set_discipline_fine_settings(
        request: SetDisciplineFineSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> DisciplineFineSettingsResponse:
        try:
            settings = repository.set_discipline_fine_settings(
                enabled=request.enabled,
                amount=request.amount,
                kickback_percent=request.kickback_percent,
                rank_quotas=request.rank_quotas,
                cooldown_minutes=request.cooldown_minutes,
                target_daily_limit=request.target_daily_limit,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return DisciplineFineSettingsResponse(
            enabled=settings.enabled,
            amount=settings.amount,
            kickback_percent=settings.kickback_percent,
            rank_quotas=settings.rank_quotas,
            cooldown_minutes=settings.cooldown_minutes,
            target_daily_limit=settings.target_daily_limit,
        )

    @app.get(
        "/internal/game/discipline-fine/records",
        response_model=PaginatedDisciplineFineRecordsResponse,
    )
    def discipline_fine_records(
        _: Annotated[None, Depends(authorize)],
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> PaginatedDisciplineFineRecordsResponse:
        items, total = repository.list_discipline_fine_records(
            page=page, page_size=page_size
        )
        return PaginatedDisciplineFineRecordsResponse(
            items=[
                DisciplineFineRecordResponse(
                    id=item.id,
                    issuer_display_name=item.issuer_display_name,
                    target_display_name=item.target_display_name,
                    group_name=item.group_name,
                    amount=item.amount,
                    kickback=item.kickback,
                    reason=item.reason,
                    via_reply=item.via_reply,
                    created_at=item.created_at,
                    revoked_at=item.revoked_at,
                )
                for item in items
            ],
            total=total,
            page=page,
            page_size=page_size,
        )

    @app.post(
        "/internal/game/discipline-fine/records/{record_id}/revoke",
        response_model=DisciplineFineRevokeResponse,
    )
    def revoke_discipline_fine_record(
        record_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> DisciplineFineRevokeResponse:
        result = repository.revoke_discipline_fine(record_id, clock())
        if result == "not_found":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "罚款记录不存在")
        return DisciplineFineRevokeResponse(status=result)

    @app.get(
        "/internal/game/birthday/members",
        response_model=list[BirthdayMemberResponse],
    )
    def birthday_members(
        _: Annotated[None, Depends(authorize)],
        now: datetime | None = Query(default=None),
    ) -> list[BirthdayMemberResponse]:
        now = datetime.now(ZoneInfo("Asia/Shanghai")) if now is None else now
        return [
            BirthdayMemberResponse(
                platform_id=row.platform_id,
                display_name=row.display_name,
                employee_number=row.employee_number,
                month=row.month,
                day=row.day,
                visibility=row.visibility,
                is_today=row.is_today,
            )
            for row in repository.list_birthday_members(now)
        ]

    @app.post(
        "/internal/game/birthday/greet",
        response_model=BirthdayGreetResponse,
    )
    def greet_birthday(
        request: BirthdayGreetRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> BirthdayGreetResponse:
        text = repository.greet_birthday_manually(
            request.platform_id, request.now, dry_run=request.dry_run
        )
        if text is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "员工不存在")
        return BirthdayGreetResponse(
            text=text, dry_run=request.dry_run, delivered=not request.dry_run
        )


    @app.get(
        "/internal/game/hide-and-seek/scenes",
        response_model=PaginatedHideAndSeekScenesResponse,
    )
    def hide_and_seek_scenes(
        _: Annotated[None, Depends(authorize)],
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ) -> PaginatedHideAndSeekScenesResponse:
        scenes, total = repository.list_hide_and_seek_scenes_page(page, page_size)
        return PaginatedHideAndSeekScenesResponse(
            items=[_hide_and_seek_scene_response(scene) for scene in scenes],
            page=page,
            page_size=page_size,
            total=total,
            pages=(total + page_size - 1) // page_size,
        )

    @app.post(
        "/internal/game/hide-and-seek/scenes",
        response_model=HideAndSeekSceneResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_hide_and_seek_scene(
        request: CreateHideAndSeekSceneRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> HideAndSeekSceneResponse:
        try:
            scene = repository.create_hide_and_seek_scene(request.name)
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _hide_and_seek_scene_response(scene)

    @app.put(
        "/internal/game/hide-and-seek/scenes/{scene_id}",
        response_model=HideAndSeekSceneResponse,
    )
    def update_hide_and_seek_scene(
        scene_id: UUID,
        request: UpdateHideAndSeekSceneRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> HideAndSeekSceneResponse:
        try:
            scene = repository.update_hide_and_seek_scene(
                scene_id, request.name, request.enabled
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _hide_and_seek_scene_response(scene)

    @app.delete(
        "/internal/game/hide-and-seek/scenes/{scene_id}",
        response_model=AcceptedResponse,
    )
    def delete_hide_and_seek_scene(
        scene_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(accepted=repository.delete_hide_and_seek_scene(scene_id))

    @app.get(
        "/internal/game/memory-assessment/settings",
        response_model=MemoryAssessmentSettingsResponse,
    )
    def memory_assessment_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> MemoryAssessmentSettingsResponse:
        return _memory_assessment_settings_response(repository)

    @app.patch(
        "/internal/game/memory-assessment/settings",
        response_model=MemoryAssessmentSettingsResponse,
    )
    def set_memory_assessment_settings(
        request: SetMemoryAssessmentSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> MemoryAssessmentSettingsResponse:
        try:
            repository.set_memory_assessment_settings(
                enabled=request.enabled,
                single_daily_limit=request.single_daily_limit,
                single_recall_seconds=request.single_recall_seconds,
                single_answer_timeout_seconds=request.single_answer_timeout_seconds,
                single_decision_timeout_seconds=request.single_decision_timeout_seconds,
                duel_recall_seconds=request.duel_recall_seconds,
                duel_difficulty_level=request.duel_difficulty_level,
                duel_base_pool=request.duel_base_pool,
                duel_wrong_freeze=request.duel_wrong_freeze,
                duel_wrong_limit=request.duel_wrong_limit,
                duel_answer_timeout_minutes=request.duel_answer_timeout_minutes,
                duel_signup_timeout_minutes=request.duel_signup_timeout_minutes,
                character_set=request.character_set,
                levels=[
                    MemoryAssessmentLevelRule(
                        level=rule.level,
                        answer_length=rule.answer_length,
                        reward=rule.reward,
                    )
                    for rule in request.levels
                ],
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _memory_assessment_settings_response(repository)

    @app.get(
        "/internal/game/undercover/settings",
        response_model=UndercoverSettingsResponse,
    )
    def undercover_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> UndercoverSettingsResponse:
        return _undercover_settings_response(repository)

    @app.patch(
        "/internal/game/undercover/settings",
        response_model=UndercoverSettingsResponse,
    )
    def set_undercover_settings(
        request: SetUndercoverSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> UndercoverSettingsResponse:
        try:
            repository.set_undercover_settings(
                request.enabled,
                request.vote_seconds,
                request.whiteboard_win_remaining,
                [
                    UndercoverRoleRule(
                        player_count=role.player_count,
                        civilian_count=role.civilian_count,
                        undercover_count=role.undercover_count,
                        whiteboard_count=role.whiteboard_count,
                    )
                    for role in request.roles
                ],
                signup_timeout_minutes=request.signup_timeout_minutes,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _undercover_settings_response(repository)

    @app.get(
        "/internal/game/undercover/session",
        response_model=UndercoverSessionResponse,
    )
    def undercover_session(
        _: Annotated[None, Depends(authorize)],
    ) -> UndercoverSessionResponse:
        summary = repository.undercover_session_summary()
        return UndercoverSessionResponse(
            state=summary.state,
            target_player_count=summary.target_player_count,
            player_count=summary.player_count,
            queued_count=summary.queued_count,
            current_vote_round=summary.current_vote_round,
            vote_deadline=summary.vote_deadline,
        )

    @app.get(
        "/internal/game/blame-bomb/settings",
        response_model=BlameGameSettingsResponse,
    )
    def blame_game_settings(
        _: Annotated[None, Depends(authorize)],
    ) -> BlameGameSettingsResponse:
        return _blame_game_settings_response(repository)

    @app.patch(
        "/internal/game/blame-bomb/settings",
        response_model=BlameGameSettingsResponse,
    )
    def set_blame_game_settings(
        request: SetBlameGameSettingsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> BlameGameSettingsResponse:
        try:
            repository.set_blame_game_settings(
                request.enabled,
                request.signup_timeout_seconds,
                request.turn_timeout_seconds,
                [
                    (
                        duration.player_count,
                        duration.minimum_seconds,
                        duration.maximum_seconds,
                    )
                    for duration in request.durations
                ],
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _blame_game_settings_response(repository)

    @app.get(
        "/internal/game/blame-bomb/incidents",
        response_model=PaginatedBlameIncidentCardsResponse,
    )
    def blame_incident_cards(
        _: Annotated[None, Depends(authorize)],
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ) -> PaginatedBlameIncidentCardsResponse:
        cards, total = repository.list_blame_incident_cards_page(page, page_size)
        return PaginatedBlameIncidentCardsResponse(
            items=[_blame_incident_card_response(card) for card in cards],
            page=page,
            page_size=page_size,
            total=total,
            pages=(total + page_size - 1) // page_size,
        )

    @app.post(
        "/internal/game/blame-bomb/incidents",
        response_model=BlameIncidentCardResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_blame_incident_card(
        request: CreateBlameIncidentCardRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> BlameIncidentCardResponse:
        try:
            card = repository.create_blame_incident_card(
                request.name, request.description, request.keywords
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _blame_incident_card_response(card)

    @app.put(
        "/internal/game/blame-bomb/incidents/{card_id}",
        response_model=BlameIncidentCardResponse,
    )
    def update_blame_incident_card(
        card_id: UUID,
        request: UpdateBlameIncidentCardRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> BlameIncidentCardResponse:
        try:
            card = repository.update_blame_incident_card(
                card_id,
                request.name,
                request.description,
                request.keywords,
                request.enabled,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _blame_incident_card_response(card)

    @app.delete(
        "/internal/game/blame-bomb/incidents/{card_id}",
        response_model=AcceptedResponse,
    )
    def delete_blame_incident_card(
        card_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(
            accepted=repository.delete_blame_incident_card(card_id)
        )

    @app.get(
        "/internal/game/blame-bomb/session",
        response_model=BlameGameSessionResponse,
    )
    def blame_game_session(
        _: Annotated[None, Depends(authorize)],
    ) -> BlameGameSessionResponse:
        return _blame_game_session_response(repository, clock())

    @app.post(
        "/internal/game/blame-bomb/end",
        response_model=AcceptedResponse,
    )
    def end_blame_game(
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        result = repository.admin_end_blame_game(clock())
        return AcceptedResponse(
            accepted=result.status in {"cancelled", "settled", "signup_expired"}
        )

    @app.get(
        "/internal/random-event-submissions",
    )
    def random_event_submissions(
        _: Annotated[None, Depends(authorize)],
        status_filter: str | None = Query(None, alias="status"),
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ) -> dict:
        allowed = {
            "draft", "cancelled", "pending", "approved", "rejected",
            "withdrawn", "expired",
        }
        if status_filter is not None and status_filter not in allowed:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "投稿状态无效")
        rows, total = repository.list_random_event_submissions(
            status_filter, page, page_size
        )
        return {
            "items": [
                _random_event_submission_response(submission, user)
                for submission, user in rows
            ],
            "page": page,
            "page_size": page_size,
            "total": total,
            "pages": (total + page_size - 1) // page_size,
        }

    @app.get("/internal/random-event-submissions/{submission_id}")
    def random_event_submission(
        submission_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> dict:
        row = repository.random_event_submission_with_user(submission_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "投稿不存在")
        return _random_event_submission_response(*row)

    @app.patch("/internal/random-event-submissions/{submission_id}")
    def update_random_event_submission(
        submission_id: UUID,
        request: dict,
        _: Annotated[None, Depends(authorize)],
    ) -> dict:
        try:
            repository.update_random_event_submission_content(
                submission_id,
                request["content"],
                datetime.fromisoformat(str(request["now"])),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        row = repository.random_event_submission_with_user(submission_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "投稿不存在")
        return _random_event_submission_response(*row)

    @app.post("/internal/random-event-submissions/{submission_id}/approve")
    def approve_random_event_submission(
        submission_id: UUID,
        request: dict,
        _: Annotated[None, Depends(authorize)],
    ) -> dict:
        try:
            repository.approve_random_event_submission(
                submission_id,
                str(request.get("reviewer", "")),
                datetime.fromisoformat(str(request["now"])),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        row = repository.random_event_submission_with_user(submission_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "投稿不存在")
        return _random_event_submission_response(*row)

    @app.post("/internal/random-event-submissions/{submission_id}/reject")
    def reject_random_event_submission(
        submission_id: UUID,
        request: dict,
        _: Annotated[None, Depends(authorize)],
    ) -> dict:
        try:
            repository.reject_random_event_submission(
                submission_id,
                str(request.get("reviewer", "")),
                str(request.get("reason", "")),
                datetime.fromisoformat(str(request["now"])),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        row = repository.random_event_submission_with_user(submission_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "投稿不存在")
        return _random_event_submission_response(*row)

    @app.get(
        "/internal/game/random-events/scenes",
        response_model=PaginatedRandomEventScenesResponse,
    )
    def random_event_scenes(
        _: Annotated[None, Depends(authorize)],
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ) -> PaginatedRandomEventScenesResponse:
        scenes, total = repository.list_random_event_scenes_page(page, page_size)
        return PaginatedRandomEventScenesResponse(
            items=[_random_event_scene_response(scene) for scene in scenes],
            page=page,
            page_size=page_size,
            total=total,
            pages=(total + page_size - 1) // page_size,
        )

    @app.post(
        "/internal/game/random-events/scenes",
        response_model=RandomEventSceneResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_random_event_scene(
        request: CreateRandomEventSceneRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> RandomEventSceneResponse:
        try:
            scene = repository.create_random_event_scene(
                request.name,
                request.signup_text,
                [event.model_dump() for event in request.events] or request.openings,
                request.reward,
                request.target_rounds,
                [(seat.role, seat.capacity) for seat in request.seats],
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _random_event_scene_response(scene)

    @app.put(
        "/internal/game/random-events/scenes/{scene_id}",
        response_model=RandomEventSceneResponse,
    )
    def update_random_event_scene(
        scene_id: UUID,
        request: UpdateRandomEventSceneRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> RandomEventSceneResponse:
        try:
            scene = repository.update_random_event_scene(
                scene_id,
                request.name,
                request.signup_text,
                [event.model_dump() for event in request.events] or request.openings,
                request.reward,
                request.target_rounds,
                [(seat.role, seat.capacity) for seat in request.seats],
                request.enabled,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _random_event_scene_response(scene)

    @app.delete(
        "/internal/game/random-events/scenes/{scene_id}",
        response_model=AcceptedResponse,
    )
    def delete_random_event_scene(
        scene_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(accepted=repository.delete_random_event_scene(scene_id))

    @app.get(
        "/internal/game/random-events/history",
        response_model=PaginatedRandomEventSchedulesResponse,
    )
    def random_event_history(
        _: Annotated[None, Depends(authorize)],
        status_filter: Annotated[
            Literal["ended", "dissolved", "skipped", "cancelled"] | None,
            Query(alias="status"),
        ] = None,
        group_chat_id: UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
    ) -> PaginatedRandomEventSchedulesResponse:
        try:
            items, total = repository.list_random_event_history_page(
                clock(),
                page,
                page_size,
                status_filter=status_filter,
                group_chat_id=group_chat_id,
                start_date=start_date,
                end_date=end_date,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return PaginatedRandomEventSchedulesResponse(
            items=[_random_event_schedule_response(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
            pages=(total + page_size - 1) // page_size,
        )

    @app.get(
        "/internal/game/random-events/vote",
        response_model=RandomEventVoteResponse,
    )
    def random_event_vote(
        _: Annotated[None, Depends(authorize)],
    ) -> RandomEventVoteResponse:
        return RandomEventVoteResponse(
            poll=_random_event_poll_report_response(
                repository.random_event_poll_report()
            )
        )

    @app.post(
        "/internal/game/random-events/vote/close",
        response_model=RandomEventVoteResponse,
    )
    def close_random_event_vote(
        request: RandomEventVoteCloseRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> RandomEventVoteResponse:
        repository.close_random_event_poll(
            clock(), winner_position=request.winner_position, force=True
        )
        return RandomEventVoteResponse(
            poll=_random_event_poll_report_response(
                repository.random_event_poll_report()
            )
        )

    @app.post(
        "/internal/game/random-events/vote/cancel",
        response_model=RandomEventVoteResponse,
    )
    def cancel_random_event_vote(
        _: Annotated[None, Depends(authorize)],
    ) -> RandomEventVoteResponse:
        repository.cancel_random_event_poll(clock())
        return RandomEventVoteResponse(
            poll=_random_event_poll_report_response(
                repository.random_event_poll_report()
            )
        )

    @app.get(
        "/internal/game/random-events/today",
        response_model=list[RandomEventScheduleResponse],
    )
    def today_random_event_schedules(
        _: Annotated[None, Depends(authorize)],
    ) -> list[RandomEventScheduleResponse]:
        return [
            _random_event_schedule_response(schedule)
            for schedule in repository.list_today_random_event_schedules(clock())
        ]

    @app.patch(
        "/internal/game/random-events/today/{schedule_id}",
        response_model=RandomEventScheduleResponse,
    )
    def reschedule_random_event(
        schedule_id: UUID,
        request: RescheduleRandomEventRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> RandomEventScheduleResponse:
        try:
            schedule = repository.reschedule_random_event(
                schedule_id, request.scheduled_at, clock()
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        return _random_event_schedule_response(schedule)

    @app.post(
        "/internal/game/random-events/today",
        response_model=RandomEventScheduleResponse,
    )
    def create_today_random_event(
        request: CreateTodayRandomEventRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> RandomEventScheduleResponse:
        try:
            return _random_event_schedule_response(
                repository.create_today_random_event(
                    request.scene_id,
                    request.event_name,
                    request.scheduled_at,
                    clock(),
                    request.group_chat_id,
                )
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))

    @app.delete(
        "/internal/game/random-events/today/{schedule_id}",
        response_model=AcceptedResponse,
    )
    def delete_today_random_event(
        schedule_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(
            accepted=repository.delete_today_random_event(schedule_id, clock())
        )

    @app.post(
        "/internal/game/random-events/today/{schedule_id}/trigger",
        response_model=RandomEventScheduleResponse,
    )
    def trigger_random_event(
        schedule_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> RandomEventScheduleResponse:
        try:
            return _random_event_schedule_response(
                repository.trigger_random_event(schedule_id, clock())
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))

    @app.get(
        "/internal/game/random-events/today/{schedule_id}/details",
        response_model=RandomEventDetailsResponse,
    )
    def random_event_details(
        schedule_id: UUID,
        _: Annotated[None, Depends(authorize)],
    ) -> RandomEventDetailsResponse:
        try:
            return RandomEventDetailsResponse(
                items=[
                    {"display_name": name, "content": content, "occurred_at": occurred_at}
                    for name, content, occurred_at in repository.list_random_event_details(schedule_id)
                ],
                tips=[
                    {
                        "sender_display_name": sender,
                        "recipient_display_name": recipient,
                        "amount": amount,
                        "created_at": created_at,
                    }
                    for sender, recipient, amount, created_at in repository.list_random_event_tips(schedule_id)
                ],
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))

    @app.post("/internal/daily-jobs/run", response_model=AcceptedResponse)
    def run_daily_jobs(
        request: DailyJobsRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        repository.run_daily_jobs(request.now)
        repository.run_stock_jobs(request.now)
        repository.advance_chess_deadlines(request.now)
        if doudizhu_game_id or club_game_id:
            repository.advance_doudizhu_deadlines(request.now)
        if drawguess_game_id or club_game_id:
            repository.advance_drawguess_deadlines(request.now)
        if mistrealm_enabled:
            repository.advance_mistrealm_deadlines(request.now)
        if club_game_id:
            repository.advance_club_card_deadlines(request.now)
            repository.advance_mahjong_deadlines(request.now)
        return AcceptedResponse(accepted=True)

    @app.get(
        "/internal/admin/login/lease",
        response_model=ManualLoginLeaseResponse | None,
    )
    def manual_login_lease(
        _: Annotated[None, Depends(authorize)],
    ) -> ManualLoginLeaseResponse | None:
        lease = repository.manual_login_lease(clock())
        return None if lease is None else _manual_login_lease_response(lease)

    @app.post(
        "/internal/admin/login/start", response_model=ManualLoginLeaseResponse
    )
    def start_manual_login(
        request: ManualLoginActorRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> ManualLoginLeaseResponse:
        try:
            lease = repository.start_manual_login(
                request.operator_id, request.operator_name, clock()
            )
        except ManualLoginBusyError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        return _manual_login_lease_response(lease)

    @app.post(
        "/internal/admin/login/finish", response_model=AcceptedResponse
    )
    def finish_manual_login(
        request: ManualLoginActorRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        try:
            repository.finish_manual_login(request.operator_id, clock())
        except ManualLoginOwnerError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error))
        return AcceptedResponse(accepted=True)

    @app.post(
        "/internal/admin/login/cancel", response_model=AcceptedResponse
    )
    def cancel_manual_login(
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(accepted=repository.cancel_manual_login(clock()))

    @app.post("/internal/worker-commands", response_model=WorkerCommandResponse)
    def enqueue_worker_command(
        request: WorkerCommandRequest, _: Annotated[None, Depends(authorize)]
    ) -> WorkerCommandResponse:
        return _worker_command_response(
            repository.enqueue_worker_command(request.command)
        )

    @app.post(
        "/internal/group-bans/{request_id}/begin-execution",
        response_model=GroupBanExecutionResponse | None,
    )
    def begin_group_ban_execution(
        request_id: UUID,
        request: GroupBanBeginRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> GroupBanExecutionResponse | None:
        execution = repository.claim_group_ban_execution(request_id, request.now)
        return None if execution is None else GroupBanExecutionResponse(
            chatroom_id=execution.chatroom_id,
            target_platform_id=execution.target_platform_id,
        )

    @app.post(
        "/internal/group-bans/{request_id}/complete",
        response_model=AcceptedResponse,
    )
    def complete_group_ban_execution(
        request_id: UUID,
        request: GroupBanCompleteRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        return AcceptedResponse(accepted=repository.complete_group_ban_execution(
            request_id, request.outcome, request.detail, request.now,
        ))

    @app.post(
        "/internal/worker-commands/claim",
        response_model=WorkerCommandResponse | None,
    )
    def claim_worker_command(
        request: ClaimRequest, _: Annotated[None, Depends(authorize)]
    ) -> WorkerCommandResponse | None:
        record = repository.claim_worker_command(
            request.worker_id, request.now, request.lease_seconds
        )
        return None if record is None else _worker_command_response(record)

    @app.post(
        "/internal/worker-commands/{command_id}/complete",
        response_model=AcceptedResponse,
    )
    def complete_worker_command(
        command_id: UUID,
        request: CompleteWorkerCommandRequest,
        _: Annotated[None, Depends(authorize)],
    ) -> AcceptedResponse:
        accepted = repository.complete_worker_command(
            command_id,
            request.worker_id,
            request.lease_token,
            request.status,
            request.now,
        )
        return AcceptedResponse(accepted=accepted)

    @app.get("/healthz", response_model=HealthResponse)
    def health(response: Response) -> HealthResponse:
        try:
            record = _latest_heartbeat(repository)
            bootstrap_ready = (
                not require_group_chat_bootstrap
                or repository.group_chat_bootstrap_ready()
            )
        except SQLAlchemyError:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return HealthResponse(
                database_available=False,
                latest_worker_heartbeat_age_seconds=None,
            )
        if not bootstrap_ready:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        age = None
        if record is not None:
            age = max(0.0, (clock() - record.recorded_at).total_seconds())
        return HealthResponse(
            database_available=True,
            latest_worker_heartbeat_age_seconds=age,
        )

    return app


def _ensure_primary_group(
    repository: CoreRepository, chat_url: str | None
) -> bool:
    try:
        if repository.group_chat_bootstrap_ready():
            return True
        if chat_url is None:
            return False
        repository.bootstrap_primary_group(chat_url, beijing_now())
        return repository.group_chat_bootstrap_ready()
    except (SQLAlchemyError, ValueError):
        return False


def _group_chat_response(group, runtime) -> GroupChatResponse:
    return GroupChatResponse(
        id=group.id,
        name=group.name,
        chat_url=group.chat_url,
        chatroom_id=group.chatroom_id,
        listening_enabled=group.listening_enabled,
        games_enabled=group.games_enabled,
        enabled_game_types=[
            game_type
            for game_type in group.enabled_game_types
            if game_type in GROUP_GAME_TYPES
        ],
        ban_operator_platform_ids=list(group.ban_operator_platform_ids),
        random_events_enabled=group.random_events_enabled,
        announcements_enabled=group.announcements_enabled,
        adult_shop_enabled=group.adult_shop_enabled,
        performances_enabled=group.performances_enabled,
        birthdays_enabled=group.birthdays_enabled,
        created_at=group.created_at,
        updated_at=group.updated_at,
        deleted_at=group.deleted_at,
        runtime=None
        if runtime is None
        else GroupChatRuntimeResponse(
            connection_state=runtime.connection_state,
            last_connected_at=runtime.last_connected_at,
            last_inbound_at=runtime.last_inbound_at,
            last_outbound_at=runtime.last_outbound_at,
            last_error_summary=runtime.last_error_summary,
            worker_id=runtime.worker_id,
            updated_at=runtime.updated_at,
        ),
    )


def _performance_response(view) -> PerformanceResponse:
    return PerformanceResponse(
        id=view.id,
        owner_platform_id=view.owner_platform_id,
        owner_display_name=view.owner_display_name,
        group_chat_id=view.group_chat_id,
        title=view.title,
        introduction=view.introduction,
        scheduled_at=view.scheduled_at,
        event_date=view.event_date,
        participant_names=list(view.participant_names),
        cover_url=view.cover_url,
        cover_alt=view.cover_alt,
        state=view.state,
        pre_notice_sent_at=view.pre_notice_sent_at,
        tipping_deadline=view.tipping_deadline,
        reviewed_by=view.reviewed_by,
        reviewed_at=view.reviewed_at,
        rejection_reason=view.rejection_reason,
        cancellation_reason=view.cancellation_reason,
        cancelled_at=view.cancelled_at,
        started_at=view.started_at,
        ended_at=view.ended_at,
        tips=[
            PerformanceTipResponse(
                sender_display_name=tip.sender_display_name,
                recipient_display_name=tip.recipient_display_name,
                amount=tip.amount,
                created_at=tip.created_at,
            )
            for tip in view.tips
        ],
        audit_events=[
            PerformanceAuditResponse(
                event_type=event.event_type,
                actor=event.actor,
                payload=event.payload,
                created_at=event.created_at,
            )
            for event in view.audit_events
        ],
        extension=None
        if view.extension is None
        else PerformanceExtensionResponse(
            id=view.extension.id,
            reservation_id=view.extension.reservation_id,
            duration_minutes=view.extension.duration_minutes,
            original_scheduled_at=view.extension.original_scheduled_at,
            proposed_scheduled_at=view.extension.proposed_scheduled_at,
            state=view.extension.state,
            rejection_reason=view.extension.rejection_reason,
            requested_at=view.extension.requested_at,
            reviewed_at=view.extension.reviewed_at,
        ),
    )


def _latest_heartbeat(repository: CoreRepository) -> WorkerInstanceRecord | None:
    with repository._session() as session:
        return session.scalar(
            select(WorkerInstanceRecord)
            .order_by(WorkerInstanceRecord.recorded_at.desc())
            .limit(1)
        )


def _heartbeat_response(record: WorkerInstanceRecord) -> HeartbeatResponse:
    return HeartbeatResponse(
        worker_id=record.worker_id,
        login_state=record.login_state,
        recorded_at=record.recorded_at,
        listening=record.listening,
        listening_desired=record.listening_desired,
        bot_delivery_state=record.bot_delivery_state,
        bot_delivery_error=record.bot_delivery_error,
    )


def _manual_login_lease_response(lease: ManualLoginLease) -> ManualLoginLeaseResponse:
    return ManualLoginLeaseResponse(
        operator_id=lease.operator_id,
        operator_name=lease.operator_name,
        expires_at=lease.expires_at,
    )


def _worker_command_response(record: WorkerCommandRecord) -> WorkerCommandResponse:
    return WorkerCommandResponse(
        id=record.id,
        command=record.command,
        status=record.status,
        lease_token=record.lease_token,
        lease_expires_at=record.lease_expires_at,
    )


def _item_response(record) -> ItemResponse:
    return ItemResponse(
        public_number=record.public_number,
        name=record.name,
        description=record.description,
        price=record.price,
        stock=record.stock,
        unlimited_stock=record.unlimited_stock,
        system_key=record.system_key,
        effect_type=record.effect_type,
        scratch_reward_min=record.scratch_reward_min,
        scratch_reward_max=record.scratch_reward_max,
        minimum_rank_order=record.minimum_rank_order,
        enabled=record.enabled,
        category=record.category,
        daily_purchase_limit=record.daily_purchase_limit,
    )


def _rank_response(record) -> RankResponse:
    return RankResponse(
        id=record.id,
        sort_order=record.sort_order,
        name=record.name,
        level_label=record.level_label,
        promotion_price=record.promotion_price,
        checkin_reward=record.checkin_reward,
        vote_weight=record.vote_weight,
        multiplayer_game_limit=record.multiplayer_game_limit,
        has_group_management=record.has_group_management,
        is_board=record.is_board,
        enabled=record.enabled,
    )


def _department_response(record) -> DepartmentResponse:
    return DepartmentResponse(
        id=record.id,
        name=record.name,
        description=record.description,
        is_default=record.is_default,
        enabled=record.enabled,
        allowance_kind=record.allowance_kind,
    )


def _user_response(profile, honor_title=None) -> UserResponse:
    if profile is None:
        raise RuntimeError("employee profile is missing")
    return UserResponse(
        platform_id=profile.user.platform_id,
        honor_title=honor_title,
        display_name=profile.user.display_name,
        platform_nickname=profile.user.platform_nickname,
        employee_number=profile.user.employee_number,
        balance=profile.user.balance,
        joined_at=profile.user.joined_at,
        rank_name=profile.rank.name,
        rank_level_label=profile.rank.level_label,
        department_name=profile.department.name,
    )


def _user_profile_response(profile) -> UserProfileResponse:
    return UserProfileResponse(
        platform_id=profile.user.platform_id,
        display_name=profile.user.display_name,
        balance=profile.user.balance,
        rank=_rank_response(profile.rank),
        department=_department_response(profile.department),
    )


def _promotion_request_response(record) -> PromotionRequestResponse:
    return PromotionRequestResponse(
        number=record.number,
        applicant_platform_id=record.applicant_platform_id,
        applicant_name=record.applicant_name,
        source_rank_name=record.source_rank_name,
        target_rank_name=record.target_rank_name,
        price=record.price,
        state=record.state,
        requested_at=record.requested_at,
        expires_at=record.expires_at,
        decided_at=record.decided_at,
    )


def _department_request_response(record) -> DepartmentRequestResponse:
    return DepartmentRequestResponse(
        number=record.number,
        applicant_platform_id=record.applicant_platform_id,
        applicant_name=record.applicant_name,
        source_department_name=record.source_department_name,
        target_department_name=record.target_department_name,
        state=record.state,
        requested_at=record.requested_at,
        expires_at=record.expires_at,
        decided_at=record.decided_at,
        approver_name=record.approver_name,
        decision=record.decision,
    )


def _game_settings_response(record) -> GameSettingsResponse:
    return GameSettingsResponse(
        currency_name=record.currency_name,
        onboarding_bonus=record.onboarding_bonus,
        checkin_reward=record.checkin_reward,
        weekly_attendance_reward=record.weekly_attendance_reward,
        season_title_minimum_rank_order=(
            record.season_title_minimum_rank_order
        ),
        season_title_daily_reward=record.season_title_daily_reward,
        company_story_novel_url=record.company_story_novel_url,
    )


def _ai_assistant_settings_response(
    repository: CoreRepository,
) -> AIAssistantSettingsResponse:
    settings, quotas = repository.get_ai_assistant_configuration()
    memory = repository.get_ai_memory_settings()
    return AIAssistantSettingsResponse(
        enabled=settings.enabled,
        trigger_prefixes=list(settings.trigger_prefixes),
        persona=settings.persona,
        system_prompt=settings.system_prompt,
        over_limit_reply=settings.over_limit_reply,
        failure_reply=settings.failure_reply,
        max_response_chars=settings.max_response_chars,
        timeout_seconds=settings.timeout_seconds,
        memory_enabled=memory.enabled,
        extraction_prompt=memory.extraction_prompt,
        history_limit=memory.history_limit,
        max_memory_chars=memory.max_memory_chars,
        batch_message_threshold=memory.batch_message_threshold,
        max_entries_per_category=memory.max_entries_per_category,
        candidate_expiry_days=memory.candidate_expiry_days,
        quotas=[
            AIRankQuotaResponse(
                rank_id=quota.rank_id,
                rank_name=quota.rank_name,
                rank_level_label=quota.rank_level_label,
                daily_limit=quota.daily_limit,
            )
            for quota in quotas
        ],
    )


def _ai_player_impression_response(record) -> AIPlayerImpressionResponse:
    return AIPlayerImpressionResponse(
        id=record.id,
        category=record.category,
        content=record.content,
        source=record.source,
        pinned=record.pinned,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _ai_knowledge_card_response(record) -> AIKnowledgeCardResponse:
    return AIKnowledgeCardResponse(
        id=record.id,
        topic=record.topic,
        title=record.title,
        keywords=list(record.keywords),
        content=record.content,
        enabled=record.enabled,
        priority=record.priority,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _ai_player_memory_response(
    repository: CoreRepository, platform_id: str
) -> AIPlayerMemoryResponse:
    result = repository.get_ai_player_memory(platform_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    user, memory = result
    impressions = repository.list_ai_player_impressions(platform_id)
    facts = repository.list_ai_activity_facts(platform_id)
    updated_candidates = [entry.updated_at for entry in impressions]
    if memory is not None:
        updated_candidates.append(memory.updated_at)
    return AIPlayerMemoryResponse(
        platform_id=user.platform_id,
        display_name=user.display_name,
        impressions=[_ai_player_impression_response(entry) for entry in impressions],
        activity_facts=[
            AIActivityFactResponse(
                activity_type=fact.activity_type,
                participation_count=fact.participation_count,
                win_count=fact.win_count,
                loss_count=fact.loss_count,
                last_result=fact.last_result,
                last_result_at=fact.last_result_at,
            )
            for fact in facts
        ],
        legacy_memory_text=memory.memory_text if memory is not None else "",
        updated_at=max(updated_candidates) if updated_candidates else None,
    )


def _activity_settings_response(settings) -> ActivitySettingsResponse:
    return ActivitySettingsResponse(
        rules=[
            ActivityLevelRuleModel(
                level=rule.level,
                character_threshold=rule.character_threshold,
                reward=rule.reward,
            )
            for rule in settings.rules
        ],
        report_times=settings.report_times,
    )


def _random_event_settings_response(settings) -> RandomEventSettingsResponse:
    return RandomEventSettingsResponse(
        schedule_times=settings.schedule_times,
        signup_notice_template=settings.signup_notice_template,
        signup_notice_group_ids=settings.signup_notice_group_ids,
        signup_invite_urls=settings.signup_invite_urls,
        signup_timeout_minutes=settings.signup_timeout_minutes,
        reminder_interval_minutes=settings.reminder_interval_minutes,
        signup_allowed_commands=settings.signup_allowed_commands,
        in_progress_allowed_commands=settings.in_progress_allowed_commands,
        blocked_message=settings.blocked_message,
        submission_enabled=settings.submission_enabled,
        submission_draft_timeout_minutes=settings.submission_draft_timeout_minutes,
        submission_max_participants=settings.submission_max_participants,
        submission_default_target_rounds=settings.submission_default_target_rounds,
        submission_default_event_reward=settings.submission_default_event_reward,
        global_completion_reward=settings.global_completion_reward,
        submission_approval_reward=settings.submission_approval_reward,
        tipping_duration_seconds=settings.tipping_duration_seconds,
        vote_enabled=settings.vote_enabled,
        vote_close_offset_minutes=settings.vote_close_offset_minutes,
        vote_broadcast_interval_minutes=settings.vote_broadcast_interval_minutes,
        vote_random_candidates=settings.vote_random_candidates,
        vote_ad_slot_limit=settings.vote_ad_slot_limit,
        vote_fallback_minutes=settings.vote_fallback_minutes,
        vote_allow_change=settings.vote_allow_change,
    )


def _hide_and_seek_settings_response(settings) -> HideAndSeekSettingsResponse:
    return HideAndSeekSettingsResponse(
        enabled=settings.enabled,
        entry_fee=settings.entry_fee,
        win_reward=settings.win_reward,
        daily_limit=settings.daily_limit,
        selection_timeout_minutes=settings.selection_timeout_minutes,
    )


def _birthday_settings_response(settings) -> BirthdaySettingsResponse:
    return BirthdaySettingsResponse(
        enabled=settings.enabled,
        greet_times=settings.greet_times,
        preview_enabled=settings.preview_enabled,
        preview_time=settings.preview_time,
        gift_amount=settings.gift_amount,
        same_day_backfill=settings.same_day_backfill,
        edit_limit_per_year=settings.edit_limit_per_year,
        checkin_multiplier=settings.checkin_multiplier,
        shop_discount_percent=settings.shop_discount_percent,
        lottery_free_tickets=settings.lottery_free_tickets,
        event_reward_bonus_percent=settings.event_reward_bonus_percent,
        tips_enabled=settings.tips_enabled,
        tip_max_amount=settings.tip_max_amount,
        tip_window_minutes=settings.tip_window_minutes,
        anniversary_enabled=settings.anniversary_enabled,
        greet_template=settings.greet_template,
        preview_template=settings.preview_template,
        tips_summary_template=settings.tips_summary_template,
    )



def _hide_and_seek_scene_response(scene) -> HideAndSeekSceneResponse:
    return HideAndSeekSceneResponse(id=scene.id, name=scene.name, enabled=scene.enabled)


def _memory_assessment_settings_response(
    repository: CoreRepository,
) -> MemoryAssessmentSettingsResponse:
    settings = repository.get_memory_assessment_settings()
    return MemoryAssessmentSettingsResponse(
        enabled=settings.enabled,
        single_daily_limit=settings.single_daily_limit,
        single_recall_seconds=settings.single_recall_seconds,
        single_answer_timeout_seconds=settings.single_answer_timeout_seconds,
        single_decision_timeout_seconds=settings.single_decision_timeout_seconds,
        duel_recall_seconds=settings.duel_recall_seconds,
        duel_difficulty_level=settings.duel_difficulty_level,
        duel_base_pool=settings.duel_base_pool,
        duel_wrong_freeze=settings.duel_wrong_freeze,
        duel_wrong_limit=settings.duel_wrong_limit,
        duel_answer_timeout_minutes=settings.duel_answer_timeout_minutes,
        duel_signup_timeout_minutes=settings.duel_signup_timeout_minutes,
        character_set=settings.character_set,
        levels=[
            MemoryAssessmentLevelRuleModel(
                level=rule.level,
                answer_length=rule.answer_length,
                reward=rule.reward,
            )
            for rule in repository.list_memory_assessment_levels()
        ],
    )


def _undercover_settings_response(repository: CoreRepository) -> UndercoverSettingsResponse:
    settings = repository.get_undercover_settings()
    return UndercoverSettingsResponse(
        enabled=settings.enabled,
        vote_seconds=settings.vote_seconds,
        whiteboard_win_remaining=settings.whiteboard_win_remaining,
        signup_timeout_minutes=settings.signup_timeout_minutes,
        roles=[
            UndercoverRoleRuleModel(
                player_count=rule.player_count,
                civilian_count=rule.civilian_count,
                undercover_count=rule.undercover_count,
                whiteboard_count=rule.whiteboard_count,
            )
            for rule in repository.list_undercover_role_rules()
        ],
    )


def _blame_game_settings_response(
    repository: CoreRepository,
) -> BlameGameSettingsResponse:
    settings = repository.get_blame_game_settings()
    return BlameGameSettingsResponse(
        enabled=settings.enabled,
        signup_timeout_seconds=settings.signup_timeout_seconds,
        turn_timeout_seconds=settings.turn_timeout_seconds,
        durations=[
            BlameGameDurationRuleModel(
                player_count=duration.player_count,
                minimum_seconds=duration.minimum_seconds,
                maximum_seconds=duration.maximum_seconds,
            )
            for duration in settings.durations
        ],
    )


def _blame_incident_card_response(card) -> BlameIncidentCardResponse:
    return BlameIncidentCardResponse(
        id=card.id,
        name=card.name,
        description=card.description,
        keywords=list(card.keywords),
        enabled=card.enabled,
    )


def _blame_game_session_response(
    repository: CoreRepository,
    now: datetime,
) -> BlameGameSessionResponse:
    summary = repository.blame_game_summary(now)
    holder = next(
        (
            player
            for player in summary.players
            if player.seat_number == summary.current_holder_number
        ),
        None,
    )
    incident = None
    if summary.incident_name is not None and summary.incident_description is not None:
        incident = BlameGameIncidentResponse(
            name=summary.incident_name,
            description=summary.incident_description,
            keywords=list(summary.incident_keywords),
        )
    return BlameGameSessionResponse(
        state=summary.state,
        target_player_count=summary.target_player_count,
        players=[
            BlameGamePlayerResponse(
                display_name=player.display_name,
                seat_number=player.seat_number,
                state=player.state,
            )
            for player in summary.players
        ],
        incident=incident,
        current_holder=(
            None
            if holder is None or holder.seat_number is None
            else BlameGameHolderResponse(
                display_name=holder.display_name,
                seat_number=holder.seat_number,
            )
        ),
        temperature=summary.temperature,
    )


def _random_event_scene_response(scene) -> RandomEventSceneResponse:
    return RandomEventSceneResponse(
        id=scene.id,
        name=scene.name,
        signup_text=scene.signup_text,
        openings=scene.openings,
        events=[{"name": event.name, "opening_text": event.opening_text} for event in scene.events],
        reward=scene.reward,
        target_rounds=scene.target_rounds,
        enabled=scene.enabled,
        seats=[{"role": seat.role, "capacity": seat.capacity} for seat in scene.seats],
    )


def _random_event_submission_response(submission, user) -> dict:
    return {
        "id": submission.id,
        "number": submission.number,
        "status": submission.status,
        "current_step": submission.current_step,
        "content": submission.content,
        "target_rounds": submission.target_rounds,
        "event_reward": submission.event_reward,
        "approval_reward": submission.approval_reward,
        "created_at": submission.created_at,
        "updated_at": submission.updated_at,
        "submitted_at": submission.submitted_at,
        "reviewer": submission.reviewer,
        "reviewed_at": submission.reviewed_at,
        "rejection_reason": submission.rejection_reason,
        "scene_id": submission.scene_id,
        "reward_granted_at": submission.reward_granted_at,
        "platform_id": user.platform_id,
        "display_name": user.display_name,
        "employee_number": format_employee_number(user.employee_number),
    }


def _random_event_poll_report_response(report) -> RandomEventPollReportResponse | None:
    if report is None:
        return None
    return RandomEventPollReportResponse(
        id=report.id,
        status=report.status,
        group_name=report.group_name,
        scheduled_at=report.scheduled_at,
        opened_at=report.opened_at,
        closes_at=report.closes_at,
        closed_at=report.closed_at,
        winner_position=report.winner_position,
        fallback_reason=report.fallback_reason,
        total_votes=report.total_votes,
        candidates=[
            RandomEventPollCandidateResponse(
                position=candidate.position,
                source=candidate.source,
                vacant=candidate.vacant,
                scene_name=candidate.scene_name,
                event_name=candidate.event_name,
                seat_summary=candidate.seat_summary,
                reward=candidate.reward,
                target_rounds=candidate.target_rounds,
                votes=candidate.votes,
                voters=list(candidate.voters),
                author_name=candidate.author_name,
            )
            for candidate in report.candidates
        ],
    )


def _random_event_schedule_response(schedule) -> RandomEventScheduleResponse:
    return RandomEventScheduleResponse(
        id=schedule.id,
        group_chat_id=schedule.group_chat_id,
        event_date=schedule.event_date,
        scheduled_at=schedule.scheduled_at,
        status=schedule.status,
        scene_name=schedule.scene_name,
        event_name=schedule.event_name,
        is_cross_day=schedule.is_cross_day,
        has_details=schedule.has_details,
    )


def _company_lottery_settings_response(settings) -> CompanyLotterySettingsResponse:
    return CompanyLotterySettingsResponse(
        enabled=settings.enabled,
        red_pool=settings.red_pool,
        red_count=settings.red_count,
        blue_pool=settings.blue_pool,
        ticket_price=settings.ticket_price,
        head_prize=settings.prizes[PrizeTier.HEAD],
        second_prize=settings.prizes[PrizeTier.SECOND],
        third_prize=settings.prizes[PrizeTier.THIRD],
        fourth_prize=settings.prizes[PrizeTier.FOURTH],
        fifth_prize=settings.prizes[PrizeTier.FIFTH],
        pool_ceiling=settings.pool_ceiling,
        pool_seed=settings.pool_seed,
        per_person_cap=settings.per_person_cap,
        max_tickets_per_day=settings.max_tickets_per_day,
        max_tickets_per_round=settings.max_tickets_per_round,
        draw_hour=settings.draw_hour,
        draw_minute=settings.draw_minute,
        close_offset_minutes=settings.close_offset_minutes,
        notify_offset_minutes=settings.notify_offset_minutes,
        draft_timeout_minutes=settings.draft_timeout_minutes,
        welfare_enabled=settings.welfare_enabled,
        welfare_per_person=settings.welfare_per_person,
        welfare_min_tenure_hours=settings.welfare_min_tenure_hours,
        combinations=settings.combinations,
    )


def _company_lottery_overview_response(
    overview,
) -> CompanyLotteryOverviewResponse:
    return CompanyLotteryOverviewResponse(
        enabled=overview.enabled,
        pool_balance=overview.pool_balance,
        adjustment_balance=overview.adjustment_balance,
        employee_count=overview.employee_count,
        current_round_number=overview.current_round_number,
        rounds=[
            CompanyLotteryRoundSummaryResponse(
                round_number=item.round_number,
                state=item.state,
                open_at=item.open_at,
                close_at=item.close_at,
                draw_at=item.draw_at,
                drawn_at=item.drawn_at,
                tickets_sold=item.tickets_sold,
                gross_amount=item.gross_amount,
                winner_count=item.winner_count,
                payable=item.payable,
                paid_total=item.paid_total,
                pool_opening=item.pool_opening,
                pool_overflow=item.pool_overflow,
                pool_closing=item.pool_closing,
                answer=item.answer,
                salt=item.salt,
            )
            for item in overview.rounds
        ],
        ledger=[
            CompanyLotteryLedgerEntryResponse(
                created_at=item.created_at,
                account=item.account,
                kind=item.kind,
                amount=item.amount,
                balance_after=item.balance_after,
                round_number=item.round_number,
                note=item.note,
            )
            for item in overview.ledger
        ],
        prizes=[
            CompanyLotteryPrizeResponse(
                round_number=item.round_number,
                display_name=item.display_name,
                ticket=item.ticket,
                tier=item.tier,
                merited_amount=item.merited_amount,
                prize_amount=item.prize_amount,
                settled_at=item.settled_at,
            )
            for item in overview.prizes
        ],
        employees=[
            CompanyLotteryEmployeeTotalResponse(
                display_name=item.display_name,
                tickets=item.tickets,
                cost=item.cost,
                prize=item.prize,
                net=item.net,
            )
            for item in overview.employees
        ],
    )


def _template_response(definition, record) -> CommandTemplateResponse:
    return CommandTemplateResponse(
        scenario=definition.scenario,
        label=definition.label,
        template=definition.default if record is None else record.template,
        variables=list(definition.variables),
    )
