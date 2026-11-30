import React from 'react';
import { RefreshControl, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import FilterBar from './FilterBar';
import { Light, Theme } from '../constants/Colors';

/** Shared page frame: title and filters on top, scrolling content with pull-to-refresh, room for the floating tab bar. */
export default function Screen({ title, children, onRefresh, refreshing, background, scrollRef, overlay, light, stickyIndices }: { title: string; stickyIndices?: number[]; background?: string; light?: boolean; scrollRef?: React.Ref<any>; overlay?: React.ReactNode; children: React.ReactNode; onRefresh?: () => void; refreshing?: boolean }) {
  const insets = useSafeAreaInsets();
  return (
    <SafeAreaView style={[s.safe, light ? { backgroundColor: Light.page } : background ? { backgroundColor: background } : null]} edges={['top']}>
      <View style={s.col}><FilterBar title={title} dark={light} /></View>
      <ScrollView
        ref={scrollRef}
        stickyHeaderIndices={stickyIndices}
        contentContainerStyle={[s.content, s.col]}
        refreshControl={onRefresh ? <RefreshControl refreshing={!!refreshing} onRefresh={onRefresh} tintColor={Theme.accent} /> : undefined}
      >
        {children}
      </ScrollView>
      {overlay ? <View pointerEvents="box-none" style={{ position: 'absolute', left: 14, right: 14, maxWidth: 560, alignSelf: 'center', bottom: insets.bottom + 84, zIndex: 20, elevation: 20 }}>{overlay}</View> : null}
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  col: { width: '100%', maxWidth: 560, alignSelf: 'center' },
  safe: { flex: 1, backgroundColor: Theme.page },
  content: { padding: 18, paddingTop: 12, paddingBottom: 120 },
});
