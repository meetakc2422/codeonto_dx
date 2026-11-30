import { Platform } from 'react-native';
import * as Device from 'expo-device';
import * as Notifications from 'expo-notifications';
import Constants from 'expo-constants';
import { apiClient } from './api';
import { storage } from './storage';

/**
 * Push notifications are opt-in. Nothing here asks the phone for permission until the person switches notifications on in the
 * Notifications screen; after that the phone's Expo token is registered with the server (so the server knows where to send), and it
 * is removed again when notifications are switched off or the person signs out. Not available in the browser version.
 */
const ENABLED_KEY = 'ss_push_on';
const TOKEN_KEY = 'ss_push_token';

export type PushToggles = { offline_alerts: boolean; online_alerts: boolean; best_seller_alerts: boolean };
export type PushResult = { ok: true; token: string } | { ok: false; reason: 'web' | 'simulator' | 'denied' | 'no_project' | 'error'; detail?: string };

export const pushSupported = Platform.OS !== 'web';

// show alerts that arrive while the app is open, too
if (pushSupported) {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldPlaySound: true, shouldSetBadge: false, shouldShowBanner: true, shouldShowList: true }),
  });
}

async function expoToken(): Promise<PushResult> {
  if (!pushSupported) return { ok: false, reason: 'web' };
  if (!Device.isDevice) return { ok: false, reason: 'simulator' };  // pushes reach real phones only
  if (Platform.OS === 'android') {
    await Notifications.setNotificationChannelAsync('alerts', { name: 'Outlet alerts', importance: Notifications.AndroidImportance.HIGH });
  }
  const projectId = Constants.expoConfig?.extra?.eas?.projectId ?? (Constants as any).easConfig?.projectId;
  if (!projectId) return { ok: false, reason: 'no_project', detail: 'The app has no EAS project id yet (run `eas init`).' };
  try {
    const token = (await Notifications.getExpoPushTokenAsync({ projectId })).data;
    return { ok: true, token };
  } catch (e: any) {
    return { ok: false, reason: 'error', detail: String(e?.message || e).slice(0, 160) };
  }
}

async function register(token: string) {
  await apiClient.post('/push/device', { token, platform: Platform.OS, app_version: Constants.expoConfig?.version || '' });
  await storage.set(ENABLED_KEY, '1');
  await storage.set(TOKEN_KEY, token);
}

/** The person switched notifications on: ask the phone for permission (this is when the system prompt appears), then register. */
export async function enablePush(): Promise<PushResult> {
  if (!pushSupported) return { ok: false, reason: 'web' };
  if (!Device.isDevice) return { ok: false, reason: 'simulator' };
  let { status } = await Notifications.getPermissionsAsync();
  if (status !== 'granted') status = (await Notifications.requestPermissionsAsync()).status;
  if (status !== 'granted') return { ok: false, reason: 'denied' };
  const t = await expoToken();
  if (!t.ok) return t;
  try { await register(t.token); } catch (e: any) { return { ok: false, reason: 'error', detail: String(e?.message || e).slice(0, 160) }; }
  return t;
}

/** Switched off, or signed out: tell the server to stop sending to this phone. */
export async function disablePush(): Promise<void> {
  const token = await storage.get(TOKEN_KEY);
  await storage.remove(ENABLED_KEY);
  await storage.remove(TOKEN_KEY);
  if (token) { try { await apiClient.delete('/push/device', { data: { token } }); } catch { /* the server forgets it later, when Expo reports the phone gone */ } }
}

/** After sign-in or on app start: a phone that had notifications on re-registers (tokens change), without asking anything again. */
export async function resyncPush(): Promise<void> {
  if (!pushSupported || (await storage.get(ENABLED_KEY)) !== '1') return;
  const { status } = await Notifications.getPermissionsAsync();
  if (status !== 'granted') return;  // withdrawn in the phone's settings: the server learns when Expo reports the phone gone
  const t = await expoToken();
  if (t.ok) { try { await register(t.token); } catch { /* retried at the next start */ } }
}

export async function pushEnabled(): Promise<boolean> {
  return pushSupported && (await storage.get(ENABLED_KEY)) === '1';
}

export async function loadToggles(): Promise<PushToggles | null> {
  const token = await storage.get(TOKEN_KEY);
  if (!token) return null;
  try { return (await apiClient.get('/push/settings', { params: { token } })).data; } catch { return null; }
}

export async function saveToggles(patch: Partial<PushToggles>): Promise<PushToggles | null> {
  const token = await storage.get(TOKEN_KEY);
  if (!token) return null;
  try { return (await apiClient.patch('/push/settings', { token, ...patch })).data; } catch { return null; }
}

/** Where tapping a notification goes. */
export function routeFor(data: any): string {
  return data?.kind === 'oos' ? '/(tabs)/stockouts' : '/(tabs)/uptime';
}
