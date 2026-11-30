import React, { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Screen from '../../components/Screen';
import { Chip, Dropdown, Sheet } from '../../components/inbox';
import { CountUp, Reveal, SkeletonCards } from '../../components/motion';
import { ErrorBox, ago, inr, rupees, rupeesShort } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useFilters } from '../../context/FilterContext';
import { apiClient, errorText } from '../../services/api';
import { notify } from '../../services/dialog';
import ZomatoAnswer, { ZomatoKind } from '../../components/ZomatoAnswer';
import { Light, noOutline } from '../../constants/Colors';

// The website's Complaints page (customer tickets) as an inbox: what needs an answer first, a few at a time.
const C = Light;
const SHOW = 5;
const PAGE = 30;
const ISSUE: Record<string, string> = { missing_items: 'Missing items', wrong_items: 'Wrong items', quality: 'Quality', quantity: 'Quantity', packaging: 'Packaging / spillage', other: 'Other' };
const STATUS: [string, string][] = [['open', 'Open'], ['in_progress', 'In progress'], ['resolved', 'Resolved'], ['', 'All']];
const TICKET: [string, string][] = [['open', 'Open'], ['in_progress', 'In progress'], ['resolved', 'Resolved']];
const issueName = (t: string) => ISSUE[t] || (t ? t.replace(/_/g, ' ') : 'Other');

/** How long the platform's reply window has left. */
function windowLeft(c: any) {
  if (c.status === 'resolved' || !c.expires_at) return null;
  const h = (new Date(c.expires_at).getTime() - Date.now()) / 36e5;
  if (h <= 0) return { text: 'window closed', color: C.muted };
  return { text: `${h < 1 ? `${Math.round(h * 60)} min` : `${Math.round(h)} h`} left to answer`, color: h <= 6 ? C.bad : C.warn };
}

function ComplaintCard({ c, canEdit }: { c: any; canEdit: boolean }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState(c.note || '');
  const [answer, setAnswer] = useState<ZomatoKind | null>(null);
  const onZomato = c.platform === 'zomato' && ['OPENED', 'FEEDBACK_SUBMITTED'].includes(c.platform_status);
  const save = useMutation({
    mutationFn: async (body: { status?: string; note?: string }) => (await apiClient.patch(`/complaints/${c.id}`, body)).data,
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['complaints'] }); qc.invalidateQueries({ queryKey: ['complaints-summary'] }); },
    onError: (e) => notify("Couldn't save", errorText(e)),
  });
  const win = windowLeft(c);
  const statusColor = c.status === 'resolved' ? C.good : c.status === 'in_progress' ? C.warn : C.bad;
  const kv = (k: string, v?: string | null) => (v ? <View style={s.kv}><Text style={s.k}>{k}</Text><Text style={s.v}>{v}</Text></View> : null);
  return (
    <View style={s.card}>
      <Pressable onPress={() => setOpen(!open)}>
        <View style={s.top}>
          <Text style={s.title} numberOfLines={2}>{c.items || issueName(c.issue_type)}</Text>
          {c.refund_amount != null ? <Text style={s.refund}>{rupees(c.refund_amount)}</Text> : null}
        </View>
        <Text style={s.sub} numberOfLines={1}>{issueName(c.issue_type)} · {c.outlet_name?.split(' · ').slice(1).join(' · ') || c.outlet_name} · {c.platform === 'swiggy' ? 'Swiggy' : 'Zomato'} · {ago(c.raised_at)}</Text>
        <View style={s.tags}>
          <Text style={[s.tag, { color: statusColor }]}>{TICKET.find(([v]) => v === c.status)?.[1] || c.status}</Text>
          {win ? <Text style={[s.tag, { color: win.color }]}>{win.text}</Text> : null}
          {c.note ? <Text style={s.tagMuted}>📝 note</Text> : null}
        </View>
      </Pressable>
      {open ? (
        <View style={{ marginTop: 10 }}>
          {kv('Complaint', c.issue_detail)}
          {kv('Order', c.order_id)}
          {kv('Customer', [c.customer_name, c.customer_context].filter(Boolean).join(' · '))}
          {kv('Platform', [c.platform_status, c.resolution].filter(Boolean).join(' · '))}
          {kv('Assigned to', c.assigned_to)}
          {canEdit && onZomato ? (
            <View style={s.zomatoRow}>
              <Pressable style={s.zBtn} onPress={() => setAnswer('refund')}><Text style={s.zBtnT}>Give refund</Text></Pressable>
              {c.platform_status === 'OPENED'
                ? <Pressable style={s.zGhost} onPress={() => setAnswer('dismiss')}><Text style={s.zGhostT}>Dismiss</Text></Pressable>
                : <Text style={s.tagMuted}>Dismissed on Zomato</Text>}
            </View>
          ) : null}
          {answer ? <ZomatoAnswer c={c} kind={answer} onClose={() => setAnswer(null)} /> : null}
          {canEdit ? (
            <>
              <View style={s.statusRow}>
                {TICKET.map(([v, l]) => (
                  <Pressable key={v} disabled={save.isPending} onPress={() => v !== c.status && save.mutate({ status: v })} style={[s.sBtn, c.status === v && { backgroundColor: C.accent, borderColor: C.accent }]}>
                    <Text style={[s.sBtnT, c.status === v && { color: '#fff' }]}>{l}</Text>
                  </Pressable>
                ))}
              </View>
              <TextInput style={s.input} multiline value={note} onChangeText={setNote} placeholder="Note: what was done about it…" placeholderTextColor={C.muted} />
              <Pressable style={[s.save, (save.isPending || note === (c.note || '')) && { opacity: 0.5 }]} disabled={save.isPending || note === (c.note || '')} onPress={() => save.mutate({ note })}>
                <Text style={s.saveT}>{save.isPending ? 'Saving…' : 'Save note'}</Text>
              </Pressable>
            </>
          ) : kv('Note', c.note)}
        </View>
      ) : null}
    </View>
  );
}

export default function Complaints() {
  const { brand, params } = useFilters();
  const { user } = useAuth();
  const id = brand?.id;
  const [status, setStatus] = useState('open');
  const [issue, setIssue] = useState('');
  const [outlet, setOutlet] = useState('');
  const [q, setQ] = useState('');
  const [sheet, setSheet] = useState<'' | 'analytics' | 'outlets'>('');
  const [visible, setVisible] = useState(SHOW);

  const summary = useQuery({ queryKey: ['complaints-summary', id, params], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/complaints/summary`, { params })).data });
  const outlets = useQuery({
    queryKey: ['outlet-names', id], enabled: !!id,
    queryFn: async () => Object.fromEntries(((await apiClient.get(`/brands/${id}/outlets`)).data.outlets || []).map((o: any) => [o.id, o.area || o.outlet_name])),
  });
  const list = useInfiniteQuery({
    queryKey: ['complaints', id, params, status, issue, outlet, q],
    enabled: !!id,
    initialPageParam: 0,
    queryFn: async ({ pageParam }) => (await apiClient.get(`/brands/${id}/complaints`, {
      params: { ...params, limit: PAGE, offset: pageParam, ...(status ? { status } : {}), ...(issue ? { issue_type: issue } : {}), ...(outlet ? { outlet_id: outlet } : {}), ...(q ? { q } : {}) },
    })).data as any[],
    getNextPageParam: (last, all) => (last.length < PAGE ? undefined : all.reduce((n, p) => n + p.length, 0)),
  });
  useEffect(() => setVisible(SHOW), [status, issue, outlet, q, id, params.start, params.end, params.platform]);

  const d = summary.data;
  const names: Record<number, string> = outlets.data || {};
  const rows = (list.data?.pages || []).flat();
  const toHandle = d ? d.open + d.in_progress : 0;
  const filtered = status !== 'open' || !!issue || !!outlet || !!q;
  const reset = () => { setStatus('open'); setIssue(''); setOutlet(''); setQ(''); };
  const refetch = () => { summary.refetch(); list.refetch(); };
  const change = d?.previous_total ? Math.round((100 * (d.total - d.previous_total)) / d.previous_total) : null;

  return (
    <Screen title="Complaints" light onRefresh={refetch} refreshing={summary.isRefetching} stickyIndices={d ? [1] : undefined}>
      {d ? (
        <View style={s.strip}>
          <Pressable style={s.cell} onPress={() => setStatus('open')}><CountUp style={[s.stripV, toHandle ? { color: C.warn } : null]} value={toHandle} format={(v) => inr.format(Math.round(v))} /><Text style={s.stripL}>to handle</Text></Pressable>
          <Pressable style={s.cell} onPress={() => setSheet('analytics')}><CountUp style={[s.stripV, d.expiring ? { color: C.bad } : null]} value={d.expiring} format={(v) => inr.format(Math.round(v))} /><Text style={s.stripL}>closing soon</Text></Pressable>
        </View>
      ) : <View />}

      {d ? (
        <View style={s.sticky}>
          <View style={s.chipRow}>
            <Dropdown title="Status" value={status} options={STATUS} onChange={setStatus} />
            <Dropdown title="Issue" placeholder="Issue" value={issue} options={[['', 'All issues'], ...(d.by_issue || []).map((i: any) => [i.issue_type, issueName(i.issue_type)] as [string, string])]} onChange={setIssue} />
            <Chip label={outlet ? `${names[Number(outlet)] || `Outlet ${outlet}`} ✕` : 'Outlet ▾'} on={!!outlet} onPress={() => (outlet ? setOutlet('') : setSheet('outlets'))} />
          </View>
          <View style={s.searchRow}>
            <TextInput style={s.search} value={q} onChangeText={setQ} placeholder="Search order, dish, customer…" placeholderTextColor={C.muted} returnKeyType="search" />
            <Pressable style={s.analytics} onPress={() => setSheet('analytics')}><Text style={s.analyticsT}>Analytics ▾</Text></Pressable>
          </View>
        </View>
      ) : <View />}

      {summary.isLoading ? <SkeletonCards /> : summary.error ? <ErrorBox text={errorText(summary.error)} onRetry={refetch} /> : d ? (
        <View>
          {filtered ? <Pressable onPress={reset}><Text style={s.reset}>Reset filters ✕</Text></Pressable> : null}
          {list.isLoading ? <SkeletonCards /> : list.error ? <ErrorBox text={errorText(list.error)} onRetry={() => list.refetch()} /> :
            rows.length === 0 ? <Text style={s.empty}>{status === 'open' && !issue && !outlet && !q ? 'No open complaints. 🎉' : 'No complaints match these filters.'}</Text> : (
              <>
                <Text style={s.count}>{status === 'open' && !filtered ? 'Waiting for an answer' : 'Matching complaints'}</Text>
                {rows.slice(0, visible).map((c, i) => <Reveal key={c.id} i={i}><ComplaintCard c={c} canEdit={user?.can_edit !== false} /></Reveal>)}
                {rows.length > visible || list.hasNextPage ? (
                  <Pressable style={s.more} disabled={list.isFetchingNextPage} onPress={() => { const next = visible + 10; setVisible(next); if (next > rows.length - 3 && list.hasNextPage) list.fetchNextPage(); }}>
                    {list.isFetchingNextPage ? <ActivityIndicator color={C.accent} /> : <Text style={s.moreT}>Show more</Text>}
                  </Pressable>
                ) : null}
              </>
            )}
        </View>
      ) : null}

      {sheet === 'analytics' && d ? (
        <Sheet title="Analytics" onClose={() => setSheet('')}>
          <View style={s.panel}>
            <Text style={s.panelT}>{inr.format(d.total)} complaint{d.total === 1 ? '' : 's'} in this period</Text>
            <Text style={s.sub}>{change == null ? '' : `${change > 0 ? 'Up' : 'Down'} ${Math.abs(change)}% on the period before · `}{inr.format(d.open)} open · {inr.format(d.in_progress)} in progress · {inr.format(d.resolved)} resolved</Text>
            {d.refunds ? <Text style={s.big}>{rupeesShort(d.refunds)} refunded</Text> : null}
          </View>
          {(d.by_issue || []).length ? (
            <View style={s.panel}>
              <Text style={s.panelT}>By issue</Text>
              {(d.by_issue || []).map((i: any) => {
                const top = Math.max(...d.by_issue.map((x: any) => x.count), 1);
                return (
                  <Pressable key={i.issue_type} style={s.rowBar} onPress={() => { setIssue(i.issue_type); setStatus(''); setSheet(''); }}>
                    <View style={{ flex: 1 }}>
                      <Text style={s.itemSm}>{issueName(i.issue_type)}</Text>
                      <View style={s.bar}><View style={[s.barFill, { width: `${Math.max(4, (100 * i.count) / top)}%` }]} /></View>
                    </View>
                    <Text style={s.itemSm}>{inr.format(i.count)}</Text>
                  </Pressable>
                );
              })}
            </View>
          ) : null}
          {(d.by_item || []).length ? (
            <View style={s.panel}>
              <Text style={s.panelT}>Dishes behind the complaints</Text>
              {d.by_item.map((i: any) => (
                <Pressable key={i.dish} style={s.rowBar} onPress={() => { setQ(i.dish); setStatus(''); setSheet(''); }}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.itemSm}>{i.dish}</Text>
                    <Text style={s.sub}>{(i.issues || []).slice(0, 2).map((x: any) => issueName(x.issue_type)).join(', ')}</Text>
                  </View>
                  <Text style={s.itemSm}>{inr.format(i.count)}</Text>
                </Pressable>
              ))}
            </View>
          ) : null}
          {(d.by_reason || []).length ? (
            <View style={s.panel}>
              <Text style={s.panelT}>What exactly went wrong</Text>
              <View style={s.pills}>{d.by_reason.map((r: any) => <Pressable key={r.reason} onPress={() => { setQ(r.reason); setStatus(''); setSheet(''); }}><Text style={s.pill}>{r.reason} · {r.count}</Text></Pressable>)}</View>
            </View>
          ) : null}
          {d.repeat && d.repeat.repeat + d.repeat.first > 0 ? (
            <View style={s.panel}>
              <Text style={s.panelT}>Who complains</Text>
              <Text style={s.sub}>{inr.format(d.repeat.repeat)} repeat customers · {inr.format(d.repeat.first)} first-time</Text>
            </View>
          ) : null}
        </Sheet>
      ) : null}
      {sheet === 'outlets' && d ? (
        <Sheet title="Pick an outlet" onClose={() => setSheet('')}>
          {(d.by_outlet || []).map((o: any) => (
            <Pressable key={o.outlet_id} style={[s.outletRow, String(o.outlet_id) === outlet && { backgroundColor: C.tile2 }]} onPress={() => { setOutlet(String(o.outlet_id)); setSheet(''); }}>
              <Text style={s.itemSm} numberOfLines={1}>{names[o.outlet_id] || `Outlet ${o.outlet_id}`}</Text>
              <Text style={[s.itemSm, o.open ? { color: C.warn } : { color: C.muted }]}>{o.open ? `${o.open} open` : 'none open'}</Text>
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
  title: { flex: 1, color: C.ink, fontSize: 15, fontWeight: '700' },
  refund: { color: C.ink, fontSize: 14, fontWeight: '800' },
  sub: { color: C.muted, fontSize: 12, marginTop: 3, lineHeight: 17 },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginTop: 6 },
  tag: { fontSize: 12, fontWeight: '700' },
  tagMuted: { fontSize: 12, color: C.muted },
  kv: { flexDirection: 'row', gap: 10, paddingVertical: 4 },
  k: { color: C.muted, fontSize: 12, width: 78 },
  v: { color: C.ink, fontSize: 13, flex: 1, lineHeight: 18 },
  zomatoRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 12 },
  zBtn: { backgroundColor: C.accent, borderRadius: 999, paddingVertical: 10, paddingHorizontal: 18 },
  zBtnT: { color: '#fff', fontWeight: '800' },
  zGhost: { borderWidth: 1, borderColor: C.line, backgroundColor: C.tile, borderRadius: 999, paddingVertical: 10, paddingHorizontal: 18 },
  zGhostT: { color: C.ink, fontWeight: '800' },
  statusRow: { flexDirection: 'row', gap: 6, marginTop: 10 },
  sBtn: { paddingVertical: 8, paddingHorizontal: 12, borderRadius: 999, borderWidth: 1, borderColor: C.line, backgroundColor: C.tile },
  sBtnT: { color: C.ink, fontSize: 12, fontWeight: '700' },
  input: { ...noOutline, backgroundColor: C.tile2, color: C.ink, borderRadius: 14, padding: 12, minHeight: 64, textAlignVertical: 'top', marginTop: 10 },
  save: { alignSelf: 'flex-start', backgroundColor: C.accent, borderRadius: 999, paddingVertical: 9, paddingHorizontal: 16, marginTop: 8 },
  saveT: { color: '#fff', fontWeight: '800' },
  more: { alignItems: 'center', paddingVertical: 14 },
  moreT: { color: C.ink, fontWeight: '700', backgroundColor: C.tile2, borderRadius: 999, paddingVertical: 10, paddingHorizontal: 18, overflow: 'hidden' },
  panel: { backgroundColor: C.tile, borderRadius: 20, padding: 14, marginBottom: 10 },
  panelT: { color: C.ink, fontSize: 15, fontWeight: '800' },
  big: { color: C.ink, fontSize: 20, fontWeight: '800', marginTop: 8 },
  rowBar: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 9, borderTopWidth: 1, borderTopColor: C.line, marginTop: 4 },
  itemSm: { color: C.ink, fontSize: 14, fontWeight: '700' },
  bar: { height: 6, backgroundColor: C.tile2, borderRadius: 99, marginTop: 6, overflow: 'hidden' },
  barFill: { height: 6, backgroundColor: C.accent, borderRadius: 99 },
  pills: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 10 },
  pill: { backgroundColor: C.tile2, color: C.ink, fontSize: 12, fontWeight: '700', paddingVertical: 6, paddingHorizontal: 11, borderRadius: 999, overflow: 'hidden' },
  outletRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 13, paddingHorizontal: 8, borderBottomWidth: 1, borderBottomColor: C.line },
});
