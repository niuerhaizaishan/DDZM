let token = sessionStorage.getItem("dzmm-admin-token") || "";
let adminSession = sessionStorage.getItem("dzmm-admin-session") || "";
let identity = JSON.parse(sessionStorage.getItem("dzmm-admin-identity") || "null");
let loginLease = null;
let configurationVersion = null;
let currentState = "unknown";
let currentBotDeliveryState = "unknown";
let currentListening = null;
let currentListeningDesired = null;
let consoleLoading = false;
let refreshLoading = false;
let gameSettings = null;
let profileSettings = null;
let activitySettings = null;
let numberBombSettings = null;
let texasHoldemSettings = null;
let clubEconomySettings = [];

let darkMarketSettings = null;
let performanceSettings = null;
let performances = [];
let performanceMessagePage = 1;
let performanceMessagesRequestId = 0;
let darkMarketPage = 1;
let companyLotterySettings = null;
let companyLotteryOverview = null;
let companyLotteryPage = 1;
let redPacketSettings = null;
let currentGameplay = null;
let gameplayVersion = null;
let randomEventSettings = null;
let employeePage = 1;
let employeeRequest;
let employeeSearchTimer;
let shopPage = 1;
let shopCategoryFilter = null;
let departmentPage = 1;
let promotionPage = 1;
let departmentRequestPage = 1;
let randomEventScenePage = 1;
let randomEventSubmissionPage = 1;
let randomEventSubmissionStatus = "pending";
let randomEventSceneOpeningTarget = null;
let randomEventAddScenes = [];
let hideAndSeekSettings = null;
let neverHaveIEverSettings = null;
let kingGameSettings = null;
let neverHaveIEverHistoryPage = 1;
let hideAndSeekScenePage = 1;
let memoryAssessmentSettings = null;
let memoryGuildHistoryPage = 1;
let undercoverSettings = null;
let blameBombSettings = null;
let blameIncidentPage = 1;
let aiAssistantSettings = null;
let aiKnowledgeCards = [];
let currentEmployeeMemory = null;
let commandDefinitions = [];
let commandPage = 1;
let customCommandImageTaskId = null;
let customCommandImageUrl = null;
let customCommandUploadGeneration = 0;
let administratorAccounts = [];
let administratorPage = 1;
let todayRandomEvents = [];
let randomEventVote = null;
let todayRandomEventPage = 1;
let randomEventHistoryPage = 1;
let randomEventHistoryRequestId = 0;
let rankDefinitions = [];
let rankPage = 1;
let groupChats = [];
let employeeGroupMessagePage = 1;

const groupGameOptions = [
  ["red_packet", "发红包", "red-packet"],
  ["hide_and_seek", "摸鱼躲猫猫", "hide-and-seek"],
  ["memory_assessment", "记忆考核", "memory-assessment"],
  ["undercover", "谁是卧底", "undercover"],
  ["blame_bomb", "甩锅游戏", "blame-bomb"],
  ["number_bomb", "蹦蹦数字炸弹", "number-bomb"],
  ["never_have_i_ever", "我有你没有", "never-have-i-ever"],
  ["king_game", "国王游戏", "king-game"],
  ["texas_holdem", "德州扑克", "texas-holdem"],
  ["blackjack", "21 点", "blackjack"],
  ["liar_dice", "大话骰子", "liar-dice"],
  ["star_disk", "色色星盘", "star-disk"],
  ["truth_trade", "真心换真心", "truth-trade"],
];

const pageSizeOptions = [5, 10, 15, 20, 50];
const pageSizeByList = new Map();
const listFilters = new Map();
const randomEventCommandOptions = [
  ["/入职", "/入职"], ["/我的物品", "/我的物品"], ["/打卡", "/打卡"],
  ["/余额", "/余额"], ["/我", "/我（含 /me）"], ["/编辑档案", "/编辑档案"], ["/编辑档案形象", "/编辑档案形象"], ["/我的档案", "/我的档案"], ["/商店", "/商店"],
  ["/帮助", "/帮助"], ["/加入", "/加入"], ["/退出", "/退出"],
  ["/摸鱼躲猫猫", "/开始摸鱼躲藏、/躲"], ["/记忆考核", "/记忆考核"],
  ["/继续", "/继续"], ["/收手", "/收手"], ["/投降", "/投降"],
  ["/谁是卧底", "/谁是卧底"], ["/开始投票", "/开始投票"], ["/投票", "/投票"],
  ["/退出谁是卧底", "/退出谁是卧底"], ["/结束游戏", "/结束游戏"],
  ["/甩锅游戏", "/甩锅游戏"], ["/甩锅", "/甩锅"], ["/退出甩锅", "/退出甩锅"],
  ["/德州扑克", "/德州扑克"], ["/看牌", "/看牌"], ["/过牌", "/过牌"], ["/跟注", "/跟注"],
  ["/加注", "/加注"], ["/全下", "/全下"], ["/弃牌", "/弃牌"],
  ["/部门", "/部门"], ["/加入部门", "/加入部门"], ["/切换部门", "/切换部门"],
  ["/部门申请列表", "/部门申请列表"], ["/同意部门", "/同意部门"], ["/全部同意部门", "/全部同意部门"],
  ["/拒绝部门", "/拒绝部门"], ["/全部拒绝部门", "/全部拒绝部门"], ["/职位", "/职位"],
  ["/晋升", "/晋升"], ["/晋升申请列表", "/晋升申请列表"],
  ["/同意", "/同意"], ["/全部同意", "/全部同意"], ["/拒绝", "/拒绝"], ["/全部拒绝", "/全部拒绝"],
  ["/事件投票", "/事件投票"], ["/事件投票情况", "/事件投票情况"],
  ["/设置生日", "/设置生日"], ["/我的生日", "/我的生日"], ["/本月生日", "/本月生日"],
];
const pageContext = {
  stocks: {crumb: "游戏运营 / 股市管理", title: "股市管理", description: "管理股票交易、冠名与冠名卡补货、员工持仓和每日战报。"},
  newcomer: {crumb: "游戏运营 / 新手任务", title: "新手任务", description: "配置入门任务、查看新人进度、核对奖励与统一停机补时。"},
  relationships: {crumb: "游戏运营 / 亲密关系", title: "亲密关系", description: "设置增长规则、管理关系与申请、调整亲密度。"},
  workstation: {crumb: "游戏运营 / 工位管理", title: "工位管理", description: "管理玩家工位、价格收益规则与结算记录。"},
  honors: {crumb: "人员与系统 / 称号与荣誉", title: "称号与荣誉", description: "每周评选、限期佩戴与历史荣誉"},
  overview: {crumb: "运营概览", title: "机器人运行状态", description: "查看服务、浏览器和人工登录状态。"},
  "operations-reports": {crumb: "运营概览", title: "运营报表", description: "查看员工活跃、拉新、游戏、摸鱼币和消息通道。"},
  "qq-bridge": {crumb: "运营概览", title: "QQ 互通", description: "配置参与互通的群聊、合批和公告额度。"},
  events: {crumb: "游戏运营 / 随机事件", title: "随机事件运营", description: "安排今日场次，管理场景、角色席位与剧情事件。"},
  "hide-and-seek": {crumb: "游戏运营 / 躲猫猫", title: "躲猫猫运营", description: "管理单人躲猫猫的经济规则与可用躲藏地点。"},
  birthday: {crumb: "游戏运营 / 生日祝福", title: "生日祝福运营", description: "配置生日祝福、礼金、随礼与寿星特权，并查看生日名单。"},
  "liar-dice": {crumb: "游戏运营 / 大话骰子", title: "大话骰子运营", description: "配置玩法开关、开局人数和回合时限，查看并管理当前对局。"},
  "star-disk": {crumb: "游戏运营 / 色色星盘", title: "色色星盘", description: "管理投票通过公告、四象、二十八星宿与灯色文案。"},
  "truth-trade": {crumb: "游戏运营 / 真心换真心", title: "真心换真心运营", description: "配置玩法开关、开局人数和提问回答时限，查看并管理当前对局。"},
  estrus: {crumb: "游戏运营 / 凿与发情值", title: "凿与发情值运营", description: "查看玩法状态、额度与摸鱼币模式，并维护概率和限制。"},
  "memory-assessment": {crumb: "游戏运营 / 记忆考核", title: "记忆考核运营", description: "配置单人挑战与双人对战的难度、奖池和限制。"},
  undercover: {crumb: "游戏运营 / 谁是卧底", title: "谁是卧底运营", description: "查看公开对局进度，并维护多人推理局的基础规则。"},
  "blame-bomb": {crumb: "游戏运营 / 甩锅游戏", title: "甩锅游戏运营", description: "管理事故卡、逐人数时长规则和当前公开对局。"},
  "texas-holdem": {crumb: "游戏运营 / 德州扑克", title: "德州扑克运营", description: "配置标准模式规则并查看不含底牌的公开牌局状态。"},
  "dark-market": {crumb: "游戏运营 / 暗网交易所", title: "暗网交易所", description: "配置匿名市场并查看真实交易记录、报价链与结算状态。"},
  "company-lottery": {crumb: "游戏运营 / 公司双色球", title: "公司双色球", description: "配置号码池、奖级与奖池，并核对每个群的期次、流水与派奖。"},
  performances: {crumb: "游戏运营 / 公演预约", title: "公演预约", description: "审核公演预约，管理未来、进行中与历史场次。"},
  "ai-assistant": {crumb: "机器人运营 / AI 总监事", title: "AI 总监事", description: "配置群内 AI 人设、系统提示词与各职位每日调用上限。"},
  mistrealm: {crumb: "游戏运营 / 雾境频道", title: "雾境频道", description: "管理雾境公开聊天、约战消息与玩家禁言。"},
  settings: {crumb: "玩法与资源 / 玩法配置", title: "玩法配置", description: "集中维护经济、打卡、全勤和日活跃度规则。"},
  commands: {crumb: "玩法与资源 / 指令库", title: "指令库", description: "配置群内指令的启用状态与标准回复模板。"},
  shop: {crumb: "玩法与资源 / 物品与商店", title: "物品与商店", description: "上架物品、维护库存，并查看当前兑换资源。"},
  organization: {crumb: "人员与系统 / 职位与部门", title: "职位与部门", description: "维护群内组织结构，以及晋升和部门申请记录。"},
  employees: {crumb: "人员与系统 / 员工", title: "员工管理", description: "查看员工资料、余额和当前群内身份。"},
  "group-chats": {crumb: "人员与系统 / 群聊管理", title: "群聊管理", description: "管理多个群的监听、玩法、随机事件和公告开关。"},
  admins: {crumb: "人员与系统 / 管理员", title: "管理员管理", description: "仅超级管理员可创建、停用或删除后台管理员账号。"},
};

function pageSizeFor(listKey) {
  return pageSizeByList.get(listKey) || 20;
}

function filterList(listKey, items, textForItem) {
  const query = (listFilters.get(listKey) || "").trim().toLocaleLowerCase();
  if (!query) return items;
  return items.filter((item) => textForItem(item).toLocaleLowerCase().includes(query));
}

function statusBadge(label, tone = "") {
  return `<span class="status-badge"${tone ? ` data-tone="${tone}"` : ""}>${escapeHtml(label)}</span>`;
}

function renderPageSizeControl(listKey, onChange) {
  const select = document.querySelector(`[data-list-page-size="${listKey}"]`);
  if (!select) return;
  select.value = String(pageSizeFor(listKey));
  if (select.dataset.boundPageSize === "true") return;
  select.dataset.boundPageSize = "true";
  select.addEventListener("change", () => {
    const next = Number(select.value);
    if (!pageSizeOptions.includes(next)) return;
    pageSizeByList.set(listKey, next);
    onChange();
  });
}

function activateManagementTab(group, paneKey) {
  const view = group.closest(".dashboard-view");
  group.querySelectorAll("[data-management-tab]").forEach((button) => {
    button.classList.toggle("active", button.dataset.managementTab === paneKey);
  });
  view.querySelectorAll("[data-management-pane]").forEach((pane) => {
    pane.hidden = pane.dataset.managementPane !== paneKey;
  });
}

function initializeManagementTabs() {
  document.querySelectorAll("[data-management-tabs]").forEach((group) => {
    group.querySelectorAll("[data-management-tab]").forEach((button) => {
      button.addEventListener("click", () => activateManagementTab(group, button.dataset.managementTab));
    });
  });
}

function renderLocalPagination(container, items, page, pageSize, unit, onPageChange) {
  const pages = Math.max(1, Math.ceil(items.length / pageSize));
  const safePage = Math.min(Math.max(page, 1), pages);
  const start = (safePage - 1) * pageSize;
  renderPagination(container, {page: safePage, page_size: pageSize, total: items.length, pages}, unit, onPageChange);
  return {items: items.slice(start, start + pageSize), page: safePage};
}

function initializePageSizeControls() {
  renderPageSizeControl("random-event-scenes", () => {
    randomEventScenePage = 1;
    void loadRandomEvents();
  });
  renderPageSizeControl("random-event-today", () => {
    todayRandomEventPage = 1;
    renderTodayRandomEvents(todayRandomEvents);
  });
  renderPageSizeControl("random-event-submissions", () => {
    randomEventSubmissionPage = 1;
    void loadRandomEventSubmissions();
  });
  renderPageSizeControl("hide-and-seek-scenes", () => {
    hideAndSeekScenePage = 1;
    void loadHideAndSeek();
  });
  renderPageSizeControl("blame-incidents", () => {
    blameIncidentPage = 1;
    void loadBlameBomb();
  });
  renderPageSizeControl("employees", () => {
    employeePage = 1;
    void loadEmployees();
  });
  renderPageSizeControl("departments", () => {
    departmentPage = 1;
    void loadOrganization();
  });
  renderPageSizeControl("promotions", () => {
    promotionPage = 1;
    void loadOrganization();
  });
  renderPageSizeControl("department-requests", () => {
    departmentRequestPage = 1;
    void loadOrganization();
  });
  renderPageSizeControl("shop", () => {
    shopPage = 1;
    void loadShop();
  });
  renderPageSizeControl("commands", () => {
    commandPage = 1;
    renderCommands(commandDefinitions);
  });
  renderPageSizeControl("admins", () => {
    administratorPage = 1;
    renderAdministrators(administratorAccounts);
  });
  renderPageSizeControl("ranks", () => {
    rankPage = 1;
    renderRanks(rankDefinitions);
  });
}

function initializeListFilters() {
  document.querySelectorAll("[data-list-filter]").forEach((input) => {
    input.addEventListener("input", () => {
      const listKey = input.dataset.listFilter;
      listFilters.set(listKey, input.value);
      if (listKey === "commands") {
        commandPage = 1;
        renderCommands(commandDefinitions);
      } else if (listKey === "admins") {
        administratorPage = 1;
        renderAdministrators(administratorAccounts);
      } else if (listKey === "random-event-today") {
        todayRandomEventPage = 1;
        renderTodayRandomEvents(todayRandomEvents);
      } else if (listKey === "random-event-scenes") {
        randomEventScenePage = 1;
        void loadRandomEvents();
      } else if (listKey === "hide-and-seek-scenes") {
        hideAndSeekScenePage = 1;
        void loadHideAndSeek();
      } else if (listKey === "blame-incidents") {
        blameIncidentPage = 1;
        void loadBlameBomb();
      } else if (listKey === "employees") {
        employeePage = 1;
        employeeRequest?.abort();
        clearTimeout(employeeSearchTimer);
        document.querySelector("#employee-pagination").hidden = true;
        employeeSearchTimer = setTimeout(() => {
          void loadEmployees().catch((error) => setResult(`搜索失败（${error.message}）`, "error"));
        }, 200);
      } else if (listKey === "departments" || listKey === "promotions" || listKey === "department-requests") {
        if (listKey === "departments") departmentPage = 1;
        if (listKey === "promotions") promotionPage = 1;
        if (listKey === "department-requests") departmentRequestPage = 1;
        void loadOrganization();
      } else if (listKey === "shop") {
        shopPage = 1;
        void loadShop();
      } else if (listKey === "ranks") {
        rankPage = 1;
        renderRanks(rankDefinitions);
      }
    });
  });
  const shopCategories = document.querySelector("#shop-category-tabs");
  shopCategories.addEventListener("click", (event) => {
    const button = event.target.closest("[data-shop-category]");
    if (!button) return;
    shopCategoryFilter = JSON.parse(button.dataset.shopCategory);
    renderShopCatalog(1);
    shopCategories.querySelector('[aria-selected="true"]').focus();
  });
  shopCategories.addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    const buttons = [...shopCategories.querySelectorAll("[data-shop-category]")];
    const index = buttons.indexOf(event.target);
    if (index < 0) return;
    event.preventDefault();
    const next = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1 : (index + (event.key === "ArrowRight" ? 1 : -1) + buttons.length) % buttons.length;
    buttons[next].click();
  });
}

const loginScreen = document.querySelector("#login-screen");
const dashboard = document.querySelector("#dashboard");
const loginForm = document.querySelector("#login-form");
const accountLoginForm = document.querySelector("#account-login-form");
const loginError = document.querySelector("#login-error");
const result = document.querySelector("#result");
const notificationRegion = document.querySelector("#notification-region");
const stateElement = document.querySelector("#state");
const stateHelp = document.querySelector("#state-help");
const loginStep = document.querySelector("#login-step");
const consolePanel = document.querySelector("#login-console-panel");
const consoleFrame = document.querySelector("#login-console-frame");
const templateModal = document.querySelector("#template-modal");
const templateModalTitle = document.querySelector("#template-modal-title");
const templateModalContext = document.querySelector("#template-modal-context");
const templateModalScenario = document.querySelector("#template-modal-scenario");
const templateModalInput = document.querySelector("#template-modal-input");
const templateModalVariables = document.querySelector("#template-modal-variables");
const customCommandModal = document.querySelector("#custom-command-modal");
const customCommandName = document.querySelector("#custom-command-name");
const customCommandDescription = document.querySelector("#custom-command-description");
const customCommandEnabled = document.querySelector("#custom-command-enabled");
const customCommandType = document.querySelector("#custom-command-type");
const customCommandContent = document.querySelector("#custom-command-content");
const customCommandImageFile = document.querySelector("#custom-command-image-file");
const customCommandImageStatus = document.querySelector("#custom-command-image-status");
const customCommandImagePreview = document.querySelector("#custom-command-image-preview");
const settingsModal = document.querySelector("#settings-modal");
const profileSettingsModal = document.querySelector("#profile-settings-modal");
const settingsCurrencyName = document.querySelector("#settings-currency-name");
const settingsOnboardingBonus = document.querySelector("#settings-onboarding-bonus");
const settingsCheckinReward = document.querySelector("#settings-checkin-reward");
const settingsWeeklyAttendanceReward = document.querySelector("#settings-weekly-attendance-reward");
const settingsSeasonTitleMinimumRank = document.querySelector("#settings-season-title-minimum-rank");
const settingsSeasonTitleDailyReward = document.querySelector("#settings-season-title-daily-reward");
const settingsCompanyStoryNovelUrl = document.querySelector("#settings-company-story-novel-url");
const activitySettingsModal = document.querySelector("#activity-settings-modal");
const activityRuleInputs = document.querySelector("#activity-rule-inputs");
const incomeReportTimeInputs = document.querySelector("#income-report-time-inputs");
const numberBombSettingsModal = document.querySelector("#number-bomb-settings-modal");
const neverHaveIEverSettingsModal = document.querySelector("#never-have-i-ever-settings-modal");
const kingGameSettingsModal = document.querySelector("#king-game-settings-modal");
const texasHoldemSettingsModal = document.querySelector("#texas-holdem-settings-modal");
const clubEconomySettingsModal = document.querySelector("#club-economy-settings-modal");

const darkMarketSettingsModal = document.querySelector("#dark-market-settings-modal");
const darkMarketDetailModal = document.querySelector("#dark-market-detail-modal");
const companyLotterySettingsModal = document.querySelector("#company-lottery-settings-modal");
const companyLotteryPoolAccount = document.querySelector("#company-lottery-pool-account");
const companyLotteryPoolAmount = document.querySelector("#company-lottery-pool-amount");
const numberBombEnabled = document.querySelector("#number-bomb-enabled");
const numberBombSignupMinutes = document.querySelector("#number-bomb-signup-minutes");
const numberBombReminderSeconds = document.querySelector("#number-bomb-reminder-seconds");
const neverHaveIEverEnabled = document.querySelector("#never-have-i-ever-enabled");
const neverHaveIEverSignupMinutes = document.querySelector("#never-have-i-ever-signup-minutes");
const neverHaveIEverStatementSeconds = document.querySelector("#never-have-i-ever-statement-seconds");
const neverHaveIEverResponseSeconds = document.querySelector("#never-have-i-ever-response-seconds");
const kingGameEnabled = document.querySelector("#king-game-enabled");
const kingGamePhaseSeconds = document.querySelector("#king-game-phase-seconds");
const redPacketSettingsModal = document.querySelector("#red-packet-settings-modal");
const redPacketExpiryMinutes = document.querySelector("#red-packet-expiry-minutes");
const redPacketEmptyProbability = document.querySelector("#red-packet-empty-probability");
const forceEndCurrentGame = document.querySelector("#force-end-current-game");
const randomEventSettingsModal = document.querySelector("#random-event-settings-modal");
const randomEventSubmissionModal = document.querySelector("#random-event-submission-modal");
const randomEventSubmissionRoles = document.querySelector("#random-event-submission-roles");
const randomEventSubmissionEvents = document.querySelector("#random-event-submission-events");
const randomEventSceneModal = document.querySelector("#random-event-scene-modal");
const randomEventTimeModal = document.querySelector("#random-event-time-modal");
const randomEventAddModal = document.querySelector("#random-event-add-modal");
const randomEventDetailsModal = document.querySelector("#random-event-details-modal");
const randomEventSceneSeats = document.querySelector("#random-event-scene-seats");
const randomEventSceneOpenings = document.querySelector("#random-event-scene-openings");
const randomEventTimeInputs = document.querySelector("#random-event-time-inputs");
const hideAndSeekSettingsModal = document.querySelector("#hide-and-seek-settings-modal");
const hideAndSeekSceneModal = document.querySelector("#hide-and-seek-scene-modal");
const memoryAssessmentSettingsModal = document.querySelector("#memory-assessment-settings-modal");
const undercoverSettingsModal = document.querySelector("#undercover-settings-modal");
const blameBombSettingsModal = document.querySelector("#blame-bomb-settings-modal");
const blameIncidentModal = document.querySelector("#blame-incident-modal");
const aiAssistantSettingsModal = document.querySelector("#ai-assistant-settings-modal");
const employeeMemoryModal = document.querySelector("#employee-memory-modal");
const employeeBalanceLedgerModal = document.querySelector("#employee-balance-ledger-modal");
let employeeBalanceLedgerRequestId = 0;
const groupChatModal = document.querySelector("#group-chat-modal");
const employeeGroupMessagesModal = document.querySelector("#employee-group-messages-modal");
const performanceMessagesModal = document.querySelector("#performance-messages-modal");
const employeeProfileModal = document.querySelector("#employee-profile-modal");
let employeeProfileImagePoll = null;
const aiKnowledgeCardModal = document.querySelector("#ai-knowledge-card-modal");
const rankModal = document.querySelector("#rank-modal");
const departmentModal = document.querySelector("#department-modal");

function setPageContext(view) {
  const context = pageContext[view] || pageContext.overview;
  dashboard.dataset.design = "refined";
  document.querySelector("#page-breadcrumb").textContent = context.crumb;
  document.querySelector("#dashboard-title").textContent = context.title;
  document.querySelector("#page-context").textContent = context.description;
}

function headers() {
  return token ? {"X-Admin-Token": token} : {"X-Admin-Session": adminSession};
}

function setResult(message, type = "") {
  result.textContent = message;
  result.dataset.type = type;
  if (message) showNotification(message, type);
}

function showNotification(message, type = "") {
  const level = type || "info";
  const title = ({success: "操作成功", error: "操作未完成", info: "提示"})[level] || "提示";
  const notification = document.createElement("section");
  notification.className = "notification";
  notification.dataset.type = level;
  notification.innerHTML = '<span class="notification-mark" aria-hidden="true"></span><div class="notification-copy"><b></b><p></p></div><button class="notification-close" type="button" aria-label="关闭提示">×</button>';
  notification.querySelector("b").textContent = title;
  notification.querySelector("p").textContent = message;
  notification.querySelector("button").addEventListener("click", () => notification.remove());
  notificationRegion.replaceChildren(notification);
  window.setTimeout(() => notification.remove(), level === "error" ? 6500 : 3600);
}

function setAuthenticated(authenticated) {
  loginScreen.hidden = authenticated;
  dashboard.hidden = !authenticated;
  document.querySelector(".topbar-meta").hidden = !authenticated;
  document.querySelector("#nav-admins").hidden = !authenticated || identity?.role !== "super_admin";
  const canManageQQ = authenticated && identity?.role === "super_admin";
  document.querySelector("#nav-qq-bridge").hidden = !canManageQQ;
  if (!canManageQQ) {
    qqBridgeForm.reset();
    qqBridgeForm.elements.namedItem("group_chat_id").replaceChildren();
    qqBridgeForm.hidden = true;
    qqBridgeStatus.textContent = "";
    if (!document.querySelector("#qq-bridge-view").hidden) showView("overview");
  }
  document.querySelector("#current-identity").textContent = authenticated ? `${identity?.username || "管理员"} · ${identity?.role === "super_admin" ? "超级管理员" : "管理员"}` : "";
  if (authenticated) setPageContext("overview");
}

function actorId() {
  return identity?.role === "super_admin" ? "super_admin" : identity?.account_id || "";
}

function configurationHeaders() {
  return configurationVersion === null ? {} : {"If-Match": String(configurationVersion)};
}

function idempotencyKey() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  // randomUUID is unavailable on HTTP origins; the API still requires a UUID.
  const bytes = new Uint8Array(16);
  if (globalThis.crypto?.getRandomValues) globalThis.crypto.getRandomValues(bytes);
  else for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function ownsLoginLease() {
  return Boolean(loginLease && loginLease.operator_id === actorId());
}

function clearAuthentication() {
  token = "";
  adminSession = "";
  identity = null;
  loginLease = null;
  sessionStorage.removeItem("dzmm-admin-token");
  sessionStorage.removeItem("dzmm-admin-session");
  sessionStorage.removeItem("dzmm-admin-identity");
  setAuthenticated(false);
}

function formatHeartbeat(value) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "short", timeStyle: "medium", timeZone: "Asia/Shanghai",
  }).format(new Date(value));
}

function escapeHtml(value) {
  return String(value).replace(/[&<>'"]/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", "\"": "&quot;",
  })[character]);
}

function safeImageUrl(value) {
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}

function commandLabel(command) {
  return command === "/摸鱼躲猫猫" ? "/开始摸鱼躲藏" : command;
}

function closeTemplateModal() {
  templateModal.hidden = true;
  delete templateModal.dataset.command;
  delete templateModal.dataset.templates;
}

function closeSettingsModal() {
  settingsModal.hidden = true;
}
function closeProfileSettingsModal() { profileSettingsModal.hidden = true; }
function closeEmployeeBalanceLedgerModal() {
  employeeBalanceLedgerRequestId += 1;
  employeeBalanceLedgerModal.hidden = true;
  delete employeeBalanceLedgerModal.dataset.platformId;
}
function closeEmployeeProfileModal() {
  clearTimeout(employeeProfileImagePoll);
  employeeProfileImagePoll = null;
  employeeProfileModal.hidden = true;
  delete employeeProfileModal.dataset.platformId;
}

function closeActivitySettingsModal() {
  activitySettingsModal.hidden = true;
}

function closeNumberBombSettingsModal() {
  numberBombSettingsModal.hidden = true;
}

function closeNeverHaveIEverSettingsModal() {
  neverHaveIEverSettingsModal.hidden = true;
}

function closeKingGameSettingsModal() {
  kingGameSettingsModal.hidden = true;
}

function closeTexasHoldemSettingsModal() {
  texasHoldemSettingsModal.hidden = true;
}


function closeClubEconomySettingsModal() {
  clubEconomySettingsModal.hidden = true;
}

function closeDarkMarketSettingsModal() {
  darkMarketSettingsModal.hidden = true;
}

function closeDarkMarketDetailModal() {
  darkMarketDetailModal.hidden = true;
}

function closeCompanyLotterySettingsModal() {
  companyLotterySettingsModal.hidden = true;
}

function closeRedPacketSettingsModal() {
  redPacketSettingsModal.hidden = true;
}

function closeRandomEventSettingsModal() { randomEventSettingsModal.hidden = true; }
function closeRandomEventSceneModal() { randomEventSceneModal.hidden = true; }
function closeRandomEventTimeModal() {
  randomEventTimeModal.hidden = true;
  delete randomEventTimeModal.dataset.scheduleId;
}
function closeRandomEventAddModal() { randomEventAddModal.hidden = true; }
function closeHideAndSeekSettingsModal() { hideAndSeekSettingsModal.hidden = true; }
function closeHideAndSeekSceneModal() {
  hideAndSeekSceneModal.hidden = true;
  delete hideAndSeekSceneModal.dataset.sceneId;
  delete hideAndSeekSceneModal.dataset.enabled;
}
function closeRankModal() {
  rankModal.hidden = true;
  delete rankModal.dataset.rank;
}
function closeDepartmentModal() {
  departmentModal.hidden = true;
  delete departmentModal.dataset.department;
}

function renderSettings(settings) {
  document.querySelector("#settings-card").innerHTML = `
    <article><span>货币名称</span><strong>${escapeHtml(settings.currency_name)}</strong><small>余额、打卡和商店的计价单位</small></article>
    <article><span>入职初始余额</span><strong>${settings.onboarding_bonus}</strong><small>仅影响之后新入职的员工</small></article>
    <article><span>默认打卡奖励</span><strong>${settings.checkin_reward}</strong><small>现有职位奖励请在职位配置中设置</small></article>
    <article><span>每周全勤奖</span><strong>${settings.weekly_attendance_reward}</strong><small>上周全勤于周一自动入账</small></article>
    <article><span>赛季称号门槛</span><strong>LV${settings.season_title_minimum_rank_order}</strong><small>按上赛季结季职位判断</small></article>
    <article><span>赛季称号权益</span><strong>${settings.season_title_daily_reward} / 日</strong><small>定义称号后随首次成功打卡入账</small></article>
    <article><span>公司故事集</span><strong>${settings.company_story_novel_url ? "已配置" : "未配置"}</strong><small>发送 /公司的故事集 分享小说</small></article>`;
}

function renderProfileSettings(settings) {
  document.querySelector("#profile-settings-card").innerHTML = `
    <article><span>每次编辑费用</span><strong>${settings.edit_cost}</strong><small>从编辑者个人余额扣除</small></article>
    <article><span>当前公共人力</span><strong>${settings.shared_labor}</strong><small>每次成功编辑消耗 1 点</small></article>`;
}

function renderActivitySettings(settings) {
  document.querySelector("#activity-settings-card").innerHTML = `
    <article><span>活跃等级</span><strong>LV1–LV10</strong><small>按累计有效字数结算</small></article>
    <article><span>最高每日奖励</span><strong>${settings.rules.at(-1).reward}</strong><small>达到最高等级后自动入账</small></article>
    <article><span>收益榜推送</span><strong>${settings.report_times.length} 个时段</strong><small>${escapeHtml(settings.report_times.join(" · "))}（北京时间）</small></article>`;
}

function renderNumberBombSettings(settings) {
  document.querySelector("#number-bomb-settings-card").innerHTML = `
    <article><span>游戏状态</span><strong>${settings.enabled ? "已启用" : "已停用"}</strong><small>停用只阻止创建新对局</small></article>
    <article><span>报名超时</span><strong>${settings.signup_timeout_minutes} 分钟</strong><small>未开局报名到期自动释放</small></article>
    <article><span>未报数提醒</span><strong>${settings.reminder_interval_seconds} 秒</strong><small>首次提醒后参与者可使用 /跳过</small></article>`;
}

function renderNeverHaveIEverSettings(settings) {
  document.querySelector("#never-have-i-ever-settings-card").innerHTML = `
    <article><span>游戏状态</span><strong>${settings.enabled ? "已启用" : "已停用"}</strong><small>停用只阻止创建新对局</small></article>
    <article><span>报名超时</span><strong>${settings.signup_timeout_minutes} 分钟</strong><small>未开局报名到期自动取消</small></article>
    <article><span>发言 / 回应</span><strong>${settings.statement_timeout_seconds} / ${settings.response_timeout_seconds} 秒</strong><small>超时自动扣除一颗心</small></article>`;
}

function renderKingGameSettings(settings) {
  document.querySelector("#king-game-settings-card").innerHTML = `
    <article><span>游戏状态</span><strong>${settings.enabled ? "已启用" : "已停用"}</strong><small>停用只阻止创建新对局</small></article>
    <article><span>国王公开时限</span><strong>${settings.king_phase_timeout_seconds} 秒</strong><small>超时跳过当前轮并重新抽取国王</small></article>`;
}

function renderTexasHoldemSettings(settings) {
  document.querySelector("#texas-holdem-settings-card").innerHTML = `
    <article><span>游戏状态</span><strong>${settings.enabled ? "已启用" : "已停用"}</strong><small>停用只阻止创建新牌局</small></article>
    <article><span>人数范围</span><strong>${settings.minimum_players}–${settings.maximum_players} 人</strong><small>单桌人数限制</small></article>
    <article><span>带入范围</span><strong>${settings.minimum_buy_in}–${settings.maximum_buy_in}</strong><small>真实摸鱼币带入</small></article>
    <article><span>报名 / 行动</span><strong>${settings.signup_timeout_seconds} / ${settings.action_timeout_seconds} 秒</strong><small>超时自动处理</small></article>
    <article><span>盲注比例</span><strong>${settings.small_blind_percent}% / ${settings.big_blind_percent}%</strong><small>小盲 / 大盲，按带入金额计算</small></article>
    <article><span>德州抽水</span><strong>${settings.rake_percent}%</strong><small>群聊指令局与 Club 摸鱼币场；休闲场不抽水</small></article>
    <article><span>每日发起</span><strong>${settings.daily_start_limit} 次</strong><small>标准模式按发起人统计</small></article>
    <article><span>乱斗带入</span><strong>1–200</strong><small>开桌金额为本桌上限，/加入 金额 自选带入</small></article>
    <article><span>乱斗每日发起</span><strong>${settings.brawl_daily_start_limit} 次</strong><small>与标准模式独立计数</small></article>
    <article><span>赌命每日发起</span><strong>${settings.deathmatch_daily_start_limit} 次</strong><small>三种模式独立计数</small></article>
    <article><span>乱斗手数上限</span><strong>${settings.brawl_max_hands || "不限"}</strong><small>赌命不限手数，直至剩一人</small></article>
    <article><span>固定大小盲</span><strong>5 / 10</strong><small>乱斗 / 赌命无前注，加注增量至少10</small></article>
    <article><span>超时与退赛</span><strong>${settings.brawl_action_timeout_seconds} 秒 · ${settings.brawl_timeout_kick_threshold > 0 ? `连续 ${settings.brawl_timeout_kick_threshold} 次踢出` : "关闭自动踢出"}</strong><small>退赛 / 踢出扣原始带入 ${settings.brawl_exit_penalty_percent}%，不足则扣完剩余筹码</small></article>`;
}



const clubEconomyGameNames = {
  mahjong: "摸鱼麻将", chess: "群聊象棋", doudizhu: "斗地主",
  drawguess: "你画我猜", texas: "德州扑克", zhajinhua: "炸金花",
  blackjack: "21 点", niuniu: "斗牛",
};

function renderClubEconomySettings(items) {
  const container = document.querySelector("#club-economy-settings-card");
  container.innerHTML = items.map(item => `
    <article class="data-row">
      <div><b>${escapeHtml(clubEconomyGameNames[item.game] || item.game)}</b><small>摸鱼币档位：${item.coin_stakes.join(" / ")} · 抽水：${item.rake_percent}%</small></div>
      <button class="secondary" data-edit-club-economy="${escapeHtml(item.game)}" type="button">编辑</button>
    </article>`).join("");
}

function darkMarketStateLabel(state) {
  return ({active: "竞价中", awaiting_receipt: "待确认收货", complaint_pending: "投诉审核中", sold: "已成交", complained: "投诉成立", unsold: "已流拍", force_delisted: "强制下架"})[state] || state;
}

function darkMarketComplaintActions(item) {
  if (item.state !== "complaint_pending") return "";
  return `<button class="danger-button" data-dark-market-complaint-action="approve" data-listing-id="${escapeHtml(item.id)}" type="button">投诉成立</button><button class="secondary" data-dark-market-complaint-action="reject" data-listing-id="${escapeHtml(item.id)}" type="button">驳回投诉</button>`;
}

function renderDarkMarketSettings(settings) {
  const group = groupChats.find((item) => item.id === settings.announcement_group_id);
  const disclosureUnit = {minute: "分钟", hour: "小时", day: "天"}[settings.disclosure_duration_unit] || settings.disclosure_duration_unit;
  document.querySelector("#dark-market-settings-card").innerHTML = `
    <article><span>交易所状态</span><strong>${settings.enabled ? "已启用" : "已停用"}</strong><small>停用不影响既有商品</small></article>
    <article><span>定时推送</span><strong>${settings.push_enabled ? escapeHtml((settings.push_times || []).join('、')) : '未开启'}</strong><small>北京时间 · 发送到暗网播报群 · 无商品也推送 · 活动期间延后</small></article>
    <article><span>暗网播报群</span><strong>${escapeHtml(group?.name || "未配置")}</strong><small>仅此群可查询并接收公告</small></article>
    <article><span>交易时长</span><strong>${settings.duration_hours} 小时</strong><small>玩家端不显示精确截止时间</small></article>
    <article><span>成交手续费</span><strong>${settings.fee_percent}%</strong><small>从卖家成交款中向上取整扣除</small></article>
    <article><span>公开确认时长</span><strong>${settings.disclosure_duration_value} ${escapeHtml(disclosureUnit)}</strong><small>保存后同步重算等待确认的交易</small></article>
    <article><span>职位额度</span><strong>${settings.rank_limits.length} 档</strong><small>${escapeHtml(settings.rank_limits.map((item) => `${item.level_label} ${item.daily_limit < 0 ? "不限" : `${item.daily_limit}次`}`).join(" · "))}</small></article>`;
}

function renderDarkMarketListings(records) {
  const container = document.querySelector("#dark-market-listings");
  container.innerHTML = records.items.map((item) => `
    <article class="data-row"><div><b>#${item.public_number} ${escapeHtml(item.name)}</b><small>${statusBadge(darkMarketStateLabel(item.state), item.state === "active" ? "success" : item.state === "complaint_pending" ? "warning" : "")}</small><small>卖家：${escapeHtml(item.seller_display_name)}（#${String(item.seller_employee_number).padStart(4, "0")}） · 当前报价者：${escapeHtml(item.current_bidder_display_name || "无")} · 起拍 ${item.starting_price}</small><small>创建：${escapeHtml(formatHeartbeat(item.created_at))} · 截止：${escapeHtml(formatHeartbeat(item.ends_at))}${item.final_amount == null ? "" : ` · 成交 ${item.final_amount} · 手续费 ${item.state === "complained" ? "无" : item.fee_amount ?? "待结算"}`}${item.receipt_deadline == null ? "" : ` · 收货期限 ${escapeHtml(formatHeartbeat(item.receipt_deadline))}`}</small></div><div class="command-actions"><button class="secondary" data-dark-market-detail="${escapeHtml(item.id)}" type="button">查看详情</button>${item.state === "active" ? `<button class="danger-button" data-action="force-delist-dark-market" data-listing-id="${escapeHtml(item.id)}" type="button">强制下架</button>` : ""}${darkMarketComplaintActions(item)}</div></article>`).join("") || '<p class="muted">没有符合条件的暗网交易记录。</p>';
  records.pages = Math.max(1, Math.ceil(records.total / records.page_size));
  renderPagination(document.querySelector("#dark-market-pagination"), records, "笔交易", loadDarkMarketListings);
}

function companyLotteryStateLabel(state) {
  return ({open: "销售中", closed: "已停售", drawn: "已开奖", cancelled: "已取消"})[state] || state;
}

function companyLotteryAccountLabel(account) {
  return ({pool: "奖池", adjustment: "调节金"})[account] || account;
}

function companyLotteryLedgerKindLabel(kind) {
  return ({deposit: "启动注入", sales: "售票", payout: "派奖", overflow: "溢出转入", manual: "手动注入", welfare: "全员福利"})[kind] || kind;
}

function companyLotteryTierLabel(tier) {
  return ({head: "一等奖", second: "二等奖", third: "三等奖", fourth: "四等奖", fifth: "五等奖"})[tier] || tier;
}

function renderCompanyLotterySettings(settings) {
  const drawTime = `${String(settings.draw_hour).padStart(2, "0")}:${String(settings.draw_minute).padStart(2, "0")}`;
  document.querySelector("#company-lottery-settings-card").innerHTML = `
    <article><span>玩法状态</span><strong>${settings.enabled ? "已启用" : "已停用"}</strong><small>停用只阻止新的购票与草稿</small></article>
    <article><span>号码池</span><strong>红球 ${settings.red_pool} 选 ${settings.red_count} + 蓝球 ${settings.blue_pool} 选 1</strong><small>共 ${settings.combinations} 种组合</small></article>
    <article><span>单注价格</span><strong>${settings.ticket_price}</strong><small>每人每日最多 ${settings.max_tickets_per_day} 注，单期最多 ${settings.max_tickets_per_round} 注</small></article>
    <article><span>奖级奖金</span><strong>${settings.head_prize} / ${settings.second_prize} / ${settings.third_prize} / ${settings.fourth_prize} / ${settings.fifth_prize}</strong><small>一至五等奖固定奖金</small></article>
    <article><span>奖池</span><strong>上限 ${settings.pool_ceiling}</strong><small>启动奖池 ${settings.pool_seed}（全公司仅首期注入一次） · 单人单期上限 ${settings.per_person_cap}</small></article>
    <article><span>投注时间</span><strong>${drawTime} 开奖</strong><small>提前 ${settings.close_offset_minutes} 分钟停售，提前 ${settings.notify_offset_minutes} 分钟提醒</small></article>
    <article><span>全员福利</span><strong>${settings.welfare_enabled ? `每人 ${settings.welfare_per_person}` : "已停用"}</strong><small>调节金达到当前员工总数时发放一轮；入职满 ${settings.welfare_min_tenure_hours} 小时才计入</small></article>
    <article><span>购票草稿</span><strong>${settings.draft_timeout_minutes} 分钟</strong><small>草稿超时作废且不扣款</small></article>`;
}

function renderCompanyLotteryOverview(overview) {
  companyLotteryOverview = overview;

  document.querySelector("#company-lottery-rounds").innerHTML = overview.rounds.map((item) => `
    <article class="data-row"><div><b>第 ${item.round_number} 期</b><small>${statusBadge(companyLotteryStateLabel(item.state), item.state === "open" ? "success" : item.state === "drawn" ? "" : "warning")}</small><small>售票 ${item.tickets_sold} 注 · 流水 ${item.gross_amount} 摸鱼币 · 开奖 ${escapeHtml(formatHeartbeat(item.draw_at))} · 停售 ${escapeHtml(formatHeartbeat(item.close_at))}</small><small>期初 ${item.pool_opening} · 溢出 ${item.pool_overflow} · 期末 ${item.pool_closing} · 中奖 ${item.winner_count} 注 · 应发 ${item.payable} · 实发 ${item.paid_total}</small><small>${item.answer ? `号码：${escapeHtml(item.answer)} · 盐：${escapeHtml(item.salt || "")}` : "号码将在开奖后公布"}</small></div></article>`).join("") || '<p class="muted">还没有彩票期次。</p>';

  document.querySelector("#company-lottery-ledger").innerHTML = overview.ledger.map((item) => `
    <article class="data-row"><div><b>${escapeHtml(companyLotteryAccountLabel(item.account))} · ${escapeHtml(companyLotteryLedgerKindLabel(item.kind))} ${item.amount > 0 ? "+" : ""}${item.amount}</b><small>余额 ${item.balance_after} 摸鱼币${item.round_number == null ? "" : ` · 第 ${item.round_number} 期`}</small><small>${escapeHtml(formatHeartbeat(item.created_at))}${item.note ? ` · ${escapeHtml(item.note)}` : ""}</small></div></article>`).join("") || '<p class="muted">没有奖池流水。</p>';

  document.querySelector("#company-lottery-prizes").innerHTML = overview.prizes.map((item) => `
    <article class="data-row"><div><b>第 ${item.round_number} 期 · ${escapeHtml(item.display_name)} · ${escapeHtml(companyLotteryTierLabel(item.tier))}</b><small>号码：${escapeHtml(item.ticket)}</small><small>面值 ${item.merited_amount} → 实发 ${item.prize_amount} 摸鱼币${item.settled_at ? ` · ${escapeHtml(formatHeartbeat(item.settled_at))}` : ""}</small></div></article>`).join("") || '<p class="muted">还没有中奖记录。</p>';

  document.querySelector("#company-lottery-employees").innerHTML = overview.employees.map((item) => `
    <article class="data-row"><div><b>${escapeHtml(item.display_name)}</b><small>投注 ${item.tickets} 注 · 累计投入 ${item.cost} · 累计中奖 ${item.prize} 摸鱼币</small><small>净收益 ${item.net > 0 ? "+" : ""}${item.net} 摸鱼币</small></div></article>`).join("") || '<p class="muted">本群还没有员工买过彩票。</p>';
}

function renderDarkMarketDetail(item) {
  const bids = item.bids.length
    ? item.bids.map((bid, index) => `<article class="data-row"><div><b>${index + 1}. ${escapeHtml(bid.bidder_display_name)} · ${bid.amount} 摸鱼币</b><small>平台 ID：${escapeHtml(bid.bidder_platform_id)} · ${escapeHtml(bid.state)} · ${escapeHtml(formatHeartbeat(bid.created_at))}</small></div></article>`).join("")
    : '<p class="muted">没有报价记录。</p>';
  const balanceTransactions = item.balance_transactions?.length
    ? item.balance_transactions.map((transaction) => `<article class="data-row"><div><b>${escapeHtml(transaction.source_label)} · ${transaction.amount > 0 ? "+" : ""}${transaction.amount} 摸鱼币</b><small>${escapeHtml(transaction.display_name)}（#${String(transaction.employee_number).padStart(4, "0")}） · ${escapeHtml(formatHeartbeat(transaction.occurred_at))}</small></div></article>`).join("")
    : '<p class="muted">没有相关余额流水。</p>';
  document.querySelector("#dark-market-detail-title").textContent = `暗网商品 #${item.public_number}`;
  document.querySelector("#dark-market-detail").innerHTML = `
    <article class="data-row"><div><b>${escapeHtml(item.name)}</b><small>用途：${escapeHtml(item.purpose)}</small><small>信息：${escapeHtml(item.details)}</small><small>匿名性别：${escapeHtml(item.gender)} · 状态：${escapeHtml(darkMarketStateLabel(item.state))}</small></div></article>
    <article class="data-row"><div><b>卖家：${escapeHtml(item.seller_display_name)}（#${String(item.seller_employee_number).padStart(4, "0")}）</b><small>平台 ID：${escapeHtml(item.seller_platform_id)}</small><small>买家：${escapeHtml(item.buyer_display_name || "尚未成交")}${item.buyer_employee_number == null ? "" : `（#${String(item.buyer_employee_number).padStart(4, "0")}）`} ${item.buyer_platform_id ? `· ${escapeHtml(item.buyer_platform_id)}` : ""}</small><small>收货阶段：开始 ${escapeHtml(formatHeartbeat(item.receipt_started_at))} · 截止 ${escapeHtml(formatHeartbeat(item.receipt_deadline))} · 处理 ${escapeHtml(formatHeartbeat(item.receipt_resolved_at))}</small><small>投诉审核：提交 ${escapeHtml(formatHeartbeat(item.complaint_requested_at))} · 审核 ${escapeHtml(formatHeartbeat(item.complaint_reviewed_at))} · 审核人 ${escapeHtml(item.complaint_reviewed_by || "无")} · 结果 ${escapeHtml(item.complaint_decision || "无")}</small><small>经济处理：手续费 ${item.state === "complained" ? "无" : item.fee_amount ?? "待结算"} · 投诉退款 ${item.complaint_refund_amount ?? "无"} · 卖家罚款 ${item.complaint_penalty_amount ?? "无"}</small><small>公开状态：${escapeHtml(item.disclosure_state || "无")} · 卖家选择 ${String(item.seller_choice)} · 买家选择 ${String(item.buyer_choice)}</small></div><div class="command-actions">${darkMarketComplaintActions(item)}</div></article>
    <article class="data-row"><div><b>报价链</b></div></article>${bids}
    <article class="data-row"><div><b>相关余额流水</b></div></article>${balanceTransactions}`;
}

function renderTexasHoldemSession(gameplay) {
  const card = document.querySelector("#texas-holdem-session-card");
  const games = (gameplay.items || []).filter((item) => item.game_type === "texas_holdem");
  if (!games.length) {
    card.innerHTML = '<p class="muted">当前没有进行中的德州牌局。</p>';
    return;
  }
  card.innerHTML = games.map((game) => {
    const players = game.participants.map((player) => {
      const seat = player.number == null ? "" : `${player.number}号 `;
      return `${seat}${player.display_name}（${({active: "存活", all_in: "全下", folded: "本手弃牌", eliminated: "淘汰", withdrawn: "退赛", kicked: "超时踢出"}[player.state] || player.state || "等待")}，筹码 ${player.stack ?? 0}，本轮 ${player.street_contribution ?? 0}，累计 ${player.total_contribution ?? 0}，累计超时 ${player.consecutive_timeouts ?? 0} 次）`;
    }).join("、");
    const board = game.board?.length ? game.board.join(" ") : "尚未发公共牌";
    const deadline = game.action_deadline ? formatHeartbeat(game.action_deadline) : "无";
    return `<article><span>${escapeHtml(game.group_name)}</span><strong>${escapeHtml(game.state || "未知状态")}</strong><small>牌局 ${escapeHtml(game.game_id)}</small></article>
      <article><span>模式</span><strong>${game.mode === "brawl" ? `乱斗（第 ${game.hand_number ?? 1}/${game.brawl_max_hands || "不限"} 手）` : game.mode === "deathmatch" ? `赌命（第 ${game.hand_number ?? 1} 手）` : "标准模式"}</strong><small>罚金池 ${game.forfeit_pool ?? 0} · 比例盲注 ${game.small_blind ?? 0}/${game.big_blind ?? 0}</small></article>
      <article><span>公共牌</span><strong>${escapeHtml(board)}</strong><small>底池 ${game.pot ?? 0} · 当前需跟 ${game.to_call ?? 0}</small></article>
      <article><span>行动位</span><strong>${game.current_seat == null ? "—" : `${game.current_seat} 号`}</strong><small>庄位 ${game.button_seat ?? "—"} 号 · 截止 ${escapeHtml(deadline)}</small></article>
      <article><span>参与者</span><strong>${game.participants.length} 人</strong><small>${escapeHtml(players)}</small><button class="danger-button" type="button" data-force-end-game data-group-chat-id="${escapeHtml(game.group_chat_id)}" data-game-type="texas_holdem" data-game-id="${escapeHtml(game.game_id)}">强制结束</button></article>`;
  }).join("");
}

function renderTurnGameSessions(gameplay, gameType, key, title) {
  const card = document.querySelector(`#${key}-session-card`);
  const games = (gameplay.items || []).filter((game) => game.game_type === gameType);
  const states = {signup: "报名中", dealing: "发骰中", calling: "叫骰中", round_end: "本轮结束", asking: "提问中", answering: "回答中", round_complete: "本轮结束",
    awaiting_spin: "等待转盘", awaiting_pick: "等待选人", awaiting_continue: "等待继续", penalty_paused: "投票暂停中", timed_out: "超时待继续"};
  const playerStates = {signup: "报名", active: "参与中"};
  card.innerHTML = games.map((game) => {
    const players = game.participants.map((player) => `${player.number == null ? "" : `${player.number}号 `}${player.display_name}（${playerStates[player.state] || player.state || "等待"}）`).join("、");
    const current = game.current_seat == null ? "等待开始" : `${game.current_seat}号 ${game.current_speaker_name || game.participants.find((player) => player.number === game.current_seat)?.display_name || ""}`;
    const progress = gameType === "liar_dice"
      ? (game.current_call ? `${game.current_call.count} 个 ${game.current_call.face}` : "尚未叫骰")
      : (game.state === "answering" ? `已回答 ${game.responded_count ?? 0} / ${game.expected_response_count ?? 0} 人` : states[game.state] || "等待");
    const deadline = game.state === "signup" ? game.signup_deadline : game.action_deadline;
    return `<section class="game-session-summary"><div class="panel-heading"><div><h3>${escapeHtml(game.group_name || "群聊")}</h3><p class="muted">对局 ${escapeHtml(game.game_id)} · ${escapeHtml(states[game.state] || game.state || "未知状态")}</p></div><button class="danger-button" type="button" data-force-end-game data-group-chat-id="${escapeHtml(game.group_chat_id)}" data-game-type="${gameType}" data-game-id="${escapeHtml(game.game_id)}">强制结束</button></div><div class="settings-card">
      ${ruleStatusCard("当前轮次", game.round_number ? `第 ${game.round_number} 轮` : "尚未开始", deadline ? `截止 ${formatHeartbeat(deadline)}` : "当前阶段无截止时间")}
      ${ruleStatusCard(gameType === "truth_trade" ? "提问玩家" : "行动玩家", current, "按当前对局的玩家编号操作")}
      ${ruleStatusCard(gameType === "liar_dice" ? "当前叫骰" : "当前进度", progress, "公开对局信息")}
      ${ruleStatusCard("参与者", `${game.participants.length} 人`, players)}
    </div></section>`;
  }).join("") || `<p class="muted">当前没有进行中的${escapeHtml(title)}对局。</p>`;
}

function renderRedPacketSettings(settings) {
  document.querySelector("#red-packet-settings-card").innerHTML = `
    <article><span>红包过期</span><strong>${settings.expiry_minutes} 分钟</strong><small>到期退还尚未领取的金额</small></article>
    <article><span>空包概率</span><strong>${settings.empty_probability_percent}%</strong><small>强制空包条件不受此概率影响</small></article>`;
}

function renderCurrentGameplay(gameplay) {
  currentGameplay = gameplay;
  gameplayVersion = gameplay.version;
  renderTexasHoldemSession(gameplay);
  renderTurnGameSessions(gameplay, "liar_dice", "liar-dice", "大话骰子");
  renderTurnGameSessions(gameplay, "truth_trade", "truth-trade", "真心换真心");
  renderTurnGameSessions(gameplay, "star_disk", "star-disk", "色色星盘");
  const card = document.querySelector("#gameplay-current-card");
  const items = gameplay.items || [];
  if (!items.length) {
    card.innerHTML = '<p class="muted">当前没有多人游戏或随机事件占用。</p>';
    forceEndCurrentGame.hidden = true;
    return;
  }
  const names = {
    star_disk: "色色星盘",
    number_bomb: "蹦蹦数字炸弹", blame_bomb: "甩锅游戏", undercover: "谁是卧底",
    memory_duel: "记忆考核对战", memory_guild: "记忆考核公会赛", random_event: "随机事件", texas_holdem: "德州扑克", blackjack: "21 点", never_have_i_ever: "我有你没有", king_game: "国王游戏", liar_dice: "大话骰子", truth_trade: "真心换真心", conflict: "玩法状态冲突",
  };
  const states = {
    awaiting_spin: "等待转盘", awaiting_pick: "等待选人", awaiting_continue: "等待继续", penalty_paused: "投票暂停中", timed_out: "超时待继续",
    signup: "报名中", betting: "边注开放", playing: "进行中", collecting: "报数中", waiting_continue: "等待继续",
    awaiting_continue: "等待继续", active: "进行中", in_progress: "进行中",
    waiting_opponent: "等待对手", configuring: "配置队伍中", waiting_lineup: "等待选手", ready: "等待开题", showing: "题目展示中", awaiting_answer: "等待作答", answering: "作答中", waiting_round_start: "等待下一小局", waiting_series: "等待下一场", awaiting_statement: "等待发言", awaiting_responses: "等待回应", free_punishment: "自由惩罚", tipping: "打赏中", conflict: "状态冲突",
  };
  card.innerHTML = items.map((item) => {
    const maximumHearts = item.game_type === "never_have_i_ever"
      ? item.participants.length + 2
      : 5;
    const participants = item.participants.map((participant) => {
      const number = participant.number == null ? "" : `${participant.number}号 `;
      const progress = participant.reported == null ? "" : participant.reported ? "（已报数）" : "（未报数）";
      const points = item.mode === "points_tournament" ? `（${participant.total_points ?? 0}分）` : "";
      const retired = participant.state === "retired" ? `（已退赛，自第${participant.retired_at_round ?? "?"}轮起）` : "";
      const hearts = participant.hearts == null ? "" : `（${"❤️".repeat(participant.hearts)}${"🖤".repeat(Math.max(0, maximumHearts - participant.hearts))}）`;
      return `${number}${participant.display_name}${progress}${points}${retired}${hearts}`;
    }).join("、") || "暂无";
    const deadline = item.tipping_deadline ? `打赏截止 ${formatHeartbeat(item.tipping_deadline)}` : item.signup_deadline ? `报名截止 ${formatHeartbeat(item.signup_deadline)}` : item.action_deadline ? `本阶段截止 ${formatHeartbeat(item.action_deadline)}` : item.next_reminder_at ? `下次提醒 ${formatHeartbeat(item.next_reminder_at)}` : "当前无倒计时";
    const numberBombProgress = item.game_type === "number_bomb"
      ? `${item.mode === "points_tournament" ? "积分赛" : "普通局"} · 第 ${item.round_number ?? 0}/${item.maximum_rounds || "不限"} 轮 · `
      : "";
    return `<article>
      <span>${escapeHtml(item.group_name)}</span>
      <strong>${escapeHtml(names[item.game_type] || item.game_type)}</strong>
      <small>${escapeHtml(numberBombProgress)}${escapeHtml(states[item.state] || item.state || "未知状态")} · ${escapeHtml(item.game_id)}</small>
      <small>${item.participants.length} 人：${escapeHtml(participants)}</small>
      <small>${item.state === "tipping" ? `已打赏 ${item.tip_total} 摸鱼币 · ` : ""}${escapeHtml(deadline)}</small>
      <button class="danger-button" type="button" data-force-end-game data-group-chat-id="${escapeHtml(item.group_chat_id)}" data-game-type="${escapeHtml(item.game_type)}" data-game-id="${escapeHtml(item.game_id)}">强制结束</button>
    </article>`;
  }).join("");
  forceEndCurrentGame.hidden = true;
}

async function loadCurrentGameplay() {
  const gameplay = await requestGame("/api/gameplay/current");
  renderCurrentGameplay(gameplay);
  return gameplay;
}

function eventStatusLabel(status) {
  return ({pending: "待开始", signup: "报名中", in_progress: "进行中", tipping: "打赏中", ended: "已结束", dissolved: "已解散", skipped: "已跳过", cancelled: "已取消"})[status] || status;
}

function formatBeijingInput(value) {
  const formatter = new Intl.DateTimeFormat("sv-SE", {timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23"});
  const parts = Object.fromEntries(formatter.formatToParts(new Date(value)).filter((part) => part.type !== "literal").map((part) => [part.type, part.value]));
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

function renderRandomEventSettings(settings) {
  const noticeGroupCount = (settings.signup_notice_group_ids || []).length;
  document.querySelector("#random-event-settings-card").innerHTML = `
    <article><span>每日固定场次</span><strong>${settings.schedule_times.length} 场</strong><small>${escapeHtml(settings.schedule_times.join(" · "))}（北京时间）</small></article>
    <article><span>报名补充说明</span><strong>已配置</strong><small>${escapeHtml(settings.signup_notice_template)}</small></article>
    <article><span>报名与提醒</span><strong>${settings.signup_timeout_minutes} / ${settings.reminder_interval_minutes} 分钟</strong><small>报名超时 / 未满员提醒</small></article>
    <article><span>跨群提醒</span><strong>${noticeGroupCount ? `已选 ${noticeGroupCount} 个群` : "未开启"}</strong></article>
    <article><span>打赏环节</span><strong>${settings.tipping_duration_seconds} 秒</strong><small>最后一名参与者退出后开始</small></article>
    <article><span>期间指令放行</span><strong>${settings.signup_allowed_commands.length} / ${settings.in_progress_allowed_commands.length}</strong><small>报名中 / 进行中</small></article>
    <article><span>完成奖励</span><strong>${settings.global_completion_reward} 摸鱼币</strong><small>所有随机事件统一按此金额结算</small></article>
    <article><span>玩家投稿</span><strong>${settings.submission_enabled ? "已开放" : "已关闭"}</strong><small>草稿 ${settings.submission_draft_timeout_minutes} 分钟过期 · 最多 ${settings.submission_max_participants} 人 · 通过奖励 ${settings.submission_approval_reward}</small></article>`;
}

function renderRandomEventScenes(scenes) {
  const filtered = filterList("random-event-scenes", scenes, (scene) => `${scene.name} ${scene.signup_text} ${scene.events.map((item) => item.name).join(" ")}`);
  document.querySelector("#random-event-scene-list").innerHTML = filtered.map((scene) => `
    <article class="data-row"><div><b>${escapeHtml(scene.name)}</b><small>${statusBadge(scene.enabled ? "已启用" : "已停用", scene.enabled ? "success" : "warning")}</small><small>报名公告：${escapeHtml(scene.signup_text)}</small><small>事件模板：${scene.events.length} 条</small><small>席位：${scene.seats.map((seat) => `${escapeHtml(seat.role)} × ${seat.capacity}`).join(" · ")}</small></div><div class="command-actions"><strong>${scene.target_rounds} 轮 · ${scene.reward} 奖励</strong><button class="secondary" data-random-event-scene="${escapeHtml(JSON.stringify(scene))}" data-scene-action="edit" type="button">编辑</button><button class="secondary" data-random-event-scene="${escapeHtml(JSON.stringify(scene))}" data-scene-action="toggle" type="button">${scene.enabled ? "停用" : "启用"}</button><button class="danger-button" data-random-event-scene="${escapeHtml(JSON.stringify(scene))}" data-scene-action="delete" type="button">删除</button></div></article>`).join("") || "<p class=\"muted\">没有符合条件的场景。</p>";
}

function randomEventSubmissionStatusLabel(status) {
  return ({draft: "草稿", pending: "待审核", approved: "已通过", rejected: "未通过", withdrawn: "已撤回", expired: "已过期", cancelled: "已取消"})[status] || status;
}

function formatRandomEventSubmissionNumber(number) {
  return `#${String(number).padStart(4, "0")}`;
}

function renderRandomEventSubmissions(pageData) {
  document.querySelector("#random-event-submission-list").innerHTML = pageData.items.map((submission) => `
    <article class="data-row"><div><b>${formatRandomEventSubmissionNumber(submission.number)} · ${escapeHtml(submission.content.scene_name || "未命名场景")}</b><small>${statusBadge(randomEventSubmissionStatusLabel(submission.status), submission.status === "pending" ? "warning" : submission.status === "approved" ? "success" : "")}</small><small>投稿人：${escapeHtml(submission.display_name)} ${escapeHtml(submission.employee_number)} · ${submission.content.participant_count || 0} 人 · ${submission.content.events?.length || 0} 个事件</small><small>${submission.submitted_at ? `提交于 ${formatHeartbeat(submission.submitted_at)}` : "尚未提交"}${submission.reviewer ? ` · 审核人 ${escapeHtml(submission.reviewer)}` : ""}</small></div><button class="secondary" data-random-event-submission-id="${submission.id}" type="button">${submission.status === "pending" ? "审核" : "查看"}</button></article>`).join("") || "<p class=\"muted\">当前没有符合条件的投稿。</p>";
  renderPagination(document.querySelector("#random-event-submission-pagination"), pageData, "份投稿", loadRandomEventSubmissions);
}

async function loadRandomEventSubmissions(page = randomEventSubmissionPage) {
  const pageSize = pageSizeFor("random-event-submissions");
  const submissions = await requestGame(buildRandomEventSubmissionsPath(page, pageSize, randomEventSubmissionStatus));
  randomEventSubmissionPage = submissions.page;
  renderRandomEventSubmissions(submissions);
  if (randomEventSubmissionStatus === "pending") {
    document.querySelector("#random-event-submission-pending-count").textContent = submissions.total ? `(${submissions.total})` : "";
  }
}

function renderHideAndSeekSettings(settings) {
  document.querySelector("#hide-and-seek-settings-card").innerHTML = `
    <article><span>游戏状态</span><strong>${settings.enabled ? "已启用" : "已停用"}</strong><small>停用后玩家无法发起新游戏</small></article>
    <article><span>每局经济</span><strong>${settings.entry_fee} / ${settings.win_reward}</strong><small>被发现扣除 / 胜利奖励</small></article>
    <article><span>每日限制</span><strong>${settings.daily_limit} 次</strong><small>选择超时 ${settings.selection_timeout_minutes} 分钟</small></article>`;
}

function renderHideAndSeekScenes(scenes) {
  const filtered = filterList("hide-and-seek-scenes", scenes, (scene) => scene.name);
  document.querySelector("#hide-and-seek-scene-list").innerHTML = filtered.map((scene) => `
    <article class="data-row"><div><b>${escapeHtml(scene.name)}</b><small>${statusBadge(scene.enabled ? "已启用" : "已停用", scene.enabled ? "success" : "warning")}</small><small>${scene.enabled ? "可被随机抽取为躲藏地点" : "不会进入新的躲猫猫游戏"}</small></div>
    <div class="command-actions"><button class="secondary" data-hide-and-seek-scene="${escapeHtml(JSON.stringify(scene))}" data-hide-and-seek-scene-action="edit" type="button">编辑</button><button class="secondary" data-hide-and-seek-scene="${escapeHtml(JSON.stringify(scene))}" data-hide-and-seek-scene-action="toggle" type="button">${scene.enabled ? "停用" : "启用"}</button><button class="danger-button" data-hide-and-seek-scene="${escapeHtml(JSON.stringify(scene))}" data-hide-and-seek-scene-action="delete" type="button">删除</button></div></article>`).join("") || "<p class=\"muted\">还没有地点。至少新增并启用 7 个地点后，玩家才能开始游戏。</p>";
}

function renderMemoryAssessmentSettings(settings) {
  document.querySelector("#memory-assessment-settings-card").innerHTML = `
    <article><span>游戏状态</span><strong>${settings.enabled ? "已启用" : "已停用"}</strong><small>考题展示后自动撤回</small></article>
    <article><span>单人挑战</span><strong>每日 ${settings.single_daily_limit} 次 / 展示 ${settings.single_recall_seconds} 秒</strong><small>作答 ${settings.single_answer_timeout_seconds} 秒，答对后选择 ${settings.single_decision_timeout_seconds} 秒；${settings.levels.map((rule) => `LV${rule.level}: ${rule.answer_length} 字符 / ${rule.reward} 奖励`).join(" · ")}</small></article>
    <article><span>双人对战</span><strong>基础奖池 ${settings.duel_base_pool} / 答错冻结 ${settings.duel_wrong_freeze}</strong><small>难度 LV${settings.duel_difficulty_level}，${settings.duel_answer_timeout_minutes} 分钟超时，答错上限 ${settings.duel_wrong_limit} 次</small></article>`;
  const duelSummary = document.querySelector("[data-memory-assessment-duel-summary]");
  if (duelSummary) {
    duelSummary.innerHTML = `
      <article><span>基础奖池</span><strong>${settings.duel_base_pool}</strong><small>创建双人局时投入</small></article>
      <article><span>题目展示</span><strong>${settings.duel_recall_seconds} 秒</strong><small>展示后自动撤回</small></article>
      <article><span>错误限制</span><strong>${settings.duel_wrong_limit} 次</strong><small>每次冻结 ${settings.duel_wrong_freeze}</small></article>`;
  }
}

function renderMemoryGuildCurrent(payload) {
  gameplayVersion = payload.version ?? gameplayVersion;
  const container = document.querySelector("#memory-guild-current-card");
  const match = payload.item;
  if (!match) {
    container.innerHTML = '<p class="muted">当前没有进行中的记忆考核公会赛。</p>';
    return;
  }
  const teams = (match.teams || []).map((team) => {
    const members = (team.members || []).map((member) => member.display_name).join("、") || "暂无";
    return `<article><span>${escapeHtml(team.name || `队伍${team.slot}`)}</span><strong>${team.series_wins} 胜</strong><small>${escapeHtml(members)}</small></article>`;
  }).join("");
  container.innerHTML = `<article><span>${escapeHtml(match.group_name)}</span><strong>${escapeHtml(match.state)}</strong><small>主持人：${escapeHtml(match.host_name)} · 当前第 ${match.current_series_number}/${match.planned_series_count} 场</small><button class="danger-button" type="button" data-force-end-game data-group-chat-id="${escapeHtml(match.group_chat_id)}" data-game-type="memory_guild" data-game-id="${escapeHtml(match.id)}">强制结束</button></article>${teams}`;
}

function renderMemoryGuildHistory(pageData) {
  const container = document.querySelector("#memory-guild-history-list");
  container.innerHTML = pageData.items.map((match) => {
    const teams = match.teams || [];
    const score = teams.length === 2 ? `${teams[0].series_wins} : ${teams[1].series_wins}` : "—";
    const names = teams.map((team) => team.name || `队伍${team.slot}`).join(" VS ");
    return `<article class="data-row"><div><b>${escapeHtml(names)}</b><small>${escapeHtml(match.group_name)} · ${escapeHtml(match.state)} · ${escapeHtml(score)}</small><small>${formatHeartbeat(match.created_at)}${match.finish_reason ? ` · ${escapeHtml(match.finish_reason)}` : ""}</small></div><button class="secondary" data-memory-guild-detail="${escapeHtml(match.id)}" type="button">查看详情</button></article>`;
  }).join("") || '<p class="muted">暂无公会赛历史。</p>';
  renderPagination(document.querySelector("#memory-guild-history-pagination"), pageData, "场比赛", loadMemoryGuildHistory);
}

async function loadMemoryGuildHistory(page = memoryGuildHistoryPage) {
  const pageData = await requestGame(`/api/game/memory-assessment/guild/history?page=${page}&page_size=20`);
  memoryGuildHistoryPage = pageData.page;
  renderMemoryGuildHistory(pageData);
}

async function loadMemoryGuildDetail(matchId) {
  const match = await requestGame(`/api/game/memory-assessment/guild/history/${encodeURIComponent(matchId)}`);
  const teams = match.teams || [];
  const teamNames = new Map(teams.map((team) => [team.id, team.name || `队伍${team.slot}`]));
  const seriesHtml = (match.series || []).map((series) => {
    const rounds = (series.rounds || []).map((round) => `第${round.sequence}局 ${round.result === "draw" ? "🤝 平局" : round.result === "won" ? "✅ 已决胜" : escapeHtml(round.state)}`).join("；") || "暂无小局";
    return `<article><span>${series.is_tiebreaker ? "⚖️ 加时赛" : `⚔️ 第${series.sequence}场`}</span><strong>${series.team1_wins} : ${series.team2_wins}</strong><small>${escapeHtml(series.team1_player || "待定")} VS ${escapeHtml(series.team2_player || "待定")} · ${escapeHtml(rounds)}</small></article>`;
  }).join("");
  const champion = match.champion_team_id ? teamNames.get(match.champion_team_id) : null;
  document.querySelector("#memory-guild-history-detail").innerHTML = `<article><span>比赛结果</span><strong>${champion ? `🏆 ${escapeHtml(champion)}` : escapeHtml(match.finish_reason || match.state)}</strong><small>${escapeHtml(match.host_name)} 主持 · ${escapeHtml(match.group_name)}</small></article>${seriesHtml}`;
}

async function loadMemoryAssessment() {
  const [settings, current] = await Promise.all([
    requestGame("/api/game/memory-assessment/settings"),
    requestGame("/api/game/memory-assessment/guild/current"),
    loadMemoryGuildHistory(1),
  ]);
  memoryAssessmentSettings = settings;
  configurationVersion = memoryAssessmentSettings.version;
  renderMemoryAssessmentSettings(memoryAssessmentSettings);
  renderMemoryGuildCurrent(current);
}

async function openMemoryAssessmentSettingsModal() {
  const settings = memoryAssessmentSettings || await requestGame("/api/game/memory-assessment/settings");
  memoryAssessmentSettings = settings;
  document.querySelector("#memory-assessment-enabled").checked = settings.enabled;
  document.querySelector("#memory-assessment-daily-limit").value = settings.single_daily_limit;
  document.querySelector("#memory-assessment-single-seconds").value = settings.single_recall_seconds;
  document.querySelector("#memory-assessment-single-answer-timeout").value = settings.single_answer_timeout_seconds;
  document.querySelector("#memory-assessment-single-decision-timeout").value = settings.single_decision_timeout_seconds;
  document.querySelector("#memory-assessment-duel-seconds").value = settings.duel_recall_seconds;
  document.querySelector("#memory-assessment-duel-level").value = settings.duel_difficulty_level;
  document.querySelector("#memory-assessment-base-pool").value = settings.duel_base_pool;
  document.querySelector("#memory-assessment-wrong-freeze").value = settings.duel_wrong_freeze;
  document.querySelector("#memory-assessment-wrong-limit").value = settings.duel_wrong_limit;
  document.querySelector("#memory-assessment-signup-timeout").value = settings.duel_signup_timeout_minutes;
  document.querySelector("#memory-assessment-timeout").value = settings.duel_answer_timeout_minutes;
  document.querySelector("#memory-assessment-character-set").value = settings.character_set;
  document.querySelector("#memory-assessment-levels").value = settings.levels.map((rule) => `${rule.answer_length},${rule.reward}`).join("\n");
  memoryAssessmentSettingsModal.hidden = false;
}

function closeMemoryAssessmentSettingsModal() { memoryAssessmentSettingsModal.hidden = true; }
function closeUndercoverSettingsModal() { undercoverSettingsModal.hidden = true; }
function closeAiAssistantSettingsModal() { aiAssistantSettingsModal.hidden = true; }
function closeEmployeeMemoryModal() { employeeMemoryModal.hidden = true; }

function renderAiAssistantSettings(settings) {
  const triggerSummary = settings.trigger_prefixes.map(escapeHtml).join("、");
  document.querySelector("#ai-assistant-settings-card").innerHTML = `
    <article><span>调用状态</span><strong>${settings.enabled ? "已启用" : "已停用"}</strong><small>触发词：${triggerSummary}</small></article>
    <article><span>每日调用上限</span><strong>${settings.quotas.length} 个职位</strong><small>北京时间 00:00 自动重置</small></article>
    <article><span>回复限制</span><strong>${settings.max_response_chars} 字 / ${settings.timeout_seconds} 秒</strong><small>失败与超限回复均可配置</small></article>
    <article><span>玩家印象</span><strong>${settings.memory_enabled ? "自动提炼" : "已停用"}</strong><small>每 ${settings.batch_message_threshold} 条有效普通消息更新；每类最多 ${settings.max_entries_per_category} 条</small></article>`;
}

function renderAiKnowledgeCards() {
  const topicLabels = {
    economy: "金币与余额", departments: "部门", ranks: "职位与晋升", shop: "商店与物品",
    checkin_activity: "打卡与活跃度", random_events: "随机事件", hide_and_seek: "摸鱼躲猫猫",
    memory_assessment: "记忆考核", undercover: "谁是卧底", blame_bomb: "甩锅游戏", number_bomb: "蹦蹦数字炸弹", texas_holdem: "德州扑克", dark_market: "暗网交易所",
    commands_help: "指令帮助", player_activity: "个人游戏经历",
  };
  document.querySelector("#ai-knowledge-card-list").innerHTML = aiKnowledgeCards.length
    ? aiKnowledgeCards.map((card) => `<article class="data-row" data-ai-knowledge-card-id="${escapeHtml(card.id)}"><div><b>${escapeHtml(card.title)}</b><small>${escapeHtml(topicLabels[card.topic] || card.topic)} · 优先级 ${card.priority} · ${card.enabled ? "已启用" : "已停用"}</small><small>${card.keywords.map(escapeHtml).join("、")}</small></div><div class="command-actions"><button class="secondary" data-edit-ai-knowledge-card type="button">编辑</button><button class="secondary" data-toggle-ai-knowledge-card type="button">${card.enabled ? "停用" : "启用"}</button><button class="danger-button" data-delete-ai-knowledge-card type="button">删除</button></div></article>`).join("")
    : '<p class="muted">暂无玩法知识卡。</p>';
}

async function loadAiAssistant() {
  const [settings, knowledge] = await Promise.all([
    requestGame("/api/ai-assistant/settings"),
    requestGame("/api/ai-knowledge-cards"),
  ]);
  aiAssistantSettings = settings;
  aiKnowledgeCards = knowledge.items;
  configurationVersion = Math.max(settings.version, knowledge.version);
  renderAiAssistantSettings(aiAssistantSettings);
  renderAiKnowledgeCards();
}

function openAiKnowledgeCardModal(card = null) {
  aiKnowledgeCardModal.dataset.cardId = card?.id || "";
  document.querySelector("#ai-knowledge-card-modal-title").textContent = card ? "编辑知识卡" : "新增知识卡";
  document.querySelector("#ai-knowledge-card-topic").value = card?.topic || "economy";
  document.querySelector("#ai-knowledge-card-title").value = card?.title || "";
  document.querySelector("#ai-knowledge-card-keywords").value = card?.keywords.join("\n") || "";
  document.querySelector("#ai-knowledge-card-content").value = card?.content || "";
  document.querySelector("#ai-knowledge-card-priority").value = card?.priority ?? 100;
  document.querySelector("#ai-knowledge-card-enabled").checked = card?.enabled ?? true;
  aiKnowledgeCardModal.hidden = false;
}

function closeAiKnowledgeCardModal() { aiKnowledgeCardModal.hidden = true; }

async function reloadAiKnowledgeCards() {
  const result = await requestGame("/api/ai-knowledge-cards");
  aiKnowledgeCards = result.items;
  configurationVersion = result.version;
  renderAiKnowledgeCards();
}

async function openAiAssistantSettingsModal() {
  const settings = aiAssistantSettings || await requestGame("/api/ai-assistant/settings");
  aiAssistantSettings = settings;
  document.querySelector("#ai-assistant-enabled").checked = settings.enabled;
  document.querySelector("#ai-assistant-trigger-prefixes").value = settings.trigger_prefixes.join("\n");
  document.querySelector("#ai-assistant-persona").value = settings.persona;
  document.querySelector("#ai-assistant-system-prompt").value = settings.system_prompt;
  document.querySelector("#ai-assistant-over-limit-reply").value = settings.over_limit_reply;
  document.querySelector("#ai-assistant-failure-reply").value = settings.failure_reply;
  document.querySelector("#ai-assistant-max-chars").value = settings.max_response_chars;
  document.querySelector("#ai-assistant-timeout").value = settings.timeout_seconds;
  document.querySelector("#ai-memory-enabled").checked = settings.memory_enabled;
  document.querySelector("#ai-memory-extraction-prompt").value = settings.extraction_prompt;
  document.querySelector("#ai-memory-batch-threshold").value = settings.batch_message_threshold;
  document.querySelector("#ai-memory-max-entries").value = settings.max_entries_per_category;
  document.querySelector("#ai-memory-candidate-expiry-days").value = settings.candidate_expiry_days;
  document.querySelector("#ai-assistant-quotas").innerHTML = settings.quotas.map((quota) => `
    <tr><td><b>${escapeHtml(quota.rank_name)}</b></td><td>${escapeHtml(quota.rank_level_label)}</td><td><input data-ai-quota="${escapeHtml(quota.rank_id)}" type="number" min="0" max="100" value="${quota.daily_limit}"></td></tr>`).join("");
  aiAssistantSettingsModal.hidden = false;
}

const impressionCategories = [
  ["expression_style", "表达方式"],
  ["group_interaction", "群聊互动"],
  ["humor_style", "幽默风格"],
  ["interests", "长期兴趣"],
  ["supervisor_interaction", "与总监事互动"],
  ["boundaries", "互动边界"],
];

function activityTypeLabel(value) {
  return ({
    random_event: "随机事件",
    hide_and_seek: "摸鱼躲猫猫",
    memory_assessment: "记忆考核",
    undercover: "谁是卧底",
    blame_bomb: "甩锅游戏",
    number_bomb: "蹦蹦数字炸弹",
    texas_holdem: "德州扑克",
  })[value] || value;
}

function activityResultLabel(value) {
  return ({win: "胜利", loss: "失败", draw: "平局", participated: "已参与", ended: "已参与"})[value] || value;
}

function renderEmployeeMemory(memory) {
  currentEmployeeMemory = memory;
  document.querySelector("#employee-memory-impressions").innerHTML = impressionCategories.map(([category, label]) => {
    const entries = memory.impressions.filter((entry) => entry.category === category);
    return `<section class="impression-section" data-impression-category="${category}">
      <h3>${label}</h3>
      ${entries.length ? entries.map((entry) => `<article class="impression-entry" data-impression-id="${escapeHtml(entry.id)}">
        <p>${escapeHtml(entry.content)} <small>${entry.pinned ? "管理员固定" : "自动维护"}</small></p>
        <div class="impression-entry-actions"><button class="secondary" data-impression-edit="${escapeHtml(entry.id)}" type="button">编辑</button><button class="secondary" data-impression-pin="${escapeHtml(entry.id)}" type="button">${entry.pinned ? "解除固定" : "固定"}</button><button class="danger-button" data-impression-delete="${escapeHtml(entry.id)}" type="button">删除</button></div>
      </article>`).join("") : '<p class="muted">暂无</p>'}
    </section>`;
  }).join("");
  document.querySelector("#employee-memory-activity-facts").innerHTML = memory.activity_facts.length
    ? memory.activity_facts.map((fact) => `<article class="data-row"><div><b>${escapeHtml(activityTypeLabel(fact.activity_type))}</b><small>参与 ${fact.participation_count} 次 · 胜 ${fact.win_count} · 负 ${fact.loss_count}</small></div><div><span>${escapeHtml(activityResultLabel(fact.last_result))}</span><small>${formatHeartbeat(fact.last_result_at)}</small></div></article>`).join("")
    : '<p class="muted">暂无已结算的活动事实。</p>';
  document.querySelector("#employee-memory-legacy-text").textContent = memory.legacy_memory_text || "无";
  document.querySelector("#employee-memory-updated-at").textContent = memory.updated_at
    ? `最近更新：${formatHeartbeat(memory.updated_at)}`
    : "尚未形成稳定印象。";
}

async function refreshEmployeeMemory() {
  const platformId = employeeMemoryModal.dataset.platformId;
  renderEmployeeMemory(await requestGame(`/api/game/users/${platformId}/ai-memory`));
}

async function openEmployeeMemoryModal(platformId, displayName) {
  const memory = await requestGame(`/api/game/users/${platformId}/ai-memory`);
  employeeMemoryModal.dataset.platformId = platformId;
  document.querySelector("#employee-memory-modal-title").textContent = `管理 ${displayName} 的稳定印象`;
  renderEmployeeMemory(memory);
  employeeMemoryModal.hidden = false;
}

function undercoverStateLabel(state) {
  return ({signup: "报名中", dealing: "发牌中", speaking: "发言中", voting: "投票中", tie_break: "并列补充发言", awaiting_continue: "等待下一局", ended: "已结束"})[state] || "暂无对局";
}

function renderUndercoverSettings(settings) {
  document.querySelector("#undercover-settings-card").innerHTML = `
    <article><span>游戏状态</span><strong>${settings.enabled ? "已启用" : "已停用"}</strong><small>仅影响之后新创建的对局</small></article>
    <article><span>投票时长</span><strong>${settings.vote_seconds} 秒</strong><small>到时自动结算当轮投票</small></article>
    <article><span>白板胜利阈值</span><strong>存活 ≤ ${settings.whiteboard_win_remaining} 人</strong><small>白板仍在场时优先判定</small></article>
    <article><span>角色配比</span><strong>4–8 人共 ${settings.roles.length} 档</strong><small>${settings.roles.map((rule) => `${rule.player_count}人：平${rule.civilian_count}/卧${rule.undercover_count}/白${rule.whiteboard_count}`).join(" · ")}</small></article>`;
}

function renderUndercoverSession(session) {
  const voteDeadline = session.vote_deadline ? ` · 截止 ${formatHeartbeat(session.vote_deadline)}` : "";
  document.querySelector("#undercover-session-card").innerHTML = `
    <article><span>对局状态</span><strong>${undercoverStateLabel(session.state)}</strong><small>${session.state ? "当前群内唯一的谁是卧底对局" : "可以由玩家使用 /谁是卧底 人数 发起"}</small></article>
    <article><span>本局人数</span><strong>${session.player_count} / ${session.target_player_count || "—"}</strong><small>候场队列 ${session.queued_count} 人</small></article>
    <article><span>投票进度</span><strong>${session.current_vote_round ? `第 ${session.current_vote_round} 轮` : "未开始"}</strong><small>${escapeHtml(voteDeadline || "暂无投票倒计时")}</small></article>`;
}

async function loadUndercover() {
  const [settings, session] = await Promise.all([
    requestGame("/api/game/undercover/settings"),
    requestGame("/api/game/undercover/session"),
  ]);
  undercoverSettings = settings;
  configurationVersion = settings.version;
  renderUndercoverSettings(settings);
  renderUndercoverSession(session);
}

function renderUndercoverRoleInputs(roles) {
  document.querySelector("#undercover-role-inputs").innerHTML = roles.map((rule) => `
    <div class="undercover-role-row" data-player-count="${rule.player_count}"><b>${rule.player_count} 人局</b><label>平民<input data-undercover-civilian type="number" min="0" max="8" value="${rule.civilian_count}"></label><label>卧底<input data-undercover-undercover type="number" min="0" max="8" value="${rule.undercover_count}"></label><label>白板<input data-undercover-whiteboard type="number" min="0" max="8" value="${rule.whiteboard_count}"></label></div>`).join("");
}

async function openUndercoverSettingsModal() {
  const settings = undercoverSettings || await requestGame("/api/game/undercover/settings");
  undercoverSettings = settings;
  document.querySelector("#undercover-enabled").checked = settings.enabled;
  document.querySelector("#undercover-vote-seconds").value = settings.vote_seconds;
  document.querySelector("#undercover-signup-timeout").value = settings.signup_timeout_minutes;
  document.querySelector("#undercover-whiteboard-threshold").value = settings.whiteboard_win_remaining;
  renderUndercoverRoleInputs(settings.roles);
  undercoverSettingsModal.hidden = false;
}

function blameStateLabel(state) {
  return ({signup: "报名中", active: "进行中"})[state] || "暂无对局";
}

function renderBlameBombSettings(settings) {
  document.querySelector("#blame-bomb-settings-card").innerHTML = `
    <article><span>游戏状态</span><strong>${settings.enabled ? "已启用" : "已停用"}</strong><small>停用后不允许创建新对局</small></article>
    <article><span>报名与操作</span><strong>${settings.signup_timeout_seconds} / ${settings.turn_timeout_seconds} 秒</strong><small>报名时限 / 单次持锅时限</small></article>
    <article><span>引爆范围</span><strong>2–10 人共 ${settings.durations.length} 档</strong><small>${settings.durations.map((rule) => `${rule.player_count}人 ${rule.minimum_seconds}–${rule.maximum_seconds}秒`).join(" · ")}</small></article>`;
}

function renderBlameBombSession(session) {
  const players = session.players.map((player) => `${player.seat_number ? `${player.seat_number}号 ` : ""}${player.display_name}`).join("、");
  const holder = session.current_holder ? `${session.current_holder.seat_number}号 ${session.current_holder.display_name}` : "—";
  const incident = session.incident ? `${session.incident.name}：${session.incident.description}` : "尚未抽取事故卡";
  document.querySelector("#blame-bomb-session-card").innerHTML = `
    <article><span>对局状态</span><strong>${blameStateLabel(session.state)}</strong><small>${session.state ? `${session.players.length} / ${session.target_player_count} 人` : "玩家可使用 /甩锅游戏 人数 发起"}</small></article>
    <article><span>参与者</span><strong>${escapeHtml(players || "—")}</strong><small>固定编号在开局时生成</small></article>
    <article><span>事故</span><strong>${escapeHtml(incident)}</strong><small>${session.incident ? `关键词：${escapeHtml(session.incident.keywords.join("、"))}` : "—"}</small></article>
    <article><span>当前持锅者</span><strong>${escapeHtml(holder)}</strong><small>温度：${escapeHtml(session.temperature || "—")}</small></article>`;
  document.querySelector("#end-blame-bomb-session").disabled = !session.state;
}

function renderBlameIncidents(incidents) {
  const filtered = filterList("blame-incidents", incidents, (incident) => `${incident.name} ${incident.description} ${incident.keywords.join(" ")}`);
  document.querySelector("#blame-incident-list").innerHTML = filtered.map((incident) => `
    <article class="data-row"><div><b>${escapeHtml(incident.name)}</b><small>${statusBadge(incident.enabled ? "已启用" : "已停用", incident.enabled ? "success" : "warning")}</small><small>${escapeHtml(incident.description)}</small><small>关键词：${escapeHtml(incident.keywords.join("、"))}</small></div><div class="command-actions"><button class="secondary" data-blame-incident="${escapeHtml(JSON.stringify(incident))}" data-blame-incident-action="edit" type="button">编辑</button><button class="secondary" data-blame-incident="${escapeHtml(JSON.stringify(incident))}" data-blame-incident-action="toggle" type="button">${incident.enabled ? "停用" : "启用"}</button><button class="danger-button" data-blame-incident="${escapeHtml(JSON.stringify(incident))}" data-blame-incident-action="delete" type="button">删除</button></div></article>`).join("") || "<p class=\"muted\">还没有事故卡，新增并启用至少一张后才能创建游戏。</p>";
}

async function loadBlameBomb(page = blameIncidentPage) {
  const [settings, incidents, session] = await Promise.all([
    requestGame("/api/game/blame-bomb/settings"),
    requestGame(`/api/game/blame-bomb/incidents?page=${page}&page_size=${pageSizeFor("blame-incidents")}`),
    requestGame("/api/game/blame-bomb/session"),
  ]);
  blameBombSettings = settings;
  blameIncidentPage = incidents.page;
  configurationVersion = settings.version;
  renderBlameBombSettings(settings);
  renderBlameBombSession(session);
  renderBlameIncidents(incidents.items);
  renderPagination(document.querySelector("#blame-incident-pagination"), incidents, "张事故卡", loadBlameBomb);
}

async function openBlameBombSettingsModal() {
  const settings = blameBombSettings || await requestGame("/api/game/blame-bomb/settings");
  blameBombSettings = settings;
  document.querySelector("#blame-bomb-enabled").checked = settings.enabled;
  document.querySelector("#blame-bomb-signup-seconds").value = settings.signup_timeout_seconds;
  document.querySelector("#blame-bomb-turn-seconds").value = settings.turn_timeout_seconds;
  document.querySelector("#blame-bomb-duration-inputs").innerHTML = settings.durations.map((rule) => `
    <div class="undercover-role-row" data-player-count="${rule.player_count}"><b>${rule.player_count} 人局</b><label>最短秒数<input data-blame-minimum type="number" min="1" max="3600" value="${rule.minimum_seconds}"></label><label>最长秒数<input data-blame-maximum type="number" min="1" max="3600" value="${rule.maximum_seconds}"></label></div>`).join("");
  blameBombSettingsModal.hidden = false;
}

function closeBlameBombSettingsModal() { blameBombSettingsModal.hidden = true; }

function openBlameIncidentModal(incident = null) {
  blameIncidentModal.dataset.incidentId = incident?.id || "";
  document.querySelector("#blame-incident-modal-title").textContent = incident ? `编辑事故卡：${incident.name}` : "新增事故卡";
  document.querySelector("#blame-incident-name").value = incident?.name || "";
  document.querySelector("#blame-incident-description").value = incident?.description || "";
  document.querySelector("#blame-incident-keywords").value = incident?.keywords.join("\n") || "";
  document.querySelector("#blame-incident-enabled").checked = incident?.enabled ?? true;
  document.querySelector("#blame-incident-enabled-row").hidden = !incident;
  document.querySelector("#save-blame-incident").textContent = incident ? "保存事故卡" : "创建事故卡";
  blameIncidentModal.hidden = false;
}

function closeBlameIncidentModal() { blameIncidentModal.hidden = true; }

async function loadHideAndSeek(page = hideAndSeekScenePage) {
  const [settings, scenes] = await Promise.all([
    requestGame("/api/game/hide-and-seek/settings"),
    requestGame(`/api/game/hide-and-seek/scenes?page=${page}&page_size=${pageSizeFor("hide-and-seek-scenes")}`),
  ]);
  hideAndSeekSettings = settings;
  hideAndSeekScenePage = scenes.page;
  configurationVersion = settings.version;
  renderHideAndSeekSettings(settings);
  renderHideAndSeekScenes(scenes.items);
  renderPagination(document.querySelector("#hide-and-seek-scene-pagination"), scenes, "个地点", loadHideAndSeek);
}

async function openHideAndSeekSettingsModal() {
  const settings = hideAndSeekSettings || await requestGame("/api/game/hide-and-seek/settings");
  hideAndSeekSettings = settings;
  document.querySelector("#hide-and-seek-enabled").checked = settings.enabled;
  document.querySelector("#hide-and-seek-entry-fee").value = settings.entry_fee;
  document.querySelector("#hide-and-seek-win-reward").value = settings.win_reward;
  document.querySelector("#hide-and-seek-daily-limit").value = settings.daily_limit;
  document.querySelector("#hide-and-seek-timeout").value = settings.selection_timeout_minutes;
  hideAndSeekSettingsModal.hidden = false;
}

function openHideAndSeekSceneModal(scene = null) {
  hideAndSeekSceneModal.dataset.sceneId = scene?.id || "";
  hideAndSeekSceneModal.dataset.enabled = String(scene?.enabled ?? true);
  document.querySelector("#hide-and-seek-scene-modal-title").textContent = scene ? `编辑地点：${scene.name}` : "新增地点";
  document.querySelector("#save-hide-and-seek-scene").textContent = scene ? "保存地点" : "创建地点";
  document.querySelector("#hide-and-seek-scene-name").value = scene?.name || "";
  hideAndSeekSceneModal.hidden = false;
  document.querySelector("#hide-and-seek-scene-name").focus();
}

function renderTodayRandomEvents(events) {
  const groupNames = new Map(groupChats.map((group) => [group.id, group.name]));
  const filtered = filterList("random-event-today", events, (event) => `${groupNames.get(event.group_chat_id) || ""} ${event.scene_name || ""} ${event.event_name || ""} ${eventStatusLabel(event.status)}`);
  const pageData = renderLocalPagination(
    document.querySelector("#today-random-event-pagination"),
    filtered,
    todayRandomEventPage,
    pageSizeFor("random-event-today"),
    "场次",
    (page) => {
      todayRandomEventPage = page;
      renderTodayRandomEvents(todayRandomEvents);
    },
  );
  todayRandomEventPage = pageData.page;
  document.querySelector("#today-random-event-list").innerHTML = pageData.items.map((event) => `
    <article class="data-row"><div><b>${escapeHtml(groupNames.get(event.group_chat_id) || "未知群聊")} · ${escapeHtml(event.scene_name || "未安排场景")}－${escapeHtml(event.event_name || "未安排事件")}${event.is_cross_day ? "（跨日）" : ""}</b><small>${statusBadge(eventStatusLabel(event.status), event.status === "in_progress" ? "success" : event.status === "pending" ? "warning" : "")}</small><small>${formatHeartbeat(event.scheduled_at)}</small></div>${event.status === "pending" ? `<div class="command-actions"><button class="secondary" data-trigger-random-event="${event.id}" type="button">立即触发</button><button class="secondary" data-adjust-random-event="${event.id}" data-scheduled-at="${event.scheduled_at}" type="button">调整时间</button><button class="danger-button" data-delete-random-event="${event.id}" type="button">移除</button></div>` : event.status === "skipped" ? "" : `<button class="secondary" data-view-random-event-details="${event.id}" type="button">查看详情</button>`}</article>`).join("") || "<p class=\"muted\">暂无符合条件的今日场次。</p>";
}

function randomEventHistoryPath(page = randomEventHistoryPage) {
  const params = new URLSearchParams({
    page: String(page),
    page_size: document.querySelector("#random-event-history-page-size").value,
  });
  for (const [name, selector] of [
    ["status", "#random-event-history-status"],
    ["group_chat_id", "#random-event-history-group"],
    ["start_date", "#random-event-history-start-date"],
    ["end_date", "#random-event-history-end-date"],
  ]) {
    const value = document.querySelector(selector).value;
    if (value) params.set(name, value);
  }
  return `/api/game/random-events/history?${params}`;
}

function renderRandomEventHistory(pageData) {
  const groupNames = new Map(groupChats.map((group) => [group.id, group.name]));
  document.querySelector("#random-event-history-list").innerHTML = pageData.items.map((event) => `
    <article class="data-row"><div><b>${escapeHtml(groupNames.get(event.group_chat_id) || "未知群聊")} · ${escapeHtml(event.scene_name || "未安排场景")}－${escapeHtml(event.event_name || "未安排事件")}</b><small>${statusBadge(eventStatusLabel(event.status))}</small><small>${formatHeartbeat(event.scheduled_at)}</small></div>${event.has_details ? `<button class="secondary" data-view-random-event-details="${event.id}" type="button">查看详情</button>` : ""}</article>`).join("") || "<p class=\"muted\">暂无符合条件的历史场次。</p>";
  renderPagination(document.querySelector("#random-event-history-pagination"), pageData, "场次", loadRandomEventHistory);
}

function renderRandomEventHistoryGroups() {
  const select = document.querySelector("#random-event-history-group");
  const selected = select.value;
  select.innerHTML = '<option value="">全部群聊</option>' + groupChats.map((group) => `<option value="${group.id}">${escapeHtml(group.name)}${group.deleted_at ? "（已删除）" : ""}</option>`).join("");
  select.value = selected;
}

async function loadRandomEventHistory(page = randomEventHistoryPage) {
  const requestId = ++randomEventHistoryRequestId;
  try {
    const history = await requestGame(randomEventHistoryPath(page));
    if (requestId !== randomEventHistoryRequestId) return;
    randomEventHistoryPage = history.page;
    renderRandomEventHistory(history);
  } catch (error) {
    if (requestId !== randomEventHistoryRequestId) return;
    document.querySelector("#random-event-history-list").innerHTML = `<p class="muted">历史场次加载失败：${escapeHtml(error.message)}</p>`;
    document.querySelector("#random-event-history-pagination").hidden = true;
    setResult(`加载历史失败（${error.message}）`, "error");
  }
}

function renderRandomEventVote(poll) {
  const target = document.querySelector("#random-event-vote");
  if (!target) return;
  if (!poll) {
    target.innerHTML = `<p class="muted">当前没有投票：上一场随机事件结束后会自动开投，也可以等兜底窗口到点。</p>`;
    return;
  }
  const statusLabel = {open: "投票中", closed: "已定稿", cancelled: "已作废"}[poll.status] || poll.status;
  const rows = poll.candidates.map((candidate) => {
    const label = candidate.vacant
      ? "✨ 优选投稿位待定"
      : `《${escapeHtml(candidate.scene_name || "")}》 by ${escapeHtml(candidate.author_name || "官方")}${candidate.seat_summary ? " " + escapeHtml(candidate.seat_summary) : ""}${candidate.reward === null || candidate.reward === undefined ? "" : " 奖" + candidate.reward}`;
    const voters = candidate.voters.length ? candidate.voters.map(escapeHtml).join("、") : "—";
    const source = candidate.source === "ad_slot" ? "优选投稿" : "随机";
    return `<tr><td>${candidate.position}</td><td>${label}</td><td>${candidate.votes}</td><td>${voters}</td><td>${source}</td></tr>`;
  }).join("");
  const winner = poll.winner_position ? `第 ${poll.winner_position} 号` : "尚未定稿";
  const reason = poll.fallback_reason ? `（${escapeHtml(poll.fallback_reason)}）` : "";
  const actions = poll.status === "open"
    ? `<div class="command-actions"><input id="random-event-vote-winner" class="list-search" type="number" min="1" max="10" placeholder="序号" style="max-width:90px"><button class="secondary" data-vote-close="pick" type="button">指定当选</button><button class="secondary" data-vote-close="now" type="button">立刻截止</button><button class="secondary" data-vote-cancel type="button">作废本期</button></div>`
    : poll.status === "closed"
    ? `<div class="command-actions"><input id="random-event-vote-winner" class="list-search" type="number" min="1" max="10" placeholder="序号" style="max-width:90px"><button class="secondary" data-vote-close="pick" type="button">改判当选</button></div>`
    : `<p class="muted">本期已作废，不能再改判。</p>`;
  target.innerHTML = `
    <p class="muted">目标场次 ${formatHeartbeat(poll.scheduled_at)} ｜ 状态 ${statusLabel} ｜ 截止 ${formatHeartbeat(poll.closes_at)} ｜ 已投 ${poll.total_votes} 票 ｜ 当选 ${winner}${reason}</p>
    <table class="data-table"><thead><tr><th>#</th><th>候选</th><th>票数</th><th>投票人</th><th>来源</th></tr></thead><tbody>${rows}</tbody></table>
    ${actions}`;
}

async function loadRandomEventVote() {
  const payload = await requestGame("/api/game/random-events/vote");
  randomEventVote = payload.poll;
  renderRandomEventVote(randomEventVote);
}
async function loadRandomEvents(page = randomEventScenePage) {
  const [settings, scenes, today, submissions, groups, vote] = await Promise.all([
    requestGame("/api/game/random-events/settings"),
    requestGame(`/api/game/random-events/scenes?page=${page}&page_size=${pageSizeFor("random-event-scenes")}`),
    requestGame("/api/game/random-events/today"),
    requestGame(buildRandomEventSubmissionsPath(randomEventSubmissionPage, pageSizeFor("random-event-submissions"), randomEventSubmissionStatus)),
    requestGame("/api/group-chats?include_deleted=true", {cache: "no-store"}),
    requestGame("/api/game/random-events/vote"),
  ]);
  randomEventSettings = settings;
  randomEventVote = vote.poll;
  randomEventScenePage = scenes.page;
  todayRandomEvents = today.items;
  groupChats = groups.items;
  configurationVersion = settings.version;
  renderRandomEventSettings(settings);
  renderRandomEventScenes(scenes.items);
  renderPagination(document.querySelector("#random-event-scene-pagination"), scenes, "个场景", loadRandomEvents);
  renderTodayRandomEvents(today.items);
  renderRandomEventVote(vote.poll);
  renderRandomEventHistoryGroups();
  randomEventSubmissionPage = submissions.page;
  renderRandomEventSubmissions(submissions);
  if (randomEventSubmissionStatus === "pending") {
    document.querySelector("#random-event-submission-pending-count").textContent = submissions.total ? `(${submissions.total})` : "";
  }
  await loadRandomEventHistory();
}

function renderRandomEventSceneSeat(role = "", capacity = 1) {
  const row = document.createElement("div");
  row.className = "scene-seat-row";
  row.innerHTML = `<input data-random-event-role maxlength="32" placeholder="角色，例如：主持" value="${escapeHtml(role)}"><input data-random-event-capacity type="number" min="1" max="99" value="${capacity}"><button class="text-button" data-remove-random-event-seat type="button">删除</button>`;
  randomEventSceneSeats.append(row);
  renderRandomEventSceneOpeningVariables();
}

function renderRandomEventSceneOpening(event = {}) {
  const row = document.createElement("div");
  row.className = "scene-opening-row";
  row.innerHTML = '<div class="scene-opening-editor"><input data-random-event-name maxlength="64" placeholder="事件名称，例如：咖啡事故"><textarea data-random-event-formal-opening rows="4" maxlength="2000" placeholder="例如：咖啡洒了一桌，主持人正在组织抢救。"></textarea><div class="scene-opening-variable-buttons"></div></div><button class="text-button" data-remove-random-event-opening type="button">删除</button>';
  row.querySelector("[data-random-event-name]").value = event.name || "";
  row.querySelector("textarea").value = event.opening_text || "";
  randomEventSceneOpenings.append(row);
  renderRandomEventSceneOpeningVariables();
}

function renderRandomEventSceneOpeningVariables() {
  const roles = [...new Set([...randomEventSceneSeats.querySelectorAll("[data-random-event-role]")]
    .map((input) => input.value.trim())
    .filter(Boolean))];
  randomEventSceneOpenings.querySelectorAll(".scene-opening-variable-buttons").forEach((container) => {
    container.innerHTML = roles.map((role) => `<button class="variable-chip" data-random-event-role-variable="${escapeHtml(role)}" type="button">{${escapeHtml(role)}}</button>`).join("");
  });
}

function insertRandomEventRoleVariable(role) {
  const hasTarget = randomEventSceneOpenings.contains(randomEventSceneOpeningTarget);
  const opening = hasTarget
    ? randomEventSceneOpeningTarget
    : randomEventSceneOpenings.querySelector("[data-random-event-formal-opening]");
  if (!opening) return;
  const token = `{${role}}`;
  if (hasTarget) {
    opening.setRangeText(token, opening.selectionStart, opening.selectionEnd, "end");
  } else {
    opening.value += token;
  }
  randomEventSceneOpeningTarget = opening;
  opening.focus();
}

function renderRandomEventSubmissionRole(role = {}) {
  const row = document.createElement("div");
  row.className = "scene-seat-row";
  row.innerHTML = `<input data-submission-role maxlength="32" placeholder="身份名称" value="${escapeHtml(role.role || "")}"><input data-submission-capacity type="number" min="1" max="999" value="${role.capacity || 1}"><button class="text-button" data-remove-submission-role type="button">删除</button>`;
  randomEventSubmissionRoles.append(row);
}

function renderRandomEventSubmissionEvent(item = {}) {
  const row = document.createElement("div");
  row.className = "scene-opening-row";
  row.innerHTML = `<div class="scene-opening-editor"><input data-submission-event-name maxlength="64" placeholder="事件名称" value="${escapeHtml(item.name || "")}"><textarea data-submission-event-opening rows="4" maxlength="2000" placeholder="正式剧情开场白">${escapeHtml(item.opening_text || "")}</textarea></div><button class="text-button" data-remove-submission-event type="button">删除</button>`;
  randomEventSubmissionEvents.append(row);
}

function randomEventSubmissionContentFromModal() {
  return {
    scene_name: document.querySelector("#random-event-submission-scene-name").value.trim(),
    signup_text: document.querySelector("#random-event-submission-signup-text").value.trim(),
    participant_count: Number(document.querySelector("#random-event-submission-participant-count").value),
    roles: [...randomEventSubmissionRoles.querySelectorAll(".scene-seat-row")].map((row) => ({
      role: row.querySelector("[data-submission-role]").value.trim(),
      capacity: Number(row.querySelector("[data-submission-capacity]").value),
    })),
    events: [...randomEventSubmissionEvents.querySelectorAll(".scene-opening-row")].map((row) => ({
      name: row.querySelector("[data-submission-event-name]").value.trim(),
      opening_text: row.querySelector("[data-submission-event-opening]").value.trim(),
    })),
  };
}

async function openRandomEventSubmissionModal(submissionId) {
  const submission = await requestGame(`/api/game/random-events/submissions/${submissionId}`);
  randomEventSubmissionModal.dataset.submissionId = submission.id;
  randomEventSubmissionModal.dataset.status = submission.status;
  document.querySelector("#random-event-submission-modal-title").textContent = `审核投稿 ${formatRandomEventSubmissionNumber(submission.number)}`;
  document.querySelector("#random-event-submission-meta").textContent = `${submission.display_name} ${submission.employee_number} · ${randomEventSubmissionStatusLabel(submission.status)}`;
  document.querySelector("#random-event-submission-scene-name").value = submission.content.scene_name || "";
  document.querySelector("#random-event-submission-signup-text").value = submission.content.signup_text || "";
  document.querySelector("#random-event-submission-participant-count").value = submission.content.participant_count || 1;
  randomEventSubmissionRoles.innerHTML = "";
  (submission.content.roles || []).forEach(renderRandomEventSubmissionRole);
  randomEventSubmissionEvents.innerHTML = "";
  (submission.content.events || []).forEach(renderRandomEventSubmissionEvent);
  document.querySelector("#random-event-submission-rewards").textContent = `固定配置：${submission.target_rounds} 轮 · 完成奖励 ${submission.event_reward} · 通过奖励 ${submission.approval_reward}`;
  document.querySelector("#random-event-submission-rejection-reason").value = submission.rejection_reason || "";
  const editable = submission.status === "pending";
  randomEventSubmissionModal.querySelectorAll("input, textarea").forEach((input) => { input.disabled = !editable; });
  randomEventSubmissionModal.querySelectorAll("[data-remove-submission-role], [data-remove-submission-event]").forEach((button) => { button.hidden = !editable; });
  for (const id of ["add-random-event-submission-role", "add-random-event-submission-event", "save-random-event-submission", "reject-random-event-submission", "approve-random-event-submission"]) {
    document.querySelector(`#${id}`).hidden = !editable;
  }
  randomEventSubmissionModal.hidden = false;
}

function closeRandomEventSubmissionModal() {
  randomEventSubmissionModal.hidden = true;
  delete randomEventSubmissionModal.dataset.submissionId;
}

async function openRandomEventSettingsModal() {
  const [settings, groups] = await Promise.all([
    requestGame("/api/game/random-events/settings", {cache: "no-store"}),
    requestGame("/api/group-chats", {cache: "no-store"}),
  ]);
  randomEventSettings = settings;
  configurationVersion = settings.version;
  const noticeGroups = new Set(settings.signup_notice_group_ids || []);
  const inviteUrls = settings.signup_invite_urls || {};
  document.querySelector("#random-event-signup-notice-groups").innerHTML = groups.items.map((group) => {
    const available = group.listening_enabled && group.announcements_enabled && group.chatroom_id;
    return `<label><input type="checkbox" data-random-event-signup-notice-group value="${escapeHtml(group.id)}"${noticeGroups.has(group.id) ? " checked" : ""}><span>${escapeHtml(group.name)}${available ? "" : "（当前不可发送）"}</span></label>`;
  }).join("") || '<span class="muted">暂无可配置的群聊。</span>';
  document.querySelector("#random-event-signup-invite-urls").innerHTML = groups.items
    .filter((group) => group.random_events_enabled || inviteUrls[group.id])
    .map((group) => `<label>${escapeHtml(group.name)}的邀请链接<input type="url" data-random-event-signup-invite-url="${escapeHtml(group.id)}" value="${escapeHtml(inviteUrls[group.id] || "")}" placeholder="https://…/invite/…" maxlength="2048"></label>`)
    .join("") || '<span class="muted">暂无开启随机事件的群聊。</span>';
  randomEventTimeInputs.innerHTML = "";
  settings.schedule_times.forEach((value) => renderRandomEventTime(value));
  document.querySelector("#random-event-signup-notice").value = settings.signup_notice_template;
  document.querySelector("#random-event-signup-timeout").value = settings.signup_timeout_minutes;
  document.querySelector("#random-event-reminder-interval").value = settings.reminder_interval_minutes;
  document.querySelector("#random-event-tipping-duration").value = settings.tipping_duration_seconds;
  document.querySelector("#random-event-vote-enabled").checked = settings.vote_enabled;
  document.querySelector("#random-event-vote-allow-change").checked = settings.vote_allow_change;
  document.querySelector("#random-event-vote-close-offset").value = settings.vote_close_offset_minutes;
  document.querySelector("#random-event-vote-broadcast-interval").value = settings.vote_broadcast_interval_minutes;
  document.querySelector("#random-event-vote-random-candidates").value = settings.vote_random_candidates;
  document.querySelector("#random-event-vote-ad-slot-limit").value = settings.vote_ad_slot_limit;
  document.querySelector("#random-event-vote-fallback-minutes").value = settings.vote_fallback_minutes;
  document.querySelector("#random-event-blocked-message").value = settings.blocked_message;
  document.querySelector("#random-event-submission-enabled").checked = settings.submission_enabled;
  document.querySelector("#random-event-submission-timeout").value = settings.submission_draft_timeout_minutes;
  document.querySelector("#random-event-submission-max-participants").value = settings.submission_max_participants;
  document.querySelector("#random-event-submission-target-rounds").value = settings.submission_default_target_rounds;
  document.querySelector("#random-event-global-completion-reward").value = settings.global_completion_reward;
  document.querySelector("#random-event-submission-event-reward").value = settings.submission_default_event_reward;
  document.querySelector("#random-event-submission-approval-reward").value = settings.submission_approval_reward;
  renderRandomEventCommandPermissions("#random-event-signup-command-permissions", "signup", settings.signup_allowed_commands);
  renderRandomEventCommandPermissions("#random-event-progress-command-permissions", "progress", settings.in_progress_allowed_commands);
  randomEventSettingsModal.hidden = false;
}

function renderRandomEventCommandPermissions(selector, phase, allowed) {
  document.querySelector(selector).innerHTML = randomEventCommandOptions.map(([value, label]) =>
    `<label><input data-random-event-${phase}-command type="checkbox" value="${value}"${allowed.includes(value) ? " checked" : ""}>${label}</label>`
  ).join("");
}

function renderRandomEventTime(value = "") {
  const row = document.createElement("div");
  row.className = "income-report-time-row";
  row.innerHTML = `<input data-random-event-time type="time" value="${escapeHtml(value)}"><button class="text-button" data-remove-random-event-time type="button">删除</button>`;
  randomEventTimeInputs.append(row);
}

function renderRandomEventAddTemplates() {
  const scene = randomEventAddScenes.find((item) => item.id === document.querySelector("#random-event-add-scene").value);
  document.querySelector("#random-event-add-template").innerHTML = (scene?.events || []).map((item) => `<option value="${escapeHtml(item.name)}">${escapeHtml(item.name)}</option>`).join("");
}

async function openRandomEventAddModal() {
  const [scenes, groups] = await Promise.all([
    requestGame("/api/game/random-events/scenes?page=1&page_size=100"),
    requestGame("/api/group-chats", {cache: "no-store"}),
  ]);
  const eligibleGroups = groups.items
    .filter((group) => group.listening_enabled && group.random_events_enabled)
    .map((group) => `<option value="${group.id}">${escapeHtml(group.name)}</option>`)
    .join("");
  const groupPlaceholder = eligibleGroups ? "请选择活动群" : "没有开启随机事件的群聊";
  document.querySelector("#random-event-add-group").innerHTML =
    `<option value="" selected disabled>${groupPlaceholder}</option>${eligibleGroups}`;
  randomEventAddScenes = scenes.items.filter((scene) => scene.enabled && scene.events.length);
  const sceneInput = document.querySelector("#random-event-add-scene");
  sceneInput.innerHTML = randomEventAddScenes.map((scene) => `<option value="${scene.id}">${escapeHtml(scene.name)}</option>`).join("");
  renderRandomEventAddTemplates();
  document.querySelector("#random-event-add-scheduled-at").value = "";
  randomEventAddModal.hidden = false;
}

function openRandomEventSceneModal(scene = null) {
  randomEventSceneModal.dataset.sceneId = scene?.id || "";
  randomEventSceneModal.dataset.enabled = String(scene?.enabled ?? true);
  document.querySelector("#random-event-scene-modal-title").textContent = scene ? `编辑场景：${scene.name}` : "新增场景";
  document.querySelector("#save-random-event-scene").textContent = scene ? "保存场景" : "创建场景";
  document.querySelector("#random-event-scene-name").value = scene?.name || "";
  document.querySelector("#random-event-scene-signup").value = scene?.signup_text || "";
  document.querySelector("#random-event-scene-rounds").value = 15;
  document.querySelector("#random-event-scene-reward").value = 50;
  randomEventSceneSeats.innerHTML = "";
  (scene?.seats || [{role: "", capacity: 1}]).forEach((seat) => renderRandomEventSceneSeat(seat.role, seat.capacity));
  randomEventSceneOpenings.innerHTML = "";
  randomEventSceneOpeningTarget = null;
  (scene?.events || scene?.openings?.map((opening) => ({name: "未命名事件", opening_text: opening})) || [{}]).forEach((event) => renderRandomEventSceneOpening(event));
  randomEventSceneModal.hidden = false;
}

function openRandomEventTimeModal(button) {
  randomEventTimeModal.dataset.scheduleId = button.dataset.adjustRandomEvent;
  document.querySelector("#random-event-scheduled-at").value = formatBeijingInput(button.dataset.scheduledAt);
  randomEventTimeModal.hidden = false;
}

async function openRandomEventDetailsModal(scheduleId) {
  const details = await requestGame(`/api/game/random-events/today/${scheduleId}/details`);
  const dialogueRows = details.items.map((detail) => `<article class="data-row"><div><b>${escapeHtml(detail.display_name)}：${escapeHtml(detail.content)}</b><small>${formatHeartbeat(detail.occurred_at)}</small></div></article>`).join("");
  const tipRows = details.tips.map((tip) => `<article class="data-row"><div><b>${escapeHtml(tip.sender_display_name)} → ${escapeHtml(tip.recipient_display_name)}：${tip.amount} 摸鱼币</b><small>${formatHeartbeat(tip.created_at)}</small></div></article>`).join("");
  document.querySelector("#random-event-details-list").innerHTML = `${dialogueRows || '<p class="muted">暂无参与者发言记录。</p>'}<h3>打赏明细</h3>${tipRows || '<p class="muted">暂无打赏记录。</p>'}`;
  randomEventDetailsModal.hidden = false;
}

async function loadSettings() {
  gameSettings = await requestGame("/api/game/settings");
  configurationVersion = gameSettings.version;
  renderSettings(gameSettings);
  return gameSettings;
}

async function loadProfileSettings() {
  profileSettings = await requestGame("/api/game/profile-settings");
  renderProfileSettings(profileSettings);
  return profileSettings;
}

async function openProfileSettingsModal() {
  const settings = profileSettings || await loadProfileSettings();
  document.querySelector("#profile-settings-edit-cost").value = settings.edit_cost;
  document.querySelector("#profile-settings-shared-labor").value = settings.shared_labor;
  profileSettingsModal.hidden = false;
}

async function openEmployeeProfileModal(platformId, displayName) {
  const profile = await requestGame(`/api/game/users/${platformId}/profile`);
  employeeProfileModal.dataset.platformId = platformId;
  document.querySelector("#employee-honors-summary").textContent = "读取荣誉信息中…";
  document.querySelector("#employee-honors-history").replaceChildren();
  document.querySelector("#employee-profile-modal-title").textContent = `编辑档案：${displayName}`;
  document.querySelector("#employee-profile-text").value = profile.profile_text;
  renderEmployeeProfileImage(profile.profile_image_url, profile.latest_upload);
  employeeProfileModal.hidden = false;
  void loadEmployeeHonors(platformId).catch((error) => {
    if (employeeProfileModal.dataset.platformId === platformId) {
      document.querySelector("#employee-honors-summary").textContent = `读取荣誉信息失败：${error.message}`;
    }
  });
}

function formatSignedAmount(amount) {
  return amount > 0 ? `+${amount}` : String(amount);
}

async function loadEmployeeBalanceLedger(page = 1) {
  const platformId = employeeBalanceLedgerModal.dataset.platformId;
  const requestId = ++employeeBalanceLedgerRequestId;
  const ledger = await requestGame(`/api/game/users/${platformId}/balance-transactions?page=${page}&page_size=20`);
  const currencyName = (gameSettings || await loadSettings()).currency_name;
  if (
    requestId !== employeeBalanceLedgerRequestId
    || platformId !== employeeBalanceLedgerModal.dataset.platformId
  ) return false;
  document.querySelector("#employee-balance-ledger-modal-title").textContent = `摸鱼币流水：${ledger.display_name}`;
  document.querySelector("#employee-balance-ledger-summary").innerHTML = `<strong>当前余额：${ledger.current_balance} ${escapeHtml(currencyName)}</strong><small>共 ${ledger.total} 条流水</small>`;
  document.querySelector("#employee-balance-ledger-list").innerHTML = ledger.items.map((item) => {
    const tone = item.amount > 0 ? "positive" : item.amount < 0 ? "negative" : "neutral";
    return `<article class="data-row balance-ledger-entry" data-tone="${tone}"><div><b>${escapeHtml(item.source_label)}</b><small>${formatHeartbeat(item.occurred_at)}</small></div><div class="balance-ledger-values"><strong class="balance-ledger-amount">${formatSignedAmount(item.amount)}</strong><small>变动后：${item.balance_after} ${escapeHtml(currencyName)}</small></div></article>`;
  }).join("") || '<p class="muted">暂无摸鱼币流水记录。</p>';
  renderPagination(document.querySelector("#employee-balance-ledger-pagination"), ledger, "条流水", (nextPage) => {
    void loadEmployeeBalanceLedger(nextPage).catch((error) => {
      setResult(`读取摸鱼币流水失败（${error.message}）`, "error");
    });
  });
  return true;
}

async function openEmployeeBalanceLedgerModal(platformId) {
  employeeBalanceLedgerModal.dataset.platformId = platformId;
  if (await loadEmployeeBalanceLedger(1)) employeeBalanceLedgerModal.hidden = false;
}

function renderEmployeeProfileImage(imageUrl, latestUpload = null) {
  const image = document.querySelector("#employee-profile-image");
  const empty = document.querySelector("#employee-profile-image-empty");
  image.hidden = !imageUrl;
  empty.hidden = Boolean(imageUrl);
  if (imageUrl) image.src = imageUrl;
  else image.removeAttribute("src");
  document.querySelector("#employee-profile-image-status").textContent = latestUpload
    ? `上传状态：${latestUpload.status}${latestUpload.failure_summary ? `（${latestUpload.failure_summary}）` : ""}`
    : "";
}

async function pollEmployeeProfileImage(taskId) {
  clearTimeout(employeeProfileImagePoll);
  const task = await requestGame(`/api/game/profile-image-uploads/${taskId}`);
  document.querySelector("#employee-profile-image-status").textContent = `上传状态：${task.status}${task.failure_summary ? `（${task.failure_summary}）` : ""}`;
  if (["pending", "processing"].includes(task.status)) {
    employeeProfileImagePoll = window.setTimeout(() => void pollEmployeeProfileImage(taskId), 1500);
    return;
  }
  if (task.status === "completed") {
    const profile = await requestGame(`/api/game/users/${employeeProfileModal.dataset.platformId}/profile`);
    renderEmployeeProfileImage(profile.profile_image_url, null);
  }
}

async function loadActivitySettings() {
  activitySettings = await requestGame("/api/game/activity-settings");
  configurationVersion = activitySettings.version;
  renderActivitySettings(activitySettings);
  return activitySettings;
}

async function loadNumberBombSettings() {
  numberBombSettings = await requestGame("/api/game/number-bomb/settings");
  configurationVersion = numberBombSettings.version;
  renderNumberBombSettings(numberBombSettings);
  return numberBombSettings;
}

async function loadNeverHaveIEverSettings() {
  neverHaveIEverSettings = await requestGame("/api/game/never-have-i-ever/settings");
  configurationVersion = neverHaveIEverSettings.version;
  renderNeverHaveIEverSettings(neverHaveIEverSettings);
  return neverHaveIEverSettings;
}

async function loadKingGameSettings() {
  kingGameSettings = await requestGame("/api/game/king-game/settings");
  configurationVersion = kingGameSettings.version;
  renderKingGameSettings(kingGameSettings);
  return kingGameSettings;
}

async function loadNeverHaveIEverHistory(page = neverHaveIEverHistoryPage) {
  const history = await requestGame(
    `/api/game/never-have-i-ever/history?page=${page}&page_size=20`
  );
  neverHaveIEverHistoryPage = history.page;
  document.querySelector("#never-have-i-ever-history").innerHTML = history.items.length
    ? history.items.map((item) => {
      const maximumHearts = item.initial_player_count + 2;
      const players = item.players.map((player) =>
        `${player.number}号 ${player.display_name} ${"❤️".repeat(player.hearts)}${"🖤".repeat(Math.max(0, maximumHearts - player.hearts))}${player.state === "withdrawn" ? "（退出）" : player.state === "eliminated" ? "（出局）" : ""}`
      ).join("、");
      const rounds = item.rounds.map((round) => {
        const statement = round.statement_timed_out
          ? "发言超时"
          : round.statement || "未提交发言";
        const responses = round.responses.length
          ? round.responses.map((response) => `${response.player_number}号 ${response.display_name}：${({deduct: "扣心", keep: "不扣", timeout_deduct: "超时扣心"}[response.choice] || response.choice)}`).join("；")
          : "无回应";
        return `<li>第${round.sequence}轮 · ${round.speaker_number}号 ${escapeHtml(round.speaker_display_name)}：${escapeHtml(statement)}<br><small>${escapeHtml(responses)}</small></li>`;
      }).join("");
      return `<article class="data-row"><div><b>${escapeHtml(item.group_name)} · ${escapeHtml(item.host_display_name)} 发起</b><small>${escapeHtml(item.state)} · ${item.round_number} 轮 · ${escapeHtml(formatHeartbeat(item.finished_at || item.created_at))}</small><small>${escapeHtml(players)}</small>${rounds ? `<details><summary>查看逐轮记录</summary><ol>${rounds}</ol></details>` : ""}</div></article>`;
    }).join("")
    : '<p class="muted">暂无历史对局。</p>';
  return history;
}

async function loadTexasHoldemSettings() {
  texasHoldemSettings = await requestGame("/api/game/texas-holdem/settings");
  configurationVersion = texasHoldemSettings.version;
  renderTexasHoldemSettings(texasHoldemSettings);
  return texasHoldemSettings;
}


async function loadClubEconomySettings() {
  const response = await requestGame("/api/game/club/economy-settings");
  clubEconomySettings = response.items;
  configurationVersion = response.version;
  renderClubEconomySettings(clubEconomySettings);
  return clubEconomySettings;
}

async function loadDarkMarketSettings() {
  if (!groupChats.length) await loadGroupChats();
  darkMarketSettings = await requestGame("/api/game/dark-market/settings");
  configurationVersion = darkMarketSettings.version;
  renderDarkMarketSettings(darkMarketSettings);
  return darkMarketSettings;
}

async function loadDarkMarketListings(page = darkMarketPage) {
  const status = document.querySelector("#dark-market-status-filter").value;
  const pageSize = Number(document.querySelector("#dark-market-page-size").value);
  const query = new URLSearchParams({page: String(page), page_size: String(pageSize)});
  if (status) query.set("status", status);
  const records = await requestGame(`/api/game/dark-market/listings?${query}`);
  darkMarketPage = records.page;
  renderDarkMarketListings(records);
  return records;
}

async function loadDarkMarket() {
  await loadDarkMarketSettings();
  await loadDarkMarketListings(1);
}

async function loadCompanyLotterySettings() {
  if (!groupChats.length) await loadGroupChats();
  companyLotterySettings = await requestGame("/api/game/company-lottery/settings");
  configurationVersion = companyLotterySettings.version;
  renderCompanyLotterySettings(companyLotterySettings);
  return companyLotterySettings;
}

async function loadCompanyLotteryOverview() {
  companyLotteryOverview = await requestGame("/api/game/company-lottery/overview");
  renderCompanyLotteryOverview(companyLotteryOverview);
  return companyLotteryOverview;
}

async function loadCompanyLottery() {
  await loadCompanyLotterySettings();
  await loadCompanyLotteryOverview();
}

async function loadRedPacketSettings() {
  redPacketSettings = await requestGame("/api/game/red-packet/settings");
  configurationVersion = redPacketSettings.version;
  renderRedPacketSettings(redPacketSettings);
  return redPacketSettings;
}

async function openNumberBombSettingsModal() {
  const settings = numberBombSettings || await loadNumberBombSettings();
  numberBombEnabled.checked = settings.enabled;
  numberBombSignupMinutes.value = settings.signup_timeout_minutes;
  numberBombReminderSeconds.value = settings.reminder_interval_seconds;
  numberBombSettingsModal.hidden = false;
  numberBombSignupMinutes.focus();
}

async function openNeverHaveIEverSettingsModal() {
  const settings = neverHaveIEverSettings || await loadNeverHaveIEverSettings();
  neverHaveIEverEnabled.checked = settings.enabled;
  neverHaveIEverSignupMinutes.value = settings.signup_timeout_minutes;
  neverHaveIEverStatementSeconds.value = settings.statement_timeout_seconds;
  neverHaveIEverResponseSeconds.value = settings.response_timeout_seconds;
  neverHaveIEverSettingsModal.hidden = false;
  neverHaveIEverSignupMinutes.focus();
}

async function openKingGameSettingsModal() {
  const settings = kingGameSettings || await loadKingGameSettings();
  kingGameEnabled.checked = settings.enabled;
  kingGamePhaseSeconds.value = settings.king_phase_timeout_seconds;
  kingGameSettingsModal.hidden = false;
  kingGamePhaseSeconds.focus();
}

async function openTexasHoldemSettingsModal() {
  const settings = texasHoldemSettings || await loadTexasHoldemSettings();
  document.querySelector("#texas-holdem-enabled").checked = settings.enabled;
  document.querySelector("#texas-holdem-minimum-players").value = settings.minimum_players;
  document.querySelector("#texas-holdem-maximum-players").value = settings.maximum_players;
  document.querySelector("#texas-holdem-minimum-buy-in").value = settings.minimum_buy_in;
  document.querySelector("#texas-holdem-maximum-buy-in").value = settings.maximum_buy_in;
  document.querySelector("#texas-holdem-daily-start-limit").value = settings.daily_start_limit;
  document.querySelector("#texas-holdem-signup-timeout").value = settings.signup_timeout_seconds;
  document.querySelector("#texas-holdem-action-timeout").value = settings.action_timeout_seconds;
  document.querySelector("#texas-holdem-small-blind").value = settings.small_blind_percent;
  document.querySelector("#texas-holdem-big-blind").value = settings.big_blind_percent;
  document.querySelector("#texas-holdem-rake").value = settings.rake_percent;
  document.querySelector("#texas-holdem-brawl-minimum-buy-in").value = settings.brawl_minimum_buy_in;
  document.querySelector("#texas-holdem-brawl-maximum-buy-in").value = settings.brawl_maximum_buy_in;
  document.querySelector("#texas-holdem-brawl-daily-start-limit").value = settings.brawl_daily_start_limit;
  document.querySelector("#texas-holdem-brawl-blind-increase-hands").value = settings.brawl_blind_increase_hands;
  document.querySelector("#texas-holdem-deathmatch-daily-start-limit").value = settings.deathmatch_daily_start_limit;
  document.querySelector("#texas-holdem-brawl-max-hands").value = settings.brawl_max_hands;
  document.querySelector("#texas-holdem-brawl-small-blind-percent").value = settings.brawl_small_blind_percent;
  document.querySelector("#texas-holdem-brawl-big-blind-percent").value = settings.brawl_big_blind_percent;
  document.querySelector("#texas-holdem-brawl-action-timeout-seconds").value = settings.brawl_action_timeout_seconds;
  document.querySelector("#texas-holdem-brawl-timeout-kick-threshold").value = settings.brawl_timeout_kick_threshold;
  document.querySelector("#texas-holdem-brawl-exit-penalty-percent").value = settings.brawl_exit_penalty_percent;


  texasHoldemSettingsModal.hidden = false;
  document.querySelector("#texas-holdem-minimum-players").focus();
}


async function openClubEconomySettingsModal(game) {
  const settings = clubEconomySettings.find(item => item.game === game)
    || (await loadClubEconomySettings()).find(item => item.game === game);
  if (!settings) throw new Error("未找到 Club 游戏配置");
  document.querySelector("#club-economy-game").value = game;
  document.querySelector("#club-economy-settings-modal-title").textContent = `编辑${clubEconomyGameNames[game] || game}场次`;
  document.querySelector("#club-economy-stakes").value = settings.coin_stakes.join(", ");
  document.querySelector("#club-economy-rake").value = settings.rake_percent;
  clubEconomySettingsModal.hidden = false;
  document.querySelector("#club-economy-stakes").focus();
}

const DARK_MARKET_DEFAULT_PUSH_TIMES = ['00:00', '08:00', '12:00', '16:00', '20:00'];

function parseDarkMarketPushTimes(value) {
  const tokens = value.normalize('NFKC').trim().split(/[,，、;；\s]+/).filter(Boolean);
  if (!tokens.length) return [...DARK_MARKET_DEFAULT_PUSH_TIMES];
  if (tokens.length > 24) throw new Error('每天最多设置24个推送时间。');
  return [...new Set(tokens.map(token => {
    const match = token.match(/^(\d{1,2})(?::(\d{1,2})|[点时](?:(\d{1,2})分?)?)?$/);
    if (!match || Number(match[1]) > 23 || Number(match[2] || match[3] || 0) > 59) {
      throw new Error(`推送时间「${token}」无效，请填写00:00至23:59之间的时间。`);
    }
    return `${match[1].padStart(2, '0')}:${String(Number(match[2] || match[3] || 0)).padStart(2, '0')}`;
  }))].sort();
}

function darkMarketSettingsError(payload) {
  if ((payload.enabled || payload.push_enabled) && !payload.announcement_group_id) return '请选择暗网播报群。';
  if (payload.push_enabled && !payload.push_times.length) return '请至少设置一个推送时间。';
  if (!Number.isInteger(payload.duration_hours) || payload.duration_hours < 1 || payload.duration_hours > 24) return '交易时长必须为1至24小时。';
  if (!Number.isInteger(payload.fee_percent) || payload.fee_percent < 1 || payload.fee_percent > 100) return '成交手续费必须为1至100的整数。';
  const units = {minute: 1, hour: 60, day: 1440};
  if (!Number.isInteger(payload.disclosure_duration_value) || payload.disclosure_duration_value < 1
      || !Object.hasOwn(units, payload.disclosure_duration_unit)
      || payload.disclosure_duration_value * units[payload.disclosure_duration_unit] > 43200) return '身份公开确认时长必须在1分钟至30天之间。';
  if (!payload.rank_limits.length || payload.rank_limits.some(item => !Number.isInteger(item.daily_limit) || item.daily_limit < -1)) return '各职位每日上架额度必须为-1或非负整数。';
  return '';
}

async function openDarkMarketSettingsModal() {
  const settings = darkMarketSettings || await loadDarkMarketSettings();
  const availableGroups = groupChats.filter((group) => group.listening_enabled && !group.deleted_at && group.chatroom_id);
  document.querySelector("#dark-market-enabled").checked = settings.enabled;
  document.querySelector("#dark-market-push-enabled").checked = Boolean(settings.push_enabled);
  document.querySelector("#dark-market-push-times").value = (settings.push_times?.length ? settings.push_times : DARK_MARKET_DEFAULT_PUSH_TIMES).join(', ');
  document.querySelector("#dark-market-group").innerHTML = '<option value="">请选择群聊</option>' + availableGroups.map((group) => `<option value="${escapeHtml(group.id)}">${escapeHtml(group.name)}</option>`).join("");
  document.querySelector("#dark-market-group").value = settings.announcement_group_id || "";
  document.querySelector("#dark-market-duration").value = settings.duration_hours;
  document.querySelector("#dark-market-fee").value = settings.fee_percent;
  document.querySelector("#dark-market-disclosure-duration-value").value = settings.disclosure_duration_value;
  document.querySelector("#dark-market-disclosure-duration-unit").value = settings.disclosure_duration_unit;
  document.querySelector("#dark-market-rank-limits").innerHTML = settings.rank_limits.map((item) => `<label>${escapeHtml(item.rank_name)}（${escapeHtml(item.level_label)}）<input data-dark-market-rank-id="${escapeHtml(item.rank_id)}" type="number" min="-1" value="${item.daily_limit}" required></label>`).join("");
  darkMarketSettingsModal.hidden = false;
  document.querySelector("#dark-market-group").focus();
}

async function openCompanyLotterySettingsModal() {
  const settings = companyLotterySettings || await loadCompanyLotterySettings();
  const field = (name) => document.querySelector(`#company-lottery-${name}`);
  document.querySelector("#company-lottery-enabled").checked = settings.enabled;
  document.querySelector("#company-lottery-welfare-enabled").checked = settings.welfare_enabled;
  for (const name of [
    "red-pool", "red-count", "blue-pool", "ticket-price",
    "head-prize", "second-prize", "third-prize", "fourth-prize", "fifth-prize",
    "pool-ceiling", "pool-seed", "per-person-cap",
    "max-tickets-per-day", "max-tickets-per-round",
    "draw-hour", "draw-minute", "close-offset-minutes",
    "notify-offset-minutes", "draft-timeout-minutes",
    "welfare-per-person", "welfare-min-tenure-hours",
  ]) {
    const key = name.replaceAll("-", "_");
    field(name).value = settings[key];
  }
  companyLotterySettingsModal.hidden = false;
  document.querySelector("#company-lottery-red-pool").focus();
}

async function openRedPacketSettingsModal() {
  const settings = redPacketSettings || await loadRedPacketSettings();
  redPacketExpiryMinutes.value = settings.expiry_minutes;
  redPacketEmptyProbability.value = settings.empty_probability_percent;
  redPacketSettingsModal.hidden = false;
  redPacketExpiryMinutes.focus();
}

async function openSettingsModal() {
  const settings = gameSettings || await loadSettings();
  settingsCurrencyName.value = settings.currency_name;
  settingsOnboardingBonus.value = settings.onboarding_bonus;
  settingsCheckinReward.value = settings.checkin_reward;
  settingsWeeklyAttendanceReward.value = settings.weekly_attendance_reward;
  if (!rankDefinitions.length) {
    rankDefinitions = await requestGame("/api/game/ranks");
  }
  settingsSeasonTitleMinimumRank.innerHTML = rankDefinitions
    .map((rank) => `<option value="${rank.sort_order}">${escapeHtml(rank.level_label)} · ${escapeHtml(rank.name)}</option>`)
    .join("");
  settingsSeasonTitleMinimumRank.value = settings.season_title_minimum_rank_order;
  settingsSeasonTitleDailyReward.value = settings.season_title_daily_reward;
  settingsCompanyStoryNovelUrl.value = settings.company_story_novel_url || "";
  settingsModal.hidden = false;
  settingsCurrencyName.focus();
}

function renderActivitySettingsInputs() {
  activityRuleInputs.innerHTML = activitySettings.rules.map((rule) => `
    <div class="activity-rule-row"><b>LV${rule.level}</b><label>累计字数<input data-activity-threshold type="number" min="0" value="${rule.character_threshold}"></label><label>奖励<input data-activity-reward type="number" min="0" max="999" value="${rule.reward}"></label></div>`).join("");
  incomeReportTimeInputs.innerHTML = activitySettings.report_times.map((reportTime) => `
    <div class="income-report-time-row"><input data-income-report-time type="time" value="${escapeHtml(reportTime)}"><button class="text-button" data-remove-income-report-time type="button">删除</button></div>`).join("");
}

async function openActivitySettingsModal() {
  const settings = activitySettings || await loadActivitySettings();
  activitySettings = settings;
  renderActivitySettingsInputs();
  activitySettingsModal.hidden = false;
}

function openTemplateModal(button) {
  const templates = JSON.parse(button.dataset.commandTemplates);
  templateModal.dataset.command = button.dataset.command;
  templateModal.dataset.templates = button.dataset.commandTemplates;
  templateModalTitle.textContent = `配置 ${commandLabel(button.dataset.command)} 回复`;
  templateModalContext.textContent = button.dataset.commandDescription;
  templateModalScenario.innerHTML = templates
    .map((template) => `<option value="${escapeHtml(template.scenario)}">${escapeHtml(template.label)}</option>`)
    .join("");
  templateModalScenario.value = templates[0].scenario;
  loadTemplateScenario();
  templateModal.hidden = false;
  templateModalInput.focus();
}

function loadTemplateScenario() {
  const template = JSON.parse(templateModal.dataset.templates).find(
    (item) => item.scenario === templateModalScenario.value,
  );
  templateModalInput.value = template.template;
  templateModalVariables.innerHTML = template.variables
    .map((variable) => `<button class="variable-pill" data-variable="${escapeHtml(variable)}" type="button">${escapeHtml(variable)}</button>`)
    .join("");
}

function updateCustomCommandFields() {
  const image = customCommandType.value === "image";
  document.querySelector("#custom-command-content-label").hidden = image;
  document.querySelector("#custom-command-image-fields").hidden = !image;
  customCommandContent.placeholder = customCommandType.value === "group_invite"
    ? "https://www.aikda.com/invite/邀请码"
    : customCommandType.value === "novel"
      ? "https://www.aikda.com/novel/小说UUID"
      : customCommandType.value === "character"
        ? "https://www.aikda.com/chat?card=游戏ID"
        : "固定回复内容";
  document.querySelector("#save-custom-command").disabled =
    customCommandModal.dataset.uploading === "true" || (image && !customCommandImageUrl);
}

function openCustomCommandModal(command = null) {
  customCommandUploadGeneration += 1;
  customCommandModal.dataset.oldCommand = command?.command || "";
  customCommandModal.dataset.uploading = "false";
  document.querySelector("#custom-command-modal-title").textContent = command ? "编辑自定义指令" : "新增自定义指令";
  customCommandName.value = command?.command || "";
  customCommandDescription.value = command?.description || "";
  customCommandEnabled.checked = command?.enabled ?? true;
  customCommandType.value = command?.reply_type || "text";
  customCommandContent.value = command?.reply_type === "group_invite"
    ? `https://www.aikda.com/invite/${command.reply_value}`
    : command?.reply_type === "novel"
      ? `https://www.aikda.com/novel/${command.reply_value}`
      : command?.reply_type === "character"
        ? `https://www.aikda.com/chat?card=${command.reply_value}`
        : command?.reply_type === "text" ? command.reply_value : "";
  customCommandImageTaskId = null;
  customCommandImageUrl = command?.reply_type === "image" ? command.reply_value : null;
  customCommandImageFile.value = "";
  customCommandImageStatus.textContent = customCommandImageUrl ? "当前图片已生效；可选择新图替换。" : "";
  customCommandImagePreview.src = customCommandImageUrl || "";
  customCommandImagePreview.hidden = !customCommandImageUrl;
  updateCustomCommandFields();
  customCommandModal.hidden = false;
  customCommandName.focus();
}

function closeCustomCommandModal() {
  customCommandUploadGeneration += 1;
  customCommandModal.hidden = true;
}

async function uploadCustomCommandImage(file) {
  const generation = ++customCommandUploadGeneration;
  customCommandModal.dataset.uploading = "true";
  customCommandImageStatus.textContent = "正在上传图片…";
  updateCustomCommandFields();
  try {
    const form = new FormData();
    form.append("file", file);
    const task = await requestGame("/api/game/custom-command-images", {method: "POST", body: form});
    if (generation !== customCommandUploadGeneration) return;
    for (let attempt = 0; attempt < 60; attempt += 1) {
      if (generation !== customCommandUploadGeneration) return;
      const status = await requestGame(`/api/game/custom-command-images/${encodeURIComponent(task.id)}`);
      if (generation !== customCommandUploadGeneration) return;
      if (status.status === "completed") {
        customCommandImageTaskId = task.id;
        customCommandImageUrl = status.result_url;
        customCommandImagePreview.src = status.result_url;
        customCommandImagePreview.hidden = false;
        customCommandImageStatus.textContent = "图片已上传，点击保存后生效。";
        return;
      }
      if (status.status === "failed") throw new Error(status.failure_summary || "图片上传失败");
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
    throw new Error("图片上传超时，请重新选择图片");
  } catch (error) {
    if (generation === customCommandUploadGeneration) customCommandImageStatus.textContent = error.message;
  } finally {
    if (generation === customCommandUploadGeneration) {
      customCommandModal.dataset.uploading = "false";
      updateCustomCommandFields();
    }
  }
}

async function requestGame(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const mutationHeaders = method === "GET" || method === "HEAD"
    ? {}
    : {"Idempotency-Key": idempotencyKey()};
  const response = await fetch(path, {
    ...options,
    headers: {...headers(), ...mutationHeaders, ...(options.headers || {})},
  });
  if (!response.ok) throw new Error(await responseError(response));
  return response.json();
}

async function responseError(response) {
  const body = await response.text();
  try {
    const detail = JSON.parse(body).detail;
    if (Array.isArray(detail)) {
      return detail.map((item) => item.msg).filter(Boolean).join("；") || String(response.status);
    }
    if (detail && typeof detail === "object") return String(detail.message || response.status);
    return String(detail || response.status);
  } catch (_) {
    return body.trim() || String(response.status);
  }
}

async function runMutation(button, busyLabel, operation) {
  if (button.dataset.busy === "true") return;
  const label = button.textContent;
  button.dataset.busy = "true";
  button.disabled = true;
  button.textContent = busyLabel;
  try {
    return await operation();
  } finally {
    delete button.dataset.busy;
    button.disabled = false;
    button.textContent = label;
  }
}

function renderPagination(container, pageData, unit, onPageChange) {
  if (!pageData.total) {
    container.hidden = true;
    container.innerHTML = "";
    return;
  }
  const start = (pageData.page - 1) * pageData.page_size + 1;
  const end = Math.min(pageData.page * pageData.page_size, pageData.total);
  container.hidden = false;
  container.innerHTML = `<small>显示 ${start}–${end} 条，共 ${pageData.total} ${unit}</small>
    <button class="secondary" data-page="${pageData.page - 1}" type="button" ${pageData.page <= 1 ? "disabled" : ""}>上一页</button>
    <button class="secondary" data-page="${pageData.page + 1}" type="button" ${pageData.page >= pageData.pages ? "disabled" : ""}>下一页</button>`;
  for (const button of container.querySelectorAll("button[data-page]")) {
    button.addEventListener("click", () => void onPageChange(Number(button.dataset.page)));
  }
}

function formatEmployeeNumber(number) {
  return `#${String(number).padStart(4, "0")}`;
}

function groupConnectionLabel(state) {
  return ({connected: "已连接", pending: "连接中", failed: "连接失败", disabled: "已停用"})[state] || "状态未知";
}

function renderGroupChats(items) {
  document.querySelector("#group-chat-list").innerHTML = items.map((group) => {
    const runtime = group.runtime || {};
    const enabledGameTypes = new Set(group.enabled_game_types || groupGameOptions.map(([type]) => type));
    const enabledGameLabels = groupGameOptions.filter(([type]) => enabledGameTypes.has(type)).map(([, label]) => label);
    const gameSummary = group.games_enabled ? (enabledGameLabels.join("、") || "无") : "总开关已关闭";
    const switches = [
      ["监听", group.listening_enabled],
      ["游戏", group.games_enabled],
      ["随机事件", group.random_events_enabled],
      ["公告", group.announcements_enabled],
      ["成人商店", group.adult_shop_enabled],
      ["公演预约", group.performances_enabled],
    ].map(([label, enabled]) => `${label}：${enabled ? "开" : "关"}`).join(" · ");
    return `<article class="data-row"><div><b>${escapeHtml(group.name)}</b><small>${statusBadge(groupConnectionLabel(runtime.connection_state), runtime.connection_state === "connected" ? "success" : runtime.connection_state === "failed" ? "warning" : "")}</small><small>群聊 ID：${escapeHtml(group.chatroom_id || "未识别")} · ${escapeHtml(switches)}</small><small>已开启玩法：${escapeHtml(gameSummary)}</small><small>${escapeHtml(group.chat_url || "未配置链接")}</small><small>最近接收：${formatHeartbeat(runtime.last_inbound_at)} · 最近发送：${formatHeartbeat(runtime.last_outbound_at)}</small>${runtime.last_error_summary ? `<small class="form-error">${escapeHtml(runtime.last_error_summary)}</small>` : ""}</div><div class="command-actions"><button class="secondary" data-add-group-chat-bot="${group.id}" type="button" ${group.chatroom_id ? "" : "disabled"}>添加长消息 Bot</button><button class="secondary" data-edit-group-chat="${group.id}" type="button">编辑</button><button class="danger-button" data-delete-group-chat="${group.id}" type="button" ${group.listening_enabled ? "disabled" : ""}>删除</button></div></article>`;
  }).join("") || '<p class="muted">还没有可管理的群聊。</p>';
}

async function loadGroupChats() {
  const response = await requestGame("/api/group-chats", {cache: "no-store"});
  groupChats = response.items;
  configurationVersion = response.version;
  renderGroupChats(groupChats);
  return groupChats;
}

let groupBanEmployees = [];
let groupBanLoadVersion = 0;
let groupBanSelectedIds = new Set();
let groupBanSelectedEmployees = new Map();
let groupBanRequest;
let groupBanSearchTimer;

function renderGroupBanOperators() {
  document.querySelector("#group-chat-ban-operators").innerHTML = groupBanEmployees.map((employee) => `<label class="group-admin-option"><input type="checkbox" value="${escapeHtml(employee.platform_id)}" ${groupBanSelectedIds.has(employee.platform_id) ? "checked" : ""}><span>${escapeHtml(employee.display_name)} · ${escapeHtml(employee.platform_nickname || "平台昵称未获取")} · ${formatEmployeeNumber(employee.employee_number)}</span></label>`).join("") || '<small class="muted">没有匹配的已入职员工。</small>';
  renderGroupBanSelectedEmployees();
}

function renderGroupBanSelectedEmployees() {
  document.querySelector("#group-chat-selected-admins").innerHTML = groupBanSelectedIds.size
    ? [...groupBanSelectedIds].map((id) => {
      const employee = groupBanSelectedEmployees.get(id);
      const name = escapeHtml(employee?.display_name || id);
      const number = employee ? ` · ${formatEmployeeNumber(employee.employee_number)}` : "";
      return `<button class="variable-chip" data-remove-group-admin="${escapeHtml(id)}" type="button" aria-label="移除管理员 ${name}">${name}${number} ×</button>`;
    }).join("")
    : '<small class="muted">尚未选择管理员。</small>';
}

async function loadGroupBanEmployees(page = 1) {
  clearTimeout(groupBanSearchTimer);
  groupBanRequest?.abort();
  const request = new AbortController();
  groupBanRequest = request;
  const query = document.querySelector("#group-chat-ban-operator-search").value.trim();
  const params = new URLSearchParams({page, page_size: 20, query});
  const pagination = document.querySelector("#group-chat-ban-pagination");
  const options = document.querySelector("#group-chat-ban-operators");
  pagination.hidden = true;
  options.innerHTML = '<small class="muted">正在查找员工…</small>';
  try {
    const result = await requestGame(`/api/game/users?${params}`, {signal: request.signal});
    if (request.signal.aborted) return;
    groupBanEmployees = result.items;
    for (const employee of groupBanEmployees) {
      if (groupBanSelectedIds.has(employee.platform_id)) groupBanSelectedEmployees.set(employee.platform_id, employee);
    }
    renderGroupBanOperators();
    renderPagination(pagination, result, "位员工", loadGroupBanEmployees);
  } catch (error) {
    if (!request.signal.aborted) options.textContent = `查找员工失败（${error.message}）`;
  }
}

async function loadGroupBanSelectedEmployees(version) {
  const ids = [...groupBanSelectedIds];
  for (let offset = 0; offset < ids.length && version === groupBanLoadVersion; offset += 20) {
    const params = new URLSearchParams({page_size: 20});
    for (const id of ids.slice(offset, offset + 20)) params.append("platform_ids", id);
    const result = await requestGame(`/api/game/users?${params}`);
    if (version !== groupBanLoadVersion) return;
    for (const employee of result.items) groupBanSelectedEmployees.set(employee.platform_id, employee);
    renderGroupBanSelectedEmployees();
  }
}

function openGroupChatModal(group = null) {
  groupChatModal.dataset.groupId = group?.id || "";
  document.querySelector("#group-chat-modal-title").textContent = group ? `编辑群聊：${group.name}` : "新增群聊";
  document.querySelector("#group-chat-name").value = group?.name || "";
  document.querySelector("#group-chat-url").value = group?.chat_url || "";
  document.querySelector("#group-chat-room-id").value = group?.chatroom_id || "";
  document.querySelector("#group-chat-ban-operator-search").value = "";
  groupBanSelectedIds = new Set(group?.ban_operator_platform_ids || []);
  groupBanSelectedEmployees = new Map();
  groupBanEmployees = [];
  renderGroupBanOperators();
  const version = ++groupBanLoadVersion;
  void loadGroupBanEmployees();
  void loadGroupBanSelectedEmployees(version).catch((error) => {
    if (version === groupBanLoadVersion) setResult(`加载已选管理员失败（${error.message}）`, "error");
  });
  document.querySelector("#group-chat-listening-enabled").checked = group?.listening_enabled ?? true;
  document.querySelector("#group-chat-games-enabled").checked = group?.games_enabled ?? true;
  const enabledGameTypes = new Set(group?.enabled_game_types || groupGameOptions.map(([type]) => type));
  for (const [type, , inputId] of groupGameOptions) {
    document.querySelector(`#group-chat-game-${inputId}`).checked = enabledGameTypes.has(type);
  }
  document.querySelector("#group-chat-random-events-enabled").checked = group?.random_events_enabled ?? true;
  document.querySelector("#group-chat-announcements-enabled").checked = group?.announcements_enabled ?? true;
  document.querySelector("#group-chat-adult-shop-enabled").checked = group?.adult_shop_enabled ?? false;
  document.querySelector("#group-chat-performances-enabled").checked = group?.performances_enabled ?? false;
  groupChatModal.hidden = false;
  document.querySelector("#group-chat-name").focus();
}

function closeGroupChatModal() {
  groupBanLoadVersion += 1;
  groupBanRequest?.abort();
  clearTimeout(groupBanSearchTimer);
  groupChatModal.hidden = true;
  groupChatModal.dataset.groupId = "";
}

function performanceStateLabel(state) {
  return ({pending_review: "待审核", approved: "已批准", waiting: "等待开场", previewed: "即将开始", performing: "演出中", tipping: "打赏中", completed: "已完成", rejected: "已拒绝", cancelled: "已取消", expired: "已过期"})[state] || state;
}

function performanceCard(item, actions = "") {
  const participants = (item.participant_names || []).join("、") || "暂无";
  const extension = item.extension;
  const canReviewExtension = extension?.state === "pending" && (!item.pre_notice_sent_at || identity?.role === "super_admin");
  const extensionText = extension ? `<small>延期：${escapeHtml(performanceStateLabel(extension.state))} · ${escapeHtml(formatHeartbeat(extension.original_scheduled_at))} → ${escapeHtml(formatHeartbeat(extension.proposed_scheduled_at))}</small>` : "";
  const reviewText = item.reviewed_at ? `<small>审核：${escapeHtml(item.reviewed_by || "系统")} · ${escapeHtml(formatHeartbeat(item.reviewed_at))}</small>` : "";
  const reasonText = item.rejection_reason ? `<small>拒绝原因：${escapeHtml(item.rejection_reason)}</small>` : item.cancellation_reason ? `<small>取消原因：${escapeHtml(item.cancellation_reason)}</small>` : "";
  const tips = item.tips || [];
  const tipText = tips.length ? `<details><summary>打赏流水（${tips.length}）</summary>${tips.map((tip) => `<small>${escapeHtml(formatHeartbeat(tip.created_at))} · ${escapeHtml(tip.sender_display_name)} → ${escapeHtml(tip.recipient_display_name)}：${tip.amount}</small>`).join("")}</details>` : "";
  const audits = item.audit_events || [];
  const auditText = audits.length ? `<details><summary>审计记录（${audits.length}）</summary>${audits.map((audit) => `<small>${escapeHtml(formatHeartbeat(audit.created_at))} · ${escapeHtml(audit.event_type)} · ${escapeHtml(audit.actor || "系统")}</small>`).join("")}</details>` : "";
  const extensionActions = canReviewExtension ? `<button class="primary" data-performance-extension-action="approve" data-extension-id="${escapeHtml(extension.id)}" type="button">批准延期</button><button class="danger-button" data-performance-extension-action="reject" data-extension-id="${escapeHtml(extension.id)}" type="button">拒绝延期</button>` : "";
  const messageAction = item.started_at ? `<button class="secondary" data-performance-messages="${escapeHtml(item.id)}" type="button">查看演出记录</button>` : "";
  const allActions = messageAction + actions + extensionActions;
  return `<article class="data-row"><div><b>${escapeHtml(item.title)}</b><small>${statusBadge(performanceStateLabel(item.state), ["performing", "tipping"].includes(item.state) ? "success" : item.state === "pending_review" ? "warning" : "")}</small><small>发起人：${escapeHtml(item.owner_display_name)} · 时间：${escapeHtml(formatHeartbeat(item.scheduled_at))}</small><small>参演：${escapeHtml(participants)}</small>${reviewText}${reasonText}${extensionText}<p>${escapeHtml(item.introduction)}</p>${item.cover_url ? `<small><a href="${escapeHtml(item.cover_url)}" target="_blank" rel="noopener">查看封面</a></small>` : ""}${tipText}${auditText}</div>${allActions ? `<div class="command-actions">${allActions}</div>` : ""}</article>`;
}

function renderPerformances(items) {
  const pending = items.filter((item) => item.state === "pending_review");
  const upcomingStates = new Set(["approved", "waiting", "previewed", "performing", "tipping"]);
  const upcoming = items.filter((item) => upcomingStates.has(item.state));
  const history = items.filter((item) => !upcomingStates.has(item.state) && item.state !== "pending_review");
  document.querySelector("#performance-pending-list").innerHTML = pending.map((item) => performanceCard(item, `<button class="primary" data-performance-action="approve" data-performance-id="${escapeHtml(item.id)}" type="button">通过</button><button class="danger-button" data-performance-action="reject" data-performance-id="${escapeHtml(item.id)}" type="button">拒绝</button>`)).join("") || '<p class="muted">暂无待审核公演。</p>';
  document.querySelector("#performance-list").innerHTML = upcoming.map((item) => {
    const actionLabel = item.state === "performing" ? "强制结束演出" : item.state === "tipping" ? "强制结算" : "强制取消";
    const canAct = (!item.pre_notice_sent_at || identity?.role === "super_admin");
    return performanceCard(item, canAct ? `<button class="danger-button" data-performance-action="cancel" data-performance-id="${escapeHtml(item.id)}" type="button">${actionLabel}</button>` : "");
  }).join("") || '<p class="muted">暂无未来或进行中的公演。</p>';
  document.querySelector("#performance-history-list").innerHTML = history.map((item) => performanceCard(item)).join("") || '<p class="muted">暂无历史公演。</p>';
}

async function loadPerformances() {
  const [listResponse, settings] = await Promise.all([
    requestGame("/api/game/performances", {cache: "no-store"}),
    requestGame("/api/game/performances/settings", {cache: "no-store"}),
  ]);
  performances = listResponse.items;
  performanceSettings = settings;
  configurationVersion = Math.max(listResponse.version ?? 0, settings.version ?? 0);
  renderPerformances(performances);
}

async function loadPerformanceMessages(page = performanceMessagePage) {
  const performanceId = performanceMessagesModal.dataset.performanceId;
  const requestId = ++performanceMessagesRequestId;
  const params = new URLSearchParams({page: String(page), page_size: "20"});
  const history = await requestGame(`/api/game/performances/${performanceId}/messages?${params}`);
  if (requestId !== performanceMessagesRequestId || performanceMessagesModal.dataset.performanceId !== performanceId) return;
  performanceMessagePage = history.page;
  document.querySelector("#performance-messages-modal-title").textContent = `演出记录：《${history.title}》`;
  const started = history.started_at ? formatHeartbeat(history.started_at) : "未开始";
  const ended = history.ended_at ? formatHeartbeat(history.ended_at) : "进行中";
  document.querySelector("#performance-messages-modal-context").textContent = `开始：${started} · 结束：${ended} · 共 ${history.total} 条`;
  const list = document.querySelector("#performance-message-list");
  list.innerHTML = history.items.map((item) => {
    const text = item.content ? `<p>${escapeHtml(item.content)}</p>` : "";
    const imageUrl = item.content_type === "image" ? safeImageUrl(item.image_url) : null;
    const image = imageUrl
      ? `<a href="${escapeHtml(imageUrl)}" target="_blank" rel="noopener"><img class="performance-message-image" src="${escapeHtml(imageUrl)}" alt="${escapeHtml(item.image_alt || "公演图片")}"></a><small class="performance-image-fallback" hidden>图片暂不可查看</small>`
      : item.content_type === "image" ? '<small class="performance-image-fallback">图片暂不可查看</small>' : "";
    return `<article class="data-row"><div><b>${escapeHtml(item.display_name)} ${formatEmployeeNumber(item.employee_number)}</b><small>${escapeHtml(formatHeartbeat(item.created_at))}</small>${text}${image}</div></article>`;
  }).join("") || '<p class="muted">该场公演暂无已记录的表演内容。</p>';
  for (const image of list.querySelectorAll("img.performance-message-image")) {
    image.addEventListener("error", () => {
      image.closest("a").hidden = true;
      image.closest("a").nextElementSibling.hidden = false;
    });
  }
  renderPagination(document.querySelector("#performance-message-pagination"), history, "条记录", loadPerformanceMessages);
}

async function openPerformanceMessagesModal(performanceId) {
  performanceMessagesModal.dataset.performanceId = performanceId;
  performanceMessagePage = 1;
  performanceMessagesModal.hidden = false;
  await loadPerformanceMessages(1);
}

async function loadEmployeeGroupMessages(page = employeeGroupMessagePage) {
  const platformId = employeeGroupMessagesModal.dataset.platformId;
  const groupId = document.querySelector("#employee-group-message-filter").value;
  const params = new URLSearchParams({page: String(page), page_size: "20"});
  if (groupId) params.set("group_chat_id", groupId);
  const history = await requestGame(`/api/game/users/${platformId}/group-messages?${params}`);
  employeeGroupMessagePage = history.page;
  document.querySelector("#employee-group-messages-modal-title").textContent = `消息记录：${history.display_name}`;
  document.querySelector("#employee-group-message-list").innerHTML = history.items.map((item) => `<article class="data-row"><div><b>${escapeHtml(item.group_name)}</b><small>${formatHeartbeat(item.received_at)}</small><p>${escapeHtml(item.content)}</p></div></article>`).join("") || '<p class="muted">该范围内暂无群聊消息。</p>';
  renderPagination(document.querySelector("#employee-group-message-pagination"), history, "条消息", loadEmployeeGroupMessages);
}

async function openEmployeeGroupMessagesModal(platformId) {
  if (!groupChats.length) await loadGroupChats();
  employeeGroupMessagesModal.dataset.platformId = platformId;
  const select = document.querySelector("#employee-group-message-filter");
  select.innerHTML = '<option value="">全部群聊</option>' + groupChats.map((group) => `<option value="${group.id}">${escapeHtml(group.name)}</option>`).join("");
  employeeGroupMessagePage = 1;
  await loadEmployeeGroupMessages(1);
  employeeGroupMessagesModal.hidden = false;
}

async function loadEmployees(page = employeePage) {
  clearTimeout(employeeSearchTimer);
  employeeRequest?.abort();
  const request = new AbortController();
  employeeRequest = request;
  const settings = gameSettings || await loadSettings();
  if (request.signal.aborted) return;
  const query = (listFilters.get("employees") || "").trim();
  const params = new URLSearchParams({page, page_size: pageSizeFor("employees"), query});
  const employees = await requestGame(`/api/game/users?${params}`, {signal: request.signal}).catch((error) => {
    if (!request.signal.aborted) throw error;
  });
  if (request.signal.aborted) return;
  employeePage = employees.page;
  document.querySelector("#employee-list").innerHTML = employees.items.map((employee) => `
    <article class="data-row employee-row"><div class="employee-info"><b>${escapeHtml(employee.display_name)}</b><small>平台昵称：${escapeHtml(employee.platform_nickname || "暂未获取")}</small><small>工号：${formatEmployeeNumber(employee.employee_number)} · ${escapeHtml(employee.rank_name || "职位未分配")}（${escapeHtml(employee.rank_level_label || "—")}）· ${escapeHtml(employee.department_name || "未分配部门")}</small><small>入职：${formatHeartbeat(employee.joined_at)}</small></div><div class="command-actions employee-actions"><strong>${employee.balance} ${escapeHtml(settings.currency_name)}</strong><button class="secondary" data-balance-ledger="${escapeHtml(employee.platform_id)}" type="button">摸鱼币流水</button><button class="secondary" data-employee-group-messages="${escapeHtml(employee.platform_id)}" type="button">群聊记录</button><button class="secondary" data-personal-profile="${escapeHtml(employee.platform_id)}" data-personal-profile-name="${escapeHtml(employee.display_name)}" type="button">档案</button><button class="secondary" data-ai-memory="${escapeHtml(employee.platform_id)}" data-ai-memory-name="${escapeHtml(employee.display_name)}" type="button">AI 记忆</button>${identity?.role === "super_admin" ? `<button class="secondary" data-board-member="${escapeHtml(employee.platform_id)}" data-board-active="${employee.rank_name === "核心董事会"}" type="button">${employee.rank_name === "核心董事会" ? "撤销董事会" : "授予董事会"}</button>` : ""}</div></article>`).join("") || `<p class="muted">${query ? "没有符合条件的员工。" : "还没有员工入职。"}</p>`;
  for (const [index, label] of [...document.querySelectorAll("#employee-list .data-row > div > b")].entries()) {
    const title = employees.items[index]?.honor_title;
    if (title) label.textContent += `【荣誉称号：${title}】`;
  }
  renderPagination(document.querySelector("#employee-pagination"), employees, "位员工", loadEmployees);
}

function openRankModal(rank) {
  rankModal.dataset.rank = JSON.stringify(rank);
  document.querySelector("#rank-modal-title").textContent = `编辑职位：${rank.name}`;
  document.querySelector("#rank-name").value = rank.name;
  document.querySelector("#rank-promotion-price").value = rank.promotion_price;
  document.querySelector("#rank-checkin-reward").value = rank.checkin_reward;
  document.querySelector("#rank-vote-weight").value = rank.vote_weight;
  document.querySelector("#rank-game-limit").value = rank.multiplayer_game_limit;
  document.querySelector("#rank-group-management").checked = rank.has_group_management;
  document.querySelector("#rank-enabled").checked = rank.enabled;
  document.querySelector("#rank-enabled").disabled = rank.is_board;
  rankModal.hidden = false;
}

function openDepartmentModal(department = null) {
  departmentModal.dataset.department = department ? JSON.stringify(department) : "";
  document.querySelector("#department-modal-title").textContent = department ? `编辑部门：${department.name}` : "新增部门";
  document.querySelector("#save-department").textContent = department ? "保存部门" : "创建部门";
  document.querySelector("#department-name").value = department?.name || "";
  document.querySelector("#department-description").value = department?.description || "";
  document.querySelector("#department-allowance").value = department?.allowance_kind || "";
  document.querySelector("#department-enabled").checked = department?.enabled ?? true;
  document.querySelector("#department-name").disabled = Boolean(department?.is_default);
  document.querySelector("#department-enabled").disabled = Boolean(department?.is_default);
  departmentModal.hidden = false;
}

function renderRanks(ranks) {
  const filtered = filterList("ranks", ranks, (rank) => `${rank.name} ${rank.level_label}`);
  const pageData = renderLocalPagination(
    document.querySelector("#rank-pagination"),
    filtered,
    rankPage,
    pageSizeFor("ranks"),
    "个职位",
    (page) => {
      rankPage = page;
      renderRanks(rankDefinitions);
    },
  );
  rankPage = pageData.page;
  document.querySelector("#rank-list").innerHTML = pageData.items.map((rank) => `
    <article class="data-row"><div><b>${escapeHtml(rank.name)}（${escapeHtml(rank.level_label)}）</b><small>${statusBadge(rank.enabled ? "已启用" : "已停用", rank.enabled ? "success" : "warning")}</small><small>晋升价格 ${rank.promotion_price} · 每日打卡 ${rank.checkin_reward} · 投票权益 ${rank.vote_weight} · 多人小游戏 ${rank.multiplayer_game_limit < 0 ? "不限" : `${rank.multiplayer_game_limit} 次`}</small><small>${rank.has_group_management ? "显示群内管理资格" : "无群内管理资格"}</small></div><button class="secondary" data-rank="${escapeHtml(JSON.stringify(rank))}" type="button">编辑</button></article>`).join("") || "<p class=\"muted\">暂无符合条件的职位。</p>";
}

function renderDepartments(departments) {
  const filtered = filterList("departments", departments, (department) => `${department.name} ${department.description || ""}`);
  document.querySelector("#department-list").innerHTML = filtered.map((department) => `
    <article class="data-row"><div><b>${escapeHtml(department.name)}</b>${department.allowance_kind === "discipline" ? '<small class="form-error">风纪执法</small>' : ""}<small>${statusBadge(department.enabled ? "已启用" : "已停用", department.enabled ? "success" : "warning")}</small><small>${escapeHtml(department.description || "暂无部门说明")}</small></div><div class="command-actions"><button class="secondary" data-department="${escapeHtml(JSON.stringify(department))}" data-department-action="edit" type="button">编辑</button>${department.is_default ? "" : `<button class="danger-button" data-department="${escapeHtml(JSON.stringify(department))}" data-department-action="delete" type="button">删除</button>`}</div></article>`).join("") || "<p class=\"muted\">没有符合条件的部门。</p>";
}

function renderPromotions(promotions, currencyName) {
  const filtered = filterList("promotions", promotions, (promotion) => `${promotion.number} ${promotion.applicant_name} ${promotion.source_rank_name} ${promotion.target_rank_name} ${promotion.state}`);
  document.querySelector("#promotion-list").innerHTML = filtered.map((promotion) => `
    <article class="data-row"><div><b>#${promotion.number} ${escapeHtml(promotion.applicant_name)}：${escapeHtml(promotion.source_rank_name)} → ${escapeHtml(promotion.target_rank_name)}</b><small>${promotion.price} ${escapeHtml(currencyName)} · ${escapeHtml(promotion.state)} · 申请于 ${formatHeartbeat(promotion.requested_at)}</small></div></article>`).join("") || "<p class=\"muted\">暂无晋升申请记录。</p>";
}

function renderDepartmentRequests(requests) {
  const filtered = filterList("department-requests", requests, (request) => `${request.number} ${request.applicant_name} ${request.source_department_name} ${request.target_department_name} ${request.state}`);
  document.querySelector("#department-request-list").innerHTML = filtered.map((request) => `
    <article class="data-row"><div><b>#${request.number} ${escapeHtml(request.applicant_name)}：${escapeHtml(request.source_department_name)} → ${escapeHtml(request.target_department_name)}</b><small>${escapeHtml(request.state)} · 申请于 ${formatHeartbeat(request.requested_at)}${request.approver_name ? ` · ${escapeHtml(request.approver_name)} ${escapeHtml(request.decision)}` : ""}</small></div></article>`).join("") || "<p class=\"muted\">暂无部门申请记录。</p>";
}

async function loadOrganization(departmentTarget = departmentPage, promotionTarget = promotionPage, departmentRequestTarget = departmentRequestPage) {
  const settings = gameSettings || await loadSettings();
  const [ranks, departments, promotions, departmentRequests] = await Promise.all([
    requestGame("/api/game/ranks"),
    requestGame(`/api/game/departments?page=${departmentTarget}&page_size=${pageSizeFor("departments")}`),
    requestGame(`/api/game/promotions?page=${promotionTarget}&page_size=${pageSizeFor("promotions")}`),
    requestGame(`/api/game/department-requests?page=${departmentRequestTarget}&page_size=${pageSizeFor("department-requests")}`),
  ]);
  departmentPage = departments.page;
  promotionPage = promotions.page;
  departmentRequestPage = departmentRequests.page;
  configurationVersion = departments.version;
  rankDefinitions = ranks;
  renderRanks(rankDefinitions);
  renderDepartments(departments.items);
  renderPromotions(promotions.items, settings.currency_name);
  renderDepartmentRequests(departmentRequests.items);
  renderPagination(document.querySelector("#department-pagination"), departments, "个部门", (page) => loadOrganization(page, promotionPage, departmentRequestPage));
  renderPagination(document.querySelector("#promotion-pagination"), promotions, "条申请", (page) => loadOrganization(departmentPage, page, departmentRequestPage));
  renderPagination(document.querySelector("#department-request-pagination"), departmentRequests, "条申请", (page) => loadOrganization(departmentPage, promotionPage, page));
}

let shopCatalogItems = new Map();
let shopEffectMetadata = null;
let shopChangePreview = null;
let shopPreviewGeneration = 0;
const shopFieldLabels = {
  name: "商品名称", description: "商品描述", price: "价格", stock: "库存",
  unlimited_stock: "无限库存", enabled: "上架状态", category: "分类",
  daily_purchase_limit: "每日限购", minimum_rank_order: "最低职位序号",
  effect_type: "效果类型", effect_config: "效果参数", deleted_at: "删除时间",
};
const shopOperationLabels = {create: "新增", update: "更新", delete: "删除", restore: "恢复"};

function shopEffectOptions(code) {
  return (shopEffectMetadata?.types || []).map((effect) => `<option value="${escapeHtml(effect.code)}" ${effect.code === (code || "none") ? "selected" : ""}>${escapeHtml(effect.label)}</option>`).join("");
}

function shopEffectFields(code, config = {}, disabled = false) {
  const effect = shopEffectMetadata?.types.find((item) => item.code === (code || "none"));
  return (effect?.fields || []).map((field) => {
    const label = shopEffectMetadata.parameter_labels[field];
    const value = config[field] ?? "";
    if (field === "template") {
      const templates = shopEffectMetadata.templates.filter((template) => template.effect_type === code);
      return `<label>${escapeHtml(label)}<select data-effect-parameter="${field}" ${disabled ? "disabled" : ""}>${templates.map((template) => `<option value="${escapeHtml(template.code)}" ${template.code === value ? "selected" : ""}>${escapeHtml(template.label)}</option>`).join("")}</select></label>`;
    }
    const minimum = ["quota", "recipient_count", "duration_minutes"].includes(field) ? 1 : 0;
    const maximum = {quota: 999, recipient_count: 5, duration_minutes: 10080}[field] || 99999;
    return `<label>${escapeHtml(label)}<input data-effect-parameter="${field}" type="number" step="1" min="${minimum}" max="${maximum}" value="${escapeHtml(String(value))}" ${disabled ? "disabled" : ""}></label>`;
  }).join("");
}

function readShopEffectFields(container) {
  return Object.fromEntries([...container.querySelectorAll("[data-effect-parameter]")].map((input) => [
    input.dataset.effectParameter, input.dataset.effectParameter === "template" ? input.value : (input.value.trim() === "" ? null : Number(input.value)),
  ]));
}

function shopDisplayValue(value) {
  if (value == null) return "空";
  if (typeof value === "boolean") return value ? "是" : "否";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function invalidateShopPreview() {
  shopPreviewGeneration += 1;
  shopChangePreview = null;
  document.querySelector("#shop-import-preview").hidden = true;
}

function renderShopPreview(preview) {
  shopChangePreview = preview;
  const panel = document.querySelector("#shop-import-preview");
  panel.hidden = false;
  const summary = preview.summary;
  panel.innerHTML = `
    <div class="panel-heading"><div><h3>商品操作预览</h3><p>新增 ${summary.create} · 更新 ${summary.update} · 无变化 ${summary.unchanged} · 删除 ${summary.delete} · 恢复 ${summary.restore} · 错误 ${summary.errors}（${summary.error_rows} 行）</p></div><button class="secondary" data-shop-preview-close type="button">关闭预览</button></div>
    <p class="muted">尚未写入商品配置。预览 30 分钟内有效；有错误需修正后重新上传，确认时再次校验并发变化。</p>
    ${preview.errors.length ? `<h4>错误及修改建议</h4><div class="list-scroll"><table><thead><tr><th>位置</th><th>填写值</th><th>错误原因</th><th>修改建议</th></tr></thead><tbody>${preview.errors.map((issue) => `<tr><td>${escapeHtml(issue.sheet)} 第 ${issue.row} 行 · ${escapeHtml(issue.column)}</td><td>${escapeHtml(shopDisplayValue(issue.value))}</td><td>${escapeHtml(issue.message)}</td><td>${escapeHtml(issue.suggestion)}</td></tr>`).join("")}</tbody></table></div>` : ""}
    ${preview.error_report ? '<button class="secondary" data-shop-error-report type="button">下载带标记的错误报告</button>' : ""}
    ${preview.warnings.length ? `<h4>需逐项确认的风险</h4>${preview.warnings.map((warning) => `<label class="data-row"><input data-shop-risk="${escapeHtml(warning.code)}" type="checkbox">第 ${warning.row} 行：${escapeHtml(warning.message)}</label>`).join("")}` : ""}
    <details><summary>查看全部变更（${preview.changes.length} 行）</summary><div class="list-scroll">${preview.changes.map((change) => `<article class="data-row"><div><b>第 ${change.row} 行 · ${escapeHtml(shopOperationLabels[change.operation])} · ${change.public_number ? `#${change.public_number}` : "新商品"} ${escapeHtml(change.after.name)}</b>${Object.entries(change.diff).map(([field, diff]) => `<small>${escapeHtml(shopFieldLabels[field] || field)}：${escapeHtml(shopDisplayValue(diff.before))} → ${escapeHtml(shopDisplayValue(diff.after))}</small>`).join("") || "<small>无变化</small>"}<small>持有人 ${change.impact.holders} · 持有量 ${change.impact.quantity} · ${change.impact.has_active_use ? "有未完成流程" : "无未完成流程"}</small></div></article>`).join("")}</div></details>
    <button class="primary" data-shop-preview-confirm type="button" ${preview.errors.length || !preview.batch_id ? "disabled" : ""}>确认整批执行</button>`;
  updateShopConfirmButton();
  document.querySelector('[data-management-tabs="shop"] [data-management-tab="items"]').click();
  panel.scrollIntoView({behavior: "smooth", block: "start"});
}

function updateShopConfirmButton() {
  const panel = document.querySelector("#shop-import-preview");
  const button = panel.querySelector("[data-shop-preview-confirm]");
  if (button) button.disabled = !shopChangePreview?.batch_id || shopChangePreview.errors.length > 0 || [...panel.querySelectorAll("[data-shop-risk]")].some((checkbox) => !checkbox.checked);
}

async function previewShopRows(rows, synchronizeStock = false) {
  const generation = ++shopPreviewGeneration;
  shopChangePreview = null;
  document.querySelector("#shop-import-preview").hidden = true;
  const preview = await requestGame("/api/game/shop/changes/preview", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({rows, synchronize_stock: synchronizeStock}),
  });
  if (generation === shopPreviewGeneration) renderShopPreview(preview);
}

function downloadShopBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function loadShop(page = shopPage) {
  const settings = gameSettings || await loadSettings();
  const [items, activity, ranks] = await Promise.all([
    requestGame(`/api/game/shop/catalog?include_deleted=${document.querySelector("#shop-include-deleted").checked}`),
    requestGame("/api/game/shop/activity?limit=100"),
    requestGame("/api/game/ranks"),
  ]);
  rankDefinitions = ranks;
  shopCatalogItems = new Map(items.items.map((item) => [item.public_number, item]));
  shopEffectMetadata = items.effects;
  const createEffect = document.querySelector("#shop-create-effect");
  const createCode = createEffect.value;
  createEffect.innerHTML = shopEffectOptions(createCode);
  createEffect.disabled = identity?.role !== "super_admin";
  const createFields = document.querySelector("#shop-create-effect-fields");
  if (!createFields.children.length) createFields.innerHTML = shopEffectFields(createCode, shopEffectMetadata.types.find((effect) => effect.code === createCode)?.defaults, identity?.role !== "super_admin");
  renderShopCatalog(page);
  document.querySelector("#shop-purchase-log").innerHTML = activity.purchases.map((entry) => `
    <article class="data-row"><div><b>${escapeHtml(entry.user_name)} 购买 #${entry.item_number} ${escapeHtml(entry.item_name)}</b><small>${escapeHtml(entry.group_name)} · ${entry.price} 摸鱼币 · ${escapeHtml(entry.created_at)}</small></div></article>`).join("") || "<p class=\"muted\">暂无购买记录。</p>";
  document.querySelector("#shop-use-log").innerHTML = activity.uses.map((entry) => `
    <article class="data-row"><div><b>${escapeHtml(entry.user_name)} 使用 #${entry.item_number} ${escapeHtml(entry.item_name)}</b><small>${escapeHtml(entry.group_name)} · 状态 ${escapeHtml(entry.state)}${entry.target_name ? ` · 目标 ${escapeHtml(entry.target_name)}` : ""}</small><small>${escapeHtml(entry.result ? JSON.stringify(entry.result) : "无附加结果")} · ${escapeHtml(entry.created_at)}</small></div></article>`).join("") || "<p class=\"muted\">暂无使用记录。</p>";
  document.querySelector("#shop-consent-log").innerHTML = activity.consents.map((entry) => `
    <article class="data-row"><div><b>卡片局 #${entry.session_number} · ${escapeHtml(entry.participant_name)}</b><small>${escapeHtml(entry.decision || "等待确认")}${entry.decided_at ? ` · ${escapeHtml(entry.decided_at)}` : ""}</small></div></article>`).join("") || "<p class=\"muted\">暂无授权记录。</p>";
  document.querySelector("#shop-scene-job-list").innerHTML = activity.scene_jobs.map((job) => `
    <article class="data-row"><div><b>卡片局 #${job.session_number} · ${escapeHtml(job.item_name)}</b><small>${escapeHtml(job.owner_name)} · ${escapeHtml(job.group_name)} · 状态 ${escapeHtml(job.status)} · 尝试 ${job.attempt_count} 次</small>${job.failure_summary ? `<small>${escapeHtml(job.failure_summary)}</small>` : ""}</div>${job.status === "failed" ? `<button class="secondary" data-retry-shop-scene="${job.id}" type="button">重新生成</button>` : ""}</article>`).join("") || "<p class=\"muted\">暂无场景生成任务。</p>";
  document.querySelector("#shop-common-state-list").innerHTML = activity.common_states.map((state) => `
    <article class="data-row"><div><b>卡片局 #${state.session_number} · ${escapeHtml(state.target_name)}</b><small>${escapeHtml(state.owner_name)} · ${escapeHtml(state.group_name)} · ${escapeHtml(state.state)}</small><small>${escapeHtml(state.content)} · 至 ${escapeHtml(state.ends_at)}</small></div>${state.state === "active" ? `<button class="danger-button" data-end-shop-state="${state.id}" type="button">强制结束</button>` : ""}</article>`).join("") || "<p class=\"muted\">暂无常识改变状态。</p>";
}

function renderShopCatalog(page = shopPage) {
  const items = [...shopCatalogItems.values()];
  const defaults = ["礼物赠送", "刮刮乐", "功能道具", "成人内容", "收藏"];
  const categories = [...new Set([...defaults, ...items.map((item) => item.category || "")])];
  if (shopCategoryFilter !== null && !categories.includes(shopCategoryFilter)) shopCategoryFilter = null;
  const tabs = [null, ...categories];
  document.querySelector("#shop-category-tabs").innerHTML = tabs.map((category, index) => {
    const count = category === null ? items.length : items.filter((item) => (item.category || "") === category).length;
    const active = category === shopCategoryFilter;
    return `<button id="shop-category-tab-${index}" class="management-tab${active ? " active" : ""}" data-shop-category="${escapeHtml(JSON.stringify(category))}" role="tab" aria-selected="${active}" aria-controls="shop-category-panel" tabindex="${active ? 0 : -1}" type="button">${escapeHtml(category === null ? "全部分类" : category || "未分类")}<span class="shop-category-count">${count}</span></button>`;
  }).join("");
  document.querySelector("#shop-category-panel").setAttribute("aria-labelledby", `shop-category-tab-${tabs.indexOf(shopCategoryFilter)}`);
  document.querySelector("#shop-category-options").innerHTML = categories.filter(Boolean).map((category) => `<option value="${escapeHtml(category)}"></option>`).join("");
  const categoryFiltered = shopCategoryFilter === null ? items : items.filter((item) => (item.category || "") === shopCategoryFilter);
  const filtered = filterList("shop", categoryFiltered, (item) => `${item.public_number} ${item.name} ${item.description} ${item.category || ""}`);
  const pageData = renderLocalPagination(document.querySelector("#shop-pagination"), filtered, page, pageSizeFor("shop"), "件商品", renderShopCatalog);
  shopPage = pageData.page;
  document.querySelector("#shop-list").innerHTML = pageData.items.map((item) => `
    <article class="data-row shop-item-card shop-item-summary" data-shop-item="${item.public_number}">
      <div class="shop-item-title"><b>#${item.public_number} ${escapeHtml(item.name)}</b><div class="shop-item-badges">${statusBadge(item.deleted_at ? "已删除" : item.enabled ? "已上架" : "已下架", item.enabled && !item.deleted_at ? "success" : "warning")}<span class="status-badge">${escapeHtml(item.category || "未分类")}</span></div></div>
      <div class="shop-summary-values"><span>价格 <strong>${item.price} 币</strong></span><span>库存 <strong>${item.unlimited_stock ? "无限" : item.stock}</strong></span><span>每日限购 <strong>${item.daily_purchase_limit ?? "不限"}</strong></span></div>
      <div class="command-actions"><button class="secondary" data-shop-item-details type="button">详情</button>${item.deleted_at ? "" : '<button class="secondary" data-shop-item-edit type="button">编辑</button>'}</div>
    </article>`).join("") || '<p class="muted shop-empty">当前分类或搜索条件下没有商品。</p>';
}

function shopItemDetails(item) {
  const rank = rankDefinitions.find((definition) => definition.sort_order === item.minimum_rank_order);
  const effect = shopEffectMetadata.types.find((definition) => definition.code === (item.effect_type || "none"));
  const entries = [
    ["商品名称", item.name], ["商品描述", item.description],
    ["上架状态", item.deleted_at ? "已删除" : item.enabled ? "已上架" : "已下架"],
    ["分类", item.category || "未分类"], ["价格", `${item.price} 摸鱼币`],
    ["库存", item.unlimited_stock ? `无限（库存记录 ${item.stock}）` : item.stock],
    ["每日限购", item.daily_purchase_limit ?? "不限"],
    ["最低职位", item.minimum_rank_order == null ? "不限职位" : rank ? `${rank.level_label} ${rank.name}` : `职位序号 ${item.minimum_rank_order}`],
    ["效果类型", effect?.label || item.effect_type || "无效果"],
    ...Object.entries(item.effect_config || {}).map(([key, value]) => [shopEffectMetadata.parameter_labels[key] || key, shopDisplayValue(value)]),
    ["系统标识", item.system_key || "普通商品"], ["持有人", item.holders], ["持有量", item.quantity],
    ["未完成流程", item.has_active_use ? "有" : "无"],
    ...(item.deleted_at ? [["删除时间", item.deleted_at]] : []),
  ];
  return `<dl class="shop-item-details">${entries.map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(String(value))}</dd></div>`).join("")}</dl><div class="template-modal-actions"><button class="secondary" data-close-shop-item-modal type="button">关闭</button>${item.deleted_at ? (identity?.role === "super_admin" ? '<button class="primary" data-restore-shop-item type="button">预览恢复</button>' : "") : '<button class="primary" data-shop-item-edit type="button">编辑商品</button>'}</div>`;
}

function shopItemEditorFields(item) {
  return `<label>商品名称<input data-item-name maxlength="64" value="${escapeHtml(item.name)}" required></label>
    <label>商品描述<textarea data-item-description maxlength="200" rows="3" required>${escapeHtml(item.description)}</textarea></label>
    <div class="shop-item-grid">
      <label>价格<input data-item-price type="number" min="0" max="999" value="${item.price}" required></label>
      <label>库存<input data-item-stock type="number" min="0" max="99999" value="${item.stock}" required></label>
      <label class="shop-item-check"><input data-item-unlimited type="checkbox" ${item.unlimited_stock ? "checked" : ""}> 无限库存</label>
      <label>分类<input data-item-category list="shop-category-options" maxlength="32" value="${escapeHtml(item.category || "")}" placeholder="未分类"></label>
      <label>每日限购<input data-item-daily-limit type="number" min="0" max="99" value="${item.daily_purchase_limit ?? ""}" placeholder="不限"></label>
      <label>最低职位<select data-item-rank aria-label="最低职位"><option value="">不限职位</option>${rankDefinitions.map((rank) => `<option value="${rank.sort_order}" ${item.minimum_rank_order === rank.sort_order ? "selected" : ""}>${escapeHtml(rank.level_label)} ${escapeHtml(rank.name)}</option>`).join("")}</select></label>
    </div>
    <label class="shop-item-check"><input data-item-enabled type="checkbox" ${item.enabled ? "checked" : ""}> 上架</label>
    <label>效果类型<select data-item-effect ${identity?.role !== "super_admin" ? "disabled" : ""}>${shopEffectOptions(item.effect_type)}</select></label>
    <div class="shop-item-grid" data-item-effect-fields>${shopEffectFields(item.effect_type, item.effect_config, identity?.role !== "super_admin")}</div>
    <p class="muted">同分类共用每日限购；效果变更影响未使用背包，进行中的流程保留旧效果。删除与效果修改需超级管理员确认。</p>
    <div class="template-modal-actions">${identity?.role === "super_admin" ? '<button class="danger-button" data-delete-shop-item type="button">预览删除</button>' : ""}<button class="secondary" data-close-shop-item-modal type="button">取消</button><button class="primary" data-save-shop-item type="button">预览保存</button></div>`;
}

let shopItemModalOpener = null;

function openShopItemModal(item, editing = false, opener = null) {
  if (!item || (editing && item.deleted_at)) return;
  const modal = document.querySelector("#shop-item-modal");
  if (modal.querySelector('[data-busy="true"]')) return;
  if (modal.hidden) shopItemModalOpener = opener;
  document.querySelector("#shop-item-modal-title").textContent = editing ? "编辑商品" : "商品详情";
  document.querySelector("#shop-item-modal-subtitle").textContent = `#${item.public_number} ${item.name}${editing ? " · 修改后先预览，再确认执行" : ""}`;
  document.querySelector("#shop-item-modal-content").innerHTML = editing
    ? `<form class="shop-item-editor" data-shop-item="${item.public_number}">${shopItemEditorFields(item)}</form>`
    : `<section data-shop-item="${item.public_number}">${shopItemDetails(item)}</section>`;
  document.querySelector("#shop-item-modal-error").hidden = true;
  modal.hidden = false;
  modal.querySelector(editing ? "[data-item-name]" : ".text-button").focus();
}

function closeShopItemModal() {
  const modal = document.querySelector("#shop-item-modal");
  if (modal.querySelector('[data-busy="true"]')) return;
  modal.hidden = true;
  if (shopItemModalOpener?.isConnected) shopItemModalOpener.focus();
}

function renderCommands(commands) {
  const filtered = filterList("commands", commands, (command) => `${command.command} ${commandLabel(command.command)} ${command.description} ${command.reply_value || ""}`);
  const pageData = renderLocalPagination(
    document.querySelector("#command-pagination"),
    filtered,
    commandPage,
    pageSizeFor("commands"),
    "条指令",
    (page) => {
      commandPage = page;
      renderCommands(commandDefinitions);
    },
  );
  commandPage = pageData.page;
  document.querySelector("#command-list").innerHTML = pageData.items.map((command) => `
    <article class="command-card">
      <div class="command-heading"><div><b>${escapeHtml(commandLabel(command.command))}</b><small>${statusBadge(command.enabled ? "已启用" : "已停用", command.enabled ? "success" : "warning")}</small><small>${escapeHtml(command.description)}</small>${command.is_custom ? `<small>${escapeHtml(({text: "文本", image: "图片", group_invite: "分享群聊", novel: "分享小说", character: "分享游戏卡"})[command.reply_type] || command.reply_type)} · ${escapeHtml((command.reply_value || "").slice(0, 100))}</small>` : ""}</div>
      <div class="command-actions">${command.is_custom ? `<button class="secondary" data-custom-command-action="edit" data-command="${escapeHtml(command.command)}" type="button">编辑</button><button class="danger-button" data-custom-command-action="delete" data-command="${escapeHtml(command.command)}" type="button">删除</button>` : `<button class="secondary" data-command-templates="${escapeHtml(JSON.stringify(command.templates))}" data-command="${escapeHtml(command.command)}" data-command-description="${escapeHtml(command.description)}" type="button">配置回复</button>`}
      <button class="${command.enabled ? "secondary" : "primary"}" data-command="${escapeHtml(command.command)}" data-enabled="${!command.enabled}" type="button">${command.enabled ? "停用" : "启用"}</button></div></div>
    </article>`).join("") || "<p class=\"muted\">暂无指令。</p>";
}

function renderAdministrators(accounts) {
  const filtered = filterList("admins", accounts, (account) => account.username);
  const pageData = renderLocalPagination(
    document.querySelector("#admin-pagination"),
    filtered,
    administratorPage,
    pageSizeFor("admins"),
    "位管理员",
    (page) => {
      administratorPage = page;
      renderAdministrators(administratorAccounts);
    },
  );
  administratorPage = pageData.page;
  document.querySelector("#admin-account-list").innerHTML = pageData.items.map((account) => `
    <article class="data-row"><div><b>${escapeHtml(account.username)}</b><small>${statusBadge(account.active ? "可登录" : "已停用", account.active ? "success" : "warning")}</small><small>${account.active ? "可登录，可运营" : "所有会话已失效"}</small></div>
    <div class="command-actions"><button class="secondary" data-admin-action="toggle" data-admin-id="${account.id}" data-admin-active="${account.active}" type="button">${account.active ? "停用" : "启用"}</button><button class="secondary" data-admin-action="password" data-admin-id="${account.id}" type="button">重置密码</button><button class="danger-button" data-admin-action="delete" data-admin-id="${account.id}" type="button">删除</button></div></article>`).join("") || "<p class=\"muted\">还没有普通管理员账号。</p>";
}

async function loadAdministrators() {
  const accounts = await requestGame("/api/admins", {cache: "no-store"});
  administratorAccounts = accounts;
  renderAdministrators(administratorAccounts);
}

async function loadMistrealmChannel() {
  const data = await requestGame("/api/game/mistrealm/channel", {cache: "no-store"});
  document.querySelector("#mistrealm-channel-list").innerHTML = data.items.map((item) => {
    const muted = item.player.muted_until && new Date(item.player.muted_until) > new Date();
    const content = item.kind === "challenge"
      ? `约战房间 · ${escapeHtml(item.room_status || "未知状态")}`
      : escapeHtml(item.text || "");
    return `<article class="data-row"><div><b>${escapeHtml(item.player.name)}</b><small>${statusBadge(item.deleted ? "已删除" : item.kind === "challenge" ? "约战" : "发言", item.deleted ? "warning" : "")}</small><small>${content}</small><small>${escapeHtml(formatHeartbeat(item.created_at))}${muted ? ` · 禁言至 ${escapeHtml(formatHeartbeat(item.player.muted_until))}` : ""}</small></div><div class="command-actions">${item.deleted ? "" : `<button class="danger-button" data-mistrealm-delete="${escapeHtml(item.id)}" type="button">删除消息</button>`}<button class="secondary" data-mistrealm-player="${escapeHtml(item.player.id)}" data-mistrealm-muted="${muted}" type="button">${muted ? "解除禁言" : "禁言 1 小时"}</button></div></article>`;
  }).join("") || '<p class="muted">频道还没有消息。</p>';
}

function showView(view) {
  for (const element of document.querySelectorAll(".dashboard-view")) {
    element.hidden = element.id !== `${view}-view`;
  }
  for (const button of document.querySelectorAll(".nav-item")) {
    button.classList.toggle("active", button.dataset.view === view);
  }
}

function ruleStatusCard(label, value, description) {
  return `<article><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong><small>${escapeHtml(description)}</small></article>`;
}

const reportNumber = new Intl.NumberFormat("zh-CN");
const reportColors = ["#5746c7", "#007d85", "#a74b17", "#2769ae", "#853b80"];
let reportRequest;
let reportResize;

function drawReportChart(canvas, rows, series, bars) {
  const width = canvas.clientWidth;
  if (!width) return;
  const height = canvas.clientHeight;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  ctx.font = "11px system-ui";
  const maximum = Math.max(1, ...rows.flatMap((row) => series.map(([key]) => row[key])));
  const step = Math.ceil(maximum / 4);
  const left = Math.ceil(ctx.measureText(reportNumber.format(step * 4)).width) + 12;
  const plotWidth = width - left - 21;
  const bottom = height - 28;
  const slot = plotWidth / rows.length;
  const y = (value) => bottom - value / (step * 4) * (bottom - 12);
  for (let index = 0; index <= 4; index++) {
    const level = y(index * step);
    ctx.strokeStyle = "#e2e5ea";
    ctx.beginPath();
    ctx.moveTo(left, level);
    ctx.lineTo(left + plotWidth, level);
    ctx.stroke();
    ctx.textAlign = "right";
    ctx.fillStyle = "#626978";
    ctx.fillText(reportNumber.format(index * step), left - 6, level + 4);
  }
  const interval = Math.ceil((rows.length - 1) / Math.max(1, Math.floor(plotWidth / 52)));
  ctx.textAlign = "center";
  rows.forEach((row, index) => {
    if (index === rows.length - 1 || (index % interval === 0 && index < rows.length - interval)) {
      ctx.fillText(row.date.slice(5), left + (index + 0.5) * slot, height - 8);
    }
  });
  series.forEach(([key], seriesIndex) => {
    ctx.strokeStyle = ctx.fillStyle = reportColors[seriesIndex];
    ctx.lineWidth = seriesIndex === 0 ? 2.5 : 1.5;
    ctx.setLineDash(seriesIndex === 0 ? [] : [2 + seriesIndex, 2]);
    ctx.beginPath();
    rows.forEach((row, index) => {
      if (bars) {
        const bar = Math.min(14, slot * 0.85 / series.length);
        const x = left + (index + 0.5) * slot + (seriesIndex - series.length / 2) * bar;
        ctx.fillRect(x, y(row[key]), bar * 0.8, bottom - y(row[key]));
      } else {
        const x = left + (index + 0.5) * slot;
        if (index === 0) ctx.moveTo(x, y(row[key]));
        else ctx.lineTo(x, y(row[key]));
      }
    });
    if (!bars) ctx.stroke();
  });
}

function renderOperationsReport(report) {
  const {days, company, health} = report;
  const content = document.querySelector("#report-content");
  const number = (value) => value == null ? "—" : reportNumber.format(value);
  const total = (key) => days.reduce((sum, day) => sum + day[key], 0);
  const today = days.at(-1);
  const signup = total("event_signups");
  const completed = total("event_completions");
  const activity = [["active", "日活跃"], ["chat", "群发言"], ["games", "游戏"], ["events", "随机事件"]];
  if (company) activity.push(["checkins", "打卡"]);
  const referrals = [["linked_joins", "链接入群"], ["attributed", "识别邀请人"], ["referral_payments", "津贴到账"]];
  if (company) referrals.push(["new_employees", "新入职"]);
  const economy = [["issued", "系统发放"], ["recovered", "系统回收"]];
  const chart = (id, series) => `<ul class="report-legend">${series.map(([, label], index) =>
    `<li><i style="background:${reportColors[index]}"></i>${label}</li>`).join("")}</ul>
    <canvas id="report-chart-${id}" class="report-chart" aria-hidden="true"></canvas>`;
  const metric = (label, value, help) => `<article class="status-card"><span>${label}</span>
    <strong>${value}</strong><small>${escapeHtml(help)}</small></article>`;
  const duration = (seconds) => seconds == null ? "—" : seconds < 60 ? `${number(seconds)} 秒` :
    `${number(Math.floor(seconds / 60))} 分 ${seconds % 60} 秒`;
  const gameMax = Math.max(1, ...report.games.map((game) => game.players));
  const allowanceLabels = {
    dept_checkin: "打卡", dept_event: "演出", dept_game_host: "开局",
    dept_game_play: "游戏参与", dept_chat: "群聊", dept_referral: "拉新",
    dept_dark_market: "暗网成交", dept_submission: "投稿",
    dept_fine: "罚款抽成",
  };
  const deliveryLabels = {ready: "正常", captcha_required: "需要验证", unconfigured: "未配置"};
  const workerLabels = {ready: "已登录", auth_required: "待验证", auth_in_progress: "验证中"};
  const columns = [...activity, ...referrals, ["referral_coins", "拉新津贴"], ["event_signups", "报名人次"],
    ["event_qualified", "达标人次"], ["event_completions", "领奖人次"], ...(company ? economy : [])];
  content.innerHTML = `
    <section class="status-grid" aria-label="运营摘要">
      ${metric("今日日活", number(today.active), "按员工去重 · 今日统计至当前")}
      ${metric("链接入群", number(total("linked_joins")), "所选日期内记录的邀请链接入群")}
      ${metric("拉新津贴", number(total("referral_coins")), `摸鱼币 · ${number(total("referral_payments"))} 笔`)}
      ${metric("随机事件领奖率", signup ? `${(100 * completed / signup).toFixed(1)}%` : "—",
        `${number(signup)} 人次报名 · ${number(total("event_qualified"))} 达标 · ${number(completed)} 领奖`)}
    </section>
    <section class="panel report-panel">
      <h2>活跃趋势</h2>
      <p class="muted">按北京时间统计。日活按员工去重，一人参与多个活动仍计一人。</p>
      ${chart("activity", activity)}
    </section>
    <div class="report-pair">
      <section class="panel report-panel">
        <h2>入职与拉新</h2>
        ${report.referral_coverage_gap ? '<p class="report-note">11 月 20–24 日的链接入群记录可能不完整。</p>' : ""}
        <dl class="report-totals">${referrals.map(([key, label]) =>
          `<div><dt>${label}</dt><dd>${number(total(key))}</dd></div>`).join("")}</dl>
        ${chart("referrals", referrals)}
      </section>
      <section class="panel report-panel">
        <h2>游戏热度</h2>
        <p class="muted">按参与人数排序，统计已记录的内置对局和第三方轮次。</p>
        ${report.games.length ? `<ul class="report-ranking">${report.games.map((game) =>
          `<li><span>${escapeHtml(game.name)}</span><small>${number(game.players)} 人 · ${number(game.completed)} ${escapeHtml(game.unit)}</small>
          <progress aria-label="${escapeHtml(game.name)}参与人数" value="${game.players}" max="${gameMax}"></progress></li>`).join("")}</ul>` :
          '<p class="muted">这段时间没有已完成的游戏。</p>'}
      </section>
    </div>
    ${company ? `<div class="report-pair">
      <section class="panel report-panel">
        <h2>摸鱼币流向</h2>
        <dl class="report-totals">
          <div><dt>系统发放</dt><dd>${number(total("issued"))}</dd></div>
          <div><dt>系统回收</dt><dd>${number(total("recovered"))}</dd></div>
          <div><dt>系统净发放</dt><dd>${number(total("issued") - total("recovered"))}</dd></div>
        </dl>
        ${chart("economy", economy)}
        <p class="muted">其他入账 ${number(total("other_in"))} · 其他出账 ${number(total("other_out"))}，含转账、托管和未分类流水。</p>
      </section>
      <section class="panel report-panel">
        <h2>部门津贴</h2>
        ${report.allowances.length ? `<dl class="report-ranking">${report.allowances.map(({kind, amount}) =>
          `<div><dt>${escapeHtml(allowanceLabels[kind] || kind)}</dt><dd>${number(amount)} 摸鱼币</dd></div>`).join("")}</dl>` :
          '<p class="muted">这段时间没有津贴发放记录。</p>'}
      </section>
    </div>` : '<p class="muted report-note">打卡、入职、第三方游戏与摸鱼币流水按公司统计。</p>'}
    <section class="panel report-panel">
      <h2>消息通道快照</h2>
      <dl class="report-totals">
        <div><dt>待发送</dt><dd>${number(health.pending)}</dd></div>
        <div><dt>发送中</dt><dd>${number(health.in_flight)}</dd></div>
        <div><dt>最久已等待</dt><dd>${duration(health.oldest_wait_seconds)}</dd></div>
        <div><dt>近 24 小时失败</dt><dd>${number(health.failed_24h)}</dd></div>
        <div><dt>最近 Worker 心跳</dt><dd>${duration(health.heartbeat_age_seconds)}${health.heartbeat_age_seconds == null ? "" : "前"}</dd></div>
        <div><dt>浏览器登录</dt><dd>${workerLabels[health.worker_state] || "未知"}</dd></div>
        <div><dt>公司监听</dt><dd>${health.listening == null ? "未知" : health.listening ? "已开启" : "已停止"}</dd></div>
        <div><dt>Bot 长消息</dt><dd>${deliveryLabels[health.bot_delivery_state] || "待检测"}</dd></div>
      </dl>
    </section>
    <details class="panel report-panel"><summary>逐日明细</summary><div class="report-table">
      <table><thead><tr><th scope="col">北京时间</th>${columns.map(([, label]) => `<th scope="col">${label}</th>`).join("")}</tr></thead>
      <tbody>${[...days].reverse().map((row) => `<tr><th scope="row">${escapeHtml(row.date)}</th>${columns.map(([key]) =>
        `<td>${number(row[key])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
    </details>`;
  content.hidden = false;
  const charts = new Map([
    ["report-chart-activity", [activity, false]],
    ["report-chart-referrals", [referrals, true]],
    ["report-chart-economy", [economy, true]],
  ]);
  reportResize?.disconnect();
  reportResize = new ResizeObserver((entries) => {
    for (const {target} of entries) drawReportChart(target, days, ...charts.get(target.id));
  });
  content.querySelectorAll("canvas").forEach((canvas) => reportResize.observe(canvas));
}

async function loadOperationsReport() {
  reportRequest?.abort();
  const controller = new AbortController();
  reportRequest = controller;
  const group = document.querySelector("#report-group");
  const message = document.querySelector("#report-status");
  const content = document.querySelector("#report-content");
  const selected = group.value;
  const params = new URLSearchParams({days: document.querySelector("#report-days").value});
  if (selected) params.set("group_chat_id", selected);
  message.textContent = "正在读取报表…";
  content.hidden = true;
  try {
    const report = await requestGame(`/api/reports/operations?${params}`, {signal: controller.signal});
    if (controller.signal.aborted) return;
    group.replaceChildren(new Option("全公司", ""), ...report.groups.map(({id, name}) => new Option(name, id)));
    group.value = selected;
    renderOperationsReport(report);
    message.textContent = `${report.days[0].date} 至 ${report.days.at(-1).date} · 更新于 ${formatHeartbeat(report.generated_at)}`;
  } catch (error) {
    if (!controller.signal.aborted) message.textContent = `报表读取失败（${error.message}）。可点击刷新重试。`;
  }
}

const qqBridgeForm = document.querySelector("#qq-bridge-form");
const qqBridgeStatus = document.querySelector("#qq-bridge-status");

async function loadQQBridge() {
  const openingIdentity = identity;
  if (openingIdentity?.role !== "super_admin") return;
  const settings = await requestGame("/api/qq-bridge");
  if (identity !== openingIdentity) return;
  qqBridgeForm.hidden = !settings.available;
  if (!settings.available) {
    qqBridgeStatus.textContent = "Core 尚未配置 QQ Bot AppID。";
    return;
  }
  const {items} = await requestGame("/api/group-chats");
  if (identity !== openingIdentity) return;
  const target = qqBridgeForm.elements.namedItem("group_chat_id");
  target.replaceChildren(...items.filter((group) => group.chatroom_id && group.listening_enabled && !group.deleted_at).map(
    (group) => new Option(group.name, group.id)
  ));
  for (const field of qqBridgeForm.elements) {
    if (!field.name) continue;
    if (field.type === "checkbox") field.checked = settings[field.name];
    else field.value = settings[field.name];
  }
  qqBridgeStatus.textContent = `${settings.enabled ? "绑定和指令已启用" : "绑定和指令已关闭"} · ${settings.relay_enabled ? "转发已启用" : "转发已关闭"} · 发往 QQ ${settings.minute_used}/${settings.minute_limit}（分钟）、${settings.daily_used}/${settings.daily_limit}（今日） · 发往 DZ ${settings.dz_minute_used}/${settings.minute_limit}（分钟）、${settings.dz_daily_used}/${settings.daily_limit}（今日） · 待合批 ${settings.pending} 句 · 近 24 小时过期未发 ${settings.expired} 句`;
}

qqBridgeForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await runMutation(event.submitter, "保存中…", async () => {
      const payload = {};
      for (const field of qqBridgeForm.elements) {
        if (!field.name) continue;
        if (field.type === "checkbox") payload[field.name] = field.checked;
        else if (field.type === "number") payload[field.name] = field.valueAsNumber;
        else payload[field.name] = field.value.trim();
      }
      if (payload.minute_reserve >= payload.minute_limit || payload.daily_reserve >= payload.daily_limit) {
        throw new Error("公告预留额度需要小于总额度。");
      }
      if (payload.enabled && !payload.qq_group) throw new Error("启用时必须填写 QQ 群 OpenID。");
      if (payload.relay_enabled && !payload.enabled) throw new Error("请先启用 QQ 绑定和指令。");
      await requestGame("/api/qq-bridge", {
        method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload),
      });
      await loadQQBridge();
      setResult("QQ 互通设置已保存。", "success");
    });
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});

function ruleOverview(key, title, description, cards) {
  return `<div class="panel-heading"><div><h2>${escapeHtml(title)}</h2><p class="muted">${escapeHtml(description)}</p></div><button id="edit-${key}-settings" class="primary" type="button">编辑${escapeHtml(title)}规则</button></div><div id="${key}-settings-card" class="settings-card" aria-live="polite">${cards}</div>`;
}

function mountRuleEditor(key, title, description, fields, saveHandler, saveLabel = "保存设置") {
  const previous = document.querySelector(`#${key}-settings-modal`);
  const wasOpen = previous && !previous.hidden;
  previous?.remove();
  const opener = document.querySelector(`#edit-${key}-settings`);
  const modal = document.createElement("div");
  modal.id = `${key}-settings-modal`;
  modal.className = "template-modal rule-settings-modal";
  modal.hidden = true;
  modal.setAttribute("role", "dialog");
  modal.setAttribute("aria-modal", "true");
  modal.setAttribute("aria-labelledby", `${key}-settings-modal-title`);
  modal.innerHTML = `<div class="template-modal-backdrop" data-close-rule-editor></div><section class="template-modal-card"><div class="template-modal-heading"><div><p class="eyebrow">参数设置</p><h2 id="${key}-settings-modal-title">编辑${escapeHtml(title)}规则</h2><p class="muted">${escapeHtml(description)}</p></div><button class="text-button" data-close-rule-editor type="button">关闭</button></div><form class="rule-settings-form"><div class="rule-settings-fields">${fields}</div><div class="template-modal-actions"><button class="secondary" data-close-rule-editor type="button">取消</button><button id="${key}-save" class="primary" type="submit">${escapeHtml(saveLabel)}</button></div></form></section>`;
  const form = modal.querySelector("form");
  const close = () => {
    if (form.querySelector('[data-busy="true"]')) return;
    modal.hidden = true;
    opener.focus();
  };
  modal.addEventListener("click", (event) => {
    if (event.target.closest("[data-close-rule-editor]")) close();
  });
  modal.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.stopPropagation();
      close();
    }
    if (event.key !== "Tab") return;
    const controls = [...modal.querySelectorAll("button, input, select, textarea")].filter((control) => !control.disabled && control.getClientRects().length);
    const first = controls[0];
    const last = controls[controls.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    void saveHandler();
  });
  opener.addEventListener("click", () => {
    form.reset();
    modal.dispatchEvent(new Event("rule-editor-open"));
    modal.hidden = false;
    modal.querySelector("input:not(:disabled), select:not(:disabled), textarea:not(:disabled), button").focus();
  });
  document.body.append(modal);
  if (wasOpen) opener.focus();
  return modal;
}

let birthdaySettings = null;
let birthdayMembers = [];
let birthdayGroups = [];

async function loadBirthday() {
  const [settings, members, groups] = await Promise.all([
    requestGame("/api/game/birthday/settings"),
    requestGame("/api/game/birthday/members"),
    requestGame("/api/group-chats", {cache: "no-store"}),
  ]);
  birthdaySettings = settings;
  birthdayMembers = members;
  birthdayGroups = groups.items;
  configurationVersion = groups.version;
  renderBirthdayPanel(settings, members, groups.items);
}

function birthdayNumberField(id, label, value, min, max) {
  return `<label>${label}<input id="${id}" type="number" min="${min}" max="${max}" value="${value}"></label>`;
}

function birthdayFlagField(id, label, checked) {
  return `<label><input id="${id}" type="checkbox"${checked ? " checked" : ""}>${label}</label>`;
}

function renderBirthdayPanel(settings, members, groups) {
  const panel = document.querySelector("#birthday-panel");
  if (!panel) return;
  const groupSwitches = groups.map((group) =>
    `<label><input data-birthday-group="${group.id}" type="checkbox"${group.birthdays_enabled ? " checked" : ""}>${escapeHtml(group.name)}</label>`
  ).join("");
  const rows = members.map((member) => {
    const date = member.month === null ? '<span class="muted">未登记</span>' : `${member.month} 月 ${member.day} 日${member.is_today ? " 🎂" : ""}`;
    const visibility = member.visibility === "private" ? "不公开" : member.visibility === "public" ? "公开" : "—";
    return `<tr><td>${escapeHtml(member.display_name)}</td><td>${member.employee_number}</td><td>${date}</td><td>${visibility}</td><td><button class="secondary" data-birthday-dry="${member.platform_id}" type="button">试跑</button> <button class="secondary" data-birthday-greet="${member.platform_id}" type="button">补发</button></td></tr>`;
  }).join("") || '<tr><td colspan="5" class="muted">还没有员工。</td></tr>';
  const fields = `
    <div class="event-input-grid">${birthdayFlagField("birthday-enabled", "开启生日祝福", settings.enabled)}${birthdayFlagField("birthday-preview-enabled", "前一天预告", settings.preview_enabled)}${birthdayFlagField("birthday-backfill", "当天补发", settings.same_day_backfill)}</div>
    <div class="event-input-grid">${birthdayFlagField("birthday-tips-enabled", "允许随礼", settings.tips_enabled)}${birthdayFlagField("birthday-anniversary-enabled", "入职周年", settings.anniversary_enabled)}</div>
    <div class="event-input-grid"><label>祝福时刻（逗号分隔，最多 10 个，如 09:00,12:00,17:00）<input id="birthday-greet-times" type="text" value="${escapeHtml((settings.greet_times || []).join(","))}"></label><label>预告时刻<input id="birthday-preview-time" type="time" value="${escapeHtml(settings.preview_time)}"></label></div>
    <div class="event-input-grid">${birthdayNumberField("birthday-gift", "生日礼金", settings.gift_amount, 0, 999)}${birthdayNumberField("birthday-free-tickets", "免单注数", settings.lottery_free_tickets, 0, 20)}${birthdayNumberField("birthday-discount", "商店折扣(%)", settings.shop_discount_percent, 1, 100)}</div>
    <div class="event-input-grid">${birthdayNumberField("birthday-checkin", "打卡倍率", settings.checkin_multiplier, 1, 10)}${birthdayNumberField("birthday-bonus", "事件奖励加成(%)", settings.event_reward_bonus_percent, 0, 500)}${birthdayNumberField("birthday-tip-max", "随礼单次上限", settings.tip_max_amount, 1, 999)}${birthdayNumberField("birthday-tip-window", "随礼窗口(分钟，0=到24:00)", settings.tip_window_minutes, 0, 1440)}</div>
    <div class="event-input-grid"><label>祝福语（可用 {寿星}）<textarea id="birthday-greet-template" rows="2">${escapeHtml(settings.greet_template)}</textarea></label><label>预告文案<textarea id="birthday-preview-template" rows="2">${escapeHtml(settings.preview_template)}</textarea></label><label>随礼汇总<textarea id="birthday-tips-template" rows="2">${escapeHtml(settings.tips_summary_template)}</textarea></label></div>`;
  const cards = [
    ruleStatusCard("祝福状态", settings.enabled ? "已启用" : "已停用", "全公司统一生日礼金与特权"),
    ruleStatusCard("祝福时刻", (settings.greet_times || []).join(" / ") || "未配置", settings.preview_enabled ? `前一天 ${settings.preview_time} 预告` : "前一天预告已停用"),
    ruleStatusCard("生日礼金", `${settings.gift_amount} 摸鱼币`, `打卡 ${settings.checkin_multiplier} 倍 · 商店 ${settings.shop_discount_percent}%`),
    ruleStatusCard("今日寿星", `${members.filter((member) => member.is_today).length} 人`, `已登记生日 ${members.filter((member) => member.month !== null).length} 人`),
    ruleStatusCard("生日特权", `免单 ${settings.lottery_free_tickets} 注`, `事件奖励加成 ${settings.event_reward_bonus_percent}%`),
    ruleStatusCard("生日随礼", settings.tips_enabled ? "已开启" : "已关闭", `单次上限 ${settings.tip_max_amount} 币 · ${settings.tip_window_minutes === 0 ? "窗口至当天 24:00" : `窗口 ${settings.tip_window_minutes} 分钟`}`),
  ].join("");
  panel.innerHTML = `
    ${ruleOverview("birthday", "生日祝福", "查看祝福状态、生日特权和生日名单；详细参数通过编辑规则设置。", cards)}
    <div class="panel-heading"><div><h2>群开关</h2><p class="muted">只有开着的群才收生日公告与预告；礼金、特权与随礼记录始终全公司一份。</p></div></div>
    <div class="event-input-grid">${groupSwitches}</div>
    <div class="panel-heading"><div><h2>生日名单</h2><p class="muted">试跑只渲染文案，不发钱、不公告；补发会真发礼金并公告。</p></div></div>
    <div class="table-scroll" role="region" aria-label="生日名单" tabindex="0"><table class="data-table"><thead><tr><th>姓名</th><th>工号</th><th>生日</th><th>可见性</th><th>操作</th></tr></thead><tbody>${rows}</tbody></table></div>
    <pre id="birthday-preview-output" class="muted"></pre>`;
  mountRuleEditor("birthday", "生日祝福", "新安装默认开启。升级时会开启已关闭的总开关和群开关，之后可在后台调整。随礼窗口填 0 表示一直有效到当天 24:00。", fields, saveBirthdaySettings, "保存生日设置");
  for (const button of panel.querySelectorAll("[data-birthday-dry]")) {
    button.addEventListener("click", () => previewBirthdayGreeting(button.dataset.birthdayDry, true));
  }
  for (const button of panel.querySelectorAll("[data-birthday-greet]")) {
    button.addEventListener("click", () => previewBirthdayGreeting(button.dataset.birthdayGreet, false));
  }
  for (const toggle of panel.querySelectorAll("[data-birthday-group]")) {
    toggle.addEventListener("change", () => toggleGroupBirthday(toggle.dataset.birthdayGroup, toggle.checked));
  }
}

async function saveBirthdaySettings() {
  const button = document.querySelector("#birthday-save");
  const payload = {
    enabled: document.querySelector("#birthday-enabled").checked,
    preview_enabled: document.querySelector("#birthday-preview-enabled").checked,
    same_day_backfill: document.querySelector("#birthday-backfill").checked,
    tips_enabled: document.querySelector("#birthday-tips-enabled").checked,
    anniversary_enabled: document.querySelector("#birthday-anniversary-enabled").checked,
    greet_times: document.querySelector("#birthday-greet-times").value.split(",").map((s) => s.trim()).filter(Boolean),
    preview_time: document.querySelector("#birthday-preview-time").value,
    gift_amount: Number(document.querySelector("#birthday-gift").value),
    lottery_free_tickets: Number(document.querySelector("#birthday-free-tickets").value),
    shop_discount_percent: Number(document.querySelector("#birthday-discount").value),
    checkin_multiplier: Number(document.querySelector("#birthday-checkin").value),
    event_reward_bonus_percent: Number(document.querySelector("#birthday-bonus").value),
    tip_max_amount: Number(document.querySelector("#birthday-tip-max").value),
    tip_window_minutes: Number(document.querySelector("#birthday-tip-window").value),
    edit_limit_per_year: birthdaySettings ? birthdaySettings.edit_limit_per_year : 1,
    greet_template: document.querySelector("#birthday-greet-template").value,
    preview_template: document.querySelector("#birthday-preview-template").value,
    tips_summary_template: document.querySelector("#birthday-tips-template").value,
  };
  try {
    await runMutation(button, "保存中…", async () => {
      birthdaySettings = await requestGame("/api/game/birthday/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
      configurationVersion = birthdaySettings.version;
      renderBirthdayPanel(birthdaySettings, birthdayMembers, birthdayGroups);
    });
    setResult("生日设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
}

async function previewBirthdayGreeting(platformId, dryRun) {
  const output = document.querySelector("#birthday-preview-output");
  if (!dryRun && !window.confirm("真的给这位员工补发生日祝福吗？会发礼金并公告。")) return;
  try {
    const result = await requestGame("/api/game/birthday/greet", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({platform_id: platformId, dry_run: dryRun, now: new Date().toISOString()}),
    });
    if (output) output.textContent = result.text;
    setResult(dryRun ? "试跑完成（未发送）" : "已补发生日祝福", "success");
  } catch (error) {
    setResult(`操作失败（${error.message}）`, "error");
  }
}

async function toggleGroupBirthday(groupId, enabled) {
  try {
    await requestGame(`/api/game/birthday/groups/${groupId}`, {
      method: "PATCH",
      headers: {"Content-Type": "application/json", ...configurationHeaders()},
      body: JSON.stringify({birthdays_enabled: enabled, now: new Date().toISOString()}),
    });
    const group = birthdayGroups.find((item) => item.id === groupId);
    if (group) group.birthdays_enabled = enabled;
    setResult(enabled ? "该群已开启生日祝福" : "该群已关闭生日祝福", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
}

let disciplineFineSettings = null;
let disciplineFinePage = 1;

async function loadDepartmentAllowances() {
  const [settings, groups] = await Promise.all([
    requestGame("/api/game/department-allowances/settings"),
    requestGame("/api/group-chats", {cache: "no-store"}),
  ]);
  configurationVersion = groups.version;
  renderDepartmentAllowancePanel(settings);
}

function renderDepartmentAllowancePanel(settings) {
  const panel = document.querySelector("#department-allowance-panel");
  if (!panel) return;
  panel.innerHTML = `
    <div class="panel-heading"><div><h2>部门津贴参数</h2><p class="muted">各津贴的单次面额、触发参数与每人每日封顶；封顶台账为全部津贴与风纪执法抽成共享。发放对象仍按「职位与部门」里的部门津贴绑定生效。</p></div><div class="command-actions"><button id="department-allowance-save" class="primary" type="button">保存津贴设置</button></div></div>
    <div class="panel-heading"><div><h2>单次面额</h2></div></div>
    <div class="event-input-grid">
      ${birthdayNumberField("allowance-checkin", "打卡奖励", settings.checkin_amount, 0, 999)}
      ${birthdayNumberField("allowance-event", "演出奖励", settings.event_amount, 0, 999)}
      ${birthdayNumberField("allowance-game-host", "开局奖励", settings.game_host_amount, 0, 999)}
      ${birthdayNumberField("allowance-game-play", "游戏参与奖励", settings.game_play_amount, 0, 999)}
      ${birthdayNumberField("allowance-submission", "投稿奖励", settings.submission_amount, 0, 999)}
      ${birthdayNumberField("allowance-chat", "水群掉落金额", settings.chat_drop_amount, 0, 999)}
      ${birthdayNumberField("allowance-referral", "拉新奖励", settings.referral_amount, 0, 999)}
    </div>
    <div class="panel-heading"><div><h2>触发参数与封顶</h2></div></div>
    <div class="event-input-grid">
      ${birthdayNumberField("allowance-game-step", "游戏参与有效轮次步长（每 N 轮发一次）", settings.game_play_step, 1, 999)}
      ${birthdayNumberField("allowance-chat-percent", "水群掉落概率(%)", settings.chat_drop_percent, 0, 100)}
      ${birthdayNumberField("allowance-chat-cooldown", "水群掉落冷却（秒，0=不冷却）", settings.chat_drop_cooldown_seconds, 0, 86400)}
      ${birthdayNumberField("allowance-daily-cap", "每人每日津贴封顶", settings.daily_cap, 1, 9999)}
    </div>`;
  document.querySelector("#department-allowance-save").addEventListener("click", saveDepartmentAllowanceSettings);
}

async function saveDepartmentAllowanceSettings() {
  const button = document.querySelector("#department-allowance-save");
  const payload = {
    checkin_amount: Number(document.querySelector("#allowance-checkin").value),
    event_amount: Number(document.querySelector("#allowance-event").value),
    game_host_amount: Number(document.querySelector("#allowance-game-host").value),
    game_play_amount: Number(document.querySelector("#allowance-game-play").value),
    game_play_step: Number(document.querySelector("#allowance-game-step").value),
    submission_amount: Number(document.querySelector("#allowance-submission").value),
    chat_drop_percent: Number(document.querySelector("#allowance-chat-percent").value),
    chat_drop_amount: Number(document.querySelector("#allowance-chat").value),
    chat_drop_cooldown_seconds: Number(document.querySelector("#allowance-chat-cooldown").value),
    referral_amount: Number(document.querySelector("#allowance-referral").value),
    daily_cap: Number(document.querySelector("#allowance-daily-cap").value),
  };
  try {
    await runMutation(button, "保存中…", async () => {
      await requestGame("/api/game/department-allowances/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
    });
    setResult("部门津贴设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
}

async function loadLiarDiceSettings() {
  const [settings, groups] = await Promise.all([
    requestGame("/api/game/liar-dice/settings"),
    requestGame("/api/group-chats", {cache: "no-store"}),
    loadCurrentGameplay(),
  ]);
  configurationVersion = groups.version;
  renderLiarDiceSettingsPanel(settings);
}

function renderLiarDiceSettingsPanel(settings) {
  const panel = document.querySelector("#liar-dice-panel");
  if (!panel) return;
  panel.innerHTML = ruleOverview("liar-dice", "大话骰子", "关闭后禁止新建对局，已有对局可继续；详细参数通过编辑规则设置。", [
    ruleStatusCard("开启状态", settings.enabled === false ? "已关闭" : "已开启", "开局同时受群聊玩法开关控制"),
    ruleStatusCard("开局人数", `至少 ${settings.min_players ?? 2} 人`, "开始对局时校验报名人数"),
    ruleStatusCard("回合时限", `${settings.turn_seconds} 秒`, "每回合的操作超时时间"),
  ].join(""));
  const fields = `
    <div class="event-input-grid">
      ${birthdayFlagField("liar-dice-enabled", "开启大话骰子", settings.enabled !== false)}
      ${birthdayNumberField("liar-dice-min-players", "最少开局人数", settings.min_players ?? 2, 2, 10)}
      ${birthdayNumberField("liar-dice-turn-seconds", "回合超时秒数", settings.turn_seconds, 30, 600)}
    </div>`;
  mountRuleEditor("liar-dice", "大话骰子", "开关控制新建对局，人数在开始时校验，时限从下一次行动起生效。", fields, saveLiarDiceSettings);
}

async function saveLiarDiceSettings() {
  const button = document.querySelector("#liar-dice-save");
  const payload = {
    turn_seconds: Number(document.querySelector("#liar-dice-turn-seconds").value),
    enabled: document.querySelector("#liar-dice-enabled").checked,
    min_players: Number(document.querySelector("#liar-dice-min-players").value),
  };
  try {
    await runMutation(button, "保存中…", async () => {
      const settings = await requestGame("/api/game/liar-dice/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
      configurationVersion = settings.version ?? configurationVersion;
      renderLiarDiceSettingsPanel(settings);
      gameplayVersion = settings.version ?? gameplayVersion;
    });
    setResult("大话骰子设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
}

async function loadTruthTradeSettings() {
  const [settings, groups] = await Promise.all([
    requestGame("/api/game/truth-trade/settings"),
    requestGame("/api/group-chats", {cache: "no-store"}),
    loadCurrentGameplay(),
  ]);
  configurationVersion = groups.version;
  renderTruthTradeSettingsPanel(settings);
}

function renderTruthTradeSettingsPanel(settings) {
  const panel = document.querySelector("#truth-trade-panel");
  if (!panel) return;
  panel.innerHTML = ruleOverview("truth-trade", "真心换真心", "关闭后禁止新建对局，已有对局可继续；详细参数通过编辑规则设置。", [
    ruleStatusCard("开启状态", settings.enabled === false ? "已关闭" : "已开启", "开局同时受群聊玩法开关控制"),
    ruleStatusCard("提问时限", `${settings.question_timeout_seconds} 秒`, "保存后的时限从下一次提问起生效"),
    ruleStatusCard("回答时限", `${settings.answer_timeout_seconds} 秒`, "保存后的时限从下一次回答阶段起生效"),
    ruleStatusCard("开局人数", `至少 ${settings.min_players} 人`, "开始及继续下一轮时校验人数"),
  ].join(""));
  const fields = `
    <div class="event-input-grid">
      ${birthdayFlagField("truth-trade-enabled", "开启真心换真心", settings.enabled !== false)}
      ${birthdayNumberField("truth-trade-question-seconds", "提问超时秒数", settings.question_timeout_seconds, 30, 3600)}
      ${birthdayNumberField("truth-trade-answer-seconds", "回答超时秒数", settings.answer_timeout_seconds, 30, 3600)}
      ${birthdayNumberField("truth-trade-min-players", "最少开局人数", settings.min_players, 2, 10)}
    </div>`;
  mountRuleEditor("truth-trade", "真心换真心", "开关控制新建对局，人数在开始及继续时校验，时限从下一次提问或回答起生效。", fields, saveTruthTradeSettings);
}

async function saveTruthTradeSettings() {
  const button = document.querySelector("#truth-trade-save");
  const payload = {
    question_timeout_seconds: Number(document.querySelector("#truth-trade-question-seconds").value),
    answer_timeout_seconds: Number(document.querySelector("#truth-trade-answer-seconds").value),
    min_players: Number(document.querySelector("#truth-trade-min-players").value),
    enabled: document.querySelector("#truth-trade-enabled").checked,
  };
  try {
    await runMutation(button, "保存中…", async () => {
      const settings = await requestGame("/api/game/truth-trade/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
      configurationVersion = settings.version ?? configurationVersion;
      renderTruthTradeSettingsPanel(settings);
      gameplayVersion = settings.version ?? gameplayVersion;
    });
    setResult("真心换真心设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
}

let estrusRanks = [];

async function loadEstrusSettings() {
  const [settings, groups, ranks] = await Promise.all([
    requestGame("/api/game/estrus/settings"),
    requestGame("/api/group-chats", {cache: "no-store"}),
    requestGame("/api/game/ranks"),
  ]);
  configurationVersion = groups.version;
  estrusRanks = ranks;
  renderEstrusSettingsPanel(settings, ranks);
}

function renderEstrusSettingsPanel(settings, ranks) {
  const panel = document.querySelector("#estrus-panel");
  if (!panel) return;
  const defaultQuotas = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 9: 9, 10: 10};
  const quotaInputs = (ranks || []).map((rank) => {
    const quota = settings.chopper_rank_quotas?.[String(rank.id)]
      ?? (rank.sort_order >= 11 ? 20 : defaultQuotas[rank.sort_order] ?? 20);
    return `<label>${escapeHtml(rank.level_label)} ${escapeHtml(rank.name)}<input data-estrus-quota="${rank.id}" type="number" min="0" max="999" value="${quota}"></label>`;
  }).join("");
  panel.innerHTML = ruleOverview("estrus", "凿与发情值", "查看玩法开关、额度和摸鱼币模式；详细概率通过编辑规则设置。", [
    ruleStatusCard("玩法状态", settings.enabled ? "已启用" : "已停用", settings.combo_chop_enabled ? "允许连续凿" : "连续凿已关闭"),
    ruleStatusCard("冷却与被凿上限", `${settings.chop_cooldown_seconds} 秒冷却`, settings.target_daily_limit ? `每人每日被凿最多 ${settings.target_daily_limit} 次（按群）` : "每人每日被凿次数不限"),
    ruleStatusCard("发情值阈值", settings.climax_threshold, `G 点概率 ${settings.g_spot_percent}% · 发情值加成 ${settings.g_spot_heat_bonus}`),
    ruleStatusCard("被凿者获得摸鱼币", settings.target_fixed_coins != null ? `固定 ${settings.target_fixed_coins} 币` : "随机 0 / 1 / 2 币", settings.target_fixed_coins != null ? "每次获得固定金额，随机概率不参与计算" : `三档概率 ${settings.coin_p0}% / ${settings.coin_p1}% / ${settings.coin_p2}%`),
    ruleStatusCard("凿者扣除摸鱼币", settings.chopper_fixed_coins != null ? `固定 ${settings.chopper_fixed_coins} 币` : "随机 0 / 1 / 2 币", settings.chopper_fixed_coins != null ? "每次扣除固定金额，随机概率不参与计算" : settings.coins_linked && settings.target_fixed_coins == null ? `关联使用被凿者概率 ${settings.coin_p0}% / ${settings.coin_p1}% / ${settings.coin_p2}%` : `三档概率 ${settings.chopper_coin_p0}% / ${settings.chopper_coin_p1}% / ${settings.chopper_coin_p2}%`),
    ruleStatusCard("扣币与发币", settings.chopper_fixed_coins != null || settings.target_fixed_coins != null ? "固定金额优先" : settings.coins_linked ? "关联抽样" : "独立抽样", "任一方启用固定金额时，另一方按自己的配置结算"),
  ].join(""));
  const fields = `
    <div class="panel-heading"><div><h2>总开关与限制</h2></div></div>
    <div class="event-input-grid">
      <label style="display:flex;align-items:center;gap:8px;"><input id="estrus-enabled" type="checkbox" ${settings.enabled ? "checked" : ""}> 启用凿与发情值玩法</label>
      <label style="display:flex;align-items:center;gap:8px;"><input id="estrus-combo" type="checkbox" ${settings.combo_chop_enabled ? "checked" : ""}> 允许连续凿（/凿 名字 次数 或引用后 /凿 次数）</label>
      ${birthdayNumberField("estrus-threshold", "高潮阈值（发情值满多少触发）", settings.climax_threshold, 10, 1000)}
      ${birthdayNumberField("estrus-cooldown", "凿者冷却（秒，0=无限制）", settings.chop_cooldown_seconds, 0, 86400)}
      ${birthdayNumberField("estrus-target-daily-limit", "每人每日被凿上限（按群，0=不限）", settings.target_daily_limit, 0, 999)}
    </div>
    <div class="panel-heading"><div><h2>职级每日凿人次数</h2><p class="muted">默认 LV1 一次、每升一级多一次，董事会 20 次；此处可按职级覆盖，0 表示该职级不能凿。</p></div></div>
    <div class="event-input-grid">${quotaInputs}</div>
    <div class="panel-heading"><div><h2>G 点（发情值大奖）</h2></div></div>
    <div class="event-input-grid">
      ${birthdayNumberField("estrus-g-spot-percent", "凿中G点概率(%)", settings.g_spot_percent, 0, 100)}
      ${birthdayNumberField("estrus-g-spot-bonus", "G点发情值加成", settings.g_spot_heat_bonus, 0, 1000)}
    </div>
    <div class="panel-heading"><div><h2>发情值增量与概率</h2></div></div>
    <div class="event-input-grid">
      ${birthdayNumberField("estrus-heat-v0", "第一档发情值增量", settings.heat_value_0 ?? 0, 0, 1000)}
      ${birthdayNumberField("estrus-heat-p0", "第一档概率(%)", settings.heat_p0, 0, 100)}
      ${birthdayNumberField("estrus-heat-v1", "第二档发情值增量", settings.heat_value_1 ?? 5, 0, 1000)}
      ${birthdayNumberField("estrus-heat-p1", "第二档概率(%)", settings.heat_p1, 0, 100)}
      ${birthdayNumberField("estrus-heat-v2", "第三档发情值增量", settings.heat_value_2 ?? 10, 0, 1000)}
      ${birthdayNumberField("estrus-heat-p2", "第三档概率(%)", settings.heat_p2, 0, 100)}
    </div>
    <div class="panel-heading"><div><h2>被凿者获得摸鱼币概率（0/1/2）</h2></div></div>
    <div class="event-input-grid">
      <label style="display:flex;align-items:center;gap:8px;"><input id="estrus-target-fixed" type="checkbox" ${settings.target_fixed_coins != null ? "checked" : ""}> 固定金额</label>
      ${birthdayNumberField("estrus-target-fixed-coins", "每次被凿固定获得（币）", settings.target_fixed_coins ?? 0, 0, 99999)}
      ${birthdayNumberField("estrus-coin-p0", "摸鱼币 0 概率(%)", settings.coin_p0, 0, 100)}
      ${birthdayNumberField("estrus-coin-p1", "摸鱼币 1 概率(%)", settings.coin_p1, 0, 100)}
      ${birthdayNumberField("estrus-coin-p2", "摸鱼币 2 概率(%)", settings.coin_p2, 0, 100)}
    </div>
    <div class="panel-heading"><div><h2>凿者扣除摸鱼币概率（0/1/2）</h2><p>默认随机且关联。双方随机时可关联抽样；任一方启用固定金额后，固定金额优先，另一方按自己的配置结算。</p></div></div>
    <div class="event-input-grid">
      <label style="display:flex;align-items:center;gap:8px;"><input id="estrus-coins-linked" type="checkbox" ${settings.coins_linked ? "checked" : ""}> 扣币与发币关联</label>
      <label style="display:flex;align-items:center;gap:8px;"><input id="estrus-chopper-fixed" type="checkbox" ${settings.chopper_fixed_coins != null ? "checked" : ""}> 固定金额</label>
      ${birthdayNumberField("estrus-chopper-fixed-coins", "每次凿固定扣除（币）", settings.chopper_fixed_coins ?? 0, 0, 99999)}
      ${birthdayNumberField("estrus-chopper-coin-p0", "凿者扣 0 币概率(%)", settings.chopper_coin_p0, 0, 100)}
      ${birthdayNumberField("estrus-chopper-coin-p1", "凿者扣 1 币概率(%)", settings.chopper_coin_p1, 0, 100)}
      ${birthdayNumberField("estrus-chopper-coin-p2", "凿者扣 2 币概率(%)", settings.chopper_coin_p2, 0, 100)}
    </div>`;
  const modal = mountRuleEditor("estrus", "凿与发情值", "/凿 玩法的开关、概率与限制；概率三档之和必须等于 100。", fields, saveEstrusSettings);
  const linkedCheckbox = document.querySelector("#estrus-coins-linked");
  const targetFixedCheckbox = document.querySelector("#estrus-target-fixed");
  const chopperFixedCheckbox = document.querySelector("#estrus-chopper-fixed");
  const updateCoinInputs = () => {
    const targetFixed = targetFixedCheckbox.checked;
    const chopperFixed = chopperFixedCheckbox.checked;
    const linkedRandom = linkedCheckbox.checked && !targetFixed && !chopperFixed;
    linkedCheckbox.disabled = targetFixed || chopperFixed;
    document.querySelector("#estrus-target-fixed-coins").disabled = !targetFixed;
    document.querySelector("#estrus-chopper-fixed-coins").disabled = !chopperFixed;
    for (const probability of [0, 1, 2]) {
      document.querySelector(`#estrus-coin-p${probability}`).disabled = targetFixed;
      document.querySelector(`#estrus-chopper-coin-p${probability}`).disabled = chopperFixed || linkedRandom;
    }
  };
  linkedCheckbox.addEventListener("change", updateCoinInputs);
  targetFixedCheckbox.addEventListener("change", updateCoinInputs);
  chopperFixedCheckbox.addEventListener("change", updateCoinInputs);
  modal.addEventListener("rule-editor-open", updateCoinInputs);
  updateCoinInputs();
}

async function saveEstrusSettings() {
  const button = document.querySelector("#estrus-save");
  const rankQuotas = {};
  for (const input of document.querySelectorAll("[data-estrus-quota]")) {
    rankQuotas[input.dataset.estrusQuota] = Number(input.value);
  }
  const payload = {
    enabled: document.querySelector("#estrus-enabled").checked,
    climax_threshold: Number(document.querySelector("#estrus-threshold").value),
    heat_p0: Number(document.querySelector("#estrus-heat-p0").value),
    heat_p1: Number(document.querySelector("#estrus-heat-p1").value),
    heat_p2: Number(document.querySelector("#estrus-heat-p2").value),
    heat_value_0: Number(document.querySelector("#estrus-heat-v0").value),
    heat_value_1: Number(document.querySelector("#estrus-heat-v1").value),
    heat_value_2: Number(document.querySelector("#estrus-heat-v2").value),
    coin_p0: Number(document.querySelector("#estrus-coin-p0").value),
    coin_p1: Number(document.querySelector("#estrus-coin-p1").value),
    coin_p2: Number(document.querySelector("#estrus-coin-p2").value),
    chop_cooldown_seconds: Number(document.querySelector("#estrus-cooldown").value),
    chopper_rank_quotas: rankQuotas,
    combo_chop_enabled: document.querySelector("#estrus-combo").checked,
    g_spot_percent: Number(document.querySelector("#estrus-g-spot-percent").value),
    g_spot_heat_bonus: Number(document.querySelector("#estrus-g-spot-bonus").value),
    chopper_coin_p0: Number(document.querySelector("#estrus-chopper-coin-p0").value),
    chopper_coin_p1: Number(document.querySelector("#estrus-chopper-coin-p1").value),
    chopper_coin_p2: Number(document.querySelector("#estrus-chopper-coin-p2").value),
    coins_linked: document.querySelector("#estrus-coins-linked").checked,
    target_daily_limit: Number(document.querySelector("#estrus-target-daily-limit").value),
    chopper_fixed_coins: document.querySelector("#estrus-chopper-fixed").checked
      ? Number(document.querySelector("#estrus-chopper-fixed-coins").value) : null,
    target_fixed_coins: document.querySelector("#estrus-target-fixed").checked
      ? Number(document.querySelector("#estrus-target-fixed-coins").value) : null,
  };
  try {
    await runMutation(button, "保存中…", async () => {
      const settings = await requestGame("/api/game/estrus/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
      configurationVersion = settings.version ?? configurationVersion;
      renderEstrusSettingsPanel(settings, estrusRanks);
    });
    setResult("凿与发情值设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
}

async function loadDisciplineFine(page = disciplineFinePage) {
  const [settings, ranks, records, groups] = await Promise.all([
    requestGame("/api/game/discipline-fine/settings"),
    requestGame("/api/game/ranks"),
    requestGame(`/api/game/discipline-fine/records?page=${page}&page_size=${pageSizeFor("discipline-fine")}`),
    requestGame("/api/group-chats", {cache: "no-store"}),
  ]);
  disciplineFineSettings = settings;
  disciplineFinePage = records.page;
  configurationVersion = groups.version;
  renderDisciplineFinePanel(settings, ranks, records);
}

function renderDisciplineFinePanel(settings, ranks, records) {
  const panel = document.querySelector("#discipline-fine-panel");
  if (!panel) return;
  const defaultQuotas = {1: 0, 2: 1, 3: 2, 4: 3, 5: 3, 6: 5, 7: 5, 8: 8, 9: 8, 10: 10, 11: 20};
  const quotaInputs = ranks.map((rank) => {
    const quota = settings.rank_quotas[String(rank.id)] ?? defaultQuotas[rank.sort_order] ?? 0;
    return `<label>${escapeHtml(rank.level_label)} ${escapeHtml(rank.name)}<input data-fine-quota="${rank.id}" type="number" min="0" max="999" value="${quota}"></label>`;
  }).join("");
  const recordRows = records.items.map((record) => {
    const action = record.revoked_at
      ? "已撤销"
      : `<button class="danger-button" data-fine-revoke="${record.id}" type="button">撤销</button>`;
    const reason = escapeHtml(record.reason || "未填写理由") + (record.via_reply ? "（引用）" : "");
    return `<tr><td>${formatHeartbeat(record.created_at)}</td><td>${escapeHtml(record.group_name || "—")}</td><td>${escapeHtml(record.issuer_display_name)}</td><td>${escapeHtml(record.target_display_name)}</td><td>${record.amount}</td><td>${record.kickback}</td><td>${reason}</td><td>${action}</td></tr>`;
  }).join("") || '<tr><td colspan="8" class="muted">还没有罚款记录。</td></tr>';
  panel.innerHTML = `
    <div class="panel-heading"><div><h2>风纪罚款</h2><p class="muted">罚款即销毁，余额不足扣到 0；执法者抽成计入每人每日 5 币津贴封顶。执法部门在「职位与部门」的部门津贴下拉里选"风纪执法"绑定；职级配额为 0 表示该职级不能罚款。</p></div><div class="command-actions"><button id="discipline-fine-save" class="primary" type="button">保存罚款设置</button></div></div>
    <div class="event-input-grid">
      <label><input id="discipline-fine-enabled" type="checkbox"${settings.enabled ? " checked" : ""}>开启风纪罚款</label>
    </div>
    <div class="event-input-grid">
      ${birthdayNumberField("discipline-fine-amount", "单次罚款(摸鱼币)", settings.amount, 1, 999)}
      ${birthdayNumberField("discipline-fine-kickback", "执法抽成(%)", settings.kickback_percent, 0, 100)}
      ${birthdayNumberField("discipline-fine-cooldown", "同人冷却(分钟)", settings.cooldown_minutes, 0, 1440)}
      ${birthdayNumberField("discipline-fine-target-limit", "被罚人每日上限(0=不限)", settings.target_daily_limit, 0, 999)}
    </div>
    <div class="panel-heading"><div><h2>职级每日罚款次数</h2></div></div>
    <div class="event-input-grid">${quotaInputs}</div>
    <div class="panel-heading"><div><h2>罚款记录</h2><p class="muted">撤销会全额退还实扣摸鱼币，不追回执法者已得抽成。</p></div></div>
    <div class="table-scroll" role="region" aria-label="罚款记录" tabindex="0"><table class="data-table"><thead><tr><th>时间</th><th>群聊</th><th>执法者</th><th>被罚人</th><th>实扣</th><th>抽成</th><th>理由</th><th>操作</th></tr></thead><tbody>${recordRows}</tbody></table></div>
    <div id="discipline-fine-pagination"></div>`;
  renderPagination(document.querySelector("#discipline-fine-pagination"), records, "条记录", (page) => loadDisciplineFine(page));
  document.querySelector("#discipline-fine-save").addEventListener("click", saveDisciplineFineSettings);
  for (const button of panel.querySelectorAll("[data-fine-revoke]")) {
    button.addEventListener("click", () => revokeDisciplineFine(button.dataset.fineRevoke));
  }
}

async function saveDisciplineFineSettings() {
  const button = document.querySelector("#discipline-fine-save");
  const rankQuotas = {};
  for (const input of document.querySelectorAll("[data-fine-quota]")) {
    rankQuotas[input.dataset.fineQuota] = Number(input.value);
  }
  const payload = {
    enabled: document.querySelector("#discipline-fine-enabled").checked,
    amount: Number(document.querySelector("#discipline-fine-amount").value),
    kickback_percent: Number(document.querySelector("#discipline-fine-kickback").value),
    rank_quotas: rankQuotas,
    cooldown_minutes: Number(document.querySelector("#discipline-fine-cooldown").value),
    target_daily_limit: Number(document.querySelector("#discipline-fine-target-limit").value),
  };
  try {
    await runMutation(button, "保存中…", async () => {
      disciplineFineSettings = await requestGame("/api/game/discipline-fine/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
      configurationVersion = disciplineFineSettings.version;
    });
    setResult("风纪罚款设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
}

async function revokeDisciplineFine(recordId) {
  if (!window.confirm("撤销这条罚款吗？会全额退还实扣摸鱼币。")) return;
  try {
    await requestGame(`/api/game/discipline-fine/records/${recordId}/revoke`, {method: "POST"});
    setResult("罚款已撤销，款项已退还", "success");
    await loadDisciplineFine();
  } catch (error) {
    setResult(`撤销失败（${error.message}）`, "error");
  }
}

async function loadGameView(view) {
  setPageContext(view);
  showView(view);
  try {
    if (view === "newcomer") {
      const host = document.querySelector("#newcomer-admin-host");
      if (host.dataset.newcomerMounted !== "true") {
        const response = await fetch("/legacy/newcomer", {cache: "no-store"});
        if (!response.ok) throw new Error("新手任务页面加载失败");
        const page = new DOMParser().parseFromString(await response.text(), "text/html");
        const root = host.shadowRoot || host.attachShadow({mode: "open"});
        root.innerHTML = `<style>${page.querySelector("style").textContent}</style>${page.querySelector("main").outerHTML}`;
        const module = await import("/static/newcomer.js");
        await module.mountNewcomer(root);
        host.dataset.newcomerMounted = "true";
      }
      return;
    }
    if (view === "relationships") {
      const host = document.querySelector("#relationships-admin-host");
      const response = await fetch("/legacy/relationships", {cache: "no-store"});
      if (!response.ok) throw new Error("关系管理页面加载失败");
      const version = response.headers.get("X-Relationships-Version") || String(Date.now());
      if (host.dataset.relationshipsVersion !== version) {
        const page = new DOMParser().parseFromString(await response.text(), "text/html");
        const root = host.shadowRoot || host.attachShadow({mode: "open"});
        root.innerHTML = `<style>${page.querySelector("style").textContent}</style>${page.querySelector("main").outerHTML}`;
        const module = await import(`/static/relationships.js?v=${encodeURIComponent(version)}`);
        await module.mountRelationships(root);
        host.dataset.relationshipsVersion = version;
      }
      return;
    }
    if (view === "stocks") {
      const host = document.querySelector("#stocks-admin-host");
      const response = await fetch("/legacy/stocks", {cache: "no-store"});
      if (!response.ok) throw new Error("交易所页面加载失败，请重试");
      const version = response.headers.get("X-Stocks-Version") || String(Date.now());
      if (host.dataset.stocksVersion !== version) {
        const page = new DOMParser().parseFromString(await response.text(), "text/html");
        const root = host.shadowRoot || host.attachShadow({mode: "open"});
        root.innerHTML = `<style>${page.querySelector("style").textContent}</style>${page.querySelector("main").outerHTML}`;
        const module = await import(`/static/stocks.js?v=${encodeURIComponent(version)}`);
        await module.mountStocks(root.querySelector("main"));
        host.dataset.stocksVersion = version;
      }
      return;
    }
    if (view === "overview") return refresh();
    if (view === "operations-reports") return loadOperationsReport();
    if (view === "qq-bridge") return await loadQQBridge();
    if (view === "settings") {
      await Promise.all([loadSettings(), loadProfileSettings(), loadClubEconomySettings(), loadActivitySettings(), loadNumberBombSettings(), loadNeverHaveIEverSettings(), loadNeverHaveIEverHistory(), loadKingGameSettings(), loadRedPacketSettings()]);
      return;
    }
    if (view === "events") return loadRandomEvents();
    if (view === "hide-and-seek") return loadHideAndSeek();
    if (view === "workstation") return await loadWorkstationAdmin();
    if (view === "birthday") return loadBirthday();
    if (view === "discipline-fine") return loadDisciplineFine();
    if (view === "department-allowance") return loadDepartmentAllowances();
    if (view === "liar-dice") return loadLiarDiceSettings();
    if (view === "star-disk") {
      const {loadStarDisk} = await import("/static/star-disk.js");
      await Promise.all([loadStarDisk({requestGame, headers, responseError, downloadBlob: downloadShopBlob, setResult}), loadCurrentGameplay()]);
      return;
    }
    if (view === "truth-trade") return loadTruthTradeSettings();
    if (view === "estrus") return loadEstrusSettings();
    if (view === "honors") return loadHonors();
    if (view === "memory-assessment") return loadMemoryAssessment();
    if (view === "undercover") return loadUndercover();
    if (view === "blame-bomb") return loadBlameBomb();
    if (view === "texas-holdem") {
      await Promise.all([loadTexasHoldemSettings(), loadCurrentGameplay()]);
      return;
    }
    if (view === "dark-market") return loadDarkMarket();
    if (view === "company-lottery") return loadCompanyLottery();
    if (view === "performances") return loadPerformances();
    if (view === "ai-assistant") return loadAiAssistant();
    if (view === "mistrealm") return loadMistrealmChannel();
    if (view === "commands") {
      const commands = await requestGame("/api/game/commands");
      configurationVersion = commands[0]?.version ?? configurationVersion;
      commandDefinitions = commands;
      renderCommands(commandDefinitions);
      return;
    }
    if (view === "organization") return loadOrganization();
    if (view === "group-chats") return loadGroupChats();
    if (view === "employees") {
      return loadEmployees();
    }
    if (view === "shop") return loadShop();
    if (identity?.role !== "super_admin") throw new Error("仅超级管理员可管理账号");
    return loadAdministrators();
  } catch (error) {
    setResult(`数据读取失败（${error.message}）`, "error");
  }
}

function updateControls(state) {
  const isRequired = state === "auth_required";
  const isProgress = state === "auth_in_progress";
  const verificationRequired = isRequired || currentBotDeliveryState === "captcha_required";
  const hasLease = Boolean(loginLease);
  document.querySelector("#start-login").disabled = !verificationRequired || hasLease;
  document.querySelector("#open-login-console").disabled = !isProgress || !ownsLoginLease();
  document.querySelector("#finish-login").disabled = !isProgress || !ownsLoginLease();
  document.querySelector("#cancel-login").disabled = !hasLease;
  document.querySelector("#restart-browser").disabled = isProgress;
  document.querySelector("#step-required").classList.toggle("active", verificationRequired && !isProgress);
  document.querySelector("#step-console").classList.toggle("active", isProgress);
  document.querySelector("#step-finish").classList.toggle("active", state === "ready" && !verificationRequired);
  loginStep.textContent = isProgress ? "验证进行中" : verificationRequired ? "需要验证" : state === "ready" ? "已登录" : "等待开始";
  const listenerUnknown = typeof currentListeningDesired !== "boolean";
  document.querySelector("#start-listening").disabled = listenerUnknown || currentListeningDesired;
  document.querySelector("#pause-listening").disabled = listenerUnknown || !currentListeningDesired;
  if (!isProgress || !ownsLoginLease()) {
    consolePanel.hidden = true;
    consoleFrame.removeAttribute("src");
  }
}

function renderBotDeliveryStatus(status) {
  currentBotDeliveryState = status.bot_delivery_state || "unknown";
  const state = document.querySelector("#bot-delivery-state");
  const help = document.querySelector("#bot-delivery-help");
  if (currentBotDeliveryState === "ready") {
    state.textContent = "正常";
    state.dataset.state = "ready";
    help.textContent = "长消息优先由 Bot 完整发送。";
  } else if (currentBotDeliveryState === "captcha_required") {
    state.textContent = "需要验证";
    state.dataset.state = "auth_required";
    help.textContent = "Bot 接口被验证码拦截，已降级为主账号分段发送。";
  } else if (currentBotDeliveryState === "unconfigured") {
    state.textContent = "未配置";
    state.dataset.state = "unknown";
    help.textContent = "未配置 Bot Token，长消息由主账号分段发送。";
  } else {
    state.textContent = "待检测";
    state.dataset.state = "unknown";
    help.textContent = "下一条长消息将自动检测 Bot 通道。";
  }
}

function renderListenerStatus(status) {
  currentListening = typeof status.listening === "boolean" ? status.listening : null;
  currentListeningDesired = typeof status.listening_desired === "boolean" ? status.listening_desired : null;
  const badge = document.querySelector("#listener-state");
  const help = document.querySelector("#listener-help");
  let tone = "";
  if (currentListeningDesired === null) {
    badge.textContent = "状态未知";
    help.textContent = "等待 Worker 心跳。";
  } else if (!currentListeningDesired) {
    badge.textContent = "已暂停";
    help.textContent = "管理员已暂停读取群聊消息，重启后仍保持暂停。";
    tone = "warning";
  } else if (status.state === "ready" && currentListening) {
    badge.textContent = "监听中";
    help.textContent = "机器人正在读取并处理群聊消息。";
    tone = "success";
  } else {
    badge.textContent = "等待恢复";
    help.textContent = "监听已开启，将在浏览器恢复后自动继续。";
    tone = "warning";
  }
  if (tone) badge.dataset.tone = tone;
  else delete badge.dataset.tone;
}

function renderStatus(status) {
  currentState = status.state || "unknown";
  renderBotDeliveryStatus(status);
  stateElement.textContent = currentState.replaceAll("_", " ");
  stateElement.dataset.state = currentState;
  stateHelp.textContent = currentState === "auth_required" ? "登录已失效，请启动人工登录" : currentState === "auth_in_progress" ? "请在登录控制台完成验证" : currentState === "ready" ? "浏览器已就绪" : "等待 Worker 心跳";
  document.querySelector("#last-heartbeat").textContent = formatHeartbeat(status.last_heartbeat);
  const queue = status.queue_counts || {};
  document.querySelector("#queue-total").textContent = String(queue.inbound_accepted || 0);
  document.querySelector("#queue-counts").textContent = Object.entries(queue).map(([key, value]) => `${key}: ${value}`).join(" · ") || "队列为空";
  renderListenerStatus(status);
  updateControls(currentState);
}

function renderLoginLease() {
  const leaseElement = document.querySelector("#login-lease");
  if (!loginLease) {
    leaseElement.textContent = "当前没有人工登录操作。";
  } else {
    const seconds = Math.max(0, Math.ceil((new Date(loginLease.expires_at).getTime() - Date.now()) / 1000));
    leaseElement.textContent = `当前由 ${loginLease.operator_name} 操作，剩余 ${seconds} 秒。${ownsLoginLease() ? " 你可完成或终止本次登录。" : " 任何管理员均可终止本次登录。"}`;
  }
  updateControls(currentState);
  if (currentState === "auth_in_progress" && ownsLoginLease() && !consoleFrame.getAttribute("src")) void openConsole();
}

async function refreshLoginLease() {
  loginLease = await requestGame("/api/login/lease");
  renderLoginLease();
}

async function refresh() {
  if ((!token && !adminSession) || refreshLoading) return;
  refreshLoading = true;
  try {
    const response = await fetch("/api/status", {headers: headers()});
    if (response.status === 401) {
      clearAuthentication();
      loginError.textContent = "登录已失效，请重新登录。";
      return;
    }
    if (!response.ok) {
      setResult(`状态读取失败（${await responseError(response)}）`, "error");
      return;
    }
    renderStatus(await response.json());
    await Promise.all([refreshLoginLease(), loadCurrentGameplay()]);
  } catch (error) {
    setResult(`状态读取失败（${error.message}）`, "error");
  } finally {
    refreshLoading = false;
  }
}

async function submitAction(button) {
  const busyLabel = button.id === "start-login" ? "启动中…" : button.id === "restart-browser" ? "重启中…" : button.id === "start-listening" ? "开启中…" : button.id === "pause-listening" ? "暂停中…" : "提交中…";
  try {
    await runMutation(button, busyLabel, async () => {
      await requestGame(button.dataset.action, {method: "POST"});
      if (button.id === "start-login") {
        setResult("正在启动安全登录桌面…", "success");
        if (await waitForLoginDesktop()) await openConsole();
      } else {
        setResult("操作指令已发送，正在等待 Worker 响应。", "success");
        window.setTimeout(refresh, 800);
      }
    });
  } catch (error) {
    setResult(`操作失败（${error.message}）`, "error");
  } finally {
    updateControls(currentState);
  }
}

async function waitForLoginDesktop() {
  for (let attempt = 0; attempt < 24; attempt += 1) {
    await new Promise((resolve) => window.setTimeout(resolve, 500));
    await refresh();
    if (currentState === "auth_in_progress") return true;
    if (currentState !== "auth_required" && currentBotDeliveryState !== "captcha_required") break;
  }
  setResult("登录桌面启动超时，请刷新状态后重试。", "error");
  return false;
}

async function openConsole() {
  if (consoleLoading || consoleFrame.getAttribute("src")) return;
  consoleLoading = true;
  const button = document.querySelector("#open-login-console");
  try {
    await runMutation(button, "加载中…", async () => {
      const response = await fetch("/api/session", {method: "POST", headers: headers()});
      if (!response.ok) throw new Error(await responseError(response));
      consoleFrame.src = "/login-console";
      consolePanel.hidden = false;
      consolePanel.scrollIntoView({behavior: "smooth", block: "start"});
      setResult("登录桌面已就绪，请在下方完成验证。", "success");
    });
  } catch (error) {
    setResult(`登录控制台授权失败（${error.message}）`, "error");
  } finally {
    consoleLoading = false;
    updateControls(currentState);
  }
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  token = document.querySelector("#admin-token").value.trim();
  if (!token) return;
  adminSession = "";
  identity = {account_id: null, username: "超级管理员", role: "super_admin"};
  sessionStorage.setItem("dzmm-admin-token", token);
  sessionStorage.removeItem("dzmm-admin-session");
  sessionStorage.setItem("dzmm-admin-identity", JSON.stringify(identity));
  loginError.textContent = "";
  setAuthenticated(true);
  await refresh();
});

accountLoginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button[type=submit]");
  const values = Object.fromEntries(new FormData(event.currentTarget));
  try {
    await runMutation(button, "登录中…", async () => {
      const response = await fetch("/api/auth/login", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(values)});
      if (!response.ok) throw new Error(await responseError(response));
      const login = await response.json();
      token = "";
      adminSession = login.session_token;
      identity = {account_id: login.account_id, username: login.username, role: login.role};
      sessionStorage.removeItem("dzmm-admin-token");
      sessionStorage.setItem("dzmm-admin-session", adminSession);
      sessionStorage.setItem("dzmm-admin-identity", JSON.stringify(identity));
      loginError.textContent = "";
      setAuthenticated(true);
      await refresh();
    });
  } catch (error) {
    loginError.textContent = `登录失败：${error.message}`;
  }
});

document.querySelector("#logout").addEventListener("click", async () => {
  if (adminSession) await fetch("/api/auth/logout", {method: "POST", headers: headers()});
  clearAuthentication();
  loginForm.reset();
  accountLoginForm.reset();
});
document.querySelector("#refresh").addEventListener("click", async (event) => {
  await runMutation(event.currentTarget, "刷新中…", () => {
    if (!document.querySelector("#operations-reports-view").hidden) return loadOperationsReport();
    if (!document.querySelector("#qq-bridge-view").hidden) return loadQQBridge();
    if (!document.querySelector("#workstation-view").hidden) return workstationAttempt(loadWorkstationAdmin);
    return refresh();
  });
});
document.querySelector("#report-days").addEventListener("change", () => void loadOperationsReport());
document.querySelector("#report-group").addEventListener("change", () => void loadOperationsReport());
document.querySelector("#open-login-console").addEventListener("click", openConsole);
document.querySelector("#cancel-login").addEventListener("click", async (event) => {
  try {
    await runMutation(event.currentTarget, "终止中…", async () => {
      await requestGame("/api/login/cancel", {method: "POST"});
      consolePanel.hidden = true;
      consoleFrame.removeAttribute("src");
      await refresh();
    });
    setResult("人工登录已终止，浏览器将恢复常驻 Worker。", "success");
  } catch (error) {
    setResult(`终止失败（${error.message}）`, "error");
  }
});
document.querySelector("#edit-settings").addEventListener("click", () => void openSettingsModal());
document.querySelector("#refresh-platform-nicknames").addEventListener("click", async (event) => {
  try {
    const result = await runMutation(event.currentTarget, "已加入队列…", () => requestGame("/api/game/users/platform-nickname-refreshes", {method: "POST"}));
    setResult(`已将 ${result.queued} 位员工加入平台昵称同步队列。`, "success");
  } catch (error) {
    setResult(`同步平台昵称失败（${error.message}）`, "error");
  }
});
document.querySelector("#edit-profile-settings").addEventListener("click", () => void openProfileSettingsModal());
document.querySelector("#edit-activity-settings").addEventListener("click", () => void openActivitySettingsModal());
document.querySelector("#edit-number-bomb-settings").addEventListener("click", () => void openNumberBombSettingsModal());
document.querySelector("#edit-never-have-i-ever-settings").addEventListener("click", () => void openNeverHaveIEverSettingsModal());
document.querySelector("#edit-king-game-settings").addEventListener("click", () => void openKingGameSettingsModal());
document.querySelector("#refresh-never-have-i-ever-history").addEventListener("click", () => void loadNeverHaveIEverHistory());
document.querySelector("#edit-texas-holdem-settings").addEventListener("click", () => void openTexasHoldemSettingsModal());
document.querySelector("#club-economy-settings-card").addEventListener("click", (event) => {
  const button = event.target.closest("[data-edit-club-economy]");
  if (button) void openClubEconomySettingsModal(button.dataset.editClubEconomy);
});

document.querySelector("#edit-dark-market-settings").addEventListener("click", () => void openDarkMarketSettingsModal());
document.querySelector("#refresh-dark-market").addEventListener("click", (event) => void runMutation(event.currentTarget, "刷新中…", () => loadDarkMarketListings()));
document.querySelector("#dark-market-status-filter").addEventListener("change", () => void loadDarkMarketListings(1));
document.querySelector("#dark-market-page-size").addEventListener("change", () => void loadDarkMarketListings(1));
document.querySelector("#edit-company-lottery-settings").addEventListener("click", () => void openCompanyLotterySettingsModal());
document.querySelector("#refresh-company-lottery").addEventListener("click", (event) => void runMutation(event.currentTarget, "刷新中…", () => loadCompanyLotteryOverview()));
document.querySelector("#company-lottery-draw").addEventListener("click", async (event) => {
  if (!window.confirm("确认对全公司当前期次手动开奖？开奖后会立即向所有群发送公告并结算全员福利。")) return;
  try {
    await runMutation(event.currentTarget, "开奖中…", async () => {
      const result = await requestGame("/api/game/company-lottery/draw", {method: "POST"});
      await loadCompanyLotteryOverview();
      setResult(`第 ${result.round_number} 期已开奖：${result.answer}，中奖 ${result.winner_count} 人，实发 ${result.paid_total} 摸鱼币。`, "success");
    });
  } catch (error) {
    setResult(`开奖失败（${error.message}）`, "error");
  }
});
document.querySelector("#company-lottery-pool-deposit").addEventListener("click", async (event) => {
  const account = companyLotteryPoolAccount.value;
  const amount = Number(companyLotteryPoolAmount.value);
  if (!Number.isInteger(amount) || amount < 1 || amount > 1000000) {
    setResult("请填写 1–1000000 的整数金额", "error");
    return;
  }
  try {
    await runMutation(event.currentTarget, "注入中…", async () => {
      const result = await requestGame("/api/game/company-lottery/pool", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({account, amount}),
      });
      await loadCompanyLotteryOverview();
      setResult(`已注入 ${amount} 摸鱼币：奖池 ${result.pool_balance}，调节金 ${result.adjustment_balance}。`, "success");
    });
  } catch (error) {
    setResult(`注入失败（${error.message}）`, "error");
  }
});
document.querySelector("#edit-red-packet-settings").addEventListener("click", () => void openRedPacketSettingsModal());
document.querySelector("#edit-random-event-settings").addEventListener("click", async () => {
  try {
    await openRandomEventSettingsModal();
  } catch (error) {
    setResult(`加载随机事件规则失败（${error.message}）`, "error");
  }
});
document.querySelector("#create-random-event-scene").addEventListener("click", () => openRandomEventSceneModal());
document.querySelector("#edit-hide-and-seek-settings").addEventListener("click", () => void openHideAndSeekSettingsModal());
document.querySelector("#create-hide-and-seek-scene").addEventListener("click", () => openHideAndSeekSceneModal());
document.querySelector("#edit-memory-assessment-settings").addEventListener("click", () => void openMemoryAssessmentSettingsModal());
document.querySelector("#edit-undercover-settings").addEventListener("click", () => void openUndercoverSettingsModal());
document.querySelector("#edit-blame-bomb-settings").addEventListener("click", () => void openBlameBombSettingsModal());
document.querySelector("#create-blame-incident").addEventListener("click", () => openBlameIncidentModal());
document.querySelector("#edit-ai-assistant-settings").addEventListener("click", () => void openAiAssistantSettingsModal());
document.querySelector("#add-ai-knowledge-card").addEventListener("click", () => openAiKnowledgeCardModal());
document.querySelector("#create-department").addEventListener("click", () => openDepartmentModal());
document.querySelector("#add-today-random-event").addEventListener("click", async (event) => {
  try {
    await runMutation(event.currentTarget, "加载中…", openRandomEventAddModal);
  } catch (error) {
    setResult(`加载场景失败（${error.message}）`, "error");
  }
});
document.querySelector("#refresh-random-event-vote").addEventListener("click", async (event) => {
  try {
    await runMutation(event.currentTarget, "刷新中…", loadRandomEventVote);
  } catch (error) {
    setResult(`刷新投票失败（${error.message}）`, "error");
  }
});

document.addEventListener("click", async (event) => {
  const closeButton = event.target.closest("button[data-vote-close]");
  const cancelButton = event.target.closest("button[data-vote-cancel]");
  if (!closeButton && !cancelButton) return;
  try {
    if (cancelButton) {
      if (!window.confirm("确认作废本期投票？")) return;
      const payload = await requestGame("/api/game/random-events/vote/cancel", {method: "POST"});
      randomEventVote = payload.poll;
      renderRandomEventVote(randomEventVote);
      setResult("已作废本期投票", "ok");
      return;
    }
    const picking = closeButton.dataset.voteClose === "pick";
    let winnerPosition = null;
    if (picking) {
      winnerPosition = Number(document.querySelector("#random-event-vote-winner")?.value || 0);
      if (!winnerPosition) {
        setResult("请先填写要指定的候选序号", "error");
        return;
      }
      if (!window.confirm(`确认指定第 ${winnerPosition} 号当选？`)) return;
    } else if (!window.confirm("确认立刻截止本期投票？")) {
      return;
    }
    const payload = await requestGame("/api/game/random-events/vote/close", {
      method: "POST",
      body: JSON.stringify({winner_position: winnerPosition}),
    });
    randomEventVote = payload.poll;
    renderRandomEventVote(randomEventVote);
    setResult(picking ? `已指定第 ${winnerPosition} 号当选` : "已立刻截止", "ok");
  } catch (error) {
    setResult(`操作失败（${error.message}）`, "error");
  }
});
document.querySelector("#refresh-random-events").addEventListener("click", async (event) => {
  try {
    await runMutation(event.currentTarget, "刷新中…", loadRandomEvents);
  } catch (error) {
    setResult(`刷新失败（${error.message}）`, "error");
  }
});
document.querySelector("#refresh-random-event-history").addEventListener("click", async (event) => {
  try {
    await runMutation(event.currentTarget, "刷新中…", () => loadRandomEventHistory());
  } catch (error) {
    setResult(`刷新历史失败（${error.message}）`, "error");
  }
});
for (const selector of [
  "#random-event-history-status",
  "#random-event-history-group",
  "#random-event-history-start-date",
  "#random-event-history-end-date",
  "#random-event-history-page-size",
]) {
  document.querySelector(selector).addEventListener("change", () => {
    randomEventHistoryPage = 1;
    void loadRandomEventHistory();
  });
}
document.querySelector("#refresh-random-event-submissions").addEventListener("click", async (event) => {
  try {
    await runMutation(event.currentTarget, "刷新中…", loadRandomEventSubmissions);
  } catch (error) {
    setResult(`刷新投稿失败（${error.message}）`, "error");
  }
});
document.querySelector("#random-event-submission-status").addEventListener("change", (event) => {
  randomEventSubmissionStatus = event.target.value;
  randomEventSubmissionPage = 1;
  void loadRandomEventSubmissions();
});
for (const button of document.querySelectorAll("button[data-action]")) {
  button.addEventListener("click", () => submitAction(button));
}
for (const button of document.querySelectorAll(".nav-item")) {
  button.addEventListener("click", () => void loadGameView(button.dataset.view));
}
document.querySelector("#refresh-mistrealm-channel").addEventListener("click", () => void loadMistrealmChannel());
document.querySelector("#mistrealm-channel-list").addEventListener("click", async (event) => {
  const remove = event.target.closest("[data-mistrealm-delete]");
  const mute = event.target.closest("[data-mistrealm-player]");
  if (!remove && !mute) return;
  try {
    if (remove) {
      if (!window.confirm("确认删除这条公开频道消息？")) return;
      await requestGame(`/api/game/mistrealm/channel/${remove.dataset.mistrealmDelete}`, {method: "DELETE"});
      setResult("频道消息已删除", "success");
    } else {
      const unmute = mute.dataset.mistrealmMuted === "true";
      await requestGame(`/api/game/mistrealm/channel/players/${mute.dataset.mistrealmPlayer}`, {
        method: "PATCH",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({mute_minutes: unmute ? 0 : 60}),
      });
      setResult(unmute ? "玩家已解除禁言" : "玩家已禁言 1 小时", "success");
    }
    await loadMistrealmChannel();
  } catch (error) {
    setResult(`频道操作失败（${error.message}）`, "error");
  }
});
document.querySelector("#create-group-chat").addEventListener("click", () => openGroupChatModal());
document.querySelector("#group-chat-ban-operator-search").addEventListener("input", () => {
  groupBanRequest?.abort();
  clearTimeout(groupBanSearchTimer);
  document.querySelector("#group-chat-ban-pagination").hidden = true;
  groupBanSearchTimer = setTimeout(() => void loadGroupBanEmployees(), 200);
});
document.querySelector("#group-chat-ban-operators").addEventListener("change", (event) => {
  if (!event.target.matches('input[type="checkbox"]')) return;
  const id = event.target.value;
  if (event.target.checked) {
    groupBanSelectedIds.add(id);
    const employee = groupBanEmployees.find((item) => item.platform_id === id);
    if (employee) groupBanSelectedEmployees.set(id, employee);
  } else {
    groupBanSelectedIds.delete(id);
    groupBanSelectedEmployees.delete(id);
  }
  renderGroupBanOperators();
});
document.querySelector("#group-chat-selected-admins").addEventListener("click", (event) => {
  const button = event.target.closest("[data-remove-group-admin]");
  if (!button) return;
  groupBanSelectedIds.delete(button.dataset.removeGroupAdmin);
  groupBanSelectedEmployees.delete(button.dataset.removeGroupAdmin);
  renderGroupBanOperators();
});
groupChatModal.addEventListener("click", (event) => {
  if (event.target.closest("[data-close-group-chat-modal]")) closeGroupChatModal();
});
document.querySelector("#save-group-chat").addEventListener("click", async (event) => {
  const groupId = groupChatModal.dataset.groupId;
  const payload = {
    name: document.querySelector("#group-chat-name").value,
    chat_url: document.querySelector("#group-chat-url").value,
    listening_enabled: document.querySelector("#group-chat-listening-enabled").checked,
    games_enabled: document.querySelector("#group-chat-games-enabled").checked,
    enabled_game_types: groupGameOptions.filter(([, , inputId]) => document.querySelector(`#group-chat-game-${inputId}`).checked).map(([type]) => type),
    random_events_enabled: document.querySelector("#group-chat-random-events-enabled").checked,
    announcements_enabled: document.querySelector("#group-chat-announcements-enabled").checked,
    adult_shop_enabled: document.querySelector("#group-chat-adult-shop-enabled").checked,
    performances_enabled: document.querySelector("#group-chat-performances-enabled").checked,
    ban_operator_platform_ids: [...groupBanSelectedIds],
  };
  try {
    await runMutation(event.currentTarget, "保存中…", async () => {
      const updated = await requestGame(groupId ? `/api/group-chats/${groupId}` : "/api/group-chats", {
        method: groupId ? "PATCH" : "POST",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
      configurationVersion = updated.version;
      closeGroupChatModal();
      await loadGroupChats();
    });
    setResult(groupId ? "群聊配置已保存" : "群聊已新增", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
document.querySelector("#group-chat-list").addEventListener("click", async (event) => {
  const addBot = event.target.closest("button[data-add-group-chat-bot]");
  if (addBot) {
    try {
      await runMutation(addBot, "添加中…", async () => {
        await requestGame(`/api/group-chats/${addBot.dataset.addGroupChatBot}/add-bot`, {
          method: "POST",
          headers: configurationHeaders(),
        });
      });
      setResult("已提交添加长消息 Bot 请求，等待 Browser Worker 执行", "success");
    } catch (error) {
      setResult(`添加长消息 Bot 失败（${error.message}）`, "error");
    }
    return;
  }
  const edit = event.target.closest("button[data-edit-group-chat]");
  if (edit) {
    openGroupChatModal(groupChats.find((group) => group.id === edit.dataset.editGroupChat));
    return;
  }
  const remove = event.target.closest("button[data-delete-group-chat]");
  if (!remove || !window.confirm("确定删除这个已停用群聊？历史消息和业务记录会保留。")) return;
  try {
    await runMutation(remove, "删除中…", async () => {
      const updated = await requestGame(`/api/group-chats/${remove.dataset.deleteGroupChat}`, {
        method: "DELETE",
        headers: configurationHeaders(),
      });
      configurationVersion = updated.version;
      await loadGroupChats();
    });
    setResult("群聊已删除", "success");
  } catch (error) {
    setResult(`删除失败（${error.message}）`, "error");
  }
});
employeeGroupMessagesModal.addEventListener("click", (event) => {
  if (event.target.closest("[data-close-employee-group-messages-modal]")) employeeGroupMessagesModal.hidden = true;
});
performanceMessagesModal.addEventListener("click", (event) => {
  if (event.target.closest("[data-close-performance-messages-modal]")) {
    performanceMessagesRequestId += 1;
    performanceMessagesModal.hidden = true;
    performanceMessagesModal.dataset.performanceId = "";
  }
});
document.querySelector("#employee-group-message-filter").addEventListener("change", () => {
  employeeGroupMessagePage = 1;
  void loadEmployeeGroupMessages(1).catch((error) => setResult(`读取群聊记录失败（${error.message}）`, "error"));
});
document.querySelector("#employee-list").addEventListener("click", async (event) => {
  const ledgerButton = event.target.closest("button[data-balance-ledger]");
  if (ledgerButton) {
    try {
      await openEmployeeBalanceLedgerModal(ledgerButton.dataset.balanceLedger);
    } catch (error) {
      setResult(`读取摸鱼币流水失败（${error.message}）`, "error");
    }
    return;
  }
  const groupMessagesButton = event.target.closest("button[data-employee-group-messages]");
  if (groupMessagesButton) {
    try {
      await openEmployeeGroupMessagesModal(groupMessagesButton.dataset.employeeGroupMessages);
    } catch (error) {
      setResult(`读取群聊记录失败（${error.message}）`, "error");
    }
    return;
  }
  const profileButton = event.target.closest("button[data-personal-profile]");
  if (profileButton) {
    try {
      await openEmployeeProfileModal(
        profileButton.dataset.personalProfile,
        profileButton.dataset.personalProfileName,
      );
    } catch (error) {
      setResult(`读取员工档案失败（${error.message}）`, "error");
    }
    return;
  }
  const memoryButton = event.target.closest("button[data-ai-memory]");
  if (memoryButton) {
    try {
      await openEmployeeMemoryModal(
        memoryButton.dataset.aiMemory,
        memoryButton.dataset.aiMemoryName,
      );
    } catch (error) {
      setResult(`读取玩家记忆失败（${error.message}）`, "error");
    }
    return;
  }
  const button = event.target.closest("button[data-board-member]");
  if (!button) return;
  const member = button.dataset.boardActive !== "true";
  if (!window.confirm(member ? "确认授予该员工核心董事会身份？" : "确认撤销该员工的核心董事会身份？")) return;
  try {
    await runMutation(button, "处理中…", async () => {
      await requestGame(`/api/game/users/${button.dataset.boardMember}/board-membership`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({member}),
      });
      await loadEmployees();
    });
    setResult(member ? "已授予核心董事会身份" : "已撤销核心董事会身份", "success");
  } catch (error) {
    setResult(`操作失败（${error.message}）`, "error");
  }
});
document.querySelector("#rank-list").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-rank]");
  if (button) openRankModal(JSON.parse(button.dataset.rank));
});
document.querySelector("#department-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-department]");
  if (!button) return;
  const department = JSON.parse(button.dataset.department);
  if (button.dataset.departmentAction === "edit") {
    openDepartmentModal(department);
    return;
  }
  if (!window.confirm(`确认删除部门“${department.name}”？`)) return;
  try {
    await runMutation(button, "删除中…", async () => {
      const updated = await requestGame(`/api/game/departments/${department.id}`, {
        method: "DELETE", headers: configurationHeaders(),
      });
      configurationVersion = updated.version;
      await loadOrganization();
    });
    setResult("部门已删除", "success");
  } catch (error) {
    setResult(`删除失败（${error.message}）`, "error");
  }
});
rankModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-rank-modal]")) {
    closeRankModal();
    return;
  }
  if (event.target.id !== "save-rank") return;
  const rank = JSON.parse(rankModal.dataset.rank);
  const payload = {
    name: document.querySelector("#rank-name").value.trim(),
    promotion_price: Number(document.querySelector("#rank-promotion-price").value),
    checkin_reward: Number(document.querySelector("#rank-checkin-reward").value),
    vote_weight: Number(document.querySelector("#rank-vote-weight").value),
    multiplayer_game_limit: Number(document.querySelector("#rank-game-limit").value),
    has_group_management: document.querySelector("#rank-group-management").checked,
    enabled: document.querySelector("#rank-enabled").checked,
  };
  try {
    await runMutation(event.target, "保存中…", async () => {
      const updated = await requestGame(`/api/game/ranks/${rank.id}`, {
        method: "PATCH", headers: {"Content-Type": "application/json", ...configurationHeaders()}, body: JSON.stringify(payload),
      });
      configurationVersion = updated.version;
      closeRankModal();
      await loadOrganization();
    });
    setResult("职位配置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
departmentModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-department-modal]")) {
    closeDepartmentModal();
    return;
  }
  if (event.target.id !== "save-department") return;
  const existing = departmentModal.dataset.department ? JSON.parse(departmentModal.dataset.department) : null;
  const payload = {
    name: document.querySelector("#department-name").value.trim(),
    description: document.querySelector("#department-description").value.trim(),
    allowance_kind: document.querySelector("#department-allowance").value || null,
    enabled: document.querySelector("#department-enabled").checked,
  };
  try {
    await runMutation(event.target, existing ? "保存中…" : "创建中…", async () => {
      const updated = await requestGame(
        existing ? `/api/game/departments/${existing.id}` : "/api/game/departments",
        {
          method: existing ? "PUT" : "POST",
          headers: {"Content-Type": "application/json", ...configurationHeaders()},
          body: JSON.stringify(payload),
        },
      );
      configurationVersion = updated.version;
      closeDepartmentModal();
      await loadOrganization();
    });
    setResult(existing ? "部门配置已保存" : "部门已创建", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
document.querySelector("#add-custom-command").addEventListener("click", () => openCustomCommandModal());
customCommandType.addEventListener("change", updateCustomCommandFields);
customCommandImageFile.addEventListener("change", () => {
  if (customCommandImageFile.files[0]) uploadCustomCommandImage(customCommandImageFile.files[0]);
});
customCommandModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-custom-command-modal]")) {
    closeCustomCommandModal();
    return;
  }
  if (event.target.id !== "save-custom-command") return;
  const button = event.target;
  if (button.disabled) return;
  const oldCommand = customCommandModal.dataset.oldCommand;
  const payload = {
    command: customCommandName.value.trim(),
    description: customCommandDescription.value.trim(),
    enabled: customCommandEnabled.checked,
    reply_type: customCommandType.value,
    content: customCommandType.value === "image" ? null : customCommandContent.value,
    upload_task_id: customCommandType.value === "image" ? customCommandImageTaskId : null,
  };
  if (oldCommand) payload.old_command = oldCommand;
  try {
    await runMutation(button, "保存中…", async () => {
      const updated = await requestGame("/api/game/custom-commands", {
        method: oldCommand ? "PUT" : "POST",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
      configurationVersion = updated.version;
      closeCustomCommandModal();
      await loadGameView("commands");
    });
    setResult("自定义指令已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
document.querySelector("#command-list").addEventListener("click", async (event) => {
  const custom = event.target.closest("button[data-custom-command-action]");
  if (custom) {
    const command = commandDefinitions.find((item) => item.command === custom.dataset.command && item.is_custom);
    if (!command) return;
    if (custom.dataset.customCommandAction === "edit") {
      openCustomCommandModal(command);
      return;
    }
    if (!window.confirm(`确定删除 ${command.command}？`)) return;
    try {
      await runMutation(custom, "删除中…", async () => {
        const deleted = await requestGame("/api/game/custom-commands", {
          method: "DELETE",
          headers: {"Content-Type": "application/json", ...configurationHeaders()},
          body: JSON.stringify({old_command: command.command}),
        });
        configurationVersion = deleted.version;
        await loadGameView("commands");
      });
      setResult("自定义指令已删除", "success");
    } catch (error) {
      setResult(`删除失败（${error.message}）`, "error");
    }
    return;
  }
  const button = event.target.closest("button[data-command][data-enabled]");
  if (button) {
    try {
      await runMutation(button, button.dataset.enabled === "true" ? "启用中…" : "停用中…", async () => {
        const updated = await requestGame("/api/game/commands", {
          method: "PATCH",
          headers: {"Content-Type": "application/json", ...configurationHeaders()},
          body: JSON.stringify({command: button.dataset.command, enabled: button.dataset.enabled === "true"}),
        });
        configurationVersion = updated.version;
        await loadGameView("commands");
      });
      setResult("指令状态已更新", "success");
    } catch (error) {
      setResult(`更新失败（${error.message}）`, "error");
    }
    return;
  }
  const configure = event.target.closest("button[data-command-templates]");
  if (configure) openTemplateModal(configure);
});
templateModalScenario.addEventListener("change", loadTemplateScenario);
templateModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-template-modal]")) {
    closeTemplateModal();
    return;
  }
  const variable = event.target.closest("button[data-variable]");
  if (variable) {
    const start = templateModalInput.selectionStart;
    const end = templateModalInput.selectionEnd;
    templateModalInput.value = `${templateModalInput.value.slice(0, start)}${variable.dataset.variable}${templateModalInput.value.slice(end)}`;
    templateModalInput.focus();
    templateModalInput.selectionStart = templateModalInput.selectionEnd = start + variable.dataset.variable.length;
    return;
  }
  if (event.target.id !== "save-template-modal") return;
  const button = event.target;
  try {
    await runMutation(button, "保存中…", async () => {
      const updated = await requestGame("/api/game/command-templates", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({
          command: templateModal.dataset.command,
          scenario: templateModalScenario.value,
          template: templateModalInput.value,
        }),
      });
      configurationVersion = updated.version;
      closeTemplateModal();
      await loadGameView("commands");
    });
    setResult("回复模板已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
settingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-settings-modal]")) {
    closeSettingsModal();
    return;
  }
  if (event.target.id !== "save-settings-modal") return;
  const button = event.target;
  try {
    await runMutation(button, "保存中…", async () => {
      gameSettings = await requestGame("/api/game/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({
          currency_name: settingsCurrencyName.value.trim(),
          onboarding_bonus: Number(settingsOnboardingBonus.value),
          checkin_reward: Number(settingsCheckinReward.value),
          weekly_attendance_reward: Number(settingsWeeklyAttendanceReward.value),
          season_title_minimum_rank_order: Number(settingsSeasonTitleMinimumRank.value),
          season_title_daily_reward: Number(settingsSeasonTitleDailyReward.value),
          company_story_novel_url: settingsCompanyStoryNovelUrl.value.trim() || null,
        }),
      });
      configurationVersion = gameSettings.version;
      renderSettings(gameSettings);
      closeSettingsModal();
    });
    setResult("经济规则已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
profileSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-profile-settings-modal]")) {
    closeProfileSettingsModal();
    return;
  }
  if (event.target.id !== "save-profile-settings") return;
  try {
    await runMutation(event.target, "保存中…", async () => {
      profileSettings = await requestGame("/api/game/profile-settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          edit_cost: Number(document.querySelector("#profile-settings-edit-cost").value),
          shared_labor: Number(document.querySelector("#profile-settings-shared-labor").value),
          version: profileSettings.version,
        }),
      });
      renderProfileSettings(profileSettings);
      closeProfileSettingsModal();
    });
    setResult("档案设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}），请刷新后重试`, "error");
  }
});
employeeBalanceLedgerModal.addEventListener("click", (event) => {
  if (event.target.closest("[data-close-employee-balance-ledger-modal]")) {
    closeEmployeeBalanceLedgerModal();
  }
});
employeeProfileModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-employee-profile-modal]")) {
    closeEmployeeProfileModal();
    return;
  }
  const platformId = employeeProfileModal.dataset.platformId;
  if (event.target.id === "upload-employee-profile-image") {
    const fileInput = document.querySelector("#employee-profile-image-file");
    const file = fileInput.files[0];
    if (!file || !["image/jpeg", "image/png", "image/webp"].includes(file.type) || file.size > 10 * 1024 * 1024) {
      setResult("请选择不超过 10 MB 的 JPEG、PNG 或 WebP 图片", "error");
      return;
    }
    const form = new FormData();
    form.append("file", file);
    try {
      const task = await requestGame(`/api/game/users/${platformId}/profile-image`, {method: "POST", body: form});
      document.querySelector("#employee-profile-image-status").textContent = "上传状态：pending";
      void pollEmployeeProfileImage(task.id);
    } catch (error) {
      setResult(`形象上传失败（${error.message}）`, "error");
    }
    return;
  }
  if (event.target.id === "clear-employee-profile-image") {
    try {
      const profile = await requestGame(`/api/game/users/${platformId}/profile-image`, {method: "DELETE"});
      renderEmployeeProfileImage(profile.profile_image_url, null);
      setResult("档案形象已清除", "success");
    } catch (error) {
      setResult(`清除失败（${error.message}）`, "error");
    }
    return;
  }
  if (event.target.id !== "save-employee-profile") return;
  try {
    await runMutation(event.target, "保存中…", async () => {
      const profile = await requestGame(`/api/game/users/${platformId}/profile`, {
        method: "PUT",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({profile_text: document.querySelector("#employee-profile-text").value}),
      });
      renderEmployeeProfileImage(profile.profile_image_url, null);
      closeEmployeeProfileModal();
    });
    setResult("员工档案已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
activitySettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-activity-settings-modal]")) {
    closeActivitySettingsModal();
    return;
  }
  if (event.target.closest("[data-remove-income-report-time]")) {
    activitySettings.report_times.splice([...incomeReportTimeInputs.querySelectorAll("[data-remove-income-report-time]")].indexOf(event.target.closest("[data-remove-income-report-time]")), 1);
    renderActivitySettingsInputs();
    return;
  }
  if (event.target.id === "add-income-report-time") {
    activitySettings.report_times.push("12:00");
    renderActivitySettingsInputs();
    return;
  }
  if (event.target.id !== "save-activity-settings-modal") return;
  const rules = [...activityRuleInputs.querySelectorAll(".activity-rule-row")].map((row, index) => ({
    level: index + 1,
    character_threshold: Number(row.querySelector("[data-activity-threshold]").value),
    reward: Number(row.querySelector("[data-activity-reward]").value),
  }));
  const report_times = [...incomeReportTimeInputs.querySelectorAll("[data-income-report-time]")].map((input) => input.value);
  if (!report_times.length || new Set(report_times).size !== report_times.length || report_times.some((value) => !value)) {
    setResult("请至少保留一个不重复的推送时段", "error");
    return;
  }
  const button = event.target;
  try {
    await runMutation(button, "保存中…", async () => {
      activitySettings = await requestGame("/api/game/activity-settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({rules, report_times}),
      });
      configurationVersion = activitySettings.version;
      renderActivitySettings(activitySettings);
      closeActivitySettingsModal();
    });
    setResult("日活跃度规则已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
numberBombSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-number-bomb-settings-modal]")) {
    closeNumberBombSettingsModal();
    return;
  }
  if (event.target.id !== "save-number-bomb-settings") return;
  const signup_timeout_minutes = Number(numberBombSignupMinutes.value);
  const reminder_interval_seconds = Number(numberBombReminderSeconds.value);
  if (!Number.isInteger(signup_timeout_minutes) || signup_timeout_minutes < 1 || signup_timeout_minutes > 60) {
    setResult("报名超时必须为 1–60 分钟", "error");
    return;
  }
  if (!Number.isInteger(reminder_interval_seconds) || reminder_interval_seconds < 5 || reminder_interval_seconds > 300) {
    setResult("提醒间隔必须为 5–300 秒", "error");
    return;
  }
  const button = event.target;
  try {
    await runMutation(button, "保存中…", async () => {
      numberBombSettings = await requestGame("/api/game/number-bomb/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({
          enabled: numberBombEnabled.checked,
          signup_timeout_minutes,
          reminder_interval_seconds,
        }),
      });
      configurationVersion = numberBombSettings.version;
      renderNumberBombSettings(numberBombSettings);
      closeNumberBombSettingsModal();
    });
    setResult("蹦蹦数字炸弹设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
neverHaveIEverSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-never-have-i-ever-settings-modal]")) {
    closeNeverHaveIEverSettingsModal();
    return;
  }
  if (event.target.id !== "save-never-have-i-ever-settings") return;
  const signup_timeout_minutes = Number(neverHaveIEverSignupMinutes.value);
  const statement_timeout_seconds = Number(neverHaveIEverStatementSeconds.value);
  const response_timeout_seconds = Number(neverHaveIEverResponseSeconds.value);
  if (![signup_timeout_minutes, statement_timeout_seconds, response_timeout_seconds].every(Number.isInteger)
    || signup_timeout_minutes < 1 || signup_timeout_minutes > 60
    || statement_timeout_seconds < 1 || statement_timeout_seconds > 600
    || response_timeout_seconds < 1 || response_timeout_seconds > 600) {
    setResult("超时时间不在允许范围内", "error");
    return;
  }
  const button = event.target;
  try {
    await runMutation(button, "保存中…", async () => {
      neverHaveIEverSettings = await requestGame("/api/game/never-have-i-ever/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({
          enabled: neverHaveIEverEnabled.checked,
          signup_timeout_minutes,
          statement_timeout_seconds,
          response_timeout_seconds,
        }),
      });
      configurationVersion = neverHaveIEverSettings.version;
      renderNeverHaveIEverSettings(neverHaveIEverSettings);
      closeNeverHaveIEverSettingsModal();
    });
    setResult("我有你没有设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
kingGameSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-king-game-settings-modal]")) {
    closeKingGameSettingsModal();
    return;
  }
  if (event.target.id !== "save-king-game-settings") return;
  const king_phase_timeout_seconds = Number(kingGamePhaseSeconds.value);
  if (!Number.isInteger(king_phase_timeout_seconds) || king_phase_timeout_seconds < 1 || king_phase_timeout_seconds > 3600) {
    setResult("国王公开时限不在允许范围内", "error");
    return;
  }
  try {
    await runMutation(event.target, "保存中…", async () => {
      kingGameSettings = await requestGame("/api/game/king-game/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({enabled: kingGameEnabled.checked, king_phase_timeout_seconds}),
      });
      configurationVersion = kingGameSettings.version;
      renderKingGameSettings(kingGameSettings);
      closeKingGameSettingsModal();
    });
    setResult("国王游戏设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
texasHoldemSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-texas-holdem-settings-modal]")) {
    closeTexasHoldemSettingsModal();
    return;
  }
  if (event.target.id !== "save-texas-holdem-settings") return;
  const payload = {
    enabled: document.querySelector("#texas-holdem-enabled").checked,
    minimum_players: Number(document.querySelector("#texas-holdem-minimum-players").value),
    maximum_players: Number(document.querySelector("#texas-holdem-maximum-players").value),
    minimum_buy_in: Number(document.querySelector("#texas-holdem-minimum-buy-in").value),
    maximum_buy_in: Number(document.querySelector("#texas-holdem-maximum-buy-in").value),
    daily_start_limit: Number(document.querySelector("#texas-holdem-daily-start-limit").value),
    signup_timeout_seconds: Number(document.querySelector("#texas-holdem-signup-timeout").value),
    action_timeout_seconds: Number(document.querySelector("#texas-holdem-action-timeout").value),
    small_blind_percent: Number(document.querySelector("#texas-holdem-small-blind").value),
    big_blind_percent: Number(document.querySelector("#texas-holdem-big-blind").value),
    rake_percent: Number(document.querySelector("#texas-holdem-rake").value),
    brawl_minimum_buy_in: Number(document.querySelector("#texas-holdem-brawl-minimum-buy-in").value),
    brawl_maximum_buy_in: Number(document.querySelector("#texas-holdem-brawl-maximum-buy-in").value),
    brawl_daily_start_limit: Number(document.querySelector("#texas-holdem-brawl-daily-start-limit").value),
    brawl_blind_increase_hands: Number(document.querySelector("#texas-holdem-brawl-blind-increase-hands").value),
    deathmatch_daily_start_limit: Number(document.querySelector("#texas-holdem-deathmatch-daily-start-limit").value),
    brawl_max_hands: Number(document.querySelector("#texas-holdem-brawl-max-hands").value),
    brawl_small_blind_percent: Number(document.querySelector("#texas-holdem-brawl-small-blind-percent").value),
    brawl_big_blind_percent: Number(document.querySelector("#texas-holdem-brawl-big-blind-percent").value),
    brawl_action_timeout_seconds: Number(document.querySelector("#texas-holdem-brawl-action-timeout-seconds").value),
    brawl_timeout_kick_threshold: Number(document.querySelector("#texas-holdem-brawl-timeout-kick-threshold").value),
    brawl_exit_penalty_percent: Number(document.querySelector("#texas-holdem-brawl-exit-penalty-percent").value),


  };
  const filled = Object.keys(payload).filter(key => key.startsWith("brawl_") || key === "deathmatch_daily_start_limit")
    .every(key => String(document.querySelector(`#texas-holdem-${key.replaceAll("_", "-")}`).value).trim() !== "");
  const valid = filled && Object.entries(payload).every(([key, value]) => key === "enabled" || Number.isInteger(value))
    && payload.minimum_players >= 2 && payload.maximum_players <= 9 && payload.minimum_players <= payload.maximum_players
    && payload.minimum_buy_in >= 1 && payload.minimum_buy_in <= payload.maximum_buy_in && payload.maximum_buy_in <= 99999
    && payload.daily_start_limit >= 1 && payload.daily_start_limit <= 100
    && payload.signup_timeout_seconds >= 10 && payload.signup_timeout_seconds <= 3600
    && payload.action_timeout_seconds >= 10 && payload.action_timeout_seconds <= 3600
    && payload.small_blind_percent >= 1 && payload.small_blind_percent < payload.big_blind_percent && payload.big_blind_percent <= 100
    && payload.rake_percent >= 0 && payload.rake_percent <= 100
    && payload.brawl_minimum_buy_in >= 1 && payload.brawl_minimum_buy_in <= payload.brawl_maximum_buy_in && payload.brawl_maximum_buy_in <= 99999
    && payload.brawl_daily_start_limit >= 1 && payload.brawl_daily_start_limit <= 100
    && payload.brawl_blind_increase_hands >= 1 && payload.brawl_blind_increase_hands <= 100
    && payload.deathmatch_daily_start_limit >= 1 && payload.deathmatch_daily_start_limit <= 100
    && payload.brawl_max_hands >= 0 && payload.brawl_max_hands <= 100
    && payload.brawl_small_blind_percent >= 1 && payload.brawl_small_blind_percent <= 99
    && payload.brawl_big_blind_percent >= 2 && payload.brawl_big_blind_percent <= 100
    && payload.brawl_action_timeout_seconds >= 10 && payload.brawl_action_timeout_seconds <= 3600
    && payload.brawl_timeout_kick_threshold >= 0 && payload.brawl_timeout_kick_threshold <= 10
    && payload.brawl_exit_penalty_percent >= 0 && payload.brawl_exit_penalty_percent <= 100
    && payload.brawl_small_blind_percent < payload.brawl_big_blind_percent && payload.brawl_big_blind_percent <= 100;
  if (!valid) {
    setResult("德州扑克设置范围无效，请检查人数、带入、时限与盲注比例", "error");
    return;
  }
  const button = event.target;
  try {
    await runMutation(button, "保存中…", async () => {
      texasHoldemSettings = await requestGame("/api/game/texas-holdem/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
      configurationVersion = texasHoldemSettings.version;
      renderTexasHoldemSettings(texasHoldemSettings);
      clubEconomySettings = clubEconomySettings.map(item => item.game === "texas" ? {...item, rake_percent: texasHoldemSettings.rake_percent} : item);
      if (clubEconomySettings.length) renderClubEconomySettings(clubEconomySettings);

      closeTexasHoldemSettingsModal();
    });
    setResult("德州扑克设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
clubEconomySettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-club-economy-settings-modal]")) {
    closeClubEconomySettingsModal();
    return;
  }
  if (event.target.id !== "save-club-economy-settings") return;
  const rawStakes = document.querySelector("#club-economy-stakes").value
    .split(",").map(value => value.trim());
  const coin_stakes = rawStakes.map(Number);
  const rake_percent = Number(document.querySelector("#club-economy-rake").value);
  const game = document.querySelector("#club-economy-game").value;
  const valid = rawStakes.length >= 1 && rawStakes.length <= 6 && rawStakes.every(Boolean)
    && coin_stakes.every(value => Number.isInteger(value) && value >= 1 && value <= 99999)
    && coin_stakes.every((value, index) => index === 0 || coin_stakes[index - 1] < value)
    && Number.isInteger(rake_percent) && rake_percent >= 0 && rake_percent <= 100;
  if (!valid) {
    setResult("请填写 1–6 个 1–99999 的升序唯一整数档位；抽水必须是 0–100 的整数", "error");
    return;
  }
  try {
    await runMutation(event.target, "保存中…", async () => {
      const updated = await requestGame("/api/game/club/economy-settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({game, coin_stakes, rake_percent}),
      });
      configurationVersion = updated.version;
      clubEconomySettings = clubEconomySettings.map(item => item.game === game ? updated : item);
      renderClubEconomySettings(clubEconomySettings);
      if (game === "texas" && texasHoldemSettings) {
        texasHoldemSettings = {...texasHoldemSettings, rake_percent};
        renderTexasHoldemSettings(texasHoldemSettings);
      }
      closeClubEconomySettingsModal();
    });
    setResult("Club 场次与抽水已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});

darkMarketSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-dark-market-settings-modal]")) {
    closeDarkMarketSettingsModal();
    return;
  }
  if (event.target.id !== "save-dark-market-settings") return;
  let pushTimes;
  try {
    pushTimes = parseDarkMarketPushTimes(document.querySelector("#dark-market-push-times").value);
  } catch (error) {
    setResult(error.message, 'error');
    return;
  }
  const rankLimits = [...document.querySelectorAll("[data-dark-market-rank-id]")].map((input) => ({
    rank_id: input.dataset.darkMarketRankId,
    daily_limit: Number(input.value),
  }));
  const payload = {
    enabled: document.querySelector("#dark-market-enabled").checked,
    push_enabled: document.querySelector("#dark-market-push-enabled").checked,
    push_times: pushTimes,
    announcement_group_id: document.querySelector("#dark-market-group").value || null,
    duration_hours: Number(document.querySelector("#dark-market-duration").value),
    fee_percent: Number(document.querySelector("#dark-market-fee").value),
    disclosure_duration_value: Number(document.querySelector("#dark-market-disclosure-duration-value").value),
    disclosure_duration_unit: document.querySelector("#dark-market-disclosure-duration-unit").value,
    rank_limits: rankLimits,
  };
  const validationError = darkMarketSettingsError(payload);
  if (validationError) {
    setResult(validationError, "error");
    return;
  }
  try {
    await runMutation(event.target, "保存中…", async () => {
      darkMarketSettings = await requestGame("/api/game/dark-market/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
      configurationVersion = darkMarketSettings.version;
      renderDarkMarketSettings(darkMarketSettings);
      closeDarkMarketSettingsModal();
    });
    setResult("暗网交易所设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
companyLotterySettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-company-lottery-settings-modal]")) {
    closeCompanyLotterySettingsModal();
    return;
  }
  if (event.target.id !== "save-company-lottery-settings") return;
  const numberAt = (name) => Number(document.querySelector(`#company-lottery-${name}`).value);
  const payload = {
    enabled: document.querySelector("#company-lottery-enabled").checked,
    red_pool: numberAt("red-pool"),
    red_count: numberAt("red-count"),
    blue_pool: numberAt("blue-pool"),
    ticket_price: numberAt("ticket-price"),
    head_prize: numberAt("head-prize"),
    second_prize: numberAt("second-prize"),
    third_prize: numberAt("third-prize"),
    fourth_prize: numberAt("fourth-prize"),
    fifth_prize: numberAt("fifth-prize"),
    pool_ceiling: numberAt("pool-ceiling"),
    pool_seed: numberAt("pool-seed"),
    per_person_cap: numberAt("per-person-cap"),
    max_tickets_per_day: numberAt("max-tickets-per-day"),
    max_tickets_per_round: numberAt("max-tickets-per-round"),
    draw_hour: numberAt("draw-hour"),
    draw_minute: numberAt("draw-minute"),
    close_offset_minutes: numberAt("close-offset-minutes"),
    notify_offset_minutes: numberAt("notify-offset-minutes"),
    draft_timeout_minutes: numberAt("draft-timeout-minutes"),
    welfare_enabled: document.querySelector("#company-lottery-welfare-enabled").checked,
    welfare_per_person: numberAt("welfare-per-person"),
    welfare_min_tenure_hours: numberAt("welfare-min-tenure-hours"),
  };
  const ranges = {
    red_pool: [5, 99], red_count: [4, 4], blue_pool: [1, 99], ticket_price: [1, 1000],
    head_prize: [0, 1000000], second_prize: [0, 1000000], third_prize: [0, 1000000],
    fourth_prize: [0, 1000000], fifth_prize: [0, 1000000],
    pool_ceiling: [0, 1000000], pool_seed: [0, 1000000], per_person_cap: [0, 1000000],
    max_tickets_per_day: [1, 1000], max_tickets_per_round: [1, 100000],
    draw_hour: [0, 23], draw_minute: [0, 59],
    close_offset_minutes: [1, 720], notify_offset_minutes: [1, 720],
    draft_timeout_minutes: [1, 240],
    welfare_per_person: [0, 1000], welfare_min_tenure_hours: [0, 8760],
  };
  const valid = Object.entries(ranges).every(([key, [low, high]]) => Number.isInteger(payload[key]) && payload[key] >= low && payload[key] <= high)
    && payload.red_count <= payload.red_pool
    && payload.notify_offset_minutes < payload.close_offset_minutes
    && payload.draw_hour * 60 + payload.draw_minute >= payload.close_offset_minutes;
  if (!valid) {
    setResult("彩票设置无效：请检查号码池、奖金区间，以及停售/提醒/开奖的时间关系", "error");
    return;
  }
  try {
    await runMutation(event.target, "保存中…", async () => {
      companyLotterySettings = await requestGame("/api/game/company-lottery/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
      configurationVersion = companyLotterySettings.version;
      renderCompanyLotterySettings(companyLotterySettings);
      closeCompanyLotterySettingsModal();
    });
    setResult("公司双色球设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
async function reviewDarkMarketComplaint(button) {
  const approve = button.dataset.darkMarketComplaintAction === "approve";
  const prompt = approve
    ? "确认投诉成立并立即退款、处罚卖家吗？"
    : "确认驳回投诉并按确认收货完成交易吗？";
  if (!window.confirm(prompt)) return;
  const path = approve
    ? `/api/game/dark-market/listings/${button.dataset.listingId}/complaint/approve`
    : `/api/game/dark-market/listings/${button.dataset.listingId}/complaint/reject`;
  await runMutation(button, "处理中…", async () => {
    await requestGame(path, {
      method: "POST",
    });
    closeDarkMarketDetailModal();
    await loadDarkMarketListings();
  });
  setResult(approve ? "投诉已判定成立" : "投诉已驳回并完成交易", "success");
}

darkMarketDetailModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-dark-market-detail-modal]")) {
    closeDarkMarketDetailModal();
    return;
  }
  const complaintButton = event.target.closest("[data-dark-market-complaint-action]");
  if (!complaintButton) return;
  try {
    await reviewDarkMarketComplaint(complaintButton);
  } catch (error) {
    setResult(`审核失败（${error.message}）`, "error");
  }
});
document.querySelector("#dark-market-listings").addEventListener("click", async (event) => {
  const detailButton = event.target.closest("[data-dark-market-detail]");
  if (detailButton) {
    try {
      const item = await requestGame(`/api/game/dark-market/listings/${detailButton.dataset.darkMarketDetail}`);
      renderDarkMarketDetail(item);
      darkMarketDetailModal.hidden = false;
    } catch (error) {
      setResult(`读取失败（${error.message}）`, "error");
    }
    return;
  }
  const complaintButton = event.target.closest("[data-dark-market-complaint-action]");
  if (complaintButton) {
    try {
      await reviewDarkMarketComplaint(complaintButton);
    } catch (error) {
      setResult(`审核失败（${error.message}）`, "error");
    }
    return;
  }
  const delistButton = event.target.closest('[data-action="force-delist-dark-market"]');
  if (!delistButton || !window.confirm("确定强制下架该商品并退还当前最高报价吗？")) return;
  try {
    await runMutation(delistButton, "下架中…", async () => {
      const response = await requestGame(`/api/game/dark-market/listings/${delistButton.dataset.listingId}/force-delist`, {
        method: "POST",
        headers: configurationHeaders(),
      });
      configurationVersion = response.version;
      await loadDarkMarketListings();
    });
    setResult("暗网商品已强制下架", "success");
  } catch (error) {
    setResult(`下架失败（${error.message}）`, "error");
  }
});
redPacketSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-red-packet-settings-modal]")) {
    closeRedPacketSettingsModal();
    return;
  }
  if (event.target.id !== "save-red-packet-settings") return;
  const expiry_minutes = Number(redPacketExpiryMinutes.value);
  const empty_probability_percent = Number(redPacketEmptyProbability.value);
  if (!Number.isInteger(expiry_minutes) || expiry_minutes < 1 || expiry_minutes > 60) {
    setResult("红包过期时间必须为 1–60 分钟", "error");
    return;
  }
  if (!Number.isInteger(empty_probability_percent) || empty_probability_percent < 0 || empty_probability_percent > 30) {
    setResult("空包概率必须为 0–30%", "error");
    return;
  }
  const button = event.target;
  try {
    await runMutation(button, "保存中…", async () => {
      redPacketSettings = await requestGame("/api/game/red-packet/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({expiry_minutes, empty_probability_percent}),
      });
      configurationVersion = redPacketSettings.version;
      renderRedPacketSettings(redPacketSettings);
      closeRedPacketSettingsModal();
    });
    setResult("随机运气红包设置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
for (const gameplayCard of document.querySelectorAll("#gameplay-current-card, #texas-holdem-session-card, #memory-guild-current-card, #liar-dice-session-card, #truth-trade-session-card, #star-disk-session-card")) gameplayCard.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-force-end-game]");
  if (!button) return;
  const {groupChatId, gameType, gameId} = button.dataset;
  const gameName = {number_bomb: "蹦蹦数字炸弹", texas_holdem: "德州扑克", blackjack: "21 点", liar_dice: "大话骰子", truth_trade: "真心换真心", star_disk: "色色星盘"}[gameType] || "当前游戏";
  if (!window.confirm(`确认强制结束${gameName}？`)) return;
  try {
    await runMutation(button, "结束中…", async () => {
      const ended = await requestGame(
        `/api/gameplay/${encodeURIComponent(groupChatId)}/${encodeURIComponent(gameType)}/${encodeURIComponent(gameId)}/force-end`,
        {
          method: "POST",
          headers: {
            "If-Match": String(gameplayVersion),
            "Idempotency-Key": idempotencyKey(),
          },
        },
      );
      gameplayVersion = ended.version;
      if (gameType === "memory_guild") await loadMemoryAssessment();
      else await loadCurrentGameplay();
    });
    setResult("当前游戏已强制结束", "success");
  } catch (error) {
    setResult(`强制结束失败（${error.message}）`, "error");
  }
});
document.querySelector("#memory-guild-history-list").addEventListener("click", (event) => {
  const button = event.target.closest("[data-memory-guild-detail]");
  if (button) void loadMemoryGuildDetail(button.dataset.memoryGuildDetail);
});
randomEventSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-random-event-settings-modal]")) {
    closeRandomEventSettingsModal();
    return;
  }
  if (event.target.id === "add-random-event-time") {
    renderRandomEventTime();
    return;
  }
  if (event.target.closest("[data-remove-random-event-time]")) {
    event.target.closest(".income-report-time-row").remove();
    return;
  }
  const signupVariable = event.target.closest("[data-random-event-signup-variable]");
  if (signupVariable) {
    const input = document.querySelector("#random-event-signup-notice");
    input.setRangeText(signupVariable.dataset.randomEventSignupVariable, input.selectionStart, input.selectionEnd, "end");
    input.focus();
    return;
  }
  if (event.target.id !== "save-random-event-settings") return;
  const button = event.target;
  const settings = {
    schedule_times: [...randomEventTimeInputs.querySelectorAll("[data-random-event-time]")].map((input) => input.value).filter(Boolean),
    signup_notice_template: document.querySelector("#random-event-signup-notice").value.trim(),
    signup_notice_group_ids: [...randomEventSettingsModal.querySelectorAll("[data-random-event-signup-notice-group]:checked")].map((input) => input.value),
    signup_invite_urls: Object.fromEntries([...randomEventSettingsModal.querySelectorAll("[data-random-event-signup-invite-url]")]
      .filter((input) => input.value.trim())
      .map((input) => [input.dataset.randomEventSignupInviteUrl, input.value.trim()])),
    signup_timeout_minutes: Number(document.querySelector("#random-event-signup-timeout").value),
    reminder_interval_minutes: Number(document.querySelector("#random-event-reminder-interval").value),
    tipping_duration_seconds: Number(document.querySelector("#random-event-tipping-duration").value),
    vote_enabled: document.querySelector("#random-event-vote-enabled").checked,
    vote_allow_change: document.querySelector("#random-event-vote-allow-change").checked,
    vote_close_offset_minutes: Number(document.querySelector("#random-event-vote-close-offset").value),
    vote_broadcast_interval_minutes: Number(document.querySelector("#random-event-vote-broadcast-interval").value),
    vote_random_candidates: Number(document.querySelector("#random-event-vote-random-candidates").value),
    vote_ad_slot_limit: Number(document.querySelector("#random-event-vote-ad-slot-limit").value),
    vote_fallback_minutes: Number(document.querySelector("#random-event-vote-fallback-minutes").value),
    signup_allowed_commands: [...randomEventSettingsModal.querySelectorAll("[data-random-event-signup-command]:checked")].map((input) => input.value),
    in_progress_allowed_commands: [...randomEventSettingsModal.querySelectorAll("[data-random-event-progress-command]:checked")].map((input) => input.value),
    blocked_message: document.querySelector("#random-event-blocked-message").value.trim(),
    submission_enabled: document.querySelector("#random-event-submission-enabled").checked,
    submission_draft_timeout_minutes: Number(document.querySelector("#random-event-submission-timeout").value),
    submission_max_participants: Number(document.querySelector("#random-event-submission-max-participants").value),
    submission_default_target_rounds: Number(document.querySelector("#random-event-submission-target-rounds").value),
    global_completion_reward: Number(document.querySelector("#random-event-global-completion-reward").value),
    submission_default_event_reward: Number(document.querySelector("#random-event-submission-event-reward").value),
    submission_approval_reward: Number(document.querySelector("#random-event-submission-approval-reward").value),
  };
  if (!settings.schedule_times.length || !settings.signup_notice_template || !settings.blocked_message) {
    setResult("请至少设置一个触发时刻、报名补充说明和拦截提示", "error");
    return;
  }
  try {
    await runMutation(button, "保存中…", async () => {
      randomEventSettings = await requestGame("/api/game/random-events/settings", {
        method: "PATCH", headers: {"Content-Type": "application/json", ...configurationHeaders()}, body: JSON.stringify(settings),
      });
      configurationVersion = randomEventSettings.version;
      renderRandomEventSettings(randomEventSettings);
      closeRandomEventSettingsModal();
    });
    setResult("随机事件规则已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
randomEventSceneModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-random-event-scene-modal]")) {
    closeRandomEventSceneModal();
    return;
  }
  if (event.target.id === "add-random-event-scene-seat") {
    renderRandomEventSceneSeat();
    return;
  }
  if (event.target.id === "add-random-event-scene-opening") {
    renderRandomEventSceneOpening();
    return;
  }
  if (event.target.closest("[data-remove-random-event-seat]")) {
    event.target.closest(".scene-seat-row").remove();
    renderRandomEventSceneOpeningVariables();
    return;
  }
  if (event.target.closest("[data-remove-random-event-opening]")) {
    event.target.closest(".scene-opening-row").remove();
    return;
  }
  const roleVariable = event.target.closest("[data-random-event-role-variable]");
  if (roleVariable) {
    insertRandomEventRoleVariable(roleVariable.dataset.randomEventRoleVariable);
    return;
  }
  if (event.target.id !== "save-random-event-scene") return;
  const name = document.querySelector("#random-event-scene-name").value.trim();
  const signupText = document.querySelector("#random-event-scene-signup").value.trim();
  const events = [...randomEventSceneOpenings.querySelectorAll(".scene-opening-row")].map((row) => ({
    name: row.querySelector("[data-random-event-name]").value.trim(),
    opening_text: row.querySelector("[data-random-event-formal-opening]").value.trim(),
  }));
  if (!name || !signupText || !events.length || events.some((item) => !item.name || !item.opening_text)) {
    setResult("请填写场景名称、报名公告和每个事件的名称、开场白", "error");
    return;
  }
  const seats = [...randomEventSceneSeats.querySelectorAll(".scene-seat-row")].map((row) => ({
    role: row.querySelector("[data-random-event-role]").value.trim(),
    capacity: Number(row.querySelector("[data-random-event-capacity]").value),
  }));
  if (!seats.length || seats.some((seat) => !seat.role || !seat.capacity)) {
    setResult("请至少设置一个有效角色席位", "error");
    return;
  }
  const button = event.target;
  const sceneId = randomEventSceneModal.dataset.sceneId;
  try {
    await runMutation(button, sceneId ? "保存中…" : "创建中…", async () => {
      const created = await requestGame(
        sceneId ? `/api/game/random-events/scenes/${sceneId}` : "/api/game/random-events/scenes",
        {
        method: sceneId ? "PUT" : "POST", headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({
          name,
          signup_text: signupText,
          events,
          target_rounds: Number(document.querySelector("#random-event-scene-rounds").value),
          reward: Number(document.querySelector("#random-event-scene-reward").value), seats,
          ...(sceneId ? {enabled: randomEventSceneModal.dataset.enabled === "true"} : {}),
        }),
      });
      configurationVersion = created.version;
      closeRandomEventSceneModal();
      await loadRandomEvents();
    });
    setResult(sceneId ? "随机事件场景已保存" : "随机事件场景已创建", "success");
  } catch (error) {
    setResult(
      error.message === "场景名称已存在"
        ? "场景已存在，请直接编辑现有场景。"
        : `${sceneId ? "保存" : "创建"}失败（${error.message}）`,
      "error",
    );
  }
});
randomEventSceneModal.addEventListener("input", (event) => {
  if (event.target.matches("[data-random-event-role]")) {
    renderRandomEventSceneOpeningVariables();
  }
});
randomEventSceneModal.addEventListener("focusin", (event) => {
  if (event.target.matches("[data-random-event-formal-opening]")) {
    randomEventSceneOpeningTarget = event.target;
  }
});
document.querySelector("#random-event-scene-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-scene-action]");
  if (!button) return;
  const scene = JSON.parse(button.dataset.randomEventScene);
  if (button.dataset.sceneAction === "edit") {
    openRandomEventSceneModal(scene);
    return;
  }
  if (button.dataset.sceneAction === "delete" && !window.confirm(`确定删除场景“${scene.name}”？`)) return;
  const deletion = button.dataset.sceneAction === "delete";
  const payload = {...scene, enabled: deletion ? scene.enabled : !scene.enabled};
  try {
    await runMutation(button, deletion ? "删除中…" : "保存中…", async () => {
      const updated = await requestGame(`/api/game/random-events/scenes/${scene.id}`, {
        method: deletion ? "DELETE" : "PUT",
        headers: configurationHeaders(),
        ...(deletion ? {} : {headers: {"Content-Type": "application/json", ...configurationHeaders()}, body: JSON.stringify(payload)}),
      });
      configurationVersion = updated.version;
      await loadRandomEvents();
    });
    setResult(deletion ? "场景已删除" : `场景已${scene.enabled ? "停用" : "启用"}`, "success");
  } catch (error) {
    setResult(`更新失败（${error.message}）`, "error");
  }
});
document.querySelector("#random-event-add-scene").addEventListener("change", renderRandomEventAddTemplates);
randomEventAddModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-random-event-add-modal]")) {
    closeRandomEventAddModal();
    return;
  }
  if (event.target.id !== "save-random-event-add") return;
  const groupInput = document.querySelector("#random-event-add-group");
  const groupId = groupInput.value;
  if (!groupId) {
    setResult("请选择活动群", "error");
    return;
  }
  const groupName = groupInput.selectedOptions[0].textContent;
  const scheduledAt = document.querySelector("#random-event-add-scheduled-at").value;
  if (!scheduledAt) {
    setResult("请选择今日未来的开始时间", "error");
    return;
  }
  const button = event.target;
  try {
    await runMutation(button, "补充中…", async () => {
      const created = await requestGame("/api/game/random-events/today", {
        method: "POST", headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({
          group_chat_id: groupId,
          scene_id: document.querySelector("#random-event-add-scene").value,
          event_name: document.querySelector("#random-event-add-template").value,
          scheduled_at: `${scheduledAt}:00+08:00`,
        }),
      });
      configurationVersion = created.version;
      closeRandomEventAddModal();
      await loadRandomEvents();
    });
    setResult(`今日随机事件已补充到「${groupName}」`, "success");
  } catch (error) {
    setResult(`补充失败（${error.message}）`, "error");
  }
});
document.querySelector("#today-random-event-list").addEventListener("click", async (event) => {
  const adjustButton = event.target.closest("button[data-adjust-random-event]");
  if (adjustButton) {
    openRandomEventTimeModal(adjustButton);
    return;
  }
  const detailButton = event.target.closest("button[data-view-random-event-details]");
  if (detailButton) {
    try {
      await openRandomEventDetailsModal(detailButton.dataset.viewRandomEventDetails);
    } catch (error) {
      setResult(`获取详情失败（${error.message}）`, "error");
    }
    return;
  }
  const triggerButton = event.target.closest("button[data-trigger-random-event]");
  const deleteButton = event.target.closest("button[data-delete-random-event]");
  if (deleteButton) {
    if (!window.confirm("确定移除这个待开始事件吗？")) return;
    try {
      await runMutation(deleteButton, "移除中…", async () => {
        const removed = await requestGame(`/api/game/random-events/today/${deleteButton.dataset.deleteRandomEvent}`, {
          method: "DELETE", headers: configurationHeaders(),
        });
        configurationVersion = removed.version;
        await loadRandomEvents();
      });
      setResult("今日随机事件已移除", "success");
    } catch (error) {
      setResult(`移除失败（${error.message}）`, "error");
    }
    return;
  }
  if (!triggerButton) return;
  try {
    await runMutation(triggerButton, "触发中…", async () => {
      const updated = await requestGame(`/api/game/random-events/today/${triggerButton.dataset.triggerRandomEvent}/trigger`, {
        method: "POST", headers: configurationHeaders(),
      });
      configurationVersion = updated.version;
      await loadRandomEvents();
    });
    setResult("随机事件已开始报名", "success");
  } catch (error) {
    setResult(`立即触发失败（${error.message}）`, "error");
  }
});
document.querySelector("#random-event-history-list").addEventListener("click", async (event) => {
  const detailButton = event.target.closest("button[data-view-random-event-details]");
  if (!detailButton) return;
  try {
    await openRandomEventDetailsModal(detailButton.dataset.viewRandomEventDetails);
  } catch (error) {
    setResult(`获取详情失败（${error.message}）`, "error");
  }
});
document.querySelector("#random-event-submission-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-random-event-submission-id]");
  if (!button) return;
  try {
    await runMutation(button, "加载中…", () => openRandomEventSubmissionModal(button.dataset.randomEventSubmissionId));
  } catch (error) {
    setResult(`读取投稿失败（${error.message}）`, "error");
  }
});
randomEventSubmissionModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-random-event-submission-modal]")) {
    closeRandomEventSubmissionModal();
    return;
  }
  if (event.target.id === "add-random-event-submission-role") {
    renderRandomEventSubmissionRole();
    return;
  }
  if (event.target.id === "add-random-event-submission-event") {
    renderRandomEventSubmissionEvent();
    return;
  }
  const removeRole = event.target.closest("[data-remove-submission-role]");
  if (removeRole) {
    removeRole.closest(".scene-seat-row").remove();
    return;
  }
  const removeEvent = event.target.closest("[data-remove-submission-event]");
  if (removeEvent) {
    removeEvent.closest(".scene-opening-row").remove();
    return;
  }
  const submissionId = randomEventSubmissionModal.dataset.submissionId;
  if (!submissionId) return;
  const button = event.target.closest("#save-random-event-submission, #approve-random-event-submission, #reject-random-event-submission");
  if (!button) return;
  try {
    await runMutation(button, "处理中…", async () => {
      if (button.id === "save-random-event-submission") {
        await requestGame(`/api/game/random-events/submissions/${submissionId}`, {
          method: "PATCH",
          headers: {"Content-Type": "application/json", "Idempotency-Key": idempotencyKey()},
          body: JSON.stringify({content: randomEventSubmissionContentFromModal()}),
        });
        setResult("投稿修改已保存", "success");
        await openRandomEventSubmissionModal(submissionId);
        return;
      }
      if (button.id === "approve-random-event-submission") {
        await requestGame(`/api/game/random-events/submissions/${submissionId}/approve`, {
          method: "POST", headers: {"Idempotency-Key": idempotencyKey()},
        });
        setResult("投稿已通过，场景与奖励已生效", "success");
      } else {
        const reason = document.querySelector("#random-event-submission-rejection-reason").value.trim();
        if (!reason) throw new Error("请填写拒绝原因");
        await requestGame(`/api/game/random-events/submissions/${submissionId}/reject`, {
          method: "POST",
          headers: {"Content-Type": "application/json", "Idempotency-Key": idempotencyKey()},
          body: JSON.stringify({reason}),
        });
        setResult("投稿已拒绝", "success");
      }
      closeRandomEventSubmissionModal();
      await loadRandomEventSubmissions();
    });
  } catch (error) {
    setResult(`审核操作失败（${error.message}）`, "error");
  }
});
randomEventDetailsModal.addEventListener("click", (event) => {
  if (event.target.closest("[data-close-random-event-details-modal]")) randomEventDetailsModal.hidden = true;
});
randomEventTimeModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-random-event-time-modal]")) {
    closeRandomEventTimeModal();
    return;
  }
  if (event.target.id !== "save-random-event-time") return;
  const scheduledAt = document.querySelector("#random-event-scheduled-at").value;
  if (!scheduledAt) return;
  const button = event.target;
  try {
    await runMutation(button, "保存中…", async () => {
      const updated = await requestGame(`/api/game/random-events/today/${randomEventTimeModal.dataset.scheduleId}`, {
        method: "PATCH", headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({scheduled_at: `${scheduledAt}:00+08:00`}),
      });
      configurationVersion = updated.version;
      closeRandomEventTimeModal();
      await loadRandomEvents();
    });
    setResult("今日事件时间已调整", "success");
  } catch (error) {
    setResult(`调整失败（${error.message}）`, "error");
  }
});
hideAndSeekSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-hide-and-seek-settings-modal]")) {
    closeHideAndSeekSettingsModal();
    return;
  }
  if (event.target.id !== "save-hide-and-seek-settings") return;
  const button = event.target;
  const settings = {
    enabled: document.querySelector("#hide-and-seek-enabled").checked,
    entry_fee: Number(document.querySelector("#hide-and-seek-entry-fee").value),
    win_reward: Number(document.querySelector("#hide-and-seek-win-reward").value),
    daily_limit: Number(document.querySelector("#hide-and-seek-daily-limit").value),
    selection_timeout_minutes: Number(document.querySelector("#hide-and-seek-timeout").value),
  };
  try {
    await runMutation(button, "保存中…", async () => {
      hideAndSeekSettings = await requestGame("/api/game/hide-and-seek/settings", {
        method: "PATCH", headers: {"Content-Type": "application/json", ...configurationHeaders()}, body: JSON.stringify(settings),
      });
      configurationVersion = hideAndSeekSettings.version;
      renderHideAndSeekSettings(hideAndSeekSettings);
      closeHideAndSeekSettingsModal();
    });
    setResult("躲猫猫规则已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
memoryAssessmentSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-memory-assessment-settings-modal]")) {
    closeMemoryAssessmentSettingsModal();
    return;
  }
  if (event.target.id !== "save-memory-assessment-settings") return;
  const levels = document.querySelector("#memory-assessment-levels").value.trim().split("\n").filter(Boolean).map((line, index) => {
    const [answerLength, reward] = line.split(",").map((value) => Number(value.trim()));
    return {level: index + 1, answer_length: answerLength, reward};
  });
  const settings = {
    enabled: document.querySelector("#memory-assessment-enabled").checked,
    single_daily_limit: Number(document.querySelector("#memory-assessment-daily-limit").value),
    single_recall_seconds: Number(document.querySelector("#memory-assessment-single-seconds").value),
    single_answer_timeout_seconds: Number(document.querySelector("#memory-assessment-single-answer-timeout").value),
    single_decision_timeout_seconds: Number(document.querySelector("#memory-assessment-single-decision-timeout").value),
    duel_recall_seconds: Number(document.querySelector("#memory-assessment-duel-seconds").value),
    duel_difficulty_level: Number(document.querySelector("#memory-assessment-duel-level").value),
    duel_base_pool: Number(document.querySelector("#memory-assessment-base-pool").value),
    duel_wrong_freeze: Number(document.querySelector("#memory-assessment-wrong-freeze").value),
    duel_wrong_limit: Number(document.querySelector("#memory-assessment-wrong-limit").value),
    duel_signup_timeout_minutes: Number(document.querySelector("#memory-assessment-signup-timeout").value),
    duel_answer_timeout_minutes: Number(document.querySelector("#memory-assessment-timeout").value),
    character_set: document.querySelector("#memory-assessment-character-set").value,
    levels,
  };
  try {
    await runMutation(event.target, "保存中…", async () => {
      memoryAssessmentSettings = await requestGame("/api/game/memory-assessment/settings", {
        method: "PATCH", headers: {"Content-Type": "application/json", ...configurationHeaders()}, body: JSON.stringify(settings),
      });
      configurationVersion = memoryAssessmentSettings.version;
      renderMemoryAssessmentSettings(memoryAssessmentSettings);
      closeMemoryAssessmentSettingsModal();
    });
    setResult("记忆考核规则已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
undercoverSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-undercover-settings-modal]")) {
    closeUndercoverSettingsModal();
    return;
  }
  if (event.target.id !== "save-undercover-settings") return;
  const roles = [...document.querySelectorAll(".undercover-role-row")].map((row) => ({
    player_count: Number(row.dataset.playerCount),
    civilian_count: Number(row.querySelector("[data-undercover-civilian]").value),
    undercover_count: Number(row.querySelector("[data-undercover-undercover]").value),
    whiteboard_count: Number(row.querySelector("[data-undercover-whiteboard]").value),
  }));
  const settings = {
    enabled: document.querySelector("#undercover-enabled").checked,
    vote_seconds: Number(document.querySelector("#undercover-vote-seconds").value),
    signup_timeout_minutes: Number(document.querySelector("#undercover-signup-timeout").value),
    whiteboard_win_remaining: Number(document.querySelector("#undercover-whiteboard-threshold").value),
    roles,
  };
  try {
    await runMutation(event.target, "保存中…", async () => {
      undercoverSettings = await requestGame("/api/game/undercover/settings", {
        method: "PATCH", headers: {"Content-Type": "application/json", ...configurationHeaders()}, body: JSON.stringify(settings),
      });
      configurationVersion = undercoverSettings.version;
      renderUndercoverSettings(undercoverSettings);
      closeUndercoverSettingsModal();
    });
    setResult("谁是卧底规则已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
blameBombSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-blame-bomb-settings-modal]")) {
    closeBlameBombSettingsModal();
    return;
  }
  if (event.target.id !== "save-blame-bomb-settings") return;
  const durations = [...document.querySelectorAll("#blame-bomb-duration-inputs .undercover-role-row")].map((row) => ({
    player_count: Number(row.dataset.playerCount),
    minimum_seconds: Number(row.querySelector("[data-blame-minimum]").value),
    maximum_seconds: Number(row.querySelector("[data-blame-maximum]").value),
  }));
  const settings = {
    enabled: document.querySelector("#blame-bomb-enabled").checked,
    signup_timeout_seconds: Number(document.querySelector("#blame-bomb-signup-seconds").value),
    turn_timeout_seconds: Number(document.querySelector("#blame-bomb-turn-seconds").value),
    durations,
  };
  try {
    await runMutation(event.target, "保存中…", async () => {
      blameBombSettings = await requestGame("/api/game/blame-bomb/settings", {
        method: "PATCH", headers: {"Content-Type": "application/json", ...configurationHeaders()}, body: JSON.stringify(settings),
      });
      configurationVersion = blameBombSettings.version;
      closeBlameBombSettingsModal();
      await loadBlameBomb();
    });
    setResult("甩锅游戏规则已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
blameIncidentModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-blame-incident-modal]")) {
    closeBlameIncidentModal();
    return;
  }
  if (event.target.id !== "save-blame-incident") return;
  const incidentId = blameIncidentModal.dataset.incidentId;
  const keywords = document.querySelector("#blame-incident-keywords").value
    .split("\n").map((value) => value.trim()).filter(Boolean);
  const incident = {
    name: document.querySelector("#blame-incident-name").value.trim(),
    description: document.querySelector("#blame-incident-description").value.trim(),
    keywords,
    ...(incidentId ? {enabled: document.querySelector("#blame-incident-enabled").checked} : {}),
  };
  try {
    await runMutation(event.target, incidentId ? "保存中…" : "创建中…", async () => {
      const saved = await requestGame(
        incidentId ? `/api/game/blame-bomb/incidents/${incidentId}` : "/api/game/blame-bomb/incidents",
        {method: incidentId ? "PUT" : "POST", headers: {"Content-Type": "application/json", ...configurationHeaders()}, body: JSON.stringify(incident)},
      );
      configurationVersion = saved.version;
      closeBlameIncidentModal();
      await loadBlameBomb();
    });
    setResult(incidentId ? "事故卡已保存" : "事故卡已创建", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
document.querySelector("#blame-incident-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-blame-incident-action]");
  if (!button) return;
  const incident = JSON.parse(button.dataset.blameIncident);
  if (button.dataset.blameIncidentAction === "edit") {
    openBlameIncidentModal(incident);
    return;
  }
  const deletion = button.dataset.blameIncidentAction === "delete";
  if (deletion && !window.confirm(`确定删除事故卡“${incident.name}”？`)) return;
  try {
    await runMutation(button, deletion ? "删除中…" : "保存中…", async () => {
      const result = await requestGame(`/api/game/blame-bomb/incidents/${incident.id}`, {
        method: deletion ? "DELETE" : "PUT",
        ...(deletion
          ? {headers: configurationHeaders()}
          : {headers: {"Content-Type": "application/json", ...configurationHeaders()}, body: JSON.stringify({...incident, enabled: !incident.enabled})}),
      });
      configurationVersion = result.version;
      await loadBlameBomb();
    });
    setResult(deletion ? "事故卡已删除" : `事故卡已${incident.enabled ? "停用" : "启用"}`, "success");
  } catch (error) {
    setResult(`更新失败（${error.message}）`, "error");
  }
});
document.querySelector("#end-blame-bomb-session").addEventListener("click", async (event) => {
  if (!window.confirm("确定强制结束当前甩锅游戏并退回全部保证金？")) return;
  try {
    await runMutation(event.currentTarget, "结束中…", async () => {
      const result = await requestGame("/api/game/blame-bomb/end", {method: "POST"});
      if (!result.accepted) throw new Error("当前没有可结束的甩锅游戏");
      await loadBlameBomb();
    });
    setResult("当前甩锅游戏已处理", "success");
  } catch (error) {
    setResult(`结束失败（${error.message}）`, "error");
  }
});
aiAssistantSettingsModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-ai-assistant-settings-modal]")) {
    closeAiAssistantSettingsModal();
    return;
  }
  if (event.target.id !== "save-ai-assistant-settings") return;
  const settings = {
    enabled: document.querySelector("#ai-assistant-enabled").checked,
    trigger_prefixes: document.querySelector("#ai-assistant-trigger-prefixes").value.split("\n").map((value) => value.trim()).filter(Boolean),
    persona: document.querySelector("#ai-assistant-persona").value,
    system_prompt: document.querySelector("#ai-assistant-system-prompt").value,
    over_limit_reply: document.querySelector("#ai-assistant-over-limit-reply").value,
    failure_reply: document.querySelector("#ai-assistant-failure-reply").value,
    max_response_chars: Number(document.querySelector("#ai-assistant-max-chars").value),
    timeout_seconds: Number(document.querySelector("#ai-assistant-timeout").value),
    memory_enabled: document.querySelector("#ai-memory-enabled").checked,
    extraction_prompt: document.querySelector("#ai-memory-extraction-prompt").value,
    history_limit: aiAssistantSettings.history_limit,
    max_memory_chars: aiAssistantSettings.max_memory_chars,
    batch_message_threshold: Number(document.querySelector("#ai-memory-batch-threshold").value),
    max_entries_per_category: Number(document.querySelector("#ai-memory-max-entries").value),
    candidate_expiry_days: Number(document.querySelector("#ai-memory-candidate-expiry-days").value),
    quotas: aiAssistantSettings.quotas.map((quota) => ({
      rank_id: quota.rank_id,
      daily_limit: Number(document.querySelector(`[data-ai-quota="${quota.rank_id}"]`).value),
    })),
  };
  try {
    await runMutation(event.target, "保存中…", async () => {
      aiAssistantSettings = await requestGame("/api/ai-assistant/settings", {
        method: "PATCH", headers: {"Content-Type": "application/json", ...configurationHeaders()}, body: JSON.stringify(settings),
      });
      configurationVersion = aiAssistantSettings.version;
      renderAiAssistantSettings(aiAssistantSettings);
      closeAiAssistantSettingsModal();
    });
    setResult("AI 总监事配置已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
document.querySelector("#ai-knowledge-card-list").addEventListener("click", async (event) => {
  const row = event.target.closest("[data-ai-knowledge-card-id]");
  if (!row) return;
  const card = aiKnowledgeCards.find((item) => String(item.id) === row.dataset.aiKnowledgeCardId);
  if (!card) return;
  if (event.target.closest("[data-edit-ai-knowledge-card]")) {
    openAiKnowledgeCardModal(card);
    return;
  }
  const deleting = Boolean(event.target.closest("[data-delete-ai-knowledge-card]"));
  const toggling = Boolean(event.target.closest("[data-toggle-ai-knowledge-card]"));
  if (!deleting && !toggling) return;
  if (deleting && !window.confirm(`确认删除知识卡“${card.title}”？`)) return;
  try {
    await runMutation(event.target.closest("button"), "处理中…", async () => {
      const result = await requestGame(`/api/ai-knowledge-cards/${card.id}`, deleting ? {
        method: "DELETE", headers: configurationHeaders(),
      } : {
        method: "PUT", headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({
          topic: card.topic, title: card.title, keywords: card.keywords,
          content: card.content, enabled: !card.enabled, priority: card.priority,
        }),
      });
      configurationVersion = result.version;
      await reloadAiKnowledgeCards();
    });
    setResult(deleting ? "知识卡已删除" : `知识卡已${card.enabled ? "停用" : "启用"}`, "success");
  } catch (error) {
    setResult(`知识卡操作失败（${error.message}）`, "error");
  }
});
aiKnowledgeCardModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-ai-knowledge-card-modal]")) {
    closeAiKnowledgeCardModal();
    return;
  }
  if (event.target.id !== "save-ai-knowledge-card") return;
  const cardId = aiKnowledgeCardModal.dataset.cardId;
  const payload = {
    topic: document.querySelector("#ai-knowledge-card-topic").value,
    title: document.querySelector("#ai-knowledge-card-title").value.trim(),
    keywords: document.querySelector("#ai-knowledge-card-keywords").value.split("\n").map((value) => value.trim()).filter(Boolean),
    content: document.querySelector("#ai-knowledge-card-content").value.trim(),
    enabled: document.querySelector("#ai-knowledge-card-enabled").checked,
    priority: Number(document.querySelector("#ai-knowledge-card-priority").value),
  };
  try {
    await runMutation(event.target, "保存中…", async () => {
      const result = await requestGame(cardId ? `/api/ai-knowledge-cards/${cardId}` : "/api/ai-knowledge-cards", {
        method: cardId ? "PUT" : "POST",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify(payload),
      });
      configurationVersion = result.version;
      closeAiKnowledgeCardModal();
      await reloadAiKnowledgeCards();
    });
    setResult("知识卡已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});
employeeMemoryModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-employee-memory-modal]")) {
    closeEmployeeMemoryModal();
    return;
  }
  const platformId = employeeMemoryModal.dataset.platformId;
  if (event.target.id === "add-employee-impression") {
    const category = document.querySelector("#employee-memory-new-category").value;
    const content = document.querySelector("#employee-memory-new-content").value.trim();
    if (!content) {
      setResult("请填写稳定印象内容", "error");
      return;
    }
    try {
      await runMutation(event.target, "新增中…", async () => {
        const created = await requestGame(`/api/game/users/${platformId}/ai-impressions`, {
          method: "POST",
          headers: {"Content-Type": "application/json", ...configurationHeaders()},
          body: JSON.stringify({category, content}),
        });
        configurationVersion = created.version;
        document.querySelector("#employee-memory-new-content").value = "";
        await refreshEmployeeMemory();
      });
      setResult("稳定印象已新增并固定", "success");
    } catch (error) {
      setResult(`新增失败（${error.message}）`, "error");
    }
    return;
  }
  if (event.target.id === "clear-employee-memory") {
    if (!window.confirm("确认清空该玩家的稳定印象和候选？旧版备份会保留。")) return;
    try {
      await runMutation(event.target, "清空中…", async () => {
        const updated = await requestGame(`/api/game/users/${platformId}/ai-memory`, {
          method: "DELETE", headers: configurationHeaders(),
        });
        configurationVersion = updated.version;
        await refreshEmployeeMemory();
      });
      setResult("玩家稳定印象和候选已清空", "success");
    } catch (error) {
      setResult(`清空失败（${error.message}）`, "error");
    }
    return;
  }
  const actionButton = event.target.closest("[data-impression-edit], [data-impression-pin], [data-impression-delete]");
  if (!actionButton) return;
  const entryId = actionButton.dataset.impressionEdit || actionButton.dataset.impressionPin || actionButton.dataset.impressionDelete;
  const entry = currentEmployeeMemory?.impressions.find((item) => String(item.id) === entryId);
  if (!entry) return;
  if (actionButton.dataset.impressionDelete && !window.confirm(`确认删除“${entry.content}”？`)) return;
  let content = entry.content;
  if (actionButton.dataset.impressionEdit) {
    const edited = window.prompt("编辑稳定印象", entry.content);
    if (edited === null) return;
    content = edited.trim();
    if (!content) {
      setResult("稳定印象内容不能为空", "error");
      return;
    }
  }
  try {
    await runMutation(actionButton, "处理中…", async () => {
      const deleting = Boolean(actionButton.dataset.impressionDelete);
      const updated = await requestGame(`/api/game/users/${platformId}/ai-impressions/${entryId}`, deleting ? {
        method: "DELETE", headers: configurationHeaders(),
      } : {
        method: "PUT", headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({
          category: entry.category,
          content,
          pinned: actionButton.dataset.impressionPin ? !entry.pinned : entry.pinned,
        }),
      });
      configurationVersion = updated.version;
      await refreshEmployeeMemory();
    });
    setResult(actionButton.dataset.impressionDelete ? "稳定印象已删除" : "稳定印象已更新", "success");
  } catch (error) {
    setResult(`操作失败（${error.message}）`, "error");
  }
});
hideAndSeekSceneModal.addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-hide-and-seek-scene-modal]")) {
    closeHideAndSeekSceneModal();
    return;
  }
  if (event.target.id !== "save-hide-and-seek-scene") return;
  const name = document.querySelector("#hide-and-seek-scene-name").value.trim();
  if (!name) {
    setResult("请填写地点名称", "error");
    return;
  }
  const button = event.target;
  const sceneId = hideAndSeekSceneModal.dataset.sceneId;
  try {
    await runMutation(button, sceneId ? "保存中…" : "创建中…", async () => {
      const scene = await requestGame(
        sceneId ? `/api/game/hide-and-seek/scenes/${sceneId}` : "/api/game/hide-and-seek/scenes",
        {
          method: sceneId ? "PUT" : "POST",
          headers: {"Content-Type": "application/json", ...configurationHeaders()},
          body: JSON.stringify({name, ...(sceneId ? {enabled: hideAndSeekSceneModal.dataset.enabled === "true"} : {})}),
        },
      );
      configurationVersion = scene.version;
      closeHideAndSeekSceneModal();
      await loadHideAndSeek();
    });
    setResult(sceneId ? "躲猫猫地点已保存" : "躲猫猫地点已创建", "success");
  } catch (error) {
    setResult(error.message === "躲猫猫地点名称已存在" ? "地点已存在，请直接编辑现有地点。" : `保存失败（${error.message}）`, "error");
  }
});
document.querySelector("#hide-and-seek-scene-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-hide-and-seek-scene-action]");
  if (!button) return;
  const scene = JSON.parse(button.dataset.hideAndSeekScene);
  if (button.dataset.hideAndSeekSceneAction === "edit") {
    openHideAndSeekSceneModal(scene);
    return;
  }
  const deletion = button.dataset.hideAndSeekSceneAction === "delete";
  if (deletion && !window.confirm(`确定删除地点“${scene.name}”？`)) return;
  try {
    await runMutation(button, deletion ? "删除中…" : "保存中…", async () => {
      const updated = await requestGame(`/api/game/hide-and-seek/scenes/${scene.id}`, {
        method: deletion ? "DELETE" : "PUT",
        ...(deletion
          ? {headers: configurationHeaders()}
          : {headers: {"Content-Type": "application/json", ...configurationHeaders()}, body: JSON.stringify({...scene, enabled: !scene.enabled})}),
      });
      configurationVersion = updated.version;
      await loadHideAndSeek();
    });
    setResult(deletion ? "地点已删除" : `地点已${scene.enabled ? "停用" : "启用"}`, "success");
  } catch (error) {
    setResult(`更新失败（${error.message}）`, "error");
  }
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !groupChatModal.hidden) closeGroupChatModal();
  if (event.key === "Escape" && !employeeGroupMessagesModal.hidden) employeeGroupMessagesModal.hidden = true;
  if (event.key === "Escape" && !templateModal.hidden) closeTemplateModal();
  if (event.key === "Escape" && !settingsModal.hidden) closeSettingsModal();
  if (event.key === "Escape" && !profileSettingsModal.hidden) closeProfileSettingsModal();
  if (event.key === "Escape" && !employeeProfileModal.hidden) closeEmployeeProfileModal();
  if (event.key === "Escape" && !randomEventDetailsModal.hidden) randomEventDetailsModal.hidden = true;
  if (event.key === "Escape" && !activitySettingsModal.hidden) closeActivitySettingsModal();
  if (event.key === "Escape" && !numberBombSettingsModal.hidden) closeNumberBombSettingsModal();
  if (event.key === "Escape" && !neverHaveIEverSettingsModal.hidden) closeNeverHaveIEverSettingsModal();
  if (event.key === "Escape" && !kingGameSettingsModal.hidden) closeKingGameSettingsModal();
  if (event.key === "Escape" && !texasHoldemSettingsModal.hidden) closeTexasHoldemSettingsModal();
  if (event.key === "Escape" && !clubEconomySettingsModal.hidden) closeClubEconomySettingsModal();

  if (event.key === "Escape" && !darkMarketSettingsModal.hidden) closeDarkMarketSettingsModal();
  if (event.key === "Escape" && !darkMarketDetailModal.hidden) closeDarkMarketDetailModal();
  if (event.key === "Escape" && !companyLotterySettingsModal.hidden) closeCompanyLotterySettingsModal();
  if (event.key === "Escape" && !randomEventSettingsModal.hidden) closeRandomEventSettingsModal();
  if (event.key === "Escape" && !randomEventSceneModal.hidden) closeRandomEventSceneModal();
  if (event.key === "Escape" && !randomEventTimeModal.hidden) closeRandomEventTimeModal();
  if (event.key === "Escape" && !randomEventAddModal.hidden) closeRandomEventAddModal();
  if (event.key === "Escape" && !hideAndSeekSettingsModal.hidden) closeHideAndSeekSettingsModal();
  if (event.key === "Escape" && !hideAndSeekSceneModal.hidden) closeHideAndSeekSceneModal();
  if (event.key === "Escape" && !blameBombSettingsModal.hidden) closeBlameBombSettingsModal();
  if (event.key === "Escape" && !blameIncidentModal.hidden) closeBlameIncidentModal();
  if (event.key === "Escape" && !aiAssistantSettingsModal.hidden) closeAiAssistantSettingsModal();
  if (event.key === "Escape" && !aiKnowledgeCardModal.hidden) closeAiKnowledgeCardModal();
  if (event.key === "Escape" && !employeeMemoryModal.hidden) closeEmployeeMemoryModal();
});
document.querySelector("#item-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(event.currentTarget));
  const button = event.currentTarget.querySelector("button[type=submit]");
  try {
    await runMutation(button, "校验中…", async () => {
      const limitValue = (values.daily_purchase_limit || "").trim();
      await previewShopRows([{row: 2, operation: "create", public_number: null, values: {
          name: values.name.trim(), description: values.description.trim(),
          price: Number(values.price),
          stock: Number(values.stock),
          enabled: true, unlimited_stock: values.unlimited_stock === "on",
          category: (values.category || "").trim() || null,
          daily_purchase_limit: limitValue === "" ? null : Number(limitValue),
          minimum_rank_order: null,
          effect_type: values.effect_type === "none" ? null : values.effect_type,
          effect_config: readShopEffectFields(document.querySelector("#shop-create-effect-fields")),
      }}]);
    });
  } catch (error) {
    setResult(`预览失败（${error.message}）`, "error");
  }
});

document.querySelector("#shop-list").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-shop-item-details], [data-shop-item-edit]");
  if (!button) return;
  const item = shopCatalogItems.get(Number(button.closest("[data-shop-item]").dataset.shopItem));
  openShopItemModal(item, button.hasAttribute("data-shop-item-edit"), button);
});

document.querySelector("#shop-item-modal").addEventListener("click", async (event) => {
  if (event.target.closest("[data-close-shop-item-modal]")) return closeShopItemModal();
  const edit = event.target.closest("[data-shop-item-edit]");
  if (edit) return openShopItemModal(shopCatalogItems.get(Number(edit.closest("[data-shop-item]").dataset.shopItem)), true);
  const button = event.target.closest("button[data-save-shop-item], button[data-delete-shop-item], button[data-restore-shop-item]");
  if (!button) return;
  const row = button.closest("[data-shop-item]");
  const item = shopCatalogItems.get(Number(row.dataset.shopItem));
  const operation = button.hasAttribute("data-delete-shop-item") ? "delete" : button.hasAttribute("data-restore-shop-item") ? "restore" : "update";
  if (operation === "update" && !row.reportValidity()) return;
  const rankValue = row.querySelector("[data-item-rank]")?.value;
  const limitValue = row.querySelector("[data-item-daily-limit]")?.value.trim();
  const payload = operation === "update" ? {
    name: row.querySelector("[data-item-name]").value.trim(),
    description: row.querySelector("[data-item-description]").value.trim(),
    enabled: row.querySelector("[data-item-enabled]").checked,
    minimum_rank_order: rankValue ? Number(rankValue) : null,
    unlimited_stock: row.querySelector("[data-item-unlimited]").checked,
    stock: Number(row.querySelector("[data-item-stock]").value),
    price: Number(row.querySelector("[data-item-price]").value),
    category: row.querySelector("[data-item-category]").value.trim() || null,
    daily_purchase_limit: limitValue === "" ? null : Number(limitValue),
    effect_type: row.querySelector("[data-item-effect]").value === "none" ? null : row.querySelector("[data-item-effect]").value,
    effect_config: readShopEffectFields(row.querySelector("[data-item-effect-fields]")),
  } : {};
  if (document.querySelector('#shop-item-modal [data-busy="true"]')) return;
  const errorMessage = document.querySelector("#shop-item-modal-error");
  errorMessage.hidden = true;
  try {
    await runMutation(button, "校验中…", async () => {
      await previewShopRows([{row: 2, operation, public_number: item.public_number,
        id: item.id, configuration_version: item.configuration_version, system_key: item.system_key,
        base_stock: item.stock, values: operation === "update" ? payload : {},
      }], operation === "update" && payload.stock !== item.stock);
    });
    closeShopItemModal();
  } catch (error) {
    errorMessage.textContent = `预览失败（${error.message}）`;
    errorMessage.hidden = false;
    setResult(`预览失败（${error.message}）`, "error");
  }
});

document.querySelector("#shop-item-modal").addEventListener("submit", (event) => {
  event.preventDefault();
  event.target.querySelector("[data-save-shop-item]")?.click();
});
document.querySelector("#shop-item-modal").addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    event.stopPropagation();
    closeShopItemModal();
  }
  if (event.key !== "Tab") return;
  const controls = [...event.currentTarget.querySelectorAll("button, input, select, textarea")].filter((control) => !control.disabled && control.getClientRects().length);
  const first = controls[0];
  const last = controls[controls.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
});
document.querySelector("#shop-item-modal").addEventListener("change", (event) => {
  invalidateShopPreview();
  if (!event.target.matches("[data-item-effect]")) return;
  const row = event.target.closest("[data-shop-item]");
  const effect = shopEffectMetadata.types.find((item) => item.code === event.target.value);
  row.querySelector("[data-item-effect-fields]").innerHTML = shopEffectFields(effect.code, effect.defaults);
});
document.querySelector("#shop-item-modal").addEventListener("input", invalidateShopPreview);
document.querySelector("#item-form").addEventListener("input", invalidateShopPreview);
document.querySelector("#shop-create-effect").addEventListener("change", (event) => {
  invalidateShopPreview();
  const effect = shopEffectMetadata.types.find((item) => item.code === event.target.value);
  document.querySelector("#shop-create-effect-fields").innerHTML = shopEffectFields(effect.code, effect.defaults);
});
document.querySelector("#shop-include-deleted").addEventListener("change", () => void loadShop(1));
document.querySelector("#shop-sync-stock").addEventListener("change", invalidateShopPreview);
for (const [selector, endpoint, filename] of [
  ["#shop-excel-export", "export", "商品列表.xlsx"],
  ["#shop-excel-template", "template", "商品导入模板.xlsx"],
]) {
  document.querySelector(selector).addEventListener("click", async (event) => {
    const button = event.currentTarget;
    try {
      await runMutation(button, "下载中…", async () => {
        const response = await fetch(`/api/game/shop/excel/${endpoint}?include_deleted=${document.querySelector("#shop-include-deleted").checked}`, {headers: headers()});
        if (!response.ok) throw new Error(await responseError(response));
        downloadShopBlob(await response.blob(), filename);
      });
    } catch (error) {
      setResult(`下载失败（${error.message}）`, "error");
    }
  });
}
document.querySelector("#shop-excel-import").addEventListener("click", () => document.querySelector("#shop-excel-file").click());
document.querySelector("#shop-excel-file").addEventListener("change", async (event) => {
  const input = event.currentTarget;
  const file = input.files[0];
  if (!file) return;
  invalidateShopPreview();
  const generation = shopPreviewGeneration;
  try {
    if (!file.name.toLowerCase().endsWith(".xlsx") || file.size > 5 * 1024 * 1024) throw new Error("请选择不超过 5MB 的 .xlsx 文件");
    await runMutation(document.querySelector("#shop-excel-import"), "上传校验中…", async () => {
      const payload = new FormData();
      payload.append("file", file);
      payload.append("synchronize_stock", String(document.querySelector("#shop-sync-stock").checked));
      const preview = await requestGame("/api/game/shop/excel/preview", {method: "POST", body: payload});
      if (generation === shopPreviewGeneration) renderShopPreview(preview);
    });
  } catch (error) {
    setResult(`上传校验失败（${error.message}）`, "error");
  } finally {
    input.value = "";
  }
});
document.querySelector("#shop-import-preview").addEventListener("change", updateShopConfirmButton);
document.querySelector("#shop-import-preview").addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.hasAttribute("data-shop-preview-close")) return invalidateShopPreview();
  if (button.hasAttribute("data-shop-error-report")) {
    const bytes = Uint8Array.from(atob(shopChangePreview.error_report), (character) => character.charCodeAt(0));
    return downloadShopBlob(new Blob([bytes], {type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}), "商品导入错误报告.xlsx");
  }
  if (!button.hasAttribute("data-shop-preview-confirm") || !shopChangePreview?.batch_id) return;
  const batchId = shopChangePreview.batch_id;
  const acknowledgements = [...document.querySelectorAll("[data-shop-risk]:checked")].map((checkbox) => checkbox.dataset.shopRisk);
  try {
    await runMutation(button, "执行中…", async () => {
      const result = await requestGame(`/api/game/shop/changes/${batchId}/confirm`, {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({acknowledgements}),
      });
      invalidateShopPreview();
      document.querySelector("#item-form").reset();
      document.querySelector("#shop-create-effect-fields").innerHTML = "";
      await loadShop(shopPage);
      setResult(`商品操作已完成，共处理 ${result.count} 件商品`, "success");
    });
  } catch (error) {
    setResult(`执行失败（${error.message}）；如提示冲突，请重新预览`, "error");
  } finally {
    updateShopConfirmButton();
  }
});

document.querySelector("#shop-scene-job-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-retry-shop-scene]");
  if (!button) return;
  try {
    await runMutation(button, "重试中…", async () => {
      await requestGame(`/api/game/shop/scene-jobs/${button.dataset.retryShopScene}/retry`, {method: "POST"});
      await loadShop(shopPage);
    });
    setResult("场景生成任务已重新排队", "success");
  } catch (error) {
    setResult(`重试失败（${error.message}）`, "error");
  }
});

document.querySelector("#shop-common-state-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-end-shop-state]");
  if (!button) return;
  if (!window.confirm("确认强制结束这条常识改变状态？该操作不会退款。")) return;
  try {
    await runMutation(button, "结束中…", async () => {
      await requestGame(`/api/game/shop/common-states/${button.dataset.endShopState}/end`, {method: "POST"});
      await loadShop(shopPage);
    });
    setResult("常识改变状态已结束", "success");
  } catch (error) {
    setResult(`结束失败（${error.message}）`, "error");
  }
});

document.querySelector("#admin-account-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button[type=submit]");
  const values = Object.fromEntries(new FormData(event.currentTarget));
  try {
    await runMutation(button, "创建中…", async () => {
      await requestGame("/api/admins", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(values),
      });
      event.currentTarget.reset();
      await loadAdministrators();
    });
    setResult("管理员账号已创建", "success");
  } catch (error) {
    setResult(`创建失败（${error.message}）`, "error");
  }
});

document.querySelector("#admin-account-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-admin-action]");
  if (!button) return;
  const {adminAction, adminId, adminActive} = button.dataset;
  let body;
  let method = "PATCH";
  if (adminAction === "toggle") body = {active: adminActive !== "true"};
  if (adminAction === "password") {
    const password = window.prompt("输入新密码（至少 8 位）");
    if (password === null) return;
    body = {password};
  }
  if (adminAction === "delete") {
    if (!window.confirm("确定删除该管理员账号？该操作会使其所有会话立即失效。")) return;
    method = "DELETE";
  }
  try {
    await runMutation(button, adminAction === "delete" ? "删除中…" : "保存中…", async () => {
      await requestGame(`/api/admins/${adminId}`, {
        method,
        ...(body ? {headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {}),
      });
      await loadAdministrators();
    });
    setResult("管理员账号已更新", "success");
  } catch (error) {
    setResult(`更新失败（${error.message}）`, "error");
  }
});

document.querySelector("#edit-performance-settings").addEventListener("click", async (event) => {
  const current = performanceSettings?.maximum_duration_minutes ?? 360;
  const raw = window.prompt("输入公演最长持续分钟数（1–10080）", String(current));
  if (raw === null) return;
  const maximumDurationMinutes = Number(raw);
  if (!Number.isInteger(maximumDurationMinutes) || maximumDurationMinutes < 1 || maximumDurationMinutes > 10080) {
    setResult("请输入 1–10080 的整数分钟数", "error");
    return;
  }
  try {
    await runMutation(event.currentTarget, "保存中…", async () => {
      performanceSettings = await requestGame("/api/game/performances/settings", {
        method: "PATCH",
        headers: {"Content-Type": "application/json", ...configurationHeaders()},
        body: JSON.stringify({maximum_duration_minutes: maximumDurationMinutes}),
      });
      configurationVersion = performanceSettings.version ?? configurationVersion;
    });
    setResult("公演最长时长已保存", "success");
  } catch (error) {
    setResult(`保存失败（${error.message}）`, "error");
  }
});

document.querySelector("#performances-view").addEventListener("click", async (event) => {
  const messagesButton = event.target.closest("button[data-performance-messages]");
  if (messagesButton) {
    try {
      await openPerformanceMessagesModal(messagesButton.dataset.performanceMessages);
    } catch (error) {
      setResult(`读取演出记录失败（${error.message}）`, "error");
    }
    return;
  }
  const extensionButton = event.target.closest("button[data-performance-extension-action]");
  if (extensionButton) {
    const {performanceExtensionAction: action, extensionId: id} = extensionButton.dataset;
    let reason = null;
    if (action === "reject") {
      reason = window.prompt("请输入拒绝原因");
      if (reason === null) return;
      if (!reason.trim()) {
        setResult("原因不能为空", "error");
        return;
      }
    } else if (!window.confirm("确认批准该延期申请？")) {
      return;
    }
    try {
      await runMutation(extensionButton, "处理中…", async () => {
        await requestGame(`/api/game/performance-extensions/${id}/${action}`, {
          method: "POST",
          headers: {"Content-Type": "application/json", "Idempotency-Key": idempotencyKey()},
          body: JSON.stringify(reason === null ? {} : {reason: reason.trim()}),
        });
        await loadPerformances();
      });
      setResult("延期申请已处理", "success");
    } catch (error) {
      setResult(`处理失败（${error.message}）`, "error");
    }
    return;
  }
  const button = event.target.closest("button[data-performance-action]");
  if (!button) return;
  const {performanceAction: action, performanceId: id} = button.dataset;
  let body = null;
  if (action === "reject" || action === "cancel") {
    const reason = window.prompt(action === "reject" ? "请输入拒绝原因" : "请输入取消原因");
    if (reason === null) return;
    if (!reason.trim()) {
      setResult("原因不能为空", "error");
      return;
    }
    body = {reason: reason.trim()};
  } else if (!window.confirm("确认通过该公演预约？")) {
    return;
  }
  try {
    await runMutation(button, "处理中…", async () => {
      await requestGame(`/api/game/performances/${id}/${action}`, {
        method: "POST",
        headers: {"Content-Type": "application/json", "Idempotency-Key": idempotencyKey()},
        ...(body ? {body: JSON.stringify(body)} : {}),
      });
      await loadPerformances();
    });
    setResult("公演预约已处理", "success");
  } catch (error) {
    setResult(`处理失败（${error.message}）`, "error");
  }
});

document.querySelectorAll("[data-open-memory-assessment-settings]").forEach((button) => {
  button.addEventListener("click", () => void openMemoryAssessmentSettingsModal());
});

initializeManagementTabs();
initializePageSizeControls();
initializeListFilters();

async function restoreIdentity() {
  if (identity || (!token && !adminSession)) return;
  const response = await fetch("/api/auth/me", {headers: headers()});
  if (!response.ok) return;
  identity = await response.json();
  sessionStorage.setItem("dzmm-admin-identity", JSON.stringify(identity));
  setAuthenticated(true);
}

setAuthenticated(Boolean(token || adminSession));
if (token || adminSession) {
  void restoreIdentity().then(refresh);
  window.setInterval(refresh, 10000);
}
window.setInterval(renderLoginLease, 1000);
