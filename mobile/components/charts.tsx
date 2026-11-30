import React from 'react';
import Svg, { Circle, G, Path, Rect, Text as SvgText } from 'react-native-svg';
import { Theme } from '../constants/Colors';

/** A smooth line through the values, scaled to fit. */
export function Sparkline({ values, color, width = 300, height = 70 }: { values: number[]; color: string; width?: number; height?: number }) {
  if (values.length < 2) return <Svg width={width} height={height} />;
  const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
  const pad = 6;
  const pts = values.map((v, i) => [pad + (i * (width - 2 * pad)) / (values.length - 1), height - pad - ((v - min) / span) * (height - 2 * pad)]);
  let d = `M ${pts[0][0]} ${pts[0][1]}`;
  for (let i = 1; i < pts.length; i++) {
    const [x0, y0] = pts[i - 1], [x1, y1] = pts[i], cx = (x0 + x1) / 2;
    d += ` C ${cx} ${y0}, ${cx} ${y1}, ${x1} ${y1}`;
  }
  return (
    <Svg width={width} height={height}>
      <Path d={d} stroke={color} strokeWidth={2.5} fill="none" strokeLinecap="round" />
    </Svg>
  );
}

/** A ring split into coloured parts with a number in the middle. Give parts an `id` and an `onPick` to make the slices tappable; `selectedId` pops one out and fades the rest. */
export function Donut({ parts, center, size = 130, track = '#EEF0F2', textColor = Theme.ink, onPick, selectedId }: { parts: { value: number; color: string; id?: string }[]; center: string; size?: number; track?: string; textColor?: string; onPick?: (id: string) => void; selectedId?: string }) {
  const total = parts.reduce((t, p) => t + p.value, 0);
  const cx = size / 2, rMid = size / 2 - 14, half = 11;
  const pt = (r: number, a: number) => [cx + r * Math.cos(a), cx + r * Math.sin(a)];
  const live = parts.filter((p) => p.value > 0);
  let a0 = -Math.PI / 2;
  const hasSel = !!selectedId && live.some((p) => p.id === selectedId);
  return (
    <Svg width={size} height={size}>
      <Circle cx={cx} cy={cx} r={rMid} stroke={track} strokeWidth={half * 2} fill="none" />
      {total > 0 ? live.map((p, i) => {
        const sweep = (p.value / total) * 2 * Math.PI;
        const isSel = p.id != null && p.id === selectedId;
        const fade = hasSel && !isSel ? 0.3 : 1;
        const grow = isSel ? 3 : 0;
        const press = onPick && p.id != null ? () => onPick(p.id!) : undefined;
        let el;
        if (live.length === 1) {
          el = <Circle key={i} cx={cx} cy={cx} r={rMid} stroke={p.color} strokeWidth={half * 2 + grow * 2} fill="none" opacity={fade} onPress={press} />;
        } else {
          const a1 = a0 + sweep, big = sweep > Math.PI ? 1 : 0;
          const [ox0, oy0] = pt(rMid + half + grow, a0), [ox1, oy1] = pt(rMid + half + grow, a1);
          const [ix1, iy1] = pt(rMid - half - grow, a1), [ix0, iy0] = pt(rMid - half - grow, a0);
          const d = `M ${ox0} ${oy0} A ${rMid + half + grow} ${rMid + half + grow} 0 ${big} 1 ${ox1} ${oy1} L ${ix1} ${iy1} A ${rMid - half - grow} ${rMid - half - grow} 0 ${big} 0 ${ix0} ${iy0} Z`;
          el = <Path key={i} d={d} fill={p.color} opacity={fade} stroke="#171B26" strokeWidth={1} onPress={press} />;
        }
        a0 += sweep;
        return el;
      }) : null}
      <SvgText x={cx} y={cx + 6} fontSize={18} fontWeight="700" fill={textColor} textAnchor="middle" pointerEvents="none">{center}</SvgText>
    </Svg>
  );
}

/** Vertical bars with a label and value under each. */
export function Bars({ items, height = 120 }: { items: { label: string; value: number; color: string }[]; height?: number }) {
  const max = Math.max(...items.map((i) => i.value), 1);
  const w = 56, gap = 22, width = items.length * (w + gap);
  return (
    <Svg width={width} height={height + 34}>
      {items.map((it, i) => {
        const h = Math.max(4, (it.value / max) * height);
        const x = i * (w + gap) + gap / 2;
        return (
          <G key={it.label}>
            <Rect x={x} y={height - h + 16} width={w} height={h} rx={8} fill={it.color} />
            <SvgText x={x + w / 2} y={height - h + 11} fontSize={12} fontWeight="700" fill={Theme.ink} textAnchor="middle">{it.value.toFixed(1)}</SvgText>
            <SvgText x={x + w / 2} y={height + 30} fontSize={11} fill={Theme.inkMuted} textAnchor="middle">{it.label}</SvgText>
          </G>
        );
      })}
    </Svg>
  );
}

/** A progress ring (0–100) with the number in the middle. */
export function Ring({ pct, size = 84, color, track, text }: { pct: number | null; size?: number; color: string; track: string; text: string }) {
  const r = size / 2 - 7, c = 2 * Math.PI * r;
  const len = Math.max(0, Math.min(100, pct ?? 0)) / 100 * c;
  return (
    <Svg width={size} height={size}>
      <G rotation={-90} origin={`${size / 2}, ${size / 2}`}>
        <Circle cx={size / 2} cy={size / 2} r={r} stroke={track} strokeWidth={9} fill="none" />
        <Circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth={9} fill="none" strokeLinecap="round" strokeDasharray={`${len} ${c - len}`} />
      </G>
      <SvgText x={size / 2} y={size / 2 + 6} fontSize={17} fontWeight="800" fill={color} textAnchor="middle">{text}</SvgText>
    </Svg>
  );
}

/** Day bars you can tap. The picked bar is solid, the rest are pale; a dashed line shows the same days of the period before. */
export function DayBars({ values, labels, prev, selected, onSelect, width, height = 120, color, line }: { values: number[]; labels: string[]; prev?: number[]; selected: number; onSelect: (i: number) => void; width: number; height?: number; color: string; line: string }) {
  const n = values.length;
  const max = Math.max(...values, ...(prev || []), 1);
  const gap = 5, bw = Math.max(6, (width - gap * (n - 1)) / n), top = 6, h = height - top;
  const x = (i: number) => i * (bw + gap);
  const y = (v: number) => top + h - (v / max) * h;
  const lineD = prev && prev.length === n ? prev.map((v, i) => `${i ? 'L' : 'M'} ${x(i) + bw / 2} ${y(v)}`).join(' ') : '';
  return (
    <Svg width={width} height={height + 18}>
      {values.map((v, i) => (
        <Rect key={i} x={x(i)} y={y(v)} width={bw} height={Math.max(3, top + h - y(v))} rx={Math.min(7, bw / 2)} fill={color} opacity={i === selected ? 1 : 0.28} />
      ))}
      {lineD ? <Path d={lineD} stroke={line} strokeWidth={1.6} strokeDasharray="4 4" fill="none" strokeLinecap="round" /> : null}
      {values.map((_, i) => (
        <Rect key={`t${i}`} x={x(i) - gap / 2} y={0} width={bw + gap} height={height} fill="transparent" onPress={() => onSelect(i)} />
      ))}
      {labels.map((l, i) => (
        <SvgText key={`l${i}`} x={x(i) + bw / 2} y={height + 13} fontSize={10} fill={i === selected ? Theme.ink : '#9CA3AF'} fontWeight={i === selected ? '700' : '400'} textAnchor="middle">{l}</SvgText>
      ))}
    </Svg>
  );
}
