import React, { useEffect, useRef, useState } from 'react';
import { StyleProp, Text, TextStyle, View, ViewStyle } from 'react-native';
import Animated, { Easing, FadeInDown, useAnimatedStyle, useSharedValue, withRepeat, withTiming } from 'react-native-reanimated';
import { Light } from '../constants/Colors';

/** Slides a card up and fades it in; `i` staggers a list so the cards arrive one after another. */
export function Reveal({ i = 0, children, style }: { i?: number; children: React.ReactNode; style?: StyleProp<ViewStyle> }) {
  return <Animated.View style={style} entering={FadeInDown.delay(Math.min(i, 8) * 40).duration(280).easing(Easing.out(Easing.cubic))}>{children}</Animated.View>;
}

/** A number that rolls from its old value (zero on first show) to the new one. */
export function CountUp({ value, format, style, ms = 700 }: { value: number | null | undefined; format?: (v: number) => string; style?: StyleProp<TextStyle>; ms?: number }) {
  const [shown, setShown] = useState(value ?? 0);
  const from = useRef(0);
  useEffect(() => {
    if (value == null) return;
    const start = from.current, delta = value - start, t0 = Date.now();
    let raf = 0;
    const tick = () => {
      const p = Math.min(1, (Date.now() - t0) / ms);
      const eased = 1 - Math.pow(1 - p, 3);
      from.current = start + delta * eased;
      setShown(from.current);
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value]);
  if (value == null) return <Text style={style}>—</Text>;
  return <Text style={style}>{format ? format(shown) : String(Math.round(shown))}</Text>;
}

function Pulse({ style }: { style: any }) {
  const o = useSharedValue(0.55);
  useEffect(() => { o.value = withRepeat(withTiming(1, { duration: 750 }), -1, true); }, []);
  const a = useAnimatedStyle(() => ({ opacity: o.value }));
  return <Animated.View style={[style, a]} />;
}

const bar = (w: number | string, h = 12) => ({ width: w as any, height: h, borderRadius: h / 2, backgroundColor: Light.tile2 });

/** Grey, softly pulsing placeholders shaped like the cards that are about to load. */
export function SkeletonCards({ n = 4 }: { n?: number }) {
  return (
    <View>
      {Array.from({ length: n }).map((_, i) => (
        <View key={i} style={{ backgroundColor: Light.tile, borderRadius: 20, padding: 14, marginBottom: 8 }}>
          <Pulse style={bar('55%', 14)} />
          <View style={{ height: 10 }} />
          <Pulse style={bar('85%')} />
          <View style={{ height: 8 }} />
          <Pulse style={bar('40%')} />
        </View>
      ))}
    </View>
  );
}
