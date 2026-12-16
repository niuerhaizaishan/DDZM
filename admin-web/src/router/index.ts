import { createRouter, createWebHistory } from 'vue-router';
import { hasCredentials } from '../api/client';
import { useAuthStore } from '../stores/auth';
import { games, modules } from './catalog';

export const router = createRouter({
  history: createWebHistory(/^\/v2(?:\/|$)/.test(window.location.pathname) ? '/v2/' : '/'),
  routes: [
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue') },
    { path: '/', component: () => import('../layouts/AdminLayout.vue'), children: [
      { path: '', redirect: '/overview' },
      { path: 'games/:gameKey', name: 'game-detail', component: () => import('../views/GameDetailView.vue'), props: route => ({ gameKey: route.params.gameKey }), meta: { title: '小游戏详情', group: '玩法与活动' } },
      ...modules.map(module => ({
        path: module.path.slice(1), name: module.path.slice(1),
        meta: { title: module.title, group: module.group, superOnly: module.superOnly },
        component: module.path === '/overview' ? () => import('../views/OverviewView.vue')
          : module.path === '/games' ? () => import('../views/GamesHubView.vue')
          : module.path === '/reports' ? () => import('../views/ReportsView.vue')
          : module.path === '/employees' ? () => import('../views/EmployeesView.vue')
          : module.path === '/organization' ? () => import('../views/OrganizationView.vue')
          : module.path === '/group-chats' ? () => import('../views/GroupChatsView.vue')
          : module.path === '/qq-bridge' ? () => import('../views/QqBridgeView.vue')
          : module.path === '/settings' ? () => import('../views/SettingsView.vue')
          : module.path === '/shop' ? () => import('../views/ShopView.vue')
          : module.path === '/dark-market' ? () => import('../views/DarkMarketView.vue')
          : module.path === '/company-lottery' ? () => import('../views/CompanyLotteryView.vue')
          : module.path === '/department-allowance' ? () => import('../views/DepartmentAllowanceView.vue')
          : module.path === '/events' ? () => import('../views/EventsView.vue')
          : module.path === '/performances' ? () => import('../views/PerformancesView.vue')
          : module.path === '/stocks' ? () => import('../views/StocksView.vue')
          : module.path === '/relationships' ? () => import('../views/RelationshipsView.vue')
          : module.path === '/newcomer' ? () => import('../views/NewcomerView.vue')
          : module.path === '/workstation' ? () => import('../views/WorkstationView.vue')
          : module.path === '/honors' ? () => import('../views/HonorsView.vue')
          : module.path === '/birthday' ? () => import('../views/BirthdayView.vue')
          : module.path === '/estrus' ? () => import('../views/EstrusView.vue')
          : module.path === '/mistrealm' ? () => import('../views/MistrealmView.vue')
          : module.path === '/commands' ? () => import('../views/CommandsView.vue')
          : module.path === '/ai-assistant' ? () => import('../views/AiAssistantView.vue')
          : module.path === '/admins' ? () => import('../views/AdminsView.vue')
            : () => import('../views/OverviewView.vue'),
      })),
    ] },
    { path: '/:pathMatch(.*)*', redirect: '/overview' },
  ],
});

router.beforeEach(async to => {
  if (to.name === 'game-detail') {
    const game = games.find(g => g.id.replaceAll('_', '-') === to.params.gameKey);
    if (!game) return '/games';
    to.meta.title = game.title;
  }
  const auth = useAuthStore();
  if (to.name === 'login') return true;
  if (!hasCredentials()) return { name: 'login', query: { redirect: to.fullPath } };
  try { await auth.restore(); }
  catch { return { name: 'login', query: { redirect: to.fullPath, reason: 'verify' } }; }
  if (to.meta.superOnly && !auth.isSuperAdmin) return '/overview';
  return true;
});
router.afterEach(to => { document.title = `${to.meta.title || '登录'} · DZMM 管理控制台`; });
