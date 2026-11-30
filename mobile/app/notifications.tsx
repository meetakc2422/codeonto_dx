import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Linking, Pressable, ScrollView, StyleSheet, Switch, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Light } from '../constants/Colors';
import { PushToggles, disablePush, enablePush, loadToggles, pushEnabled, pushSupported, saveToggles } from '../services/push';

const C = Light;
const ROWS: [keyof PushToggles, string, string][] = [
  ['offline_alerts', 'Outlet goes offline', 'When one of your outlets goes offline during its opening hours.'],
  ['best_seller_alerts', 'Best seller out of stock', 'When one of an outlet’s top-selling items goes off the menu.'],
  ['online_alerts', 'Back online', 'When an outlet that was offline comes back.'],
];
const WHY: Record<string, string> = {
  denied: 'Notifications are switched off for this app in your phone’s settings. Turn them on there, then come back.',
  simulator: 'Notifications only work on a real phone, not in a simulator.',
  web: 'Notifications are only available in the phone app.',
  no_project: 'This build of the app isn’t set up for notifications yet.',
  error: 'We couldn’t switch notifications on. Try again in a moment.',
};

export default function NotificationsScreen() {
  const router = useRouter();
  const [on, setOn] = useState(false);
  const [toggles, setToggles] = useState<PushToggles | null>(null);
  const [busy, setBusy] = useState(true);
  const [problem, setProblem] = useState('');

  const load = useCallback(async () => {
    const enabled = await pushEnabled();
    setOn(enabled);
    setToggles(enabled ? await loadToggles() : null);
    setBusy(false);
  }, []);
  useEffect(() => { load(); }, [load]);

  const switchOn = async (v: boolean) => {
    setProblem(''); setBusy(true);
    if (v) {
      const r = await enablePush();
      if (r.ok) { setOn(true); setToggles(await loadToggles()); } else setProblem(WHY[r.reason] || WHY.error);
    } else { await disablePush(); setOn(false); setToggles(null); }
    setBusy(false);
  };
  const flip = async (k: keyof PushToggles, v: boolean) => {
    setToggles((t) => (t ? { ...t, [k]: v } : t));
    const saved = await saveToggles({ [k]: v });
    if (saved) setToggles(saved);
  };

  return (
    <SafeAreaView style={s.safe}>
      <View style={s.head}>
        <Pressable onPress={() => router.back()} hitSlop={10}><Text style={s.back}>‹ Back</Text></Pressable>
        <Text style={s.title}>Notifications</Text>
      </View>
      <ScrollView contentContainerStyle={s.body}>
        <View style={s.card}>
          <View style={s.row}>
            <View style={{ flex: 1 }}>
              <Text style={s.rowT}>Alerts on this phone</Text>
              <Text style={s.rowS}>Get a notification when something needs your attention at your outlets. You can switch this off at any time.</Text>
            </View>
            {busy ? <ActivityIndicator color={C.accent} /> : <Switch value={on} onValueChange={switchOn} disabled={!pushSupported} trackColor={{ true: C.accent }} />}
          </View>
          {problem ? <Text style={s.problem}>{problem}{problem === WHY.denied ? '' : ''}</Text> : null}
          {problem === WHY.denied ? <Pressable onPress={() => Linking.openSettings()}><Text style={s.link}>Open phone settings</Text></Pressable> : null}
          {!pushSupported ? <Text style={s.problem}>{WHY.web}</Text> : null}
        </View>

        {on && toggles ? (
          <View style={s.card}>
            <Text style={s.cardT}>Tell me when</Text>
            {ROWS.map(([k, t, sub]) => (
              <View key={k} style={s.row}>
                <View style={{ flex: 1 }}><Text style={s.rowT}>{t}</Text><Text style={s.rowS}>{sub}</Text></View>
                <Switch value={!!toggles[k]} onValueChange={(v) => flip(k, v)} trackColor={{ true: C.accent }} />
              </View>
            ))}
            <Text style={s.foot}>You only hear about outlets your login can see.</Text>
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: C.page },
  head: { paddingHorizontal: 18, paddingTop: 8, paddingBottom: 6 },
  back: { color: C.accent, fontSize: 15, fontWeight: '700', marginBottom: 6 },
  title: { color: C.ink, fontSize: 28, fontWeight: '800' },
  body: { padding: 18, gap: 14, maxWidth: 560, width: '100%', alignSelf: 'center' },
  card: { backgroundColor: C.tile, borderRadius: 20, padding: 16, gap: 14 },
  cardT: { color: C.ink, fontSize: 16, fontWeight: '800' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  rowT: { color: C.ink, fontSize: 15, fontWeight: '700' },
  rowS: { color: C.muted, fontSize: 13, marginTop: 2 },
  problem: { color: C.bad, fontSize: 13 },
  link: { color: C.accent, fontSize: 14, fontWeight: '700' },
  foot: { color: C.muted, fontSize: 12 },
});
