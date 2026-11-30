import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Dropdown } from './inbox';
import { apiClient } from '../services/api';

type Outlet = { id: number; outlet_name: string; area: string; city: string; zomato?: string | null; swiggy?: string | null };
type Pick = { brand?: number; city: string; area: string; listing: string };  // listing: "<platform>:<res id>"
const NONE: Pick = { city: '', area: '', listing: '' };
const PLATFORMS = [['zomato', 'Zomato'], ['swiggy', 'Swiggy']] as const;
const unique = (xs: string[]) => [...new Set(xs.filter(Boolean))].sort((a, b) => a.localeCompare(b));
const withAll = (all: string, xs: string[]): [string, string][] => [['', all], ...xs.map((x) => [x, x] as [string, string])];

/**
 * "City ▾ → Subzone ▾ → Res ID ▾" for a screen whose numbers cover all outlets until something is picked. Each narrows the next
 * (a city's subzones, a subzone's ids), and changing one clears those after it. A res id is one listing, so picking it narrows to
 * that outlet on that platform. The pick belongs to the brand it was made in. Spread `params` into a request's parameters (after the
 * shared ones, so a res id's platform wins); `key` changes whenever the pick does.
 */
export function useOutletFilter(brandId: number | undefined, platform?: string) {
  const [state, setState] = useState<Pick>(NONE);
  const pick = state.brand === brandId ? state : NONE;
  const q = useQuery<Outlet[]>({
    queryKey: ['brand-outlets', brandId], enabled: !!brandId,
    queryFn: async () => (await apiClient.get(`/brands/${brandId}/outlets`)).data.outlets || [],
  });
  const all = q.data || [];
  const inCity = all.filter((o) => !pick.city || o.city === pick.city);
  const inArea = inCity.filter((o) => !pick.area || o.area === pick.area);
  // ids offered: those of the outlets still in view, only the chosen platform's when one is chosen at the top
  const listings = inArea.flatMap((o) => PLATFORMS.filter(([p]) => o[p] && (!platform || platform === p))
    .map(([p, name]) => ({ value: `${p}:${o[p]}`, label: `${o[p]} · ${name} · ${o.area || o.outlet_name}`, platform: p, outlet: o.id })));
  const chosen = listings.find((l) => l.value === pick.listing);

  const set = (next: Partial<Pick>) => setState({ ...pick, ...next, brand: brandId });
  const params: { outlet_id?: string; platform?: string } = chosen ? { outlet_id: String(chosen.outlet), platform: chosen.platform }
    : pick.city || pick.area ? { outlet_id: inArea.map((o) => o.id).join(',') } : {};
  const cities = unique(all.map((o) => o.city));
  const areas = unique(inCity.map((o) => o.area));
  const dropdowns = (
    <>
      {cities.length > 1 ? <Dropdown title="City" placeholder="City" value={pick.city} options={withAll('All cities', cities)} onChange={(city) => set({ city, area: '', listing: '' })} /> : null}
      {areas.length > 1 || pick.area ? <Dropdown title="Subzone" placeholder="Subzone" value={pick.area} options={withAll('All subzones', areas)} onChange={(area) => set({ area, listing: '' })} /> : null}
      {all.length > 1 ? <Dropdown title="Res ID" placeholder="Res ID" value={chosen ? chosen.value : ''} options={[['', 'All res IDs'], ...listings.map((l) => [l.value, l.label] as [string, string])]} onChange={(listing) => set({ listing })} /> : null}
    </>
  );
  const active = !!(chosen || pick.city || pick.area);
  return { dropdowns: all.length > 1 ? dropdowns : null, params, active, key: JSON.stringify(params), reset: () => setState(NONE) };
}
