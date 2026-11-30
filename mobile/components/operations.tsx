import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { ErrorBox, ago, inr, minutesText, rupeesShort } from './ui';
import { CountUp, Reveal } from './motion';
import { errorText } from '../services/api';
import { Light } from '../constants/Colors';

// The operations half of Insights: what is offline or out of stock right now, then downtime and stock-outs over the period.
// A number that couldn't be read shows as "—" and says why: an owner must never read a failed load as "all fine".
const C = Light;
const STALE_MIN = 30;  // the uptime check runs every few minutes; older than this, "online" can't be trusted
const SHOW = 4;
type Q = { data?: any; error: unknown; isLoading: boolean; refetch: () => void };
const plural = (n: number, one: string, many = `${one}s`) => `${inr.format(n)} ${n === 1 ? one : many}`;
const range = (low: number, high: number) => (low === high ? rupeesShort(low) : `${rupeesShort(low)}–${rupeesShort(high)}`);

/** Open another tab showing exactly what was tapped. `at` makes tapping the same thing again apply the filter again. */
function useGo() {
  const router = useRouter();
  return (screen: 'uptime' | 'stockouts', params: { status: string; q?: string }) =>
    router.navigate({ pathname: `/${screen}`, params: { ...params, q: params.q || '', at: String(Date.now()) } } as any);
}

function Row({ title, sub, right, tone, onPress }: { title: string; sub?: string; right?: string; tone?: 'bad' | 'warn'; onPress?: () => void }) {
  return (
    <Pressable style={s.row} onPress={onPress} disabled={!onPress}>
      <View style={[s.dot, { backgroundColor: tone === 'warn' ? C.warn : C.bad }]} />
      <View style={{ flex: 1 }}>
        <Text style={s.rowT} numberOfLines={1}>{title}</Text>
        {sub ? <Text style={s.rowS} numberOfLines={1}>{sub}</Text> : null}
      </View>
      {right ? <Text style={[s.rowR, { color: tone === 'warn' ? C.warn : C.bad }]}>{right}</Text> : null}
      {onPress ? <Text style={s.chev}>›</Text> : null}
    </Pressable>
  );
}

function All({ text, onPress }: { text: string; onPress: () => void }) {
  return <Pressable onPress={onPress} hitSlop={8}><Text style={s.all}>{text} ›</Text></Pressable>;
}

/** The two numbers that matter this minute, and what is behind them. */
export function NowSection({ uptime, stock, platform }: { uptime: Q; stock: Q; platform?: string }) {
  const go = useGo();
  const u = uptime.data, k = stock.data;
  const swiggyOnly = platform === 'swiggy';
  const offline: any[] = (u?.outlets || []).filter((o: any) => o.offline_since).sort((a: any, b: any) => String(a.offline_since).localeCompare(String(b.offline_since)));
  const offNow: number | null = swiggyOnly || !u ? null : u.offline_now;
  const outNow: number | null = k ? Math.max(0, k.active - k.long_off) : null;
  const checkedMin = u?.last_checked_at ? (Date.now() - new Date(u.last_checked_at).getTime()) / 60000 : null;
  const stale = !swiggyOnly && !!u && (checkedMin == null || checkedMin > STALE_MIN);
  const out: any[] = k?.top_sellers_out?.items || [];
  const longOff: any[] = k?.long_off_top_sellers || [];

  const big = (label: string, value: number | null, sub: string, onPress: () => void) => (
    <Pressable style={[s.big, value ? s.bigBad : null]} onPress={onPress}>
      <Text style={s.bigL}>{label}</Text>
      <CountUp style={[s.bigV, { color: value ? C.bad : value === 0 ? C.good : C.muted }]} value={value} format={(v) => inr.format(Math.round(v))} />
      <Text style={s.bigS}>{sub}</Text>
    </Pressable>
  );

  return (
    <View>
      <View style={s.pair}>
        {big('Outlets offline now', offNow, swiggyOnly ? 'tracked on Zomato only' : uptime.isLoading ? 'checking…' : !u ? 'couldn’t check' : stale ? 'status may be old' : offNow ? 'tap to see them ›' : 'all online ›', () => go('uptime', { status: offNow ? 'offline' : 'all' }))}
        {big('Items out of stock now', outNow, stock.isLoading ? 'checking…' : !k ? 'couldn’t check' : k.long_off ? `+${inr.format(k.long_off)} off for ${k.long_off_days}+ days` : outNow ? 'tap to see them ›' : 'nothing newly out', () => go('stockouts', { status: !outNow && k?.long_off ? 'long' : 'active' }))}
      </View>
      {stale ? <Text style={s.stale}>Offline status was last checked {u.last_checked_at ? ago(u.last_checked_at) : 'never in this period'}. Treat it with care.</Text> : null}
      {uptime.error ? <ErrorBox text={errorText(uptime.error)} onRetry={() => uptime.refetch()} /> : null}
      {stock.error ? <ErrorBox text={errorText(stock.error)} onRetry={() => stock.refetch()} /> : null}

      {!swiggyOnly && offline.length ? (
        <Reveal i={0}>
          <Text style={s.section}>Offline right now</Text>
          <View style={s.card}>
            {offline.slice(0, SHOW).map((o) => <Row key={o.id} title={o.name} sub={o.city} right={`since ${ago(o.offline_since)}`} onPress={() => go('uptime', { status: 'offline', q: o.name })} />)}
            <All text={offline.length > SHOW ? `See all ${offline.length}` : 'All offline outlets'} onPress={() => go('uptime', { status: 'offline' })} />
          </View>
        </Reveal>
      ) : null}

      {k ? (
        <Reveal i={1}>
          <Text style={s.section}>{out.length || !longOff.length ? 'Best sellers out of stock' : 'Best sellers off for days'}</Text>
          <View style={s.card}>
            {out.length ? out.slice(0, SHOW).map((i) => (
              <Row key={i.item_name} title={i.item_name} sub={`${plural(i.outlets, 'outlet')}${i.since ? ` · since ${ago(i.since)}` : ''}`} right={i.high ? `${range(i.low, i.high)} today` : undefined} onPress={() => go('stockouts', { status: 'active', q: i.item_name })} />
            )) : longOff.length ? longOff.slice(0, SHOW).map((i) => (
              <Row key={i.item_name} tone="warn" title={i.item_name} sub={`best seller at ${plural(i.outlets, 'outlet')} · still off`} right={plural(i.days, 'day')} onPress={() => go('stockouts', { status: 'long', q: i.item_name })} />
            )) : <Text style={s.fine}>No best seller is out right now.</Text>}
            <All text="All stock-outs" onPress={() => go('stockouts', { status: !out.length && longOff.length ? 'long' : 'active' })} />
          </View>
        </Reveal>
      ) : null}
    </View>
  );
}

/** How long outlets were offline over the chosen period, day by day, and which were worst. */
export function DowntimeSection({ uptime, platform }: { uptime: Q; platform?: string }) {
  const go = useGo();
  const u = uptime.data;
  if (platform === 'swiggy' || !u) return null;
  const trend: any[] = (u.trend || []).filter((d: any) => d.value != null).slice(-30);
  const floor = Math.min(90, ...trend.map((d) => d.value));  // bars show the shortfall: a 96% day must look different from 100%
  const worst: any[] = (u.outlets || []).filter((o: any) => o.downtime_minutes > 0 || (o.uptime_pct != null && o.uptime_pct < 99))
    .sort((a: any, b: any) => b.downtime_minutes - a.downtime_minutes || (a.uptime_pct ?? 100) - (b.uptime_pct ?? 100)).slice(0, 3);
  const tone = (v: number) => (v < 90 ? C.bad : v < 97 ? C.warn : C.good);
  const cell = (v: string, l: string, color?: string) => (
    <Pressable style={s.cell} onPress={() => go('uptime', { status: 'all' })}><Text style={[s.cellV, color ? { color } : null]}>{v}</Text><Text style={s.cellL}>{l} ›</Text></Pressable>
  );
  return (
    <Reveal i={2}>
      <Text style={s.section}>Downtime in this period</Text>
      <View style={s.card}>
        <View style={s.cells}>
          {cell(minutesText(u.total_downtime), 'time offline', u.total_downtime ? C.bad : C.good)}
          {cell(inr.format(u.events), u.events === 1 ? 'time offline' : 'times offline')}
          {cell(u.uptime_pct == null ? '—' : `${u.uptime_pct.toFixed(1)}%`, 'uptime', u.uptime_pct == null ? undefined : tone(u.uptime_pct))}
        </View>
        {trend.length > 1 ? (
          <Pressable onPress={() => go('uptime', { status: 'attention' })}>
            <View style={s.bars}>
              {trend.map((d) => <View key={d.date} style={[s.bar, { height: 6 + (34 * (d.value - floor)) / Math.max(1, 100 - floor), backgroundColor: tone(d.value) }]} />)}
            </View>
            <Text style={s.cellL}>Uptime each day · shorter bars are worse days</Text>
          </Pressable>
        ) : null}
        {worst.map((o) => <Row key={o.id} tone={o.uptime_pct != null && o.uptime_pct >= 90 ? 'warn' : 'bad'} title={o.name} sub={`${o.city || ''}${o.events ? ` · ${plural(o.events, 'time')} offline` : ''}`} right={o.downtime_minutes ? minutesText(o.downtime_minutes) : `${Math.round(o.uptime_pct)}%`} onPress={() => go('uptime', { status: 'all', q: o.name })} />)}
        <All text="Uptime by outlet" onPress={() => go('uptime', { status: 'all' })} />
      </View>
    </Reveal>
  );
}

/** What stock-outs cost over the chosen period. */
export function StockSection({ stock }: { stock: Q }) {
  const go = useGo();
  const [showRejected, setShowRejected] = useState(false);
  const k = stock.data;
  if (!k) return null;
  const loss = k.period_loss;
  const rejected = k.stock_rejections;
  const items: any[] = (loss?.items || []).filter((i: any) => i.high > 0).slice(0, 3);
  // the tab that lists this dish: still out (newly, or for days), or already back
  const where = (i: any) => {
    const open = (i.episodes || []).filter((e: any) => !e.back);
    if (!open.length) return 'restored';
    const days = (Date.now() - Math.max(...open.map((e: any) => new Date(e.from).getTime()))) / 86400000;
    return days > (k.long_off_days || 3) ? 'long' : 'active';
  };
  return (
    <Reveal i={3}>
      <Text style={s.section}>Cost of stock-outs in this period</Text>
      <View style={s.card}>
        <View style={s.cells}>
          <Pressable style={s.cell} onPress={() => go('stockouts', { status: 'active' })}><Text style={[s.cellV, loss?.high ? { color: C.bad } : null]}>{loss ? range(loss.low, loss.high) : '—'}</Text><Text style={s.cellL}>sales missed (estimate) ›</Text></Pressable>
          <Pressable style={s.cell} onPress={() => setShowRejected(!showRejected)} disabled={!rejected?.by_outlet?.length}><Text style={[s.cellV, rejected?.orders ? { color: C.bad } : null]}>{rejected ? inr.format(rejected.orders) : '—'}</Text><Text style={s.cellL}>{rejected?.value ? `orders rejected · ${rupeesShort(rejected.value)} ${showRejected ? '▴' : '▾'}` : 'orders rejected'}</Text></Pressable>
        </View>
        {showRejected ? (rejected?.by_outlet || []).slice(0, 8).map((o: any) => <Row key={o.outlet} title={o.outlet} sub={`${plural(o.orders, 'order')} rejected for stock`} right={rupeesShort(o.value)} />) : null}
        {items.map((i) => <Row key={i.item_name} tone="warn" title={i.item_name} sub={plural(i.outlets, 'outlet')} right={range(i.low, i.high)} onPress={() => go('stockouts', { status: where(i), q: i.item_name })} />)}
        <All text="All stock-outs" onPress={() => go('stockouts', { status: 'active' })} />
      </View>
    </Reveal>
  );
}

const s = StyleSheet.create({
  pair: { flexDirection: 'row', gap: 10 },
  big: { flex: 1, backgroundColor: C.tile, borderRadius: 22, padding: 14, borderWidth: 1.5, borderColor: 'transparent' },
  bigBad: { borderColor: C.bad, backgroundColor: '#FDF0F0' },
  bigL: { color: C.ink, fontSize: 12, fontWeight: '700' },
  bigV: { fontSize: 44, fontWeight: '800', letterSpacing: -1, marginTop: 2 },
  bigS: { color: C.muted, fontSize: 12 },
  stale: { color: C.warn, fontSize: 12, fontWeight: '700', marginTop: 8 },
  section: { color: C.ink, fontSize: 16, fontWeight: '800', marginTop: 18, marginBottom: 8 },
  card: { backgroundColor: C.tile, borderRadius: 22, paddingHorizontal: 14, paddingVertical: 8 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, borderBottomWidth: 1, borderBottomColor: C.line },
  dot: { width: 8, height: 8, borderRadius: 4 },
  rowT: { color: C.ink, fontSize: 14, fontWeight: '700' },
  rowS: { color: C.muted, fontSize: 12, marginTop: 1 },
  rowR: { fontSize: 12, fontWeight: '800' },
  chev: { color: C.muted, fontSize: 18, fontWeight: '700' },
  all: { color: C.accent, fontSize: 13, fontWeight: '700', paddingVertical: 8 },
  fine: { color: C.muted, fontSize: 13, paddingVertical: 10 },
  cells: { flexDirection: 'row', paddingVertical: 8 },
  cell: { flex: 1 },
  cellV: { color: C.ink, fontSize: 20, fontWeight: '800' },
  cellL: { color: C.muted, fontSize: 11, marginTop: 2 },
  bars: { flexDirection: 'row', alignItems: 'flex-end', gap: 3, height: 42, marginTop: 4 },
  bar: { flex: 1, borderRadius: 3, maxWidth: 22 },
});
