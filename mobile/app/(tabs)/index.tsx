import React, { useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { AlertTriangle, ChevronRight, CircleCheck, PowerOff } from 'lucide-react-native';
import Screen from '../../components/Screen';
import { DayBars, Ring } from '../../components/charts';
import { ErrorBox, Pill, inr, rupeesShort } from '../../components/ui';
import { CountUp, Reveal, SkeletonCards } from '../../components/motion';
import { useFilters } from '../../context/FilterContext';
import { useOutletFilter } from '../../components/OutletFilter';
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
  const { brand, params: shared } = useFilters();
  const { params: outletParams, dropdowns, active: narrowed, key: outletKey } = useOutletFilter(brand?.id, shared.platform);
  const params = { ...shared, ...outletParams };  // everything on this page narrows to the picked city, subzone or res id
  const router = useRouter();
  const { width } = useWindowDimensions();
  const id = brand?.id;
  const [metric, setMetric] = useState<keyof typeof METRICS>('revenue');
  const [open, setOpen] = useState<'' | 'daily' | 'weekly' | 'monthly' | 'dow'>('');
  const m = METRICS[metric];
  const range = useMemo(() => { const end = new Date(), start = new Date(); start.setDate(end.getDate() - 180); return { start: iso(start), end: iso(end) }; }, []);
  const q = useQuery<Point[]>({
    queryKey: ['trend', id, metric, params.platform, outletKey, range],
    enabled: !!id,
    queryFn: async () => (await apiClient.get(`/brands/${id}/kpis/${m.code}/trend`, { params: { ...range, ...outletParams, ...(params.platform ? { platform: params.platform } : {}) } })).data,
  });
  const uptime = useQuery({ queryKey: ['uptime', id, params], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/uptime/summary`, { params })).data });
  const stock = useQuery({ queryKey: ['so-summary', id, params], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/stock-outs/summary`, { params })).data });
  const reviews = useQuery({ queryKey: ['reviews-summary', id, params], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/reviews/summary`, { params })).data });
  // the same number for each platform over the chosen period, for the Zomato / Swiggy split (only when no single platform is picked)
  const platTotal = (p: string) => useQuery<number>({
    queryKey: ['trend-plat', id, metric, p, outletKey, params.start, params.end],
    enabled: !!id && !params.platform,
    queryFn: async () => ((await apiClient.get(`/brands/${id}/kpis/${m.code}/trend`, { params: { start: params.start, end: params.end, ...outletParams, platform: p } })).data as Point[]).reduce((t, x) => t + (x.value || 0), 0),
  });
  const zomato = platTotal('zomato'), swiggy = platTotal('swiggy');
  const [pickedDay, setPickedDay] = useState('');

  const cards = useMemo(() => {
    const pts = (q.data || []).filter((p) => p.value != null);
    if (pts.length < 2) return null;
    const daily = pts.slice(-14);
    const prevDaily = pts.slice(-28, -14);
    const weekly = group(pts, weekKey).slice(-9);
    const monthly = group(pts, (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`).slice(-6);
    const byDay = DAYS.map((_, i) => { const v = pts.filter((p) => (new Date(`${p.date}T00:00:00`).getDay() + 6) % 7 === i).map((p) => p.value); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : 0; });
    return { daily, prevDaily, weekly, monthly, byDay };
  }, [q.data]);

  const stockOut = stock.data ? stock.data.active - stock.data.long_off : 0;
  const offline = uptime.data?.offline_now || 0;
  const found = cards ? cards.daily.findIndex((p) => p.date === pickedDay) : -1;
  const sel = cards ? (found >= 0 ? found : cards.daily.length - 1) : 0;
  const day = cards ? cards.daily[sel] : null;
  const dayBefore = cards && sel > 0 ? cards.daily[sel - 1] : null;
  const pending = reviews.data?.pending || 0;
  const things = (stockOut > 0 ? 1 : 0) + (offline > 0 ? 1 : 0) + (pending > 0 ? 1 : 0);
  const zv = zomato.data ?? 0, sv = swiggy.data ?? 0, split = zv + sv;
  const todayIso = iso(new Date()), yIso = (() => { const x = new Date(); x.setDate(x.getDate() - 1); return iso(x); })();
  const dayWord = (d: string) => (d === yIso ? 'yesterday' : d === todayIso ? 'today' : `on ${new Date(`${d}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}`);
  const dChange = day && dayBefore ? pct(day.value, dayBefore.value) : null;
  const bestIdx = cards ? cards.byDay.indexOf(Math.max(...cards.byDay)) : 0;
  const tile = (key: typeof open) => () => setOpen(open === key ? '' : key);
  const lastWeek = cards && cards.weekly.length >= 3 ? last(cards.weekly, 2)[1] : null;
  const weekBefore = cards && cards.weekly.length >= 3 ? last(cards.weekly, 3)[1] : 0;

  return (
    <Screen title="Insights" light onRefresh={() => { q.refetch(); uptime.refetch(); stock.refetch(); reviews.refetch(); zomato.refetch(); swiggy.refetch(); }} refreshing={q.isRefetching}>
      {dropdowns ? <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 12 }}>{dropdowns}</View> : null}
      {cards && last(cards.daily) ? (
        <Text style={s.brief}>
          <Text style={s.briefB}>{m.fmt(last(cards.daily).value)}{metric === 'orders' ? ' orders' : ''}</Text> {dayWord(last(cards.daily).date)}
          {pct(last(cards.daily).value, last(cards.daily, 2).value) == null ? '' : `, ${pct(last(cards.daily).value, last(cards.daily, 2).value)! >= 0 ? 'up' : 'down'} ${Math.abs(pct(last(cards.daily).value, last(cards.daily, 2).value)!)}% on the day before`}.
          {' '}{things ? `${things} thing${things === 1 ? '' : 's'} need${things === 1 ? 's' : ''} attention.` : 'Nothing needs attention.'}
        </Text>
      ) : null}
      <View style={{ flexDirection: 'row', marginBottom: 12 }}>
        {(Object.keys(METRICS) as (keyof typeof METRICS)[]).map((k) => <Pill key={k} tone={metric === k ? 'blue' : 'grey'} text={METRICS[k].label} active={metric === k} onPress={() => setMetric(k)} />)}
      </View>

      <Text style={s.kicker}>Needs attention</Text>
      {stockOut > 0 ? <Strip icon={<AlertTriangle size={16} color={C.red} />} text={`${inr.format(stockOut)} item${stockOut === 1 ? '' : 's'} out of stock`} onPress={() => router.navigate('/stockouts' as any)} /> : null}
      {offline > 0 ? <Strip icon={<PowerOff size={16} color={C.red} />} text={`${offline} outlet${offline === 1 ? '' : 's'} offline right now`} onPress={() => router.navigate('/uptime' as any)} /> : null}
      {pending > 0 ? <Strip icon={<AlertTriangle size={16} color={C.warn} />} text={`${inr.format(pending)} review${pending === 1 ? '' : 's'} waiting for a reply`} onPress={() => router.navigate('/reviews' as any)} /> : null}
      {stockOut <= 0 && offline <= 0 && pending <= 0 && !stock.isLoading && !uptime.isLoading ? <Strip ok icon={<CircleCheck size={16} color={C.up} />} text={narrowed ? 'All clear for this selection: nothing out of stock, online, every review answered' : 'All clear: nothing out of stock, every outlet online, every review answered'} /> : null}

      {q.isLoading ? <SkeletonCards /> : q.error ? <ErrorBox text={errorText(q.error)} onRetry={() => q.refetch()} /> : !cards ? <Text style={s.empty}>Not enough data yet.</Text> : (
        <>
          <Reveal i={0}>
            <View style={[s.tile, { backgroundColor: C.tile, marginTop: 10 }]}>
              <Text style={s.tileLabel}>{m.label} · {day ? new Date(`${day.date}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' }) : ''}</Text>
              <View style={s.valueRow}>
                <CountUp style={s.hero} value={day?.value ?? null} format={m.fmt} />
                {dChange != null ? <Text style={[s.change, { color: dChange >= 0 ? C.up : C.down }]}>{dChange >= 0 ? '▲' : '▼'} {Math.abs(dChange)}%</Text> : null}
              </View>
              <View style={{ marginTop: 10 }}>
                <DayBars values={cards.daily.map((p) => p.value)} labels={cards.daily.map((p) => 'MTWTFSS'[(new Date(`${p.date}T00:00:00`).getDay() + 6) % 7])}
                  prev={cards.prevDaily.length === cards.daily.length ? cards.prevDaily.map((p) => p.value) : undefined}
                  selected={sel} onSelect={(i) => setPickedDay(cards.daily[i].date)} width={Math.min(width, 560) - 36 - 28} color={C.accent} line="#94A3B8" />
              </View>
              <Text style={s.legend}>Tap a bar for that day{cards.prevDaily.length === cards.daily.length ? ' · dashed line is the 14 days before' : ''}</Text>
            </View>
          </Reveal>

          {!params.platform && split > 0 ? (
            <Reveal i={1}>
              <View style={[s.tile, { backgroundColor: C.tile, marginTop: 10 }]}>
                <Text style={s.tileLabel}>{m.label} by platform · this period</Text>
                <View style={s.split}>
                  <View style={{ flex: zv || 0.001, backgroundColor: '#E23744' }} />
                  <View style={{ flex: sv || 0.001, backgroundColor: '#FC8019' }} />
                </View>
                <View style={s.splitRow}>
                  <Text style={s.splitT}><Text style={{ color: '#E23744' }}>●</Text> Zomato  <Text style={s.splitB}>{m.fmt(zv)}</Text>  {Math.round((100 * zv) / split)}%</Text>
                  <Text style={s.splitT}><Text style={{ color: '#FC8019' }}>●</Text> Swiggy  <Text style={s.splitB}>{m.fmt(sv)}</Text>  {Math.round((100 * sv) / split)}%</Text>
                </View>
              </View>
            </Reveal>
          ) : null}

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
  brief: { color: C.ink, fontSize: 18, lineHeight: 26, marginBottom: 14 },
  briefB: { fontWeight: '800' },
  legend: { color: C.muted, fontSize: 11, marginTop: 6 },
  split: { flexDirection: 'row', height: 12, borderRadius: 6, overflow: 'hidden', marginTop: 12, gap: 2 },
  splitRow: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 10 },
  splitT: { color: C.muted, fontSize: 12 },
  splitB: { color: C.ink, fontWeight: '800' },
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
