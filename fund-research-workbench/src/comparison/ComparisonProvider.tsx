import { createContext, useContext, useState, type ReactNode } from 'react';
import { createStore } from 'zustand/vanilla';
import { useStore } from 'zustand';
import { useAuth } from '../auth/AuthProvider';
import { addComparison, type ComparisonFund } from './selection';

function makeStore() {
  return createStore<{ items: ComparisonFund[]; add: (fund: ComparisonFund) => void; remove: (id: string) => void; clear: () => void }>()((set) => ({
    items: [], add: (fund) => set((state) => ({ items: addComparison(state.items, fund) })),
    remove: (id) => set((state) => ({ items: state.items.filter((f) => f.fund_id !== id) })), clear: () => set({ items: [] }),
  }));
}
const Context = createContext<ReturnType<typeof makeStore> | null>(null);
function Scope({ children }: { children: ReactNode }) {
  const [store] = useState(makeStore);
  return <Context.Provider value={store}>{children}</Context.Provider>;
}
export default function ComparisonProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  return <Scope key={user?.username}>{children}</Scope>;
}
export function useComparison() {
  const store = useContext(Context);
  if (!store) throw new Error('对比选择需要全局作用域');
  return useStore(store);
}
