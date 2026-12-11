import { createContext, useContext, useEffect } from 'react';

// Context lives here, the provider (engine plus UI) in components/help/HelpProvider.jsx.
export const HelpContext = createContext(null);

// Without a provider (unit tests of single components) help is inert.
const INERT = {
  active: false,
  startLesson: () => false,
  stopLesson: () => {},
  currentContext: () => ({ activeTab: null, modal: null, lessonId: null, stepIndex: null }),
  openDrawer: () => {},
  closeDrawer: () => {},
  isDrawerOpen: false,
  enabled: false
};

/** { startLesson(id), stopLesson(), currentContext(), openDrawer(), closeDrawer() } */
export function useHelp() {
  return useContext(HelpContext) || INERT;
}

export const cartSignature = (cartItems) => (cartItems || []).map((i) => `${i.lineId ?? i.id}:${i.quantity}`).join('|');

/**
 * App reports what is on screen so lessons can advance on real events.
 * modal: name of the open modal ('payment', 'custom', ...) or null.
 */
export function useHelpSignals({ activeTab, setActiveTab, cartItems, modal, storeConfig }) {
  const ctx = useContext(HelpContext);
  const report = ctx?.report;
  const cartSig = cartSignature(cartItems);
  const cartCount = cartItems?.length || 0;
  useEffect(() => {
    if (report) report({ activeTab, setActiveTab, cartSig, cartCount, modal, storeConfig });
  }, [report, activeTab, setActiveTab, cartSig, cartCount, modal, storeConfig]);
}

/** Has the parent done what the step waits for? */
export function isStepDone(step, baseSig, signals) {
  const on = step.advanceOn;
  if (on === 'cartChanged') return signals.cartSig !== baseSig;
  if (typeof on === 'string' && on.startsWith('tabOpen:')) return signals.activeTab === on.slice('tabOpen:'.length);
  if (typeof on === 'string' && on.startsWith('modalOpen:')) return signals.modal === on.slice('modalOpen:'.length);
  return false;
}

export function shouldSkipStep(step, signals) {
  if (step.skipWhen === 'cartNotEmpty') return signals.cartCount > 0;
  if (step.skipWhen === 'cartEmpty') return signals.cartCount === 0;
  return false;
}
