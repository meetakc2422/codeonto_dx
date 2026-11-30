import React, { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Animated, { interpolateColor, useAnimatedStyle, useSharedValue, withSpring, withTiming } from 'react-native-reanimated';
import { inr } from './ui';
import { Light } from '../constants/Colors';

const C = Light;
const AnimatedPressable = Animated.createAnimatedComponent(Pressable);

/** A bottom sheet over the page: a title, Close, and scrolling content. */
export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose}>
      {/* the keyboard pushes the sheet up on iPhones instead of covering what is being typed */}
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <Pressable style={s.backdrop} onPress={onClose} />
      <View style={s.sheet}>
        <View style={s.sheetHead}>
          <Text style={s.sheetTitle}>{title}</Text>
          <Pressable onPress={onClose} hitSlop={10}><Text style={s.close}>Close ✕</Text></Pressable>
        </View>
        <ScrollView showsVerticalScrollIndicator={false} keyboardShouldPersistTaps="handled">{children}</ScrollView>
      </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

/** A filter that fits on one line: a chip showing what is picked, which opens the choices in a sheet.
 *  With `placeholder`, the empty value ('') shows the placeholder and isn't highlighted; without it the chip reads "Title: choice". */
export function Dropdown({ title, value, options, onChange, placeholder }: { title: string; value: string; options: [string, string][]; onChange: (v: string) => void; placeholder?: string }) {
  const [open, setOpen] = useState(false);
  const picked = options.find(([v]) => v === value)?.[1] ?? value;
  const empty = !!placeholder && !value;
  return (
    <>
      <Chip label={empty ? `${placeholder} ▾` : placeholder ? `${picked} ▾` : `${title}: ${picked} ▾`} on={!empty} onPress={() => setOpen(true)} />
      {open ? (
        <Sheet title={title} onClose={() => setOpen(false)}>
          {options.map(([v, l]) => (
            <Pressable key={v || 'any'} style={s.opt} onPress={() => { onChange(v); setOpen(false); }}>
              <Text style={[s.optT, v === value && { fontWeight: '800' }]}>{l}</Text>
              {v === value ? <View style={s.optDot} /> : null}
            </Pressable>
          ))}
        </Sheet>
      ) : null}
    </>
  );
}

/** A filter chip. `n` is a count; `linked` shows it in blue; `faded` dims it; `tone` colours the label. It squishes when pressed and fills smoothly when picked. */
export function Chip({ label, n, on, linked, faded, tone, onPress }: { label: string; n?: number; on?: boolean; linked?: boolean; faded?: boolean; tone?: 'bad'; onPress: () => void }) {
  const fill = useSharedValue(on ? 1 : 0);
  const press = useSharedValue(1);
  const fade = useSharedValue(faded ? 0.35 : 1);
  useEffect(() => { fill.value = withTiming(on ? 1 : 0, { duration: 220 }); }, [on]);
  useEffect(() => { fade.value = withTiming(faded ? 0.35 : 1, { duration: 220 }); }, [faded]);
  const box = useAnimatedStyle(() => ({
    transform: [{ scale: press.value }],
    opacity: fade.value,
    backgroundColor: interpolateColor(fill.value, [0, 1], [linked ? 'rgba(64,143,202,0.1)' : C.tile, C.accent]),
    borderColor: interpolateColor(fill.value, [0, 1], [linked ? C.accent : C.line, C.accent]),
  }));
  const text = useAnimatedStyle(() => ({ color: interpolateColor(fill.value, [0, 1], [tone === 'bad' ? C.bad : C.ink, '#ffffff']) }));
  const num = useAnimatedStyle(() => ({ color: interpolateColor(fill.value, [0, 1], [linked ? C.accent : C.muted, '#ffffff']) }));
  return (
    <AnimatedPressable
      onPress={onPress}
      onPressIn={() => { press.value = withSpring(0.93, { damping: 14, stiffness: 400 }); }}
      onPressOut={() => { press.value = withSpring(1, { damping: 9, stiffness: 300 }); }}
      style={[s.chip, box]}
    >
      <Animated.Text style={[s.chipT, text]}>{label}</Animated.Text>
      {n != null ? <Animated.Text style={[s.chipN, num, linked && !on && { fontWeight: '800' }]}>{inr.format(n)}</Animated.Text> : null}
    </AnimatedPressable>
  );
}

const s = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(11,18,41,0.45)' },
  sheet: { backgroundColor: C.page, borderTopLeftRadius: 26, borderTopRightRadius: 26, padding: 18, paddingBottom: 30, maxHeight: '82%' },
  sheetHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  sheetTitle: { color: C.ink, fontSize: 16, fontWeight: '800' },
  close: { color: C.accent, fontSize: 12, fontWeight: '700' },
  opt: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: C.line },
  optT: { color: C.ink, fontSize: 15, fontWeight: '600' },
  optDot: { width: 10, height: 10, borderRadius: 5, backgroundColor: C.accent },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: C.tile, borderRadius: 999, paddingVertical: 8, paddingHorizontal: 12, borderWidth: 1, borderColor: C.line },
  chipOn: { backgroundColor: C.accent, borderColor: C.accent },
  chipLinked: { borderColor: C.accent, backgroundColor: 'rgba(64,143,202,0.1)' },
  chipT: { color: C.ink, fontSize: 13, fontWeight: '700' },
  chipN: { color: C.muted, fontSize: 12, fontWeight: '600' },
});
