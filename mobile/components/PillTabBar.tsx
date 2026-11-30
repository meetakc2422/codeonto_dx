import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Theme } from '../constants/Colors';

/** One tab: its icon with the name under it, always visible. The active tab is blue with a soft blue chip behind the icon. */
function TabItem({ active, label, icon, onPress }: { active: boolean; label: string; icon: React.ReactNode; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ selected: active }} onPress={onPress} style={s.item}>
      <View style={[s.chip, active && s.chipActive]}>{icon}</View>
      <Text numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.8} style={[s.label, active && s.labelActive]}>{label}</Text>
    </Pressable>
  );
}

/** A white bar docked to the bottom: every tab shows its icon and name, so nothing has to be guessed. */
// props come from expo-router's Tabs (SDK 58: `emitter` + `navigateToTab`; older SDKs: `navigation`)
export default function PillTabBar({ state, descriptors, navigation, emitter, navigateToTab }: any) {
  return (
    <SafeAreaView edges={['bottom']} style={s.wrap} pointerEvents="box-none">
      <View style={s.bar}>
        {state.routes.map((route: any, index: number) => {
          const { options } = descriptors[route.key];
          const active = state.index === index;
          const label = (options.title as string) || route.name;
          const icon = options.tabBarIcon?.({ focused: active, color: active ? Theme.accent : Theme.inkMuted, size: 20 });
          return (
            <TabItem
              key={route.key}
              active={active}
              label={label}
              icon={icon}
              onPress={() => {
                const e = (emitter ?? navigation).emit({ type: 'tabPress', target: route.key, canPreventDefault: true });
                if (!active && !e.defaultPrevented) navigateToTab ? navigateToTab(route.key) : navigation.navigate(route.name);
              }}
            />
          );
        })}
      </View>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  wrap: { position: 'absolute', left: 0, right: 0, bottom: 0, backgroundColor: Theme.white, borderTopWidth: 1, borderTopColor: 'rgba(11,18,41,0.08)', shadowColor: '#000', shadowOpacity: 0.08, shadowRadius: 12, shadowOffset: { width: 0, height: -3 }, elevation: 10 },
  bar: { flexDirection: 'row', width: '100%', maxWidth: 560, alignSelf: 'center', paddingHorizontal: 4, paddingTop: 6, paddingBottom: 4 },
  item: { flex: 1, alignItems: 'center', gap: 3, minHeight: 48, paddingHorizontal: 1 },
  chip: { width: 40, height: 26, borderRadius: 13, alignItems: 'center', justifyContent: 'center' },
  chipActive: { backgroundColor: Theme.accentSoft },
  label: { color: Theme.inkMuted, fontSize: 10, fontWeight: '600', maxWidth: '100%' },
  labelActive: { color: Theme.accent, fontWeight: '800' },
});
