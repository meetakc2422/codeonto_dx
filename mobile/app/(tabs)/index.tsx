import React, { useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { AlertTriangle, ChevronRight, CircleCheck, PowerOff } from 'lucide-react-native';
import Screen from '../../components/Screen';
import { Ring, Sparkline } from '../../components/charts';
import { ErrorBox, Pill, inr, rupeesShort } from '../../components/ui';
import { CountUp, Reveal, SkeletonCards } from '../../components/motion';
import { useFilters } from '../../context/FilterContext';
import { apiClient, errorText } from '../../services/api';
import { Light } from '../../constants/Colors';

type Point = { date: string; value: number };
const METRICS = { revenue: { code: 'gross_revenue', label: 'Revenue', fmt: (v: number) => rupeesShort(v) }, orders: { code: 'delivered_orders', label: 'Orders', fmt: (v: number) => inr.format(Math.round(v)) } };
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const pct = (now: number, before: number) => (before ? Math.round((100 * (now - before)) / before) : null);
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const C = { ...Light, red: Light.bad, up: Light.good, down: Light.bad };

function group(points: Point[], key: (d: Date) => string) {
  const m = new Map<string, number>();
  points.forEach((p) => { const k = key(new Date(`${p.date}T00:00:00`)); m.set(k, (m.get(k) || 0) + p.value); });
  return [...m.entries()].sort(([a], [b]) => a.localeCompare(b));
}
const weekKey = (d: Date) => { const x = new Date(d); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return iso(x); };
const last = <T,>(a: T[], n = 1) => a[a.length - n];

function Change({ now, before, color }: { now: number; before: number; color?: string }) {
  const p = pct(now, before);
  if (p == null) return null;
  return <Text style={[s.change, { color: color || (p >= 0 ? C.up : C.down) }]}>{p >= 0 ? '▲' : '▼'} {Math.abs(p)}%</Text>;
}

/** Insights as colour-block tiles: what needs attention, the latest day with its trend, uptime, best weekday, last week and this month. */
export default function Insights() {
  const { brand, params } = useFilters();
  const router = useRouter();
  const { width } = useWindowDimensions();
  const id = brand?.id;
  const [metric, setMetric] = useState<keyof typeof METRICS>('revenue');
  const [open, setOpen] = useState<'' | 'daily' | 'weekly' | 'monthly' | 'dow'>('');
  const m = METRICS[metric];
  const range = useMemo(() => { const end = new Date(), start = new Date(); start.setDate(end.getDate() - 180); return { start: iso(start), end: iso(end) }; }, []);
  const q = useQuery<Point[]>({
    queryKey: ['trend', id, metric, params.platform, range],
    enabled: !!id,
    queryFn: async () => (await apiClient.get(`/brands/${id}/kpis/${m.code}/trend`, { params: { ...range, ...(params.platform ? { platform: params.platform } : {}) } })).data,
  });
  const uptime = useQuery({ queryKey: ['uptime', id, params], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/uptime/summary`, { params })).data });
  const stock = useQuery({ queryKey: ['so-summary', id, params], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/stock-outs/summary`, { params })).data });

  const cards = useMemo(() => {
    const pts = (q.data || []).filter((p) => p.value != null);
    if (pts.length < 2) return null;
    const daily = pts.slice(-14);
    const weekly = group(pts, weekKey).slice(-9);
    const monthly = group(pts, (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`).slice(-6);
    const byDay = DAYS.map((_, i) => { const v = pts.filter((p) => (new Date(`${p.date}T00:00:00`).getDay() + 6) % 7 === i).map((p) => p.value); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : 0; });
    return { daily, weekly, monthly, byDay };
  }, [q.data]);

  const stockOut = stock.data ? stock.data.active - stock.data.long_off : 0;
  const offline = uptime.data?.offline_now || 0;
  const bestIdx = cards ? cards.byDay.indexOf(Math.max(...cards.byDay)) : 0;
  const tile = (key: typeof open) => () => setOpen(open === key ? '' : key);
  const lastWeek = cards && cards.weekly.length >= 3 ? last(cards.weekly, 2)[1] : null;
  const weekBefore = cards && cards.weekly.length >= 3 ? last(cards.weekly, 3)[1] : 0;

  return (
    <Screen title="Insights" light onRefresh={() => { q.refetch(); uptime.refetch(); stock.refetch(); }} refreshing={q.isRefetching}>
      <View style={{ flexDirection: 'row', marginBottom: 12 }}>
        {(Object.keys(METRICS) as (keyof typeof METRICS)[]).map((k) => <Pill key={k} tone={metric === k ? 'blue' : 'grey'} text={METRICS[k].label} active={metric === k} onPress={() => setMetric(k)} />)}
      </View>

      <Text style={s.kicker}>Needs attention</Text>
      {stockOut > 0 ? <Strip icon={<AlertTriangle size={16} color={C.red} />} text={`${inr.format(stockOut)} item${stockOut === 1 ? '' : 's'} out of stock`} onPress={() => router.navigate('/stockouts' as any)} /> : null}
      {offline > 0 ? <Strip icon={<PowerOff size={16} color={C.red} />} text={`${offline} outlet${offline === 1 ? '' : 's'} offline right now`} onPress={() => router.navigate('/uptime' as any)} /> : null}
      {stockOut <= 0 && offline <= 0 && !stock.isLoading && !uptime.isLoading ? <Strip ok icon={<CircleCheck size={16} color={C.up} />} text="All clear: nothing out of stock, every outlet online" /> : null}

      {q.isLoading ? <SkeletonCards /> : q.error ? <ErrorBox text={errorText(q.error)} onRetry={() => q.refetch()} /> : !cards ? <Text style={s.empty}>Not enough data yet.</Text> : (
        <>
          <Reveal i={0}>
          <Pressable onPress={tile('daily')} style={[s.tile, { backgroundColor: C.tile, marginTop: 10 }]}>
            <Text style={s.tileLabel}>{m.label} · {last(cards.daily).date.slice(5)}</Text>
            <View style={s.valueRow}>
              <CountUp style={s.hero} value={last(cards.daily).value} format={m.fmt} />
              <Change now={last(cards.daily).value} before={last(cards.daily, 2).value} />
            </View>
            <Sparkline values={cards.daily.map((p) => p.value)} color={C.accent} width={width - 36 - 28} height={64} />
          </Pressable>
          </Reveal>

          <View style={s.grid}>
            <Reveal i={1} style={s.half}><View style={[s.tile, s.fill]}>
              <Text style={s.tileLabel}>Uptime</Text>
              <View style={{ alignItems: 'center', marginTop: 6 }}>
                <Ring pct={uptime.data?.uptime_pct ?? null} color={C.accent} track={C.track} text={uptime.data?.uptime_pct == null ? '—' : `${Math.round(uptime.data.uptime_pct)}%`} />
              </View>
            </View></Reveal>
            <Reveal i={2} style={s.half}><Pressable onPress={tile('dow')} style={[s.tile, s.fill]}>
              <Text style={s.tileLabel}>Best day</Text>
              <Text style={[s.big, { marginTop: 14 }]}>{DAYS[bestIdx]}</Text>
              <Text style={s.sub}>avg {m.fmt(cards.byDay[bestIdx])}</Text>
            </Pressable></Reveal>
            <Reveal i={3} style={s.half}><Pressable onPress={tile('weekly')} style={[s.tile, s.fill]}>
              <Text style={s.tileLabel}>Last week</Text>
              <CountUp style={s.big} value={lastWeek} format={m.fmt} />
              {lastWeek != null ? <Change now={lastWeek} before={weekBefore} /> : null}
            </Pressable></Reveal>
            <Reveal i={4} style={s.half}><Pressable onPress={tile('monthly')} style={[s.tile, s.fill]}>
              <Text style={s.tileLabel}>This month</Text>
              <CountUp style={s.big} value={last(cards.monthly)[1]} format={m.fmt} />
              <Text style={s.sub}>so far</Text>
            </Pressable></Reveal>
          </View>

          {open ? (
            <View style={[s.tile, { backgroundColor: C.tile, marginTop: 4 }]}>
              <Text style={[s.tileLabel, { marginBottom: 6 }]}>{open === 'daily' ? 'Last 14 days' : open === 'weekly' ? 'Last 9 weeks' : open === 'monthly' ? 'Last 6 months' : 'Average by weekday'}</Text>
              {open === 'daily' && cards.daily.slice().reverse().map((p) => <Line key={p.date} l={p.date} r={m.fmt(p.value)} />)}
              {open === 'weekly' && cards.weekly.slice().reverse().map(([k, v], i) => <Line key={k} l={`Week of ${k.slice(5)}${i === 0 ? ' (so far)' : ''}`} r={m.fmt(v)} />)}
              {open === 'monthly' && cards.monthly.slice().reverse().map(([k, v]) => <Line key={k} l={k} r={m.fmt(v)} />)}
              {open === 'dow' && DAYS.map((d, i) => <Line key={d} l={d} r={`${m.fmt(cards.byDay[i])} avg`} />)}
            </View>
          ) : <Text style={s.tap}>Tap a tile to see the numbers behind it</Text>}
        </>
      )}
    </Screen>
  );
}

function Strip({ icon, text, onPress, ok }: { icon: React.ReactNode; text: string; onPress?: () => void; ok?: boolean }) {
  return (
    <Pressable onPress={onPress} disabled={!onPress} style={s.strip}>
      {icon}
      <Text style={s.stripText}>{text}</Text>
      {onPress ? <ChevronRight size={16} color={C.muted} /> : null}
    </Pressable>
  );
}
const Line = ({ l, r }: { l: string; r: string }) => (
  <View style={s.line}><Text style={s.lineL}>{l}</Text><Text style={s.lineR}>{r}</Text></View>
);

const s = StyleSheet.create({
  kicker: { color: C.muted, fontSize: 12, marginBottom: 6 },
  strip: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: C.tile, borderRadius: 14, paddingVertical: 10, paddingHorizontal: 12, marginBottom: 6 },
  stripText: { flex: 1, color: C.ink, fontSize: 13, fontWeight: '700' },
  tile: { backgroundColor: C.tile, borderRadius: 22, padding: 14 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginVertical: 10 },
  half: { width: '48.4%' as any },
  fill: { minHeight: 124 },
  tileLabel: { color: C.muted, fontSize: 12, fontWeight: '600' },
  valueRow: { flexDirection: 'row', alignItems: 'baseline', gap: 10, marginTop: 4 },
  hero: { color: C.ink, fontSize: 40, fontWeight: '800', letterSpacing: -1 },
  big: { color: C.ink, fontSize: 24, fontWeight: '800', marginTop: 8 },
  sub: { color: C.muted, fontSize: 12, marginTop: 2 },
  change: { fontSize: 12, fontWeight: '800', marginTop: 4 },
  tap: { color: C.muted, fontSize: 12, textAlign: 'center', marginTop: 6 },
  line: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: C.line },
  lineL: { color: C.muted, fontSize: 13 },
  lineR: { color: C.ink, fontSize: 13, fontWeight: '700' },
  empty: { color: C.muted, textAlign: 'center', marginTop: 30 },
});
