import React, { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Sheet } from './inbox';
import { apiClient, errorText } from '../services/api';
import { confirm } from '../services/dialog';
import { Light, noOutline } from '../constants/Colors';

const C = Light;
export type ZomatoKind = 'refund' | 'dismiss';
const exact = (v: number) => `₹${v.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const OTHER = 'Other reasons';
const WAS: Record<string, string> = { sent: 'sent', failed: 'failed', unknown: 'not confirmed', dry_run: 'test only', sending: 'sending' };

/** Give a Zomato refund or dismiss the complaint, as on the website. A refund is money out of the payout and can't be undone: the
 *  choices are read live from Zomato, the button names the amount, a confirmation is asked, and the server checks it all again.
 *  Until the server is switched on it is "test mode": the request is shown and nothing goes to Zomato. */
export default function ZomatoAnswer({ c, kind, onClose }: { c: any; kind: ZomatoKind; onClose: () => void }) {
  const qc = useQueryClient();
  const info = useQuery({ queryKey: ['zomato-complaint', c.id], retry: false, staleTime: 0, gcTime: 0, refetchOnWindowFocus: false, queryFn: async () => (await apiClient.get(`/complaints/${c.id}/zomato`, { timeout: 40000 })).data });
  const [picked, setPicked] = useState<number | 'custom' | null>(null);
  const [custom, setCustom] = useState('');
  const [reason, setReason] = useState('');
  const [text, setText] = useState('');
  const send = useMutation({
    mutationFn: async (body: any) => (await apiClient.post(`/complaints/${c.id}/zomato/action`, body, { timeout: 60000 })).data,
    retry: false,  // money: never sent a second time by the app
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['complaints'] }); qc.invalidateQueries({ queryKey: ['complaints-summary'] }); },
  });

  const z = info.data;
  const open = z?.state === 'OPENED';
  const nothingToDo = z && !open && !(z.state === 'FEEDBACK_SUBMITTED' && kind === 'refund');
  const choice = picked ?? (z?.options?.length ? z.options[0] : 'custom');
  const amount: number | null = !z ? null : open ? z.requested : choice === 'custom' ? Number(custom) || null : choice;
  const why = reason || z?.reasons?.[0] || '';
  const ready = kind === 'refund' ? !!amount : !!why && (why !== OTHER || !!text.trim());
  const go = () => {
    const body = kind === 'refund' ? { action: 'refund', amount } : { action: 'dismiss', reason: why, text };
    if (!z.live) return send.mutate(body);
    if (kind === 'refund') confirm(`Send ${exact(amount!)} to the customer?`, `Order ${c.order_id}. It comes out of your payout and can't be undone.`, `Send ${exact(amount!)}`, () => send.mutate(body));
    else confirm('Dismiss this complaint?', `Order ${c.order_id}. This can't be undone.`, 'Dismiss', () => send.mutate(body));
  };
  const option = (key: string, label: string, on: boolean, onPress: () => void) => (
    <Pressable key={key} style={s.opt} onPress={onPress} accessibilityRole="radio" accessibilityState={{ selected: on }}>
      <View style={[s.radio, on && s.radioOn]} />
      <Text style={s.optT}>{label}</Text>
    </Pressable>
  );

  return (
    <Sheet title={`${kind === 'refund' ? 'Give refund' : 'Dismiss complaint'} · order ${c.order_id}`} onClose={onClose}>
      <Text style={s.muted}>{[c.outlet_name, c.customer_name, c.items].filter(Boolean).join(' · ')}</Text>
      {info.isLoading ? <View style={s.wait}><ActivityIndicator color={C.accent} /><Text style={s.muted}>Reading this complaint from Zomato…</Text></View>
        : info.error ? <Text style={s.error}>{errorText(info.error)}</Text>
        : send.data ? (
          <View>
            <Text style={[s.result, !['sent', 'dry_run'].includes(send.data.status) && { color: C.bad }]}>{send.data.detail}</Text>
            {send.data.status === 'dry_run' ? <Text style={s.code} selectable>{JSON.stringify(send.data.payload, null, 2)}</Text> : null}
          </View>
        ) : nothingToDo ? <Text style={s.muted}>Zomato shows this complaint as closed, so there is nothing to send.</Text> : (
          <View>
            {!z.live ? <Text style={s.test}>Test mode: nothing is sent to Zomato. You’ll see the request that would be sent.</Text> : null}
            {kind === 'refund' && open ? (
              <Text style={s.body}>The customer asked for <Text style={s.bold}>{z.requested != null ? exact(z.requested) : 'an unknown amount'}</Text>. This sends the full amount from your payout. For a part refund use Zomato’s dashboard.</Text>
            ) : kind === 'refund' ? (
              <View>
                {z.options.map((v: number) => option(String(v), exact(v), choice === v, () => setPicked(v)))}
                {option('custom', 'Another amount', choice === 'custom', () => setPicked('custom'))}
                {choice === 'custom' ? <TextInput style={s.input} value={custom} onChangeText={setCustom} keyboardType="decimal-pad" placeholder={`${z.min} to ${z.max}`} placeholderTextColor={C.muted} /> : null}
                <Text style={s.muted}>The amount goes to the customer from your payout.</Text>
              </View>
            ) : (
              <View>
                {z.reasons.map((r: string) => option(r, r, why === r, () => setReason(r)))}
                {why === OTHER ? <TextInput style={[s.input, { minHeight: 70 }]} multiline value={text} onChangeText={setText} maxLength={300} placeholder="Write the reason" placeholderTextColor={C.muted} /> : null}
                {z.issues_on_order > 1 ? <Text style={s.muted}>This order has {z.issues_on_order} complaints; Zomato takes the reason for the order.</Text> : null}
              </View>
            )}
            {send.error ? <Text style={s.error}>{errorText(send.error)}</Text> : null}
            <Pressable style={[s.go, (!ready || send.isPending) && { opacity: 0.5 }]} disabled={!ready || send.isPending} onPress={go}>
              <Text style={s.goT}>{send.isPending ? 'Working…' : kind === 'dismiss' ? 'Dismiss complaint' : amount ? `Refund ${exact(amount)}` : 'Refund'}</Text>
            </Pressable>
          </View>
        )}
      {z?.history?.length && !send.data ? (
        <Text style={[s.muted, { marginTop: 12 }]}>Earlier from here: {z.history.map((h: any) => `${h.kind}${h.amount != null ? ` ${exact(h.amount)}` : ''} (${WAS[h.status] || h.status}, ${h.by})`).join('; ')}</Text>
      ) : null}
    </Sheet>
  );
}

const s = StyleSheet.create({
  muted: { color: C.muted, fontSize: 13, marginTop: 4 },
  body: { color: C.ink, fontSize: 14, lineHeight: 20, marginTop: 10 },
  bold: { fontWeight: '800' },
  wait: { alignItems: 'center', gap: 8, paddingVertical: 24 },
  error: { color: C.bad, fontSize: 13, marginTop: 10 },
  test: { color: C.warn, fontSize: 13, fontWeight: '700', marginTop: 10 },
  opt: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: C.line },
  optT: { color: C.ink, fontSize: 15, fontWeight: '600', flex: 1 },
  radio: { width: 18, height: 18, borderRadius: 9, borderWidth: 2, borderColor: C.muted },
  radioOn: { borderWidth: 6, borderColor: C.accent },
  input: { ...noOutline, backgroundColor: C.tile, color: C.ink, borderRadius: 14, padding: 12, marginTop: 10, textAlignVertical: 'top', fontSize: 15 },
  go: { alignSelf: 'flex-start', backgroundColor: C.accent, borderRadius: 999, paddingVertical: 11, paddingHorizontal: 20, marginTop: 14 },
  goT: { color: '#fff', fontWeight: '800', fontSize: 14 },
  result: { color: C.ink, fontSize: 14, fontWeight: '800', marginTop: 12 },
  code: { backgroundColor: C.tile2, color: C.ink, borderRadius: 12, padding: 12, marginTop: 10, fontSize: 12, fontFamily: 'Courier' },
});
