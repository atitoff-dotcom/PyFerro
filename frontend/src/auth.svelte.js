/**
 * Состояние сессии панели управления (/pyferro_admin).
 * Хранит строго паспортные поля из `SessionData`:
 * `{ userId, username, roles, isAdmin }`
 *
 * Допуск в `/pyferro_admin` разрешен ТОЛЬКО если у пользователя есть роль
 * `admin` или хотя бы одна роль `adm_*`.
 */

import { rpc, setStoredToken } from "./rpc.js";

export const authState = $state({
  userId: null,
  username: "guest",
  roles: [],
  isAdmin: false,
  loading: true,
});

export function canAccessAdminPanel() {
  if (authState.isAdmin) return true;
  return authState.roles.some((r) => r === "admin" || r.startsWith("adm_"));
}

export function hasAdminSection(section) {
  if (authState.isAdmin || authState.roles.includes("admin")) return true;
  return authState.roles.includes(`adm_${section}`);
}

export async function refreshSession() {
  authState.loading = true;
  try {
    let me = await rpc.call("auth.me");
    if ((!me || !me.user_id) && rpc.isRefreshTokensEnabled()) {
      const refreshed = await rpc.refreshAccessToken();
      if (refreshed && refreshed.token) {
        me = refreshed.user || (await rpc.call("auth.me"));
      }
    }
    authState.userId = me?.user_id ?? null;
    authState.username = me?.username || "guest";
    authState.roles = me?.roles || [];
    authState.isAdmin = Boolean(me?.is_admin);
    if (authState.userId) {
      if (rpc.isRefreshTokensEnabled()) {
        rpc.scheduleProactiveRefresh();
      }
      rpc.connect();
    } else {
      rpc.clearRefreshTimer();
    }
  } catch {
    rpc.clearRefreshTimer();
    authState.userId = null;
    authState.username = "guest";
    authState.roles = [];
    authState.isAdmin = false;
  } finally {
    authState.loading = false;
  }
}

export async function loginAdmin(username, password) {
  const res = await rpc.call("auth.login", { username, password });
  setStoredToken(res.token);
  if (rpc.isRefreshTokensEnabled()) {
    rpc.scheduleProactiveRefresh(res.expires_in);
  }
  const u = res.user;
  authState.userId = u.user_id;
  authState.username = u.username;
  authState.roles = u.roles || [];
  authState.isAdmin = Boolean(u.is_admin);
  rpc.connect();
  return u;
}

export async function logoutAdmin() {
  try {
    await rpc.call("auth.logout");
  } catch {
    // Игнорируем сетевые ошибки при выходе
  }
  rpc.notifyLogout();
  setStoredToken("");
  rpc.disconnect();
  authState.userId = null;
  authState.username = "guest";
  authState.roles = [];
  authState.isAdmin = false;
}

rpc.onPermissionDisconnect = () => {
  refreshSession();
};
