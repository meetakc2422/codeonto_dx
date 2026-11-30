import React, { useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import Screen from '../../components/Screen';
import { Dropdown, Sheet } from '../../components/inbox';
import { ErrorBox, inr, rupees, rupeesShort, shortDate } from '../../components/ui';
import { CountUp, Reveal, SkeletonCards } from '../../components/motion';
import { useFilters } from '../../context/FilterContext';
import { useOutletFilter } from '../../components/OutletFilter';
import { apiClient, errorText } from '../../services/api';
import { Light, noOutline } from '../../constants/Colors';

// Payouts as an inbox: the numbers in one line, filter chips pinned under them, and the payouts that need a look first, a few at a time.
const C = Light;
const SHOW = 5;
type Status = 'issues' | '' | 'paid' | 'to_be_paid';
const STATUS: [Status, string][] = [['issues', 'To check'], ['', 'All'], ['paid', 'Paid'], ['to_be_paid', 'To be paid']];

function Detail({ brandId, cycleId }: { brandId: number; cycleId: number }) {
  const q = useQuery({ queryKey: ['cycle', brandId, cycleId], queryFn: async () => (await apiClient.get(`/brands/${brandId}/payouts/cycles/${cycleId}`)).data });
  if (q.isLoading) return <SkeletonCards n={1} />;
  if (q.error || !q.data) return <Text style={s.sub}>{errorText(q.error)}</Text>;
  const d = q.data;
  const base = (d.breakdown || []).find((x: any) => /^net order value/i.test(x.label || ''));
  return (
    <View style={{ marginTop: 12 }}>
      {d.issues?.length ? d.issues.map((c: string) => <Text key={c} style={s.issue}>• {d.issue_labels?.[c] || c}</Text>) : null}
      {(d.breakdown || []).map((sec: any) => (
        <View key={sec.id || sec.label} style={s.line}>
          <Text style={s.lineLabel}>{sec.label}</Text>
          <Text style={s.lineValue}>{rupees(sec.value)}{base && base.value ? `  ${(100 * Math.abs(sec.value) / Math.abs(base.value)).toFixed(1)}%` : ''}</Text>
        </View>
      ))}
      <View style={[s.line, { borderTopWidth: 1, borderTopColor: C.line, marginTop: 6, paddingTop: 8 }]}>
        <Text style={[s.lineLabel, { fontWeight: '800', color: C.ink }]}>Net payout</Text>
        <Text style={[s.lineValue, { fontWeight: '800' }]}>{rupees(d.net_payout)}</Text>
      </View>
      {d.reconciled ? (
        <View style={{ marginTop: 10 }}>
          <View style={s.line}><Text style={s.lineLabel}>Our check: expected payout</Text><Text style={s.lineValue}>{rupees(d.expected_payout)}</Text></View>
          <View style={s.line}><Text style={s.lineLabel}>Difference</Text><Text style={[s.lineValue, { color: d.issues?.includes('payout_mismatch') ? C.bad : C.good }]}>{rupees(d.discrepancy)}</Text></View>
        </View>
      ) : <Text style={[s.sub, { marginTop: 8 }]}>Orders are checked once this payout is paid.</Text>}
    </View>
  );
}

function PayoutCard({ c, brandId }: { c: any; brandId: number }) {
  const [open, setOpen] = useState(false);
  const paid = /^paid$/i.test(c.status);
  return (
    <View style={s.card}>
      <Pressable onPress={() => setOpen(!open)}>
        <View style={s.top}>
          <View style={{ flex: 1 }}>
            <Text style={s.name} numberOfLines={1}>{c.outlet}</Text>
            <Text style={s.sub}>{c.city} · {c.platform === 'swiggy' ? 'Swiggy' : 'Zomato'} · {shortDate(c.start_date)}{c.end_date !== c.start_date ? ` – ${shortDate(c.end_date)}` : ''}</Text>
          </View>
          <Text style={s.amount}>{rupees(c.net_payout)}</Text>
        </View>
        <View style={s.tags}>
          <Text style={[s.tag, { color: paid ? C.good : C.warn }]}>{c.status}{!paid && c.payout_date ? ` · pays ${shortDate(c.payout_date)}` : ''}</Text>
          {c.issues?.length ? <Text style={[s.tag, { color: C.bad }]}>{c.issues.length} to check</Text> : c.reconciled ? <Text style={[s.tag, { color: C.good }]}>matches</Text> : null}
          <Text style={s.tagMuted}>{c.order_count} orders</Text>
          {c.utr ? <Text style={s.tagMuted}>UTR {c.utr}</Text> : null}
        </View>
      </Pressable>
      {open ? <Detail brandId={brandId} cycleId={c.id} /> : null}
    </View>
  );
}

export default function Payouts() {
  const { brand, params: shared } = useFilters();
  const id = brand?.id;
  const { outlet, setOutlet, params: outletParams, dropdown: outletDropdown } = useOutletFilter(id);
  const params = { ...shared, ...outletParams };  // totals and list both narrow to the picked outlet
  const [status, setStatus] = useState<Status>('issues');
  const [city, setCity] = useState('');
  const [q, setQ] = useState('');
  const [sheet, setSheet] = useState(false);
  const [visible, setVisible] = useState(SHOW);
  const summary = useQuery({ queryKey: ['pay-summary', id, params], enabled: !!id, queryFn: async () => (await apiClient.get(`/brands/${id}/payouts/summary`, { params })).data });
  const list = useQuery({
    queryKey: ['pay-list', id, params, status], enabled: !!id,
    queryFn: async () => (await apiClient.get(`/brands/${id}/payouts/cycles`, { params: { ...params, limit: 200, ...(status ? { status } : {}) } })).data,
  });
  useEffect(() => setVisible(SHOW), [status, city, q, outlet, id, params.start, params.end, params.platform]);

  const d = summary.data;
  const all: any[] = list.data?.results || [];
  const cities = useMemo(() => [...new Set(all.map((c) => c.city).filter(Boolean))].sort() as string[], [all]);
  const rows = all.filter((c) => !city || c.city === city).filter((c) => !q || `${c.outlet} ${c.city} ${c.utr || ''}`.toLowerCase().includes(q.toLowerCase()));
  const filtered = status !== 'issues' || !!city || !!q || !!outlet;
  const reset = () => { setStatus('issues'); setCity(''); setQ(''); setOutlet(''); };
  useEffect(() => { if (outlet) setCity(''); }, [outlet]);
  const refetch = () => { summary.refetch(); list.refetch(); };

  return (
    <Screen title="Payouts" light onRefresh={refetch} refreshing={list.isRefetching} stickyIndices={d ? [1] : undefined}>
      {d ? (
        <View style={s.strip}>
          <Pressable style={s.cell} onPress={() => setStatus('issues')}><CountUp style={[s.stripV, d.with_issues ? { color: C.bad } : { color: C.good }]} value={d.with_issues} format={(v) => inr.format(Math.round(v))} /><Text style={s.stripL}>to check</Text></Pressable>
          <Pressable style={s.cell} onPress={() => setStatus('to_be_paid')}><CountUp style={s.stripV} value={d.to_be_paid_total} format={(v) => rupeesShort(v)} /><Text style={s.stripL}>to be paid</Text></Pressable>
        </View>
      ) : <View />}

      {d ? (
        <View style={s.sticky}>
          <View style={s.chipRow}>
            <Dropdown title="Status" value={status} options={STATUS} onChange={(v) => setStatus(v as Status)} />
            {outletDropdown}
            {cities.length > 1 ? <Dropdown title="City" placeholder="City" value={city} options={[['', 'All cities'], ...cities.map((c) => [c, c] as [string, string])]} onChange={setCity} /> : null}
          </View>
          <View style={s.searchRow}>
            <TextInput style={s.search} value={q} onChangeText={setQ} placeholder="Search outlet or UTR…" placeholderTextColor={C.muted} returnKeyType="search" />
            <Pressable style={s.analytics} onPress={() => setSheet(true)}><Text style={s.analyticsT}>Analytics ▾</Text></Pressable>
          </View>
        </View>
      ) : <View />}

      {summary.isLoading ? <SkeletonCards /> : summary.error ? <ErrorBox text={errorText(summary.error)} onRetry={refetch} /> : d ? (
        <View>
          {filtered ? <Pressable onPress={reset}><Text style={s.reset}>Reset filters ✕</Text></Pressable> : null}
          {list.isLoading ? <SkeletonCards /> : list.error ? <ErrorBox text={errorText(list.error)} onRetry={refetch} /> : rows.length === 0 ? (
            <Text style={s.empty}>{status === 'issues' && !city && !q && !outlet ? 'Every checked payout matches its orders. 🎉' : 'No payouts match these filters.'}</Text>
          ) : (
            <>
              <Text style={s.count}>{status === 'issues' && !city && !q ? 'Payouts that need a look' : 'Payouts'}</Text>
              {rows.slice(0, visible).map((c, i) => <Reveal key={c.id} i={i}><PayoutCard c={c} brandId={id!} /></Reveal>)}
              {rows.length > visible ? <Pressable style={s.more} onPress={() => setVisible(visible + 10)}><Text style={s.moreT}>Show 10 more</Text></Pressable> : null}
              {list.data && list.data.total > all.length ? <Text style={s.sub}>Showing the first {all.length} of {inr.format(list.data.total)}. Choose a shorter period to see the rest.</Text> : null}
            </>
          )}
        </View>
      ) : null}

      {sheet && d ? (
        <Sheet title="Analytics" onClose={() => setSheet(false)}>
          {d.discrepancy_total ? (
            <View style={s.panel}>
              <Text style={s.panelT}>Unexplained difference</Text>
              <Text style={[s.big, { color: C.bad }]}>{rupeesShort(Math.abs(d.discrepancy_total))}</Text>
              <Text style={s.sub}>between what Zomato or Swiggy paid and what the orders say they should have paid</Text>
            </View>
          ) : null}
          {d.issues?.length ? (
            <View style={s.panel}>
              <Text style={s.panelT}>What needs checking</Text>
              {d.issues.map((i: any) => <Text key={i.code} style={s.issue}>• {i.count} · {i.label}</Text>)}
            </View>
          ) : null}
          <View style={s.panel}>
            <Text style={s.panelT}>Money</Text>
            <View style={s.line}><Text style={s.lineLabel}>Paid</Text><Text style={s.lineValue}>{rupees(d.paid_total)}</Text></View>
            <View style={s.line}><Text style={s.lineLabel}>To be paid ({d.to_be_paid_cycles})</Text><Text style={s.lineValue}>{rupees(d.to_be_paid_total)}</Text></View>
            {d.carried_forward_cycles ? <View style={s.line}><Text style={s.lineLabel}>Carried forward ({d.carried_forward_cycles})</Text><Text style={s.lineValue}>{rupees(d.carried_forward_total)}</Text></View> : null}
            {d.commissionable_total ? <View style={s.line}><Text style={s.lineLabel}>Commissionable value (fee is charged on this)</Text><Text style={s.lineValue}>{rupees(d.commissionable_total)}</Text></View> : null}
            {d.commissionable_gst_total ? <View style={s.line}><Text style={s.lineLabel}>…of which customer GST</Text><Text style={s.lineValue}>{rupees(d.commissionable_gst_total)}</Text></View> : null}
            {d.take_rate != null ? <View style={s.line}><Text style={s.lineLabel}>Platform fees, share of sales</Text><Text style={s.lineValue}>{d.take_rate}%</Text></View> : null}
            <Text style={s.sub}>{inr.format(d.reconciled)} of {inr.format(d.cycles)} payouts checked against their orders</Text>
          </View>
        </Sheet>
      ) : null}
    </Screen>
  );
}

const s = StyleSheet.create({
  strip: { flexDirection: 'row', backgroundColor: C.tile, borderRadius: 18, paddingVertical: 12, marginBottom: 10 },
  cell: { flex: 1, alignItems: 'center' },
  stripV: { color: C.ink, fontSize: 18, fontWeight: '800' },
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
  top: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  name: { color: C.ink, fontSize: 15, fontWeight: '700' },
  amount: { color: C.ink, fontSize: 16, fontWeight: '800' },
  sub: { color: C.muted, fontSize: 12, marginTop: 3, lineHeight: 17 },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginTop: 8 },
  tag: { fontSize: 12, fontWeight: '700' },
  tagMuted: { fontSize: 12, color: C.muted },
  issue: { color: C.ink, fontSize: 13, marginTop: 6 },
  line: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 4 },
  lineLabel: { color: C.muted, fontSize: 13, flex: 1, paddingRight: 8 },
  lineValue: { color: C.ink, fontSize: 13 },
  more: { alignItems: 'center', paddingVertical: 14 },
  moreT: { color: C.ink, fontWeight: '700', backgroundColor: C.tile2, borderRadius: 999, paddingVertical: 10, paddingHorizontal: 18, overflow: 'hidden' },
  panel: { backgroundColor: C.tile, borderRadius: 20, padding: 14, marginBottom: 10 },
  panelT: { color: C.ink, fontSize: 15, fontWeight: '800' },
  big: { color: C.ink, fontSize: 22, fontWeight: '800', marginTop: 6 },
});
