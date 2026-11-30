import React, { useEffect, useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View, useWindowDimensions } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import Screen from '../../components/Screen';
import { Sparkline } from '../../components/charts';
import { Chip, Sheet } from '../../components/inbox';
import { ErrorBox, ago, inr, minutesText } from '../../components/ui';
import { CountUp, Reveal, SkeletonCards } from '../../components/motion';
import { useFilters } from '../../context/FilterContext';
import { apiClient, errorText } from '../../services/api';
import { Light } from '../../constants/Colors';

// Uptime as an inbox: the numbers in one line, filter chips pinned under them, and the outlets that need attention first, a few at a time.
const C = Light;
const SHOW = 5;
const STATUS: [string, string][] = [['attention', 'Needs attention'], ['offline', 'Offline now'], ['all', 'All outlets']];

function OutletCard({ o }: { o: any }) {
  return (
    <View style={s.card}>
      <View style={s.top}>
        <View style={{ flex: 1 }}>
          <Text style={s.name} numberOfLines={1}>{o.name}</Text>
          <Text style={s.sub}>{o.city}{o.offline_since ? ` · offline since ${ago(o.offline_since)}` : ''}</Text>
        </View>
        <Text style={[s.pct, o.uptime_pct != null && o.uptime_pct < 85 ? { color: C.bad } : o.uptime_pct != null && o.uptime_pct < 95 ? { color: C.warn } : null]}>{o.uptime_pct == null ? '—' : `${o.uptime_pct.toFixed(1)}%`}</Text>
      </View>
      <View style={s.tags}>
        {o.offline_since ? <Text style={[s.tag, { color: C.bad }]}>offline now</Text> : null}
        {o.zomato_hours ? <Text style={[s.tag, { color: C.warn }]}>Zomato: {o.zomato_hours.toFixed(1)} h offline</Text> : null}
        {o.events ? <Text style={s.tagMuted}>{o.events} event{o.events === 1 ? '' : 's'} · {minutesText(o.downtime_minutes)}</Text> : null}
      </View>
    </View>
  );
}

export default function Uptime() {
  const { brand, params } = useFilters();
  const { width } = useWindowDimensions();
  const id = brand?.id;
  const [status, setStatus] = useState('attention');
  const [city, setCity] = useState('');
  const [q, setQ] = useState('');
  const [sheet, setSheet] = useState(false);
  const [visible, setVisible] = useState(SHOW);
  const query = useQuery({ queryKey: ['uptime', id, params], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/uptime/summary`, { params })).data });
  useEffect(() => setVisible(SHOW), [status, city, q, id, params.start, params.end, params.platform]);

  const d = query.data;
  const all: any[] = d?.outlets || [];
  const cities = useMemo(() => [...new Set(all.map((o) => o.city).filter(Boolean))].sort() as string[], [all]);
  const needs = (o: any) => !!o.offline_since || (o.uptime_pct != null && o.uptime_pct < 95);
  const rank = (o: any) => (o.offline_since ? -1000 : 0) + (o.uptime_pct ?? 100);
  const rows = all
    .filter((o) => (status === 'offline' ? !!o.offline_since : status === 'attention' ? needs(o) : true))
    .filter((o) => !city || o.city === city)
    .filter((o) => !q || `${o.name} ${o.city}`.toLowerCase().includes(q.toLowerCase()))
    .sort((a, b) => rank(a) - rank(b));
  const filtered = status !== 'attention' || !!city || !!q;
  const reset = () => { setStatus('attention'); setCity(''); setQ(''); };
  const trend: number[] = (d?.trend || []).map((t: any) => t.value).filter((v: any) => v != null);

  return (
    <Screen title="Uptime" light onRefresh={() => query.refetch()} refreshing={query.isRefetching} stickyIndices={d ? [1] : undefined}>
      {d ? (
        <View style={s.strip}>
          <Pressable style={s.cell2} onPress={() => setStatus('offline')}><CountUp style={[s.stripV, d.offline_now ? { color: C.bad } : null]} value={d.offline_now} format={(v) => inr.format(Math.round(v))} /><Text style={s.stripL}>offline now</Text></Pressable>
          <View style={s.cell2}><CountUp style={[s.stripV, d.uptime_pct != null && d.uptime_pct < 95 ? { color: C.warn } : null]} value={d.uptime_pct} format={(v) => `${v.toFixed(1)}%`} /><Text style={s.stripL}>uptime</Text></View>
          <View style={s.cell2}><CountUp style={s.stripV} value={d.events} format={(v) => inr.format(Math.round(v))} /><Text style={s.stripL}>events</Text></View>
          <View style={s.cell2}><CountUp style={s.stripV} value={d.avg_downtime} format={(v) => minutesText(Math.round(v))} /><Text style={s.stripL}>avg downtime</Text></View>
        </View>
      ) : <View />}

      {d ? (
        <View style={s.sticky}>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chipRow}>
            {STATUS.map(([v, l]) => <Chip key={v} label={l} n={v === 'offline' ? d.offline_now : v === 'attention' ? all.filter(needs).length : all.length} on={status === v} onPress={() => setStatus(v)} />)}
            {cities.length > 1 ? <View style={s.sep} /> : null}
            {cities.length > 1 ? cities.map((c) => <Chip key={c} label={c} on={city === c} onPress={() => setCity(city === c ? '' : c)} />) : null}
          </ScrollView>
          <View style={s.searchRow}>
            <TextInput style={s.search} value={q} onChangeText={setQ} placeholder="Search outlet…" placeholderTextColor={C.muted} returnKeyType="search" />
            <Pressable style={s.analytics} onPress={() => setSheet(true)}><Text style={s.analyticsT}>Analytics ▾</Text></Pressable>
          </View>
        </View>
      ) : <View />}

      {query.isLoading ? <SkeletonCards /> : query.error ? <ErrorBox text={errorText(query.error)} onRetry={() => query.refetch()} /> : d ? (
        <View>
          {filtered ? <Pressable onPress={reset}><Text style={s.reset}>Reset filters ✕</Text></Pressable> : null}
          {all.length === 0 ? <Text style={s.empty}>No uptime checks in this period.</Text> : rows.length === 0 ? (
            <Text style={s.empty}>{status === 'attention' && !city && !q ? 'Every outlet is healthy. 🎉' : 'No outlets match these filters.'}</Text>
          ) : (
            <>
              <Text style={s.count}>{status === 'attention' && !city && !q ? `${inr.format(rows.length)} outlet${rows.length === 1 ? '' : 's'} need attention · worst first · showing ${Math.min(visible, rows.length)}` : `${inr.format(rows.length)} outlet${rows.length === 1 ? '' : 's'} · showing ${Math.min(visible, rows.length)}`}</Text>
              {rows.slice(0, visible).map((o, i) => <Reveal key={o.id} i={i}><OutletCard o={o} /></Reveal>)}
              {rows.length > visible ? <Pressable style={s.more} onPress={() => setVisible(visible + 10)}><Text style={s.moreT}>Show 10 more</Text></Pressable> : null}
            </>
          )}
        </View>
      ) : null}

      {sheet && d ? (
        <Sheet title="Analytics" onClose={() => setSheet(false)}>
          <View style={s.panel}>
            <Text style={s.panelT}>Uptime by day</Text>
            <Text style={s.sub}>{d.last_checked_at ? `last checked ${ago(d.last_checked_at)}` : 'no checks yet'} · Zomato, during opening hours</Text>
            {trend.length > 1 ? <View style={{ marginTop: 8 }}><Sparkline values={trend} color={C.accent} width={Math.min(width, 560) - 36 - 28} height={80} /></View> : <Text style={s.sub}>Not enough days yet.</Text>}
          </View>
          <View style={s.panel}>
            <Text style={s.panelT}>Downtime</Text>
            <Text style={s.big}>{minutesText(d.total_downtime)}</Text>
            <Text style={s.sub}>{inr.format(d.events)} offline event{d.events === 1 ? '' : 's'} · average {minutesText(d.avg_downtime)} each</Text>
          </View>
        </Sheet>
      ) : null}
    </Screen>
  );
}

const s = StyleSheet.create({
  strip: { flexDirection: 'row', backgroundColor: C.tile, borderRadius: 18, paddingVertical: 12, marginBottom: 10 },
  cell2: { flex: 1, alignItems: 'center' },
  stripV: { color: C.ink, fontSize: 19, fontWeight: '800' },
  stripL: { color: C.muted, fontSize: 11, marginTop: 2 },
  sticky: { backgroundColor: C.page, paddingBottom: 8, paddingTop: 2, marginHorizontal: -18, paddingHorizontal: 18 },
  chipRow: { gap: 6, paddingRight: 18, alignItems: 'center' },
  sep: { width: 1, height: 22, backgroundColor: C.line, marginHorizontal: 2 },
  searchRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 8 },
  search: { flex: 1, minWidth: 0, backgroundColor: C.tile, color: C.ink, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8, fontSize: 13, borderWidth: 1, borderColor: C.line },
  analytics: { backgroundColor: C.tile, borderRadius: 999, paddingVertical: 9, paddingHorizontal: 14, borderWidth: 1, borderColor: C.line },
  analyticsT: { color: C.ink, fontWeight: '800', fontSize: 13 },
  reset: { color: C.accent, fontSize: 12, fontWeight: '700', marginBottom: 8, textAlign: 'right' },
  count: { color: C.muted, fontSize: 12, marginBottom: 8 },
  empty: { color: C.muted, textAlign: 'center', marginTop: 24 },
  card: { backgroundColor: C.tile, borderRadius: 20, padding: 14, marginBottom: 8 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  name: { color: C.ink, fontSize: 15, fontWeight: '700' },
  sub: { color: C.muted, fontSize: 12, marginTop: 3, lineHeight: 17 },
  pct: { color: C.ink, fontSize: 18, fontWeight: '800' },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginTop: 8 },
  tag: { fontSize: 12, fontWeight: '700' },
  tagMuted: { fontSize: 12, color: C.muted },
  more: { alignItems: 'center', paddingVertical: 14 },
  moreT: { color: C.ink, fontWeight: '700', backgroundColor: C.tile2, borderRadius: 999, paddingVertical: 10, paddingHorizontal: 18, overflow: 'hidden' },
  panel: { backgroundColor: C.tile, borderRadius: 20, padding: 14, marginBottom: 10 },
  panelT: { color: C.ink, fontSize: 15, fontWeight: '800' },
  big: { color: C.ink, fontSize: 20, fontWeight: '800', marginTop: 6 },
});
