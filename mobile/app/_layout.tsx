import { Stack, useRouter, useSegments } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import React, { useEffect } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, useAuth } from '../context/AuthContext';
import { FilterProvider } from '../context/FilterContext';
import * as Notifications from 'expo-notifications';
import { pushSupported, resyncPush, routeFor } from '../services/push';

export { ErrorBoundary } from 'expo-router';
export const unstable_settings = { initialRouteName: '(tabs)' };

SplashScreen.preventAutoHideAsync();

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 1000 * 60 * 2 } } });

function Guard() {
  const { token, isLoading } = useAuth();
  const segments = useSegments();
  const router = useRouter();

  useEffect(() => {
    if (isLoading) return;
    const onLogin = segments[0] === 'login';
    if (!token && !onLogin) router.replace('/login');
    else if (token && onLogin) router.replace('/(tabs)');
  }, [token, isLoading, segments]);

  // a phone that had notifications on registers again after sign-in (tokens change); tapping a notification opens the right tab
  useEffect(() => { if (token) resyncPush(); }, [token]);
  useEffect(() => {
    if (!pushSupported) return;
    const sub = Notifications.addNotificationResponseReceivedListener((r) => router.push(routeFor(r.notification.request.content.data) as any));
    return () => sub.remove();
  }, []);

  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Screen name="(tabs)" />
      <Stack.Screen name="login" />
      <Stack.Screen name="notifications" />
    </Stack>
  );
}

export default function RootLayout() {
  useEffect(() => { SplashScreen.hideAsync(); }, []);
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <FilterProvider>
          <StatusBar style="dark" />
          <Guard />
        </FilterProvider>
      </AuthProvider>
    </QueryClientProvider>
  );
}
