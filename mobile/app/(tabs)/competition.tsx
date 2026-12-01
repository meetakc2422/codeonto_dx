import React, { useEffect, useMemo, useState, useRef } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import Screen from '../../components/Screen';
import { Chip, Sheet } from '../../components/inbox';
import { ErrorBox, inr } from '../../components/ui';
import { Reveal, SkeletonCards } from '../../components/motion';
import { useFilters } from '../../context/FilterContext';
import { apiClient, errorText } from '../../services/api';
import { Light, noOutline } from '../../constants/Colors';

// Competition as an inbox: who you are up against nearby, best-rated first. Tap a few and compare them head to head.
const C = Light;
const COLORS = ['#D9480F', '#E08C3E', '#7C6CF0', '#14A37F', '#D6458A', '#0891B2', '#B08900'];
const PLATFORMS: [string, string][] = [['zomato', 'Zomato'], ['swiggy', 'Swiggy']];
const short = (n: string) => (n.length > 18 ? `${n.slice(0, 17)}…` : n);
const toneColor = (t: string) => (t === 'good' ? C.good : t === 'bad' ? C.bad : C.muted);

/** One bar per restaurant for a single figure: you first, then each competitor in its own colour. */
function Bars({ label, people, names, get, fmt }: { label: string; people: any[]; names: string[]; get: (p: any) => number | null | undefined; fmt: (v: number) => string }) {
  const vals = people.map(get);
  if (vals.every((v) => v == null)) return null;
  const max = Math.max(...vals.map((v) => v || 0), 1);
  return (
    <View style={s.metric}>
      <Text style={s.metricL}>{label}</Text>
      {people.map((p, i) => (
        <View key={i} style={s.barRow}>
          <Text style={s.barName} numberOfLines={1}>{names[i]}</Text>
          <View style={s.track}><View style={[s.fill, { width: `${vals[i] == null ? 0 : Math.max(3, (100 * (vals[i] as number)) / max)}%`, backgroundColor: COLORS[i % COLORS.length] }]} /></View>
          <Text style={s.barV}>{vals[i] == null ? '—' : fmt(vals[i] as number)}</Text>
        </View>
      ))}
    </View>
  );
}

function HeadToHead({ d, onClose }: { d: any; onClose: () => void }) {
  const people = [d.us, ...d.rivals.map((r: any) => r.them)];
  // short names beside each bar; two restaurants with the same name (two outlets of one chain) get a number so they can be told apart
  const seen: Record<string, number> = {};
  const names = people.map((p, i) => { if (!i) return 'You'; const n = short(p.name); seen[n] = (seen[n] || 0) + 1; return n; }).map((n, i, all) => (i && all.filter((x) => x === n).length > 1 ? `${n} (${all.slice(1, i + 1).filter((x) => x === n).length})` : n));
  // the dishes both of us and a competitor sell, the biggest price gaps first
  const byDish = new Map<string, any>();
  d.rivals.forEach((rv: any, ri: number) => rv.pairs.forEach((p: any) => { const e = byDish.get(p.dish) || { dish: p.dish, ours: p.ours, at: {} }; e.at[ri + 1] = p; byDish.set(p.dish, e); }));
  const gaps = [...byDish.values()].map((e) => ({ ...e, spread: Math.max(...(Object.values(e.at) as any[]).map((p) => Math.abs(p.diff))) })).sort((a, b) => b.spread - a.spread).slice(0, 8);
  return (
    <Sheet title={`You vs ${d.rivals.length === 1 ? short(d.rivals[0].them.name) : `${d.rivals.length} competitors`}`} onClose={onClose}>
      <View style={s.narrow}>
      <View style={s.legend}>
        {people.map((p, i) => (
          <View key={i} style={s.legendItem}><View style={[s.dot, { backgroundColor: COLORS[i % COLORS.length] }]} /><Text style={s.legendT} numberOfLines={1}>{names[i]}</Text></View>
        ))}
      </View>
      {d.rivals.map((rv: any, i: number) => rv.verdict.length ? (
        <View key={i} style={s.panel}>
          {d.rivals.length > 1 ? <Text style={s.panelT}>{names[i + 1]}</Text> : null}
          {rv.verdict.map((v: any, j: number) => <Text key={j} style={[s.verdict, { color: toneColor(v.tone) }]}>• {v.text}</Text>)}
        </View>
      ) : null)}
      <View style={s.panel}>
        <Text style={s.panelT}>Key numbers</Text>
        <Bars names={names} label="Rating" people={people} get={(p) => p.rating} fmt={(v) => `${Number(v).toFixed(1)} ★`} />
        <Bars names={names} label="Cost for one" people={people} get={(p) => p.cost} fmt={(v) => `₹${inr.format(v)}`} />
        <Bars names={names} label="Average item price" people={people} get={(p) => p.avg_price} fmt={(v) => `₹${inr.format(v)}`} />
        <Bars names={names} label="Menu items" people={people} get={(p) => p.items} fmt={(v) => inr.format(v)} />
        <Bars names={names} label="Items with a photo" people={people} get={(p) => p.photo_pct} fmt={(v) => `${v}%`} />
      </View>
      {people.some((p) => p.hygiene?.score != null) ? (
        <View style={s.panel}>
          <Text style={s.panelT}>Menu hygiene</Text>
          <Text style={s.sub}>photos 50%, descriptions 25%, variants 25%</Text>
          <Bars names={names} label="Score" people={people} get={(p) => p.hygiene?.score} fmt={(v) => String(v)} />
          <Bars names={names} label="Variants set up (dishes all sell)" people={people} get={(p) => p.hygiene?.variant_pct} fmt={(v) => `${v}%`} />
          {d.us.hygiene?.no_photo ? <Text style={s.fix}>{inr.format(d.us.hygiene.no_photo)} of your dishes have no photo{d.us.hygiene.fix_photo?.length ? ` · e.g. ${d.us.hygiene.fix_photo.slice(0, 3).join(', ')}` : ''}</Text> : null}
          {d.us.hygiene?.no_desc ? <Text style={s.fix}>{inr.format(d.us.hygiene.no_desc)} have no real description</Text> : null}
        </View>
      ) : null}
      {gaps.length ? (
        <View style={s.panel}>
          <Text style={s.panelT}>Price on matching dishes</Text>
          <Text style={s.sub}>biggest gaps first</Text>
          {gaps.map((e) => {
            const prices = [e.ours, ...(Object.values(e.at) as any[]).map((p) => p.theirs)];
            const lo = Math.min(...(Object.values(e.at) as any[]).map((p) => p.theirs));
            return (
              <View key={e.dish} style={s.gapRow}>
                <Text style={s.gapDish} numberOfLines={1}>{e.dish}</Text>
                <Text style={s.gapP}>{prices.map((p) => `₹${inr.format(p)}`).join(' · ')}</Text>
                <Text style={[s.gapD, { color: lo < e.ours ? C.bad : lo > e.ours ? C.good : C.muted }]}>{lo < e.ours ? `₹${inr.format(e.ours - lo)} cheaper elsewhere` : lo > e.ours ? 'you are the cheapest' : 'same price'}</Text>
              </View>
            );
          })}
        </View>
      ) : null}
      {d.skipped?.length ? <Text style={s.sub}>Menu not read yet: {d.skipped.join(', ')}.</Text> : null}
      </View>
    </Sheet>
  );
}

/** Add competitors: what the app suggests nearby, or a search by restaurant, dish or cuisine. */
function AddSheet({ brandId, outletId, platform, platformName, hasUs, onClose, onChanged }: { brandId: number; outletId: number; platform: string; platformName: string; hasUs: boolean; onClose: () => void; onChanged: () => void }) {
  const [q, setQ] = useState('');
  const [results, setResults] = useState<any[] | null>(null);
  const [more, setMore] = useState<string | null>(null);
  const [moreBusy, setMoreBusy] = useState(false);
  const [moreMsg, setMoreMsg] = useState('');
  const searchNo = useRef(0); // so a late "Show more" answer never lands in a newer search
  const [busy, setBusy] = useState('');
  const [msg, setMsg] = useState('');
  const [added, setAdded] = useState<string[]>([]);
  const base = `/brands/${brandId}/competition/${outletId}/${platform}`;
  const sug = useQuery({ queryKey: ['comp-suggested', brandId, outletId, platform], queryFn: async () => (await apiClient.get(`${base}/suggested`, { timeout: 90000 })).data });

  const search = async () => {
    if (!q.trim()) return;
    searchNo.current += 1;
    setBusy('search'); setMsg(''); setMore(null); setMoreBusy(false); setMoreMsg('');
    try { const r = (await apiClient.post(`${base}/search`, { q: q.trim() }, { timeout: 90000 })).data; setResults(r.results || []); setMore(r.more || null); if (!(r.results || []).length) setMsg('Nothing found for that.'); }
    catch (e) { setMsg(errorText(e)); } finally { setBusy(''); }
  };
  const showMore = async () => {
    const mine = searchNo.current;
    setMoreBusy(true); setMoreMsg('');
    try {
      const r = (await apiClient.post(`${base}/search`, { more }, { timeout: 90000 })).data;
      if (mine !== searchNo.current) return;
      setResults((was) => [...(was || []), ...(r.results || []).filter((x: any) => !(was || []).some((w) => w.res_id === x.res_id))]);
      setMore(r.more || null);
      if (r.expired) setMoreMsg('These results are old now. Search again to see more.');
    } catch (e) { if (mine === searchNo.current) setMoreMsg(errorText(e)); }
    if (mine === searchNo.current) setMoreBusy(false);
  };
  const track = async (r: any) => {
    setBusy(r.res_id); setMsg('');
    try { await apiClient.post(`${base}/track`, { res_id: r.res_id, name: r.name, distance_km: r.distance_km ?? null, delivery_time: r.delivery_time || '' }, { timeout: 90000 }); setAdded((a) => [...a, r.res_id]); onChanged(); }
    catch (e) { setMsg(errorText(e)); } finally { setBusy(''); }
  };
  const markUs = async (r: any) => {
    setBusy(r.res_id); setMsg('');
    try { await apiClient.post(`${base}/us`, { res_id: r.res_id }); onChanged(); setMsg(`${r.name} is now marked as your listing.`); }
    catch (e) { setMsg(errorText(e)); } finally { setBusy(''); }
  };
  const row = (r: any) => {
    const done = r.tracked || added.includes(r.res_id);
    return (
      <View key={r.res_id} style={s.addRow}>
        <View style={{ flex: 1 }}>
          <Text style={s.itemSm} numberOfLines={2}>{r.name}{r.rating != null ? `  ·  ${Number(r.rating).toFixed(1)} ★` : ''}</Text>
          <Text style={s.sub} numberOfLines={2}>{[r.area, r.cost_for_two || r.cost_text, r.distance_km != null ? `${Number(r.distance_km).toFixed(1)} km` : '', (r.cuisines || []).slice(0, 3).join(', ')].filter(Boolean).join(' · ')}</Text>
        </View>
        {r.is_us ? <Text style={s.addDone}>This is you</Text>
          : busy === r.res_id ? <ActivityIndicator color={C.accent} />
          : done ? <Text style={s.addDone}>Added ✓</Text>
          : <View style={{ gap: 6, alignItems: 'flex-end' }}>
              <Pressable style={s.addBtn} onPress={() => track(r)}><Text style={s.addBtnT}>Add</Text></Pressable>
              {!hasUs ? <Pressable onPress={() => markUs(r)}><Text style={s.remove}>This is us</Text></Pressable> : null}
            </View>}
      </View>
    );
  };
  const picks: any[] = sug.data?.suggestions || [];
  return (
    <Sheet title={`Add ${platformName} competitors`} onClose={onClose}>
      <View style={s.searchRow}>
        <TextInput style={s.search} value={q} onChangeText={setQ} placeholder="Restaurant, dish or cuisine…" placeholderTextColor={C.muted} returnKeyType="search" onSubmitEditing={search} />
        <Pressable style={s.addBtn} onPress={search}><Text style={s.addBtnT}>Search</Text></Pressable>
      </View>
      {msg ? <Text style={[s.sub, { marginTop: 8 }]}>{msg}</Text> : null}
      {busy === 'search' ? <ActivityIndicator color={C.accent} style={{ marginTop: 16 }} /> : null}
      {results ? (
        <>
          {results.map(row)}
          {moreBusy ? <ActivityIndicator color={C.accent} style={{ marginTop: 14 }} />
            : more ? <Pressable style={[s.addBtn, s.moreBtn]} onPress={showMore}><Text style={s.addBtnT}>Show more</Text></Pressable> : null}
          {moreMsg ? <Text style={[s.sub, { marginTop: 8 }]}>{moreMsg}</Text> : null}
        </>
      ) : (
        <>
          <Text style={s.panelT2}>Suggested nearby</Text>
          {sug.isLoading ? <><ActivityIndicator color={C.accent} style={{ marginTop: 12 }} /><Text style={s.sub}>Looking at what's around…</Text></>
            : sug.error ? <Text style={s.sub}>{errorText(sug.error)}</Text>
            : picks.length ? picks.map(row) : <Text style={s.sub}>{sug.data?.detail || 'No suggestions right now. Try the search above.'}</Text>}
        </>
      )}
    </Sheet>
  );
}

function Rival({ r, picked, onPick, onRemove }: { r: any; picked: boolean; onPick: () => void; onRemove: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <Pressable style={[s.card, picked && s.cardOn]} onPress={() => setOpen(!open)}>
      <View style={s.top}>
        <Pressable onPress={onPick} hitSlop={8} style={[s.check, picked && s.checkOn]}>{picked ? <Text style={s.tick}>✓</Text> : null}</Pressable>
        <Text style={s.name} numberOfLines={2}>{r.name}</Text>
        <Text style={s.rating}>{r.rating != null ? `${Number(r.rating).toFixed(1)} ★` : '—'}</Text>
      </View>
      <Text style={s.sub} numberOfLines={1}>
        {[r.cost_for_two, r.distance_km != null ? `${Number(r.distance_km).toFixed(1)} km` : '', r.delivery_time, r.items ? `${inr.format(r.items)} items` : ''].filter(Boolean).join(' · ')}
        {open ? '  ▴' : '  ▾'}
      </Text>
      {open ? (
        <View style={s.more}>
          {r.cuisines?.length ? <Text style={s.sub}>{r.cuisines.slice(0, 5).join(', ')}</Text> : null}
          <Text style={s.sub}>Avg item ₹{r.avg_price ?? '—'} · {r.veg_pct ?? '—'}% veg · {r.photo_pct ?? '—'}% with a photo · {r.out_of_stock ?? 0} out of stock</Text>
          {(r.offers || []).slice(0, 3).map((o: any, i: number) => <Text key={i} style={s.offer}>🏷 {typeof o === 'string' ? o : o.text}</Text>)}
          {r.top_sellers?.length ? <Text style={s.sub}>Best sellers: {r.top_sellers.map((t: any) => t.name).join(', ')}</Text> : null}
          <Pressable onPress={onRemove} hitSlop={8}><Text style={s.remove}>Stop comparing with this one</Text></Pressable>
        </View>
      ) : null}
    </Pressable>
  );
}

export default function Competition() {
  const { brand, platform: filterPlatform } = useFilters();
  const id = brand?.id;
  const [outletId, setOutletId] = useState<number | null>(null);
  const [platform, setPlatform] = useState('zomato');
  const [picked, setPicked] = useState<string[]>([]);
  const [sheet, setSheet] = useState<'' | 'outlets' | 'h2h' | 'add'>('');
  const qc = useQueryClient();
  const [compare, setCompare] = useState<string[]>([]);

  useEffect(() => { if (filterPlatform) setPlatform(filterPlatform); }, [filterPlatform]);
  useEffect(() => { setOutletId(null); setPicked([]); }, [id]);

  const outlets = useQuery({ queryKey: ['comp-outlets', id], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/competition`)).data as any[] });
  const list: any[] = (outlets.data as any)?.outlets || (Array.isArray(outlets.data) ? outlets.data : []);
  const outlet = list.find((o) => o.outlet_id === outletId) || list[0];
  const oid = outlet?.outlet_id;

  const overview = useQuery({ queryKey: ['comp-overview', id, oid, platform], enabled: !!id && !!oid, queryFn: async () => (await apiClient.get(`/brands/${id}/competition/${oid}/${platform}`)).data });
  const d = overview.data;
  const rivals: any[] = d?.competitors || [];
  useEffect(() => setPicked([]), [oid, platform]);

  const h2h = useQuery({
    queryKey: ['comp-h2h', id, oid, platform, compare.join(',')],
    enabled: sheet === 'h2h' && compare.length > 0,
    queryFn: async () => (await apiClient.get(`/brands/${id}/competition/${oid}/${platform}/head-to-head`, { params: { res_ids: compare.join(',') }, timeout: 90000 })).data,
  });

  const changed = () => { overview.refetch(); qc.invalidateQueries({ queryKey: ['comp-suggested'] }); };
  const remove = async (rid: string) => { try { await apiClient.post(`/brands/${id}/competition/${oid}/${platform}/track`, { res_id: rid, tracked: false }); setPicked((p) => p.filter((x) => x !== rid)); overview.refetch(); } catch { /* the list stays as it was */ } };
  const toggle = (rid: string) => setPicked((p) => (p.includes(rid) ? p.filter((x) => x !== rid) : [...p, rid]));
  const open = () => { setCompare(picked.length ? picked : rivals.slice(0, 3).map((r) => r.res_id)); setSheet('h2h'); };
  const median = useMemo(() => { const v = rivals.map((r) => r.rating).filter((x) => x != null).sort((a, b) => a - b); return v.length ? v[Math.floor(v.length / 2)] : null; }, [rivals]);
  const outletLabel = outlet ? [outlet.name, outlet.city].filter(Boolean).join(' · ') : 'Outlet';
  const canCompare = !!d?.our_res_id && rivals.length > 0;

  return (
    <Screen
      title="Competition"
      light
      onRefresh={() => { outlets.refetch(); overview.refetch(); }}
      refreshing={overview.isRefetching}
      overlay={canCompare ? (
        <Pressable style={s.cta} onPress={open}>
          <Text style={s.ctaT}>{picked.length ? `Compare ${picked.length} head to head` : `Compare top ${Math.min(3, rivals.length)} head to head`}</Text>
        </Pressable>
      ) : undefined}
    >
      <View style={[s.chipRow, { marginBottom: 10 }]}>
        {PLATFORMS.map(([k, label]) => <Chip key={k} label={label} on={platform === k} onPress={() => setPlatform(k)} />)}
        <View style={s.sep} />
        {list.length > 1 ? <Chip label={`${outletLabel} ▾`} on onPress={() => setSheet('outlets')} /> : null}
        {oid ? <Chip label="＋ Add" linked onPress={() => setSheet('add')} /> : null}
      </View>

      {outlets.isLoading || overview.isLoading ? <SkeletonCards /> : outlets.error ? <ErrorBox text={errorText(outlets.error)} onRetry={() => outlets.refetch()} />
        : !outlet ? <Text style={s.empty}>No outlets to show.</Text>
        : overview.error ? <ErrorBox text={errorText(overview.error)} onRetry={() => overview.refetch()} />
        : d ? (
          <View>
            {d.area ? <Text style={s.near}>Around {d.area.title}{d.area.address ? `, ${d.area.address}` : ''}</Text> : null}
            {d.us ? (
              <View style={s.strip}>
                <View style={s.cell}><Text style={s.stripV}>{d.us.rating != null ? `${Number(d.us.rating).toFixed(1)} ★` : '—'}</Text><Text style={s.stripL}>You</Text></View>
                <View style={s.cell}><Text style={s.stripV}>{median != null ? `${Number(median).toFixed(1)} ★` : '—'}</Text><Text style={s.stripL}>Typical rival</Text></View>
                <View style={s.cell}><Text style={s.stripV}>{rivals.length}</Text><Text style={s.stripL}>Competitors</Text></View>
              </View>
            ) : null}
            {!d.our_res_id ? <View><Text style={s.empty}>We couldn't find this outlet's own {d.platform_name} listing yet. Search for your restaurant and tap "This is us".</Text><Pressable style={[s.cta, { marginTop: 14 }]} onPress={() => setSheet('add')}><Text style={s.ctaT}>Find our listing</Text></Pressable></View>
              : rivals.length === 0 ? <View><Text style={s.empty}>No competitors are tracked for this outlet on {d.platform_name} yet.</Text><Pressable style={[s.cta, { marginTop: 14 }]} onPress={() => setSheet('add')}><Text style={s.ctaT}>Add competitors</Text></Pressable></View>
              : (
                <>
                  <Text style={s.count}>Best rated first · tick the ones to compare</Text>
                  {rivals.map((r, i) => <Reveal key={r.res_id} i={i}><Rival r={r} picked={picked.includes(r.res_id)} onPick={() => toggle(r.res_id)} onRemove={() => remove(r.res_id)} /></Reveal>)}
                </>
              )}
          </View>
        ) : null}

      {sheet === 'outlets' ? (
        <Sheet title="Pick an outlet" onClose={() => setSheet('')}>
          {list.map((o) => (
            <Pressable key={o.outlet_id} style={[s.outletRow, o.outlet_id === oid && { backgroundColor: C.tile2 }]} onPress={() => { setOutletId(o.outlet_id); setSheet(''); }}>
              <Text style={s.itemSm} numberOfLines={1}>{[o.name, o.city].filter(Boolean).join(' · ')}</Text>
            </Pressable>
          ))}
        </Sheet>
      ) : null}
      {sheet === 'add' && id && oid ? <AddSheet brandId={id} outletId={oid} platform={platform} platformName={d?.platform_name || platform} hasUs={!!d?.our_res_id} onClose={() => setSheet('')} onChanged={changed} /> : null}
      {sheet === 'h2h' ? (
        h2h.data ? <HeadToHead d={h2h.data} onClose={() => setSheet('')} /> : (
          <Sheet title="Head to head" onClose={() => setSheet('')}>
            {h2h.error ? <ErrorBox text={errorText(h2h.error)} onRetry={() => h2h.refetch()} /> : <><SkeletonCards n={3} /><Text style={s.sub}>Reading the menus… the first time can take a minute.</Text></>}
          </Sheet>
        )
      ) : null}
    </Screen>
  );
}

const s = StyleSheet.create({
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center' },
  sep: { width: 1, height: 22, backgroundColor: C.line, marginHorizontal: 2 },
  near: { color: C.muted, fontSize: 12, marginBottom: 10 },
  strip: { flexDirection: 'row', backgroundColor: C.tile, borderRadius: 18, paddingVertical: 12, marginBottom: 10 },
  cell: { flex: 1, alignItems: 'center' },
  stripV: { color: C.ink, fontSize: 19, fontWeight: '800' },
  stripL: { color: C.muted, fontSize: 11, marginTop: 2 },
  count: { color: C.muted, fontSize: 12, marginBottom: 8 },
  empty: { color: C.muted, textAlign: 'center', marginTop: 24, lineHeight: 20 },
  card: { backgroundColor: C.tile, borderRadius: 20, padding: 14, marginBottom: 8, borderWidth: 1, borderColor: 'transparent' },
  cardOn: { borderColor: C.accent },
  top: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  check: { width: 22, height: 22, borderRadius: 7, borderWidth: 1.5, borderColor: C.line, alignItems: 'center', justifyContent: 'center' },
  checkOn: { backgroundColor: C.accent, borderColor: C.accent },
  tick: { color: '#fff', fontSize: 13, fontWeight: '800' },
  name: { flex: 1, color: C.ink, fontSize: 15, fontWeight: '700' },
  rating: { color: C.ink, fontSize: 14, fontWeight: '800' },
  sub: { color: C.muted, fontSize: 12, marginTop: 3, lineHeight: 17 },
  more: { marginTop: 8, paddingTop: 8, borderTopWidth: 1, borderTopColor: C.line, gap: 3 },
  offer: { color: C.warn, fontSize: 12, fontWeight: '600' },
  cta: { backgroundColor: C.accent, borderRadius: 999, paddingVertical: 14, alignItems: 'center', shadowColor: '#000', shadowOpacity: 0.18, shadowRadius: 10, shadowOffset: { width: 0, height: 4 } },
  ctaT: { color: '#fff', fontWeight: '800', fontSize: 14 },
  outletRow: { paddingVertical: 13, paddingHorizontal: 8, borderBottomWidth: 1, borderBottomColor: C.line },
  itemSm: { color: C.ink, fontSize: 14, fontWeight: '700' },
  legend: { flexDirection: 'row', flexWrap: 'wrap', gap: 12, marginBottom: 10 },
  legendItem: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  legendT: { color: C.ink, fontSize: 12, fontWeight: '700', maxWidth: 130 },
  dot: { width: 9, height: 9, borderRadius: 5 },
  panel: { backgroundColor: C.tile, borderRadius: 20, padding: 14, marginBottom: 10 },
  panelT: { color: C.ink, fontSize: 15, fontWeight: '800' },
  verdict: { fontSize: 13, marginTop: 6, lineHeight: 18, fontWeight: '600' },
  metric: { marginTop: 12 },
  metricL: { color: C.muted, fontSize: 12, marginBottom: 4 },
  barRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 5 },
  narrow: { width: '100%', maxWidth: 560, alignSelf: 'center' },
  barName: { width: 92, color: C.muted, fontSize: 11 },
  track: { flex: 1, height: 10, backgroundColor: C.tile2, borderRadius: 99, overflow: 'hidden' },
  fill: { height: 10, borderRadius: 99 },
  barV: { width: 64, textAlign: 'right', color: C.ink, fontSize: 12, fontWeight: '800' },
  fix: { color: C.bad, fontSize: 12, marginTop: 8, lineHeight: 17 },
  searchRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  search: { ...noOutline, flex: 1, minWidth: 0, backgroundColor: C.tile, color: C.ink, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 9, fontSize: 13, borderWidth: 1, borderColor: C.line },
  addRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: C.line },
  addBtn: { backgroundColor: C.accent, borderRadius: 999, paddingVertical: 8, paddingHorizontal: 16 },
  addBtnT: { color: '#fff', fontWeight: '800', fontSize: 13 },
  moreBtn: { alignSelf: 'center', marginTop: 14 },
  addDone: { color: C.good, fontWeight: '800', fontSize: 12 },
  remove: { color: C.accent, fontSize: 12, fontWeight: '700', marginTop: 6 },
  panelT2: { color: C.ink, fontSize: 15, fontWeight: '800', marginTop: 14, marginBottom: 2 },
  gapRow: { paddingVertical: 8, borderTopWidth: 1, borderTopColor: C.line },
  gapDish: { color: C.ink, fontSize: 13, fontWeight: '700' },
  gapP: { color: C.muted, fontSize: 12, marginTop: 2 },
  gapD: { fontSize: 12, fontWeight: '700', marginTop: 2 },
});
