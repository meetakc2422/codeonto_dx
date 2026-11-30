import React, { useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Linking, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View, useWindowDimensions } from 'react-native';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Screen from '../../components/Screen';
import { Donut } from '../../components/charts';
import { Chip, Sheet } from '../../components/inbox';
import { ErrorBox, Pill, ago, inr } from '../../components/ui';
import { CountUp, Reveal, SkeletonCards } from '../../components/motion';
import { useAuth } from '../../context/AuthContext';
import { useFilters } from '../../context/FilterContext';
import { apiClient, errorText } from '../../services/api';
import { Light, noOutline } from '../../constants/Colors';

// The same page as the website's Reviews: numbers on top, three rings that filter the list, outlets to look at, then the reviews to read and answer.
const C = { ...Light, tile2: Light.tile2 };
const RING = ['#408FCA', '#7C8DB5', '#4FB3A5', '#C58BD1', '#D6A15C', '#8AA66B'];
const PLATFORM_NAME: Record<string, string> = { zomato: 'Zomato', swiggy: 'Swiggy', google: 'Google' };
const PLATFORM_COLOR: Record<string, string> = { zomato: '#E23744', swiggy: '#FC8019', google: '#4285F4' };
const STATUS: [string, string][] = [['', 'Any'], ['pending', 'Pending'], ['drafted', 'Drafted'], ['replied', 'Replied'], ['ignored', 'Ignored']];
const BAND_LABEL: Record<string, string> = { neg: '1–2★', mid: '3★', pos: '4–5★' };
const BAND_COLOR: Record<string, string> = { neg: C.bad, mid: C.warn, pos: C.good };

type Sel = { rating: string; platform: string; topic: string; outlet: string; status: string; q: string; contact: boolean };
const EMPTY: Sel = { rating: '', platform: '', topic: '', outlet: '', status: '', q: '', contact: false };

const SAFETY = /stomach|vomit|food poison|poison|hair|insect|cockroach|worm|hospital|sick|\bill\b|infection|fungus|plastic|glass/i;
const TOPICS: [RegExp, string][] = [
  [/salt/i, 'the food being too salty'], [/spic(y|e)|\bhot\b.*chilli|mirchi/i, 'the spice level'], [/bland|tasteless|no taste|not tasty|taste/i, 'the taste'],
  [/cold|not hot|lukewarm|thanda/i, 'the food arriving cold'], [/late|delay|slow|waited|took (too )?long/i, 'the delay with your order'],
  [/packag|spill|leak|box|seal/i, 'the packaging'], [/missing|not delivered|wrong item|forgot|without|didn.?t (get|receive)/i, 'the missing or incorrect item'],
  [/quantity|portion|small|less|little/i, 'the portion size'], [/price|expensive|costly|overpriced|value/i, 'the pricing'],
  [/stale|old|smell|rotten|spoil/i, 'the freshness'], [/oily|oil\b|greasy|undercook|raw|burn|dry|hard|chewy|soggy/i, 'how the food was cooked'],
];

/** A reply to start from, matched to the stars and to what the customer complained about. Staff edit it before sending. */
function suggest(r: any, brand: string) {
  const first = (r.author_name || '').trim().split(/\s+/)[0];
  const hi = first && !/^(anonymous|zomato|swiggy|customer|guest)$/i.test(first) ? `Hi ${first}` : 'Hi there';
  const sign = brand ? `\n\nWarm regards,\nTeam ${brand}` : '\n\nWarm regards,\nThe team';
  const stars = r.rating != null ? Math.round(r.rating) : null;
  const text = `${r.title || ''} ${r.body || ''}`;
  if (SAFETY.test(text)) return `${hi}, we are very sorry to hear this and we take it seriously. Food safety is our first priority. Please contact us with your order details so our team can look into it right away.${sign}`;
  const topic = (TOPICS.find(([re]) => re.test(text)) || [])[1];
  if (stars == null || stars >= 4) {
    if (topic) return `${hi}, thank you for the ${stars || ''}${stars ? '-star ' : ''}rating and for your honest feedback about ${topic}. We have shared it with our kitchen team so we get it right next time. We look forward to serving you again soon.${sign}`;
    return text.trim()
      ? `${hi}, thank you so much for the kind words${stars ? ` and the ${stars}-star rating` : ''}! We are delighted you enjoyed your order and look forward to serving you again soon.${sign}`
      : `${hi}, thank you so much${stars ? ` for the ${stars}-star rating` : ''}! We are glad you enjoyed your order and hope to serve you again soon.${sign}`;
  }
  if (stars === 3) return `${hi}, thank you for your feedback. We are sorry your experience was not perfect${topic ? `, especially ${topic}` : ''}. We have shared your comments with our team so we can improve, and we would love another chance to serve you better.${sign}`;
  if (topic) return `${hi}, we are sorry about ${topic} on your recent order. This is not the standard we aim for, and we have shared your feedback with our team so it is put right. Please reach out to us so we can make it up to you.${sign}`;
  return `${hi}, we are sorry your order did not meet your expectations. We would like to understand what went wrong and make it right, so please reach out to us. We would love another chance to serve you better.${sign}`;
}

function contactMessage(r: any) {
  const outlet = (r.outlet_name || '').split(' · ')[0];
  const name = (r.author_name || '').split(' ')[0];
  return r.rating != null && r.rating <= 2
    ? `Hi${name ? ` ${name}` : ''}, this is ${outlet}. We saw your review of your recent order${r.order_id ? ` (${r.order_id})` : ''} and we're sorry it wasn't right. Could you tell us what went wrong? We'd like to make it up to you.`
    : `Hi${name ? ` ${name}` : ''}, this is ${outlet}. Thank you for your review of your recent order! We'd love to hear what you'd like us to make for you next time.`;
}

/** A reviewer's shared number: masked until View, which the server logs; never kept after Hide. */
function ContactBox({ r }: { r: any }) {
  const [phone, setPhone] = useState('');
  const [busy, setBusy] = useState(false);
  const view = async () => {
    setBusy(true);
    try { setPhone((await apiClient.post(`/reviews/${r.id}/contact`, { action: 'view' })).data.phone); }
    catch (e) { Alert.alert("Couldn't show the number", errorText(e)); }
    setBusy(false);
  };
  const shown = phone ? phone.replace(/(\d{5})(\d{5})/, '$1 $2') : r.contact.hint;
  return (
    <View style={s.contact}>
      <Text style={s.muted}>Shared number</Text>
      <Text style={s.contactNum}>📞 {shown}</Text>
      {phone ? (
        <>
          <Pressable style={s.btn} onPress={() => { apiClient.post(`/reviews/${r.id}/contact`, { action: 'whatsapp' }).catch(() => {}); Linking.openURL(`https://wa.me/91${phone}?text=${encodeURIComponent(contactMessage(r))}`); }}><Text style={s.btnText}>WhatsApp</Text></Pressable>
          <Pressable style={s.btnGhost} onPress={() => setPhone('')}><Text style={s.btnGhostText}>Hide</Text></Pressable>
        </>
      ) : <Pressable style={s.btnGhost} disabled={busy} onPress={view}><Text style={s.btnGhostText}>{busy ? '…' : 'View'}</Text></Pressable>}
    </View>
  );
}

function ReviewCard({ r, brandName, canEdit }: { r: any; brandName: string; canEdit: boolean }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const canReply = canEdit && r.reply_status !== 'replied' && !r.queued;
  const auto = r.send_mode === 'ai';
  const send = useMutation({
    mutationFn: async (now: boolean) => (await apiClient.post(`/reviews/${r.id}/replies`, { body: text.trim(), ...(now ? { send: true } : {}) })).data,
    onSuccess: (res, now) => {
      qc.invalidateQueries({ queryKey: ['reviews'] });
      qc.invalidateQueries({ queryKey: ['reviews-summary'] });
      Alert.alert(now ? (res.sent ? 'Posted to Zomato' : 'Queued') : 'Draft saved', now && !res.sent ? 'It will be posted to Zomato shortly.' : undefined);
      setOpen(false);
    },
    onError: (e) => Alert.alert("Couldn't send", errorText(e)),
  });
  const tone = r.rating == null ? C.muted : r.rating <= 2 ? C.bad : r.rating < 4 ? C.warn : C.good;
  const status = r.queued ? 'queued' : r.reply_status;
  return (
    <View style={s.card}>
      <Pressable onPress={() => { setOpen(!open); if (!open && !text && !auto) setText(suggest(r, brandName)); }}>
        <View style={s.top}>
          <Text style={[s.stars, { color: tone }]}>{r.rating == null ? '—' : `${r.rating}★`}</Text>
          <Text style={s.meta} numberOfLines={1}>{r.outlet_name?.split(' · ').pop()} · {PLATFORM_NAME[r.platform] || r.platform} · {ago(r.reviewed_at)}</Text>
          <Text style={[s.status, status === 'replied' ? { color: C.good } : status === 'pending' ? { color: C.warn } : null]}>{status}</Text>
        </View>
        <Text style={[s.body, !r.body && { color: C.muted }]} numberOfLines={open ? undefined : 3}>{r.body || 'Rating only, no text'}</Text>
        <Text style={s.author}>{r.author_name || 'Anonymous'}{r.contact ? '  📞' : ''}</Text>
      </Pressable>
      {r.latest_reply ? <View style={s.reply}><Text style={s.replyText}>{r.latest_reply}</Text></View> : null}
      {open && r.contact ? <ContactBox r={r} /> : null}
      {open && r.queued ? <Text style={s.note}>✓ Queued: it goes to Zomato within a few hours, when the collector next runs.</Text> : null}
      {open && canReply && auto ? <Text style={s.note}>Automatic replies are on for this outlet: a reply is written and posted within a few hours. You can still write your own below.</Text> : null}
      {open && canReply ? (
        <View style={{ marginTop: 10 }}>
          {!auto ? <Text style={s.muted}>Suggested reply: edit it before you send.</Text> : null}
          <TextInput style={[s.input, auto && { minHeight: 56 }]} multiline value={text} onChangeText={setText} placeholder="Write a reply…" placeholderTextColor={C.muted} />
          <View style={s.actions}>
            <Pressable style={s.btnGhost} disabled={send.isPending || !text.trim()} onPress={() => send.mutate(false)}><Text style={s.btnGhostText}>Save draft</Text></Pressable>
            {r.send_mode ? (
              <Pressable
                style={[s.btn, (send.isPending || !text.trim()) && { opacity: 0.5 }]}
                disabled={send.isPending || !text.trim()}
                onPress={() => Alert.alert('Send to Zomato now?', "Once it is posted it can't be edited here.", [{ text: 'Cancel', style: 'cancel' }, { text: 'Send', onPress: () => send.mutate(true) }])}
              ><Text style={s.btnText}>{send.isPending ? 'Sending…' : 'Send to Zomato'}</Text></Pressable>
            ) : null}
          </View>
        </View>
      ) : null}
    </View>
  );
}

type Slice = { key: string; label: string; color: string; count: number; sub?: string };
/** A ring with a tappable legend: tapping a row filters the reviews below to it, tapping it again clears it. */
function RingCard({ title, hint, slices, selected, onPick, extra, rel, dim, width }: { title: string; hint: string; slices: Slice[]; selected: string; onPick: (k: string) => void; extra?: React.ReactNode; rel?: Map<string, number>; dim?: boolean; width?: number }) {
  const total = slices.reduce((t, x) => t + x.count, 0);
  return (
    <View style={[s.card, width ? { width, marginBottom: 0 } : null]}>
      <Text style={s.cardTitle}>{title}</Text>
      <Text style={s.muted}>{hint}</Text>
      <View style={s.ringRow}>
        <Donut size={116} track={C.track} textColor={C.ink} center={inr.format(total)} parts={slices.map((x) => ({ value: x.count, color: x.color, id: x.key }))} onPick={onPick} selectedId={selected} />
        <View style={{ flex: 1, gap: 2 }}>
          {slices.map((x) => {
            const n = rel?.get(x.key);
            const isSel = selected === x.key;
            return (
            <Pressable key={x.key} onPress={() => onPick(x.key)} style={[s.legend, isSel && s.legendSel, !isSel && n ? s.legendRel : null, dim && !isSel && !n ? { opacity: 0.35 } : null]}>
              <View style={[s.dot, { backgroundColor: x.color }]} />
              <View style={{ flex: 1 }}>
                <Text style={s.legendL} numberOfLines={1}>{x.label}</Text>
                {x.sub ? <Text style={[s.muted, { fontSize: 11 }]}>{x.sub}</Text> : null}
              </View>
              {n && !isSel ? <Text style={s.linkN}>{inr.format(n)}</Text> : <Text style={s.legendN}>{inr.format(x.count)}</Text>}
            </Pressable>
            );
          })}
          {extra}
        </View>
      </View>
    </View>
  );
}

function Stat({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: 'bad' | 'warn' }) {
  return (
    <View style={s.stat}>
      <Text style={s.muted}>{label}</Text>
      <Text style={[s.statV, tone === 'bad' && { color: C.bad }, tone === 'warn' && { color: C.warn }]}>{value}</Text>
      {sub ? <Text style={[s.muted, { fontSize: 11 }]} numberOfLines={2}>{sub}</Text> : null}
    </View>
  );
}

function Segmented<T extends string>({ options, value, onChange }: { options: [T, string][]; value: T; onChange: (v: T) => void }) {
  return (
    <View style={s.seg}>
      {options.map(([v, l]) => (
        <Pressable key={v} style={[s.segItem, value === v && { backgroundColor: C.accent }]} onPress={() => onChange(v)}>
          <Text style={[s.segText, value === v && { color: '#fff' }]}>{l}</Text>
        </Pressable>
      ))}
    </View>
  );
}

const PAGE = 30;
const SHOW = 5;

export default function Reviews() {
  const { brand, params } = useFilters();
  const { user } = useAuth();
  const id = brand?.id;
  const [view, setView] = useState<'store' | 'item'>('store');
  const [sel, setSel] = useState<Sel>({ ...EMPTY, status: 'pending' });  // an inbox: what still needs an answer comes first
  const [sheet, setSheet] = useState<'' | 'analytics' | 'outlets' | 'rating' | 'topic' | 'platform'>('');
  const [allOutlets, setAllOutlets] = useState(false);
  const [page, setPage] = useState(0);
  const [visible, setVisible] = useState(SHOW);  // an inbox, not a feed: a handful at a time
  const { width: winW } = useWindowDimensions();
  const cw = Math.min(winW, 560) - 56;
  // like the website: one pick at a time (a rating band, a topic, an outlet or a platform); it lights up what is linked to it and filters the list
  const toggle = (k: 'rating' | 'platform' | 'topic' | 'outlet') => (v: string) => {
    const off = sel[k] === v;
    setSel((x) => ({ ...x, rating: '', platform: '', topic: '', outlet: '', [k]: off ? '' : v }));
  };
  const pick = (k: 'rating' | 'platform' | 'topic' | 'outlet') => (v: string) => { toggle(k)(v); setSheet(''); };
  const pickType = sel.rating ? 'band' : sel.topic ? 'topic' : sel.outlet ? 'outlet' : sel.platform ? 'platform' : '';
  const pickKey = sel.rating || sel.topic || sel.outlet || sel.platform;

  const summary = useQuery({ queryKey: ['reviews-summary', id, params], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/reviews/summary`, { params })).data });
  const kpis = useQuery({ queryKey: ['kpis-reviews', id, params], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/kpis`, { params })).data });
  const outlets = useQuery({
    queryKey: ['outlet-names', id], enabled: !!id,
    queryFn: async () => Object.fromEntries(((await apiClient.get(`/brands/${id}/outlets`)).data.outlets || []).map((o: any) => [o.id, o.area || o.outlet_name])),
  });
  const items = useQuery({ queryKey: ['items', id, params], enabled: !!id && view === 'item', queryFn: async () => (await apiClient.get(`/brands/${id}/items`, { params })).data });
  const list = useInfiniteQuery({
    queryKey: ['reviews', id, params, sel],
    enabled: !!id && view === 'store',
    initialPageParam: 0,
    queryFn: async ({ pageParam }) => (await apiClient.get(`/brands/${id}/reviews`, {
      params: {
        ...params, limit: PAGE, offset: pageParam,
        ...(sel.platform ? { platform: sel.platform } : {}), ...(sel.outlet ? { outlet_id: sel.outlet } : {}), ...(sel.rating ? { rating: sel.rating } : {}),
        ...(sel.topic ? { topic: sel.topic } : {}), ...(sel.status ? { reply_status: sel.status } : {}), ...(sel.q ? { q: sel.q } : {}), ...(sel.contact ? { contact: 'shared' } : {}),
      },
    })).data as any[],
    getNextPageParam: (last, all) => (last.length < PAGE ? undefined : all.reduce((n, p) => n + p.length, 0)),
  });

  const d = summary.data;
  const names: Record<number, string> = outlets.data || {};
  const kp = (code: string) => (kpis.data?.kpis || []).find((k: any) => k.code === code && k.value != null);
  const listing = kp('listing_rating'), ratingCount = kp('rating_count');
  const refetch = () => { summary.refetch(); kpis.refetch(); items.refetch(); list.refetch(); };
  const bandCount = (b: string) => (d?.by_rating || []).filter((r: any) => (b === 'mid' ? r.stars === 3 : b === 'pos' ? r.stars >= 4 : r.stars <= 2)).reduce((t: number, r: any) => t + r.count, 0);
  const topicsAll: any[] = (d?.by_topic?.topics || []).filter((t: any) => t.count).sort((a: any, b: any) => ((b.slug === 'food_safety' && b.negative) ? 1 : 0) - ((a.slug === 'food_safety' && a.negative) ? 1 : 0) || b.negative - a.negative || b.count - a.count);
  const links: any[] = pickType ? (d?.links || []).filter((l: any) => String(l[pickType]) === String(pickKey)) : [];
  const rel = (type: string) => { const m = new Map<string, number>(); if (pickType && type !== pickType) links.forEach((l) => { const k = String(l[type]); if (k !== '') m.set(k, (m.get(k) || 0) + l.n); }); return m; };
  const relBand = rel('band'), relPlat = rel('platform'), relTopic = rel('topic');
  useEffect(() => setVisible(SHOW), [sel, id, params.start, params.end, params.platform]);
  const rows = (list.data?.pages || []).flat();
  const rated = ((items.data?.items || []) as any[]).filter((i) => i.avg_item_rating != null && i.rated >= 5).sort((a, b) => a.avg_item_rating - b.avg_item_rating);
  const brandName = brand?.name?.replace(/\b\w/g, (c) => c.toUpperCase()) || '';
  const outletList: any[] = d?.by_outlet || [];
  const chip = (type: string, rmap: Map<string, number>, key: string, label: string, total: number, selected: string, set: (v: string) => void, tone?: 'bad') => (
    <Chip key={`${type}-${key}`} label={label} on={selected === key} tone={tone}
      n={rmap.has(key) && selected !== key ? rmap.get(key) : undefined} linked={rmap.has(key)} faded={!!pickType && pickType !== type && !rmap.has(key)} onPress={() => set(key)} />
  );
  const pickedTopic = topicsAll.find((t) => t.slug === sel.topic);
  const pickedOutlet = sel.outlet ? names[Number(sel.outlet)] || `Outlet ${sel.outlet}` : '';
  const hasFilters = !!(sel.rating || sel.platform || sel.topic || sel.outlet || sel.q || sel.contact || sel.status !== 'pending');

  return (
    <Screen title="Reviews" light onRefresh={refetch} refreshing={summary.isRefetching} stickyIndices={d && view === 'store' ? [2] : undefined}>
      <View style={s.topRow}>
        <View style={s.seg}>
          {([['store', 'Reviews'], ['item', 'Dishes']] as ['store' | 'item', string][]).map(([v, l]) => (
            <Pressable key={v} style={[s.segItem, view === v && { backgroundColor: C.accent }]} onPress={() => setView(v)}><Text style={[s.segText, view === v && { color: '#fff' }]}>{l}</Text></Pressable>
          ))}
        </View>
        {view === 'store' ? <Pressable style={s.analytics} onPress={() => setSheet('analytics')}><Text style={s.analyticsT}>Analytics ▾</Text></Pressable> : null}
      </View>

      {d && view === 'store' ? (
        <View style={s.strip}>
          <View style={s.stripCell}><Text style={s.stripV}><CountUp value={listing ? Number(listing.value) : d.avg_rating} format={(v) => v.toFixed(2)} /><Text style={s.stripStar}> ★</Text></Text><Text style={s.stripL}>rating</Text></View>
          <View style={s.stripCell}><CountUp style={[s.stripV, d.pending ? { color: C.warn } : null]} value={d.pending} format={(v) => inr.format(Math.round(v))} /><Text style={s.stripL}>to reply</Text></View>
        </View>
      ) : <View />}

      {d && view === 'store' ? (
        <View style={s.sticky}>
          <View style={s.chipRow}>
            <Chip label={sel.rating ? BAND_LABEL[sel.rating] : 'Rating ▾'} on={!!sel.rating} tone={sel.rating === 'neg' ? 'bad' : undefined} onPress={() => setSheet('rating')} />
            <Chip label={pickedTopic ? `${pickedTopic.slug === 'other' ? 'Other' : pickedTopic.label} ▾` : 'Topic ▾'} on={!!sel.topic} onPress={() => setSheet('topic')} />
            {(d.by_platform || []).length > 1 ? <Chip label={sel.platform ? `${PLATFORM_NAME[sel.platform] || sel.platform} ▾` : 'Platform ▾'} on={!!sel.platform} onPress={() => setSheet('platform')} /> : null}
            <Chip label={pickedOutlet ? `${pickedOutlet} ✕` : 'Outlet ▾'} on={!!sel.outlet} onPress={() => (sel.outlet ? toggle('outlet')(sel.outlet) : setSheet('outlets'))} />
          </View>
          <View style={s.searchRow}>
            <TextInput style={s.search} value={sel.q} onChangeText={(q) => setSel((x) => ({ ...x, q }))} placeholder="Search reviews…" placeholderTextColor={C.muted} returnKeyType="search" />
            {STATUS.slice(0, 4).map(([v, l]) => <Pressable key={v || 'any'} onPress={() => setSel((x) => ({ ...x, status: v }))} style={[s.sChip, sel.status === v && s.sChipOn]}><Text style={[s.sChipT, sel.status === v && { color: '#fff' }]}>{l}</Text></Pressable>)}
          </View>
        </View>
      ) : <View />}

      {summary.isLoading ? <SkeletonCards /> : summary.error ? <ErrorBox text={errorText(summary.error)} onRetry={refetch} /> : d ? (
        view === 'store' ? (
          <View>
            {hasFilters ? <Pressable onPress={() => setSel({ ...EMPTY, status: 'pending' })}><Text style={s.reset}>Reset filters ✕</Text></Pressable> : null}
            {list.isLoading ? <SkeletonCards /> : list.error ? <ErrorBox text={errorText(list.error)} onRetry={() => list.refetch()} /> :
              rows.length === 0 ? <Text style={s.empty}>{sel.status === 'pending' && !pickType && !sel.q ? 'Nothing waiting for a reply. 🎉' : 'No reviews match these filters.'}</Text> : (
                <>
                  <Text style={s.count}>{sel.status === 'pending' && !pickType && !sel.q && !sel.contact ? 'Waiting for a reply' : 'Matching reviews'}</Text>
                  {rows.slice(0, visible).map((r, i) => <Reveal key={r.id} i={i}><ReviewCard r={r} brandName={brandName} canEdit={user?.can_edit !== false} /></Reveal>)}
                  {rows.length > visible || list.hasNextPage ? (
                    <Pressable style={s.loadMore} disabled={list.isFetchingNextPage} onPress={() => { const next = visible + 10; setVisible(next); if (next > rows.length - 3 && list.hasNextPage) list.fetchNextPage(); }}>
                      {list.isFetchingNextPage ? <ActivityIndicator color={C.accent} /> : <Text style={s.btnGhostText}>Show 10 more</Text>}
                    </Pressable>
                  ) : null}
                </>
              )}
          </View>
        ) : (
          <View>
            <Text style={s.cardTitle}>Dish ratings</Text>
            <Text style={[s.muted, { marginBottom: 10 }]}>from dish feedback in reviews · lowest rated first · dishes with 5 or more ratings</Text>
            {items.isLoading ? <SkeletonCards /> : items.error ? <ErrorBox text={errorText(items.error)} onRetry={refetch} /> : rated.length === 0 ? <Text style={s.empty}>Not enough dish ratings in this period.</Text> : rated.slice(0, 40).map((i: any, n: number) => (
              <Reveal key={i.name} i={n}><View style={s.card}>
                <View style={s.top}>
                  <Text style={s.legendL} numberOfLines={1}>{i.name}</Text>
                  <Text style={[s.legendN, { color: i.avg_item_rating < 3.5 ? C.bad : i.avg_item_rating >= 4.2 ? C.good : C.ink }]}>{i.avg_item_rating.toFixed(1)}★</Text>
                </View>
                <Text style={s.muted}>{i.rated} ratings · {i.bad_review_pct}% at 1–2★ · {i.complaints} complaints · {i.outlets} outlets</Text>
              </View></Reveal>
            ))}
          </View>
        )
      ) : null}

      {sheet === 'analytics' && d ? (
        <Sheet title="Analytics" onClose={() => setSheet('')}>
          <Text style={[s.muted, { marginBottom: 8 }]}>Tap a slice to filter your inbox to it.</Text>
          <ScrollView horizontal snapToInterval={cw + 10} decelerationRate="fast" showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 10 }} onMomentumScrollEnd={(e) => setPage(Math.round(e.nativeEvent.contentOffset.x / (cw + 10)))} style={{ marginBottom: 6 }}>
            <RingCard width={cw} title="By rating" hint="tap to filter" selected={sel.rating} onPick={pick('rating')}
              slices={(['pos', 'mid', 'neg'] as const).map((b) => ({ key: b, label: { pos: '4–5★ positive', mid: '3★ neutral', neg: '1–2★ negative' }[b], color: BAND_COLOR[b], count: bandCount(b) }))} />
            {(d.by_platform || []).length > 1 ? (
              <RingCard width={cw} title="By platform" hint="where the reviews came from" selected={sel.platform} onPick={pick('platform')}
                slices={d.by_platform.map((p: any, i: number) => ({ key: p.platform, label: PLATFORM_NAME[p.platform] || p.platform, color: PLATFORM_COLOR[p.platform] || RING[i % RING.length], count: p.count, sub: p.avg_rating != null ? `avg ${p.avg_rating.toFixed(2)} ★` : undefined }))} />
            ) : null}
            <RingCard width={cw} title="What customers talk about" hint={d.by_topic?.no_text ? `${inr.format(d.by_topic.no_text)} rated with no text` : 'tap to filter'} selected={sel.topic} onPick={pick('topic')}
              slices={topicsAll.slice(0, 6).map((t, i) => ({ key: t.slug, label: t.slug === 'other' ? 'No specific topic' : t.label, color: t.slug === 'food_safety' ? C.bad : RING[i % RING.length], count: t.count, sub: t.negative ? `${inr.format(t.negative)} negative` : undefined }))} />
          </ScrollView>
          <View style={s.dots}>{[0, 1, 2].slice(0, (d.by_platform || []).length > 1 ? 3 : 2).map((i) => <View key={i} style={[s.pdot, page === i && s.pdotOn]} />)}</View>
          <OutletRows list={outletList} names={names} selected={sel.outlet} onPick={pick('outlet')} all={allOutlets} onToggleAll={() => setAllOutlets(!allOutlets)} />
        </Sheet>
      ) : null}
      {sheet === 'rating' && d ? (
        <Sheet title="Rating" onClose={() => setSheet('')}>
          {(['neg', 'mid', 'pos'] as const).map((b) => <Opt key={b} label={BAND_LABEL[b]} n={bandCount(b)} on={sel.rating === b} bad={b === 'neg'} onPress={() => pick('rating')(b)} />)}
          {sel.rating ? <Opt label="Clear" onPress={() => pick('rating')(sel.rating)} /> : null}
        </Sheet>
      ) : null}
      {sheet === 'topic' && d ? (
        <Sheet title="Topic" onClose={() => setSheet('')}>
          {topicsAll.map((t) => <Opt key={t.slug} label={t.slug === 'other' ? 'Other' : t.label} n={t.count} on={sel.topic === t.slug} bad={t.slug === 'food_safety'} onPress={() => pick('topic')(t.slug)} />)}
          {sel.topic ? <Opt label="Clear" onPress={() => pick('topic')(sel.topic)} /> : null}
        </Sheet>
      ) : null}
      {sheet === 'platform' && d ? (
        <Sheet title="Platform" onClose={() => setSheet('')}>
          {(d.by_platform || []).map((p: any) => <Opt key={p.platform} label={PLATFORM_NAME[p.platform] || p.platform} n={p.count} on={sel.platform === p.platform} onPress={() => pick('platform')(p.platform)} />)}
          {sel.platform ? <Opt label="Clear" onPress={() => pick('platform')(sel.platform)} /> : null}
        </Sheet>
      ) : null}
      {sheet === 'outlets' && d ? (
        <Sheet title="Pick an outlet" onClose={() => setSheet('')}>
          <OutletRows list={outletList} names={names} selected={sel.outlet} onPick={pick('outlet')} all onToggleAll={() => {}} />
        </Sheet>
      ) : null}
    </Screen>
  );
}

/** One row of a filter dropdown: the name, how many reviews it has, a dot when it is the picked one. */
function Opt({ label, n, on, bad, onPress }: { label: string; n?: number; on?: boolean; bad?: boolean; onPress: () => void }) {
  return (
    <Pressable style={s.opt} onPress={onPress}>
      <Text style={[s.optName, bad && { color: C.bad }, on && { fontWeight: '800' }]}>{label}</Text>
      <View style={s.optRight}>{n != null ? <Text style={s.optN}>{inr.format(n)}</Text> : null}{on ? <View style={s.optDot} /> : null}</View>
    </Pressable>
  );
}

function OutletRows({ list, names, selected, onPick, all, onToggleAll }: { list: any[]; names: Record<number, string>; selected: string; onPick: (v: string) => void; all: boolean; onToggleAll: () => void }) {
  return (
    <View style={s.card}>
      <Text style={s.cardTitle}>Outlets to look at</Text>
      <Text style={s.muted}>most 1–2★ reviews first · tap to filter</Text>
      {(all ? list : list.slice(0, 5)).map((o: any) => (
        <Pressable key={o.outlet_id} onPress={() => onPick(String(o.outlet_id))} style={[s.outlet, selected === String(o.outlet_id) && s.legendSel]}>
          <View style={{ flex: 1 }}>
            <Text style={s.legendL} numberOfLines={1}>{names[o.outlet_id] || `Outlet ${o.outlet_id}`}</Text>
            <Text style={[s.muted, { fontSize: 11 }]}>{o.count} reviews · <Text style={o.negative ? { color: C.bad } : undefined}>{o.negative} at 1–2★</Text> · <Text style={o.pending ? { color: C.warn } : undefined}>{o.pending} pending</Text></Text>
          </View>
          <Text style={[s.legendN, o.avg_rating && o.avg_rating < 3.5 ? { color: C.bad } : null]}>{o.avg_rating ? `${o.avg_rating.toFixed(2)}★` : '—'}</Text>
        </Pressable>
      ))}
      {list.length > 5 && !all ? <Pressable onPress={onToggleAll}><Text style={s.more}>{`Show all ${list.length} outlets`}</Text></Pressable> : null}
    </View>
  );
}

const s = StyleSheet.create({
  topRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 10 },
  analytics: { backgroundColor: C.tile, borderRadius: 999, paddingVertical: 10, paddingHorizontal: 14, borderWidth: 1, borderColor: C.line },
  analyticsT: { color: C.ink, fontWeight: '800', fontSize: 13 },
  strip: { flexDirection: 'row', backgroundColor: C.tile, borderRadius: 18, paddingVertical: 12, marginBottom: 10 },
  stripCell: { flex: 1, alignItems: 'center' },
  stripV: { color: C.ink, fontSize: 19, fontWeight: '800' },
  stripStar: { fontSize: 14, color: C.warn },
  stripL: { color: C.muted, fontSize: 11, marginTop: 2 },
  sticky: { backgroundColor: C.page, paddingBottom: 8, paddingTop: 2, marginHorizontal: -18, paddingHorizontal: 18 },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  opt: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: C.line },
  optName: { color: C.ink, fontSize: 15, fontWeight: '600' },
  optRight: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  optN: { color: C.muted, fontSize: 13, fontWeight: '600' },
  optDot: { width: 10, height: 10, borderRadius: 5, backgroundColor: C.accent },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: C.tile, borderRadius: 999, paddingVertical: 8, paddingHorizontal: 12, borderWidth: 1, borderColor: C.line },
  chipOn: { backgroundColor: C.accent, borderColor: C.accent },
  chipLinked: { borderColor: C.accent, backgroundColor: 'rgba(64,143,202,0.1)' },
  chipT: { color: C.ink, fontSize: 13, fontWeight: '700' },
  chipN: { color: C.muted, fontSize: 12, fontWeight: '600' },
  searchRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 8 },
  search: { ...noOutline, flex: 1, minWidth: 0, backgroundColor: C.tile, color: C.ink, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8, fontSize: 13, borderWidth: 1, borderColor: C.line },
  sChip: { paddingVertical: 8, paddingHorizontal: 9, borderRadius: 999 },
  sChipOn: { backgroundColor: C.ink },
  sChipT: { color: C.muted, fontSize: 12, fontWeight: '700' },
  count: { color: C.muted, fontSize: 12, marginBottom: 8 },
  reset: { color: C.accent, fontSize: 12, fontWeight: '700', marginBottom: 8, textAlign: 'right' },
  backdrop: { flex: 1, backgroundColor: 'rgba(11,18,41,0.45)' },
  sheet: { backgroundColor: C.page, borderTopLeftRadius: 26, borderTopRightRadius: 26, padding: 18, paddingBottom: 30, maxHeight: '82%' },
  sheetHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  dbg: { backgroundColor: '#FEF3C7', color: '#92400E', fontSize: 12, fontWeight: '700', padding: 8, borderRadius: 10, marginBottom: 8 },
  dots: { flexDirection: 'row', justifyContent: 'center', gap: 6, marginBottom: 12 },
  pdot: { width: 6, height: 6, borderRadius: 3, backgroundColor: 'rgba(11,18,41,0.18)' },
  pdotOn: { width: 18, backgroundColor: C.accent },
  seg: { flex: 1, flexDirection: 'row', backgroundColor: C.tile, borderRadius: 999, padding: 4 },
  segItem: { flex: 1, alignItems: 'center', paddingVertical: 8, borderRadius: 999 },
  segText: { color: C.muted, fontWeight: '800', fontSize: 14 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginBottom: 10 },
  stat: { width: '48.4%' as any, backgroundColor: C.tile, borderRadius: 20, padding: 14, minHeight: 92 },
  statV: { color: C.ink, fontSize: 24, fontWeight: '800', marginTop: 4 },
  card: { backgroundColor: C.tile, borderRadius: 22, padding: 14, marginBottom: 10 },
  cardTitle: { color: C.ink, fontSize: 16, fontWeight: '800' },
  muted: { color: C.muted, fontSize: 12 },
  ringRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 10 },
  legendSel: { backgroundColor: C.tile2, borderWidth: 1, borderColor: C.accent },
  legendRel: { backgroundColor: 'rgba(64,143,202,0.12)' },
  linkN: { color: C.accent, fontSize: 13, fontWeight: '800', minWidth: 24, textAlign: 'right' },
  bar: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', shadowColor: '#000', shadowOpacity: 0.15, shadowRadius: 12, shadowOffset: { width: 0, height: 4 }, elevation: 6, borderRadius: 18, paddingVertical: 8, paddingLeft: 14, paddingRight: 8, borderWidth: 1, borderColor: C.line },
  barText: { flex: 1, color: C.ink, fontSize: 13 },
  legend: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6, paddingHorizontal: 8, borderRadius: 12 },
  dot: { width: 10, height: 10, borderRadius: 5 },
  legendL: { color: C.ink, fontSize: 13, fontWeight: '600' },
  legendN: { color: C.ink, fontSize: 14, fontWeight: '800' },
  more: { color: C.accent, fontSize: 12, fontWeight: '700', paddingVertical: 8, paddingHorizontal: 8 },
  outlet: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 9, paddingHorizontal: 8, borderRadius: 12, marginTop: 2, borderBottomWidth: 1, borderBottomColor: C.line },
  listHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 6, marginBottom: 6 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', marginBottom: 6 },
  empty: { color: C.muted, textAlign: 'center', marginTop: 24 },
  loadMore: { alignItems: 'center', paddingVertical: 14 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 6, justifyContent: 'space-between' },
  stars: { fontSize: 15, fontWeight: '800' },
  meta: { color: C.muted, fontSize: 12, flex: 1 },
  status: { color: C.muted, fontSize: 11, fontWeight: '700', textTransform: 'capitalize' },
  body: { color: C.ink, fontSize: 14, lineHeight: 20 },
  author: { color: C.muted, fontSize: 12, marginTop: 6 },
  reply: { marginTop: 10, borderLeftWidth: 3, borderLeftColor: C.accent, paddingLeft: 10 },
  replyText: { color: C.muted, fontSize: 13, lineHeight: 18 },
  note: { color: C.good, fontSize: 12, marginTop: 8, lineHeight: 17 },
  contact: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginTop: 10 },
  contactNum: { color: C.ink, fontWeight: '700' },
  input: { ...noOutline, backgroundColor: C.tile2, color: C.ink, borderRadius: 14, padding: 12, minHeight: 120, textAlignVertical: 'top', marginTop: 6 },
  actions: { flexDirection: 'row', gap: 10, marginTop: 10 },
  btn: { backgroundColor: C.accent, borderRadius: 999, paddingVertical: 10, paddingHorizontal: 18 },
  btnText: { color: '#fff', fontWeight: '800' },
  btnGhost: { backgroundColor: C.tile2, borderRadius: 999, paddingVertical: 10, paddingHorizontal: 18 },
  btnGhostText: { color: C.ink, fontWeight: '700' },
});
