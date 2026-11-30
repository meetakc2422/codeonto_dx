import React, { useEffect, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import Screen from '../../components/Screen';
import { Chip } from '../../components/inbox';
import { CountUp, Reveal, SkeletonCards } from '../../components/motion';
import { ErrorBox, ago, inr } from '../../components/ui';
import { useFilters } from '../../context/FilterContext';
import { apiClient, errorText } from '../../services/api';
import { Light, noOutline } from '../../constants/Colors';

// The website's Alerts page as an inbox: what is wrong right now, worst first, a few at a time.
const C = Light;
const SHOW = 5;
const SEV: Record<string, { color: string; label: string; mark: string }> = {
  critical: { color: C.bad, label: 'Critical', mark: '!' },
  warning: { color: C.warn, label: 'Warning', mark: '!' },
  info: { color: C.accent, label: 'Info', mark: 'i' },
};

function AlertCard({ a }: { a: any }) {
  const sev = SEV[a.severity] || SEV.info;
  const color = a.is_open ? sev.color : C.good;
  return (
    <View style={s.card}>
      <View style={[s.dot, { backgroundColor: `${color}22` }]}><Text style={[s.dotT, { color }]}>{a.is_open ? sev.mark : '✓'}</Text></View>
      <View style={{ flex: 1 }}>
        <Text style={s.title}>{a.title}</Text>
        <Text style={s.sub}>{a.outlet_name?.split(' · ').slice(1).join(' · ') || a.outlet_name}{a.detail ? ` · ${a.detail}` : ''}</Text>
        <Text style={s.when}>{a.is_open ? `since ${ago(a.first_seen_at)}` : `resolved ${ago(a.resolved_at)}`}</Text>
      </View>
    </View>
  );
}

export default function Alerts() {
  const { brand, params } = useFilters();
  const id = brand?.id;
  const [status, setStatus] = useState<'open' | 'resolved' | 'all'>('open');
  const [sev, setSev] = useState('');
  const [q, setQ] = useState('');
  const [visible, setVisible] = useState(SHOW);
  const query = useQuery({
    queryKey: ['alerts', id, status],
    enabled: !!id,
    queryFn: async () => (await apiClient.get(`/brands/${id}/alerts`, { params: { status } })).data as any[],
  });
  useEffect(() => setVisible(SHOW), [status, sev, q, id]);

  const all = query.data || [];
  const open = all.filter((a) => a.is_open);
  const count = (v: string) => open.filter((a) => a.severity === v).length;
  const rows = all.filter((a) => !sev || a.severity === sev).filter((a) => !q || `${a.title} ${a.outlet_name} ${a.detail}`.toLowerCase().includes(q.toLowerCase()));
  const filtered = status !== 'open' || !!sev || !!q;
  const reset = () => { setStatus('open'); setSev(''); setQ(''); };

  return (
    <Screen title="Alerts" light onRefresh={() => query.refetch()} refreshing={query.isRefetching} stickyIndices={query.data ? [1] : undefined}>
      {query.data ? (
        <View style={s.strip}>
          <Pressable style={s.cell} onPress={() => { setStatus('open'); setSev('critical'); }}><CountUp style={[s.stripV, count('critical') ? { color: C.bad } : null]} value={count('critical')} format={(v) => inr.format(Math.round(v))} /><Text style={s.stripL}>critical</Text></Pressable>
          <Pressable style={s.cell} onPress={() => { setStatus('open'); setSev('warning'); }}><CountUp style={[s.stripV, count('warning') ? { color: C.warn } : null]} value={count('warning')} format={(v) => inr.format(Math.round(v))} /><Text style={s.stripL}>warnings</Text></Pressable>
        </View>
      ) : <View />}

      {query.data ? (
        <View style={s.sticky}>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chipRow}>
            {([['open', 'Open'], ['resolved', 'Resolved'], ['all', 'All']] as ['open' | 'resolved' | 'all', string][]).map(([v, l]) => <Chip key={v} label={l} on={status === v} onPress={() => setStatus(v)} />)}
            <View style={s.sep} />
            {['critical', 'warning', 'info'].map((v) => <Chip key={v} label={SEV[v].label} on={sev === v} tone={v === 'critical' ? 'bad' : undefined} onPress={() => setSev(sev === v ? '' : v)} />)}
          </ScrollView>
          <TextInput style={s.search} value={q} onChangeText={setQ} placeholder="Search alerts…" placeholderTextColor={C.muted} returnKeyType="search" />
        </View>
      ) : <View />}

      {query.isLoading ? <SkeletonCards /> : query.error ? <ErrorBox text={errorText(query.error)} onRetry={() => query.refetch()} /> : (
        <View>
          {filtered ? <Pressable onPress={reset}><Text style={s.reset}>Reset filters ✕</Text></Pressable> : null}
          {rows.length === 0 ? <Text style={s.empty}>{status === 'open' && !sev && !q ? 'All clear. No open alerts right now. 🎉' : 'Nothing matches these filters.'}</Text> : (
            <>
              <Text style={s.count}>{status === 'open' ? 'Worst first' : status === 'resolved' ? 'Recently fixed' : 'Everything'}</Text>
              {rows.slice(0, visible).map((a, i) => <Reveal key={a.id} i={i}><AlertCard a={a} /></Reveal>)}
              {rows.length > visible ? <Pressable style={s.more} onPress={() => setVisible(visible + 10)}><Text style={s.moreT}>Show more</Text></Pressable> : null}
              <Text style={s.foot}>Checked automatically against reviews, Google performance, listing health, stock-outs and store uptime.</Text>
            </>
          )}
        </View>
      )}
    </Screen>
  );
}

const s = StyleSheet.create({
  strip: { flexDirection: 'row', backgroundColor: C.tile, borderRadius: 18, paddingVertical: 12, marginBottom: 10 },
  cell: { flex: 1, alignItems: 'center' },
  stripV: { color: C.ink, fontSize: 19, fontWeight: '800' },
  stripL: { color: C.muted, fontSize: 11, marginTop: 2 },
  sticky: { backgroundColor: C.page, paddingBottom: 8, paddingTop: 2, marginHorizontal: -18, paddingHorizontal: 18 },
  chipRow: { gap: 6, paddingRight: 18, alignItems: 'center' },
  sep: { width: 1, height: 22, backgroundColor: C.line, marginHorizontal: 2 },
  search: { ...noOutline, marginTop: 8, backgroundColor: C.tile, color: C.ink, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8, fontSize: 13, borderWidth: 1, borderColor: C.line },
  reset: { color: C.accent, fontSize: 12, fontWeight: '700', marginBottom: 8, textAlign: 'right' },
  count: { color: C.muted, fontSize: 12, marginBottom: 8 },
  empty: { color: C.muted, textAlign: 'center', marginTop: 24 },
  card: { flexDirection: 'row', gap: 12, backgroundColor: C.tile, borderRadius: 20, padding: 14, marginBottom: 8 },
  dot: { width: 30, height: 30, borderRadius: 15, alignItems: 'center', justifyContent: 'center', marginTop: 1 },
  dotT: { fontSize: 15, fontWeight: '800' },
  title: { color: C.ink, fontSize: 15, fontWeight: '700' },
  sub: { color: C.muted, fontSize: 12, marginTop: 3, lineHeight: 17 },
  when: { color: C.muted, fontSize: 11, marginTop: 5 },
  more: { alignItems: 'center', paddingVertical: 14 },
  moreT: { color: C.ink, fontWeight: '700', backgroundColor: C.tile2, borderRadius: 999, paddingVertical: 10, paddingHorizontal: 18, overflow: 'hidden' },
  foot: { color: C.muted, fontSize: 11, textAlign: 'center', marginTop: 6, marginBottom: 8 },
});
