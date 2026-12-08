import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { useLocalSearchParams } from 'expo-router';
import Screen from '../../components/Screen';
import { Chip, Dropdown, Sheet } from '../../components/inbox';
import { ErrorBox, ago, inr, minutesText, rupeesShort } from '../../components/ui';
import { CountUp, Reveal, SkeletonCards } from '../../components/motion';
import { useFilters } from '../../context/FilterContext';
import { apiClient, errorText } from '../../services/api';
import { Light, noOutline } from '../../constants/Colors';

// Stock-outs as an inbox: the numbers in one line, filter chips pinned under them, and the items that cost the most first, a few at a time.
const C = Light;
const STATUS: [string, string][] = [['active', 'Out now'], ['restored', 'Back'], ['long', 'Off for days']];
const PAGE = 100;
const SHOW = 5;
const PLATFORM = (p: string) => (p === 'zomato' ? 'Zomato' : p === 'swiggy' ? 'Swiggy' : p);

/** One dish: how many outlets it is out in and what it costs, once. Tap to see which outlets. */
function Group({ g, loss }: { g: { name: string; rows: any[] }; loss?: any }) {
  const [open, setOpen] = useState(false);
  const one = g.rows.length === 1 ? g.rows[0] : null;
  const first = g.rows.reduce((a, r) => (!a || (r.first_detected_at && r.first_detected_at < a) ? r.first_detected_at : a), '');
  const back = g.rows.every((r) => !r.is_active);
  const long = g.rows.some((r) => r.long_off);
  const short = (r: any) => r.outlet_name?.split(' · ').slice(1).join(' · ') || r.outlet_name;
  return (
    <Pressable style={s.card} onPress={() => g.rows.length > 1 && setOpen(!open)}>
      <View style={s.top}>
        <Text style={s.item} numberOfLines={2}>{g.name}</Text>
        {loss ? <Text style={s.loss}>~{rupeesShort(Math.round((loss.low + loss.high) / 2))}</Text> : null}
      </View>
      <Text style={s.sub} numberOfLines={1}>
        {one ? `${short(one)} · ${PLATFORM(one.platform)}` : `${g.rows.length} outlets`}
        {' · '}{back ? 'back in stock' : `${long ? 'off since ' : 'out '}${ago(first)}`}
        {g.rows.length > 1 ? (open ? '  ▴' : '  ▾') : ''}
      </Text>
      {open ? g.rows.map((r) => (
        <View key={r.id} style={s.sub2}>
          <Text style={s.subRow} numberOfLines={1}>{short(r)} · {PLATFORM(r.platform)}{r.mealtime ? ` · ${r.mealtime}` : ''}</Text>
          <Text style={s.subRow}>{r.is_active ? ago(r.first_detected_at) : `back after ${minutesText(r.downtime_minutes)}`}</Text>
        </View>
      )) : null}
    </Pressable>
  );
}

export default function StockOuts() {
  const { brand, params } = useFilters();
  const id = brand?.id;
  const [status, setStatus] = useState('active');
  const [meal, setMeal] = useState('');
  const [outlet, setOutlet] = useState('');
  const [q, setQ] = useState('');
  const [sheet, setSheet] = useState<'' | 'analytics' | 'outlets'>('');
  const [visible, setVisible] = useState(SHOW);
  // opened from a number or a row on Insights: show exactly that
  const from = useLocalSearchParams<{ status?: string; q?: string; at?: string }>();
  useEffect(() => { if (from.at) { setStatus(from.status || 'active'); setMeal(''); setOutlet(''); setQ(from.q || ''); } }, [from.at]);

  const summary = useQuery({ queryKey: ['so-summary', id, params], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/stock-outs/summary`, { params })).data });
  const list = useInfiniteQuery({
    queryKey: ['so-list', id, params, status, meal, outlet, q],
    enabled: !!id,
    initialPageParam: 0,
    queryFn: async ({ pageParam }) => (await apiClient.get(`/brands/${id}/stock-outs`, {
      params: { ...params, status, limit: PAGE, offset: pageParam, ...(meal ? { mealtime: meal } : {}), ...(outlet ? { outlet_id: outlet } : {}), ...(q ? { q } : {}) },
    })).data as any[],
    getNextPageParam: (last, all) => (last.length < PAGE ? undefined : all.reduce((n, p) => n + p.length, 0)),
  });
  useEffect(() => setVisible(SHOW), [status, meal, outlet, q, id, params.start, params.end, params.platform]);

  const d = summary.data;
  const loss = d?.period_loss;
  const lossBy: Record<string, any> = Object.fromEntries((loss?.items || []).map((i: any) => [i.item_name, i]));
  const outNow = d ? d.active - d.long_off : 0;
  const rows = [...(list.data?.pages || []).flat()].sort((a, b) => (((lossBy[b.item_name]?.high) || 0) - ((lossBy[a.item_name]?.high) || 0)));
  const groups = useMemo(() => {
    const m = new Map<string, any[]>();
    rows.forEach((r) => { const k = r.item_name; m.set(k, [...(m.get(k) || []), r]); });
    return [...m.entries()].map(([name, rs]) => ({ name, rows: rs }));
  }, [list.data, lossBy]);
  const outletName = (oid: string) => (d?.by_outlet || []).find((o: any) => String(o.outlet_id) === oid)?.outlet?.split(' · ').slice(1).join(' · ') || `Outlet ${oid}`;
  const refetch = () => { summary.refetch(); list.refetch(); };
  const reset = () => { setMeal(''); setOutlet(''); setQ(''); setStatus('active'); };
  const filtered = !!(meal || outlet || q || status !== 'active');

  return (
    <Screen title="Stock-outs" light onRefresh={refetch} refreshing={summary.isRefetching} stickyIndices={d ? [1] : undefined}>
      {d ? (
        <View style={s.strip}>
          <Pressable style={s.cell} onPress={() => setStatus('active')}><CountUp style={[s.stripV, outNow ? { color: C.bad } : null]} value={outNow} format={(v) => inr.format(Math.round(v))} /><Text style={s.stripL}>items out now</Text></Pressable>
          <Pressable style={s.cell} onPress={() => setSheet('analytics')}><CountUp style={s.stripV} value={loss?.high ? Math.round((loss.low + loss.high) / 2) : null} format={(v) => rupeesShort(Math.round(v))} /><Text style={s.stripL}>sales lost</Text></Pressable>
        </View>
      ) : <View />}

      {d ? (
        <View style={s.sticky}>
          <View style={s.chipRow}>
            <Dropdown title="Show" value={status} options={STATUS} onChange={setStatus} />
            <Dropdown title="Meal" placeholder="Meal" value={meal} options={[['', 'All meals'], ...(d.by_meal || []).filter((m: any) => (status === 'active' ? m.out : m.count) > 0 || meal === m.meal).map((m: any) => [m.meal, m.meal] as [string, string])]} onChange={setMeal} />
            <Chip label={outlet ? `${outletName(outlet)} ✕` : 'Outlet ▾'} on={!!outlet} onPress={() => (outlet ? setOutlet('') : setSheet('outlets'))} />
          </View>
          <View style={s.searchRow}>
            <TextInput style={s.search} value={q} onChangeText={setQ} placeholder="Search item…" placeholderTextColor={C.muted} returnKeyType="search" />
            <Pressable style={s.analytics} onPress={() => setSheet('analytics')}><Text style={s.analyticsT}>Analytics ▾</Text></Pressable>
          </View>
        </View>
      ) : <View />}

      {summary.isLoading ? <SkeletonCards /> : summary.error ? <ErrorBox text={errorText(summary.error)} onRetry={refetch} /> : d ? (
        <View>
          {filtered ? <Pressable onPress={reset}><Text style={s.reset}>Reset filters ✕</Text></Pressable> : null}
          {list.isLoading ? <SkeletonCards /> : list.error ? <ErrorBox text={errorText(list.error)} onRetry={() => list.refetch()} /> :
            groups.length === 0 ? <Text style={s.empty}>{status === 'active' && !filtered ? 'Nothing is out of stock right now. 🎉' : 'Nothing matches these filters.'}</Text> : (
              <>
                <Text style={s.count}>{status === 'active' && !filtered ? 'Biggest losses first' : status === 'restored' ? 'Back in stock' : status === 'long' ? 'Off for days: removed from the menu, or really out?' : 'Matching dishes'}</Text>
                {groups.slice(0, visible).map((g, i) => <Reveal key={g.name} i={i}><Group g={g} loss={g.rows.some((r) => r.is_active) ? lossBy[g.name] : undefined} /></Reveal>)}
                {groups.length > visible || list.hasNextPage ? (
                  <Pressable style={s.more} disabled={list.isFetchingNextPage} onPress={() => { const next = visible + 10; setVisible(next); if (next > groups.length - 3 && list.hasNextPage) list.fetchNextPage(); }}>
                    {list.isFetchingNextPage ? <ActivityIndicator color={C.accent} /> : <Text style={s.moreT}>Show more</Text>}
                  </Pressable>
                ) : null}
              </>
            )}
        </View>
      ) : null}

      {sheet === 'analytics' && d ? (
        <Sheet title="Analytics" onClose={() => setSheet('')}>
          {loss?.high ? (
            <View style={s.panel}>
              <Text style={s.panelT}>Sales lost on your best dishes</Text>
              <Text style={s.sub}>about {rupeesShort(Math.round((loss.low + loss.high) / 2))} · between {rupeesShort(loss.low)} and {rupeesShort(loss.high)} · only each stock-out's first 3 days count</Text>
              {(loss.items || []).slice(0, 8).map((i: any) => {
                const top = Math.max(...(loss.items || []).map((x: any) => x.high || 0), 1);
                const now = (d.top_sellers_out?.items || []).find((x: any) => x.item_name === i.item_name);  // out right now: what a whole normal day of it is worth
                const day = now?.day_high ? Math.round((now.day_low + now.day_high) / 2) : 0;
                return (
                  <View key={i.item_name} style={s.lossRow}>
                    <View style={{ flex: 1 }}>
                      <Text style={s.itemSm}>{i.item_name}</Text>
                      <Text style={s.sub}>{i.outlets} outlet{i.outlets === 1 ? '' : 's'}{i.price ? ` · ₹${inr.format(i.price)} each` : ''}{day ? ` · about ${rupeesShort(day)} a day if it stays out` : ''}</Text>
                      <View style={s.bar}><View style={[s.barFill, { width: `${Math.max(4, (100 * i.high) / top)}%` }]} /></View>
                    </View>
                    <Text style={s.amt}>{rupeesShort(Math.round((i.low + i.high) / 2))}</Text>
                  </View>
                );
              })}
            </View>
          ) : null}
          {d.stock_rejections?.orders ? (
            <View style={s.panel}>
              <Text style={s.panelT}>Orders turned away for stock</Text>
              <Text style={s.big}>{inr.format(d.stock_rejections.orders)} orders · {rupeesShort(d.stock_rejections.value)}</Text>
              <Text style={s.sub}>measured, not estimated</Text>
            </View>
          ) : null}
          {d.long_off_top_sellers?.length ? (
            <View style={s.panel}>
              <Text style={s.panelT}>Top sellers off for {d.long_off_days}+ days</Text>
              <Text style={s.sub}>Removed from the menu, or really out? Worth a call.</Text>
              <View style={s.pills}>{d.long_off_top_sellers.map((t: any) => <Text key={t.item_name} style={s.pill}>{t.item_name} · {t.days}d</Text>)}</View>
            </View>
          ) : null}
          <View style={s.panel}>
            <Text style={s.panelT}>Avg downtime</Text>
            <Text style={s.big}>{minutesText(d.avg_downtime)}</Text>
            <Text style={s.sub}>{inr.format(d.restored)} items back in stock in this period</Text>
          </View>
        </Sheet>
      ) : null}
      {sheet === 'outlets' && d ? (
        <Sheet title="Pick an outlet" onClose={() => setSheet('')}>
          {(d.by_outlet || []).map((o: any) => (
            <Pressable key={o.outlet_id} style={[s.outletRow, String(o.outlet_id) === outlet && { backgroundColor: C.tile2 }]} onPress={() => { setOutlet(String(o.outlet_id)); setSheet(''); }}>
              <Text style={s.itemSm} numberOfLines={1}>{o.outlet?.split(' · ').slice(1).join(' · ') || o.outlet}</Text>
              <Text style={[s.itemSm, o.active ? { color: C.bad } : { color: C.muted }]}>{o.active ? `${o.active} out` : 'all in'}</Text>
            </Pressable>
          ))}
        </Sheet>
      ) : null}
    </Screen>
  );
}

const s = StyleSheet.create({
  strip: { flexDirection: 'row', backgroundColor: C.tile, borderRadius: 18, paddingVertical: 12, marginBottom: 10 },
  cell: { flex: 1, alignItems: 'center' },
  stripV: { color: C.ink, fontSize: 19, fontWeight: '800' },
  stripL: { color: C.muted, fontSize: 11, marginTop: 2 },
  sticky: { backgroundColor: C.page, paddingBottom: 8, paddingTop: 2, marginHorizontal: -18, paddingHorizontal: 18 },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center' },
  searchRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 8 },
  search: { ...noOutline, flex: 1, minWidth: 0, backgroundColor: C.tile, color: C.ink, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8, fontSize: 13, borderWidth: 1, borderColor: C.line },
  analytics: { backgroundColor: C.tile, borderRadius: 999, paddingVertical: 9, paddingHorizontal: 14, borderWidth: 1, borderColor: C.line },
  analyticsT: { color: C.ink, fontWeight: '800', fontSize: 13 },
  reset: { color: C.accent, fontSize: 12, fontWeight: '700', marginBottom: 8, textAlign: 'right' },
  count: { color: C.muted, fontSize: 12, marginBottom: 8 },
  empty: { color: C.muted, textAlign: 'center', marginTop: 24 },
  card: { backgroundColor: C.tile, borderRadius: 20, padding: 14, marginBottom: 8 },
  top: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: 8 },
  item: { flex: 1, color: C.ink, fontSize: 15, fontWeight: '700' },
  itemSm: { color: C.ink, fontSize: 14, fontWeight: '700' },
  loss: { color: C.bad, fontSize: 14, fontWeight: '800' },
  sub: { color: C.muted, fontSize: 12, marginTop: 3, lineHeight: 17 },
  sub2: { flexDirection: 'row', justifyContent: 'space-between', gap: 10, paddingTop: 8, marginTop: 8, borderTopWidth: 1, borderTopColor: C.line },
  subRow: { color: C.muted, fontSize: 12, flexShrink: 1 },
  tags: { flexDirection: 'row', gap: 10, marginTop: 6 },
  tag: { fontSize: 12, fontWeight: '700' },
  tagMuted: { fontSize: 12, color: C.muted },
  more: { alignItems: 'center', paddingVertical: 14 },
  moreT: { color: C.ink, fontWeight: '700', backgroundColor: C.tile2, borderRadius: 999, paddingVertical: 10, paddingHorizontal: 18, overflow: 'hidden' },
  panel: { backgroundColor: C.tile, borderRadius: 20, padding: 14, marginBottom: 10 },
  panelT: { color: C.ink, fontSize: 15, fontWeight: '800' },
  big: { color: C.ink, fontSize: 20, fontWeight: '800', marginTop: 6 },
  lossRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 10, borderTopWidth: 1, borderTopColor: C.line },
  bar: { height: 6, backgroundColor: C.tile2, borderRadius: 99, marginTop: 6, overflow: 'hidden' },
  barFill: { height: 6, backgroundColor: C.bad, borderRadius: 99 },
  amt: { color: C.ink, fontSize: 16, fontWeight: '800' },
  pills: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 10 },
  pill: { backgroundColor: 'rgba(217,119,6,0.12)', color: C.warn, fontSize: 12, fontWeight: '700', paddingVertical: 5, paddingHorizontal: 10, borderRadius: 999, overflow: 'hidden' },
  outletRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 13, paddingHorizontal: 8, borderBottomWidth: 1, borderBottomColor: C.line },
});
