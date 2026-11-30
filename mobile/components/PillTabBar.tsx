import React, { useEffect } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import Animated, { FadeIn, FadeOut, LinearTransition, interpolateColor, useAnimatedStyle, useSharedValue, withSequence, withSpring, withTiming } from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Theme } from '../constants/Colors';

const AnimatedPressable = Animated.createAnimatedComponent(Pressable);
const SLIDE = LinearTransition.springify().damping(19).stiffness(190).mass(0.8);

/** One tab: the active one grows into a blue pill with its name sliding in, and its icon gives a small bounce. */
function TabItem({ active, label, icon, onPress, tight }: { active: boolean; label: string; icon: React.ReactNode; onPress: () => void; tight?: boolean }) {
  const on = useSharedValue(active ? 1 : 0);
  const pop = useSharedValue(1);
  useEffect(() => {
    on.value = withTiming(active ? 1 : 0, { duration: 260 });
    if (active) pop.value = withSequence(withTiming(0.78, { duration: 90 }), withSpring(1, { damping: 7, stiffness: 220 }));
  }, [active]);
  const bg = useAnimatedStyle(() => ({ backgroundColor: interpolateColor(on.value, [0, 1], ['#1C2438', Theme.accent]) }));
  const iconStyle = useAnimatedStyle(() => ({ transform: [{ scale: pop.value }] }));
  return (
    <AnimatedPressable accessibilityLabel={label} onPress={onPress} layout={SLIDE} style={[s.item, tight && s.itemTight, active && s.itemActive, bg]}>
      <Animated.View style={iconStyle}>{icon}</Animated.View>
      {active ? <Animated.Text entering={FadeIn.duration(220).delay(60)} exiting={FadeOut.duration(80)} numberOfLines={1} style={s.label}>{label}</Animated.Text> : null}
    </AnimatedPressable>
  );
}

/** A floating dark pill: icons for the tabs, and the active one opens into a blue pill with its name. */
// props come from expo-router's Tabs (SDK 58: `emitter` + `navigateToTab`; older SDKs: `navigation`)
export default function PillTabBar({ state, descriptors, navigation, emitter, navigateToTab }: any) {
  const tight = state.routes.length > 6;  // seven tabs: the buttons shrink a little so the bar still fits a phone
  return (
    <SafeAreaView edges={['bottom']} style={s.wrap} pointerEvents="box-none">
      <Animated.View layout={SLIDE} style={s.bar}>
        {state.routes.map((route: any, index: number) => {
          const { options } = descriptors[route.key];
          const active = state.index === index;
          const label = (options.title as string) || route.name;
          const icon = options.tabBarIcon?.({ focused: active, color: active ? Theme.white : Theme.whiteMuted, size: 20 });
          return (
            <TabItem
              key={route.key}
              tight={tight}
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
      </Animated.View>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  wrap: { position: 'absolute', left: 0, right: 0, bottom: 0, alignItems: 'center' },
  bar: { flexDirection: 'row', backgroundColor: '#121A33', borderRadius: 40, padding: 5, gap: 3, marginBottom: 8, borderWidth: 1, borderColor: 'rgba(255,255,255,0.08)', shadowColor: '#000', shadowOpacity: 0.25, shadowRadius: 14, shadowOffset: { width: 0, height: 6 }, elevation: 8 },
  item: { height: 42, minWidth: 42, borderRadius: 21, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 6, paddingHorizontal: 10 },
  itemTight: { height: 38, minWidth: 38, borderRadius: 19, paddingHorizontal: 8 },
  itemActive: { paddingHorizontal: 14 },
  label: { color: Theme.white, fontWeight: '800', fontSize: 13 },
});
