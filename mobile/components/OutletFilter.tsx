import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Dropdown } from './inbox';
import { apiClient } from '../services/api';

/** "Outlet ▾" for a screen whose numbers cover all outlets until one is picked. The pick belongs to the brand it was made in, so
 *  switching brand goes back to all outlets. Spread `params` into a request's parameters to narrow it to the picked outlet. */
export function useOutletFilter(brandId: number | undefined) {
  const [pick, setPick] = useState<{ brand?: number; id: string }>({ id: '' });
  const outlet = pick.brand === brandId ? pick.id : '';
  const q = useQuery<any[]>({
    queryKey: ['brand-outlets', brandId], enabled: !!brandId,
    queryFn: async () => (await apiClient.get(`/brands/${brandId}/outlets`)).data.outlets || [],
  });
  const options: [string, string][] = (q.data || []).map((o) => [String(o.id), [o.area || o.outlet_name, o.city].filter(Boolean).join(', ')]);
  const setOutlet = (id: string) => setPick({ brand: brandId, id });
  const params: { outlet_id?: string } = outlet ? { outlet_id: outlet } : {};
  const dropdown = options.length > 1
    ? <Dropdown title="Outlet" placeholder="Outlet" value={outlet} options={[['', 'All outlets'], ...options]} onChange={setOutlet} />
    : null;
  return { outlet, setOutlet, params, dropdown };
}
