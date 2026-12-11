// Guided lessons for the register. Vietnamese only (see docs/plans/USER_MANUAL_PLAN.md).
// Kept out of translations.js on purpose: that file needs identical keys in cs, vi and en.
//
// Text: `vi` is shown. `cs` is optional and never shown (the owner reads it to check the meaning).
// `{{path}}` inside text becomes the button label from translations.vi, so a renamed button
// never leaves a stale lesson.
//
// Step:
//   target     CSS selector of the thing to point at (string, or list: first one on screen wins)
//   text       what to say, one sentence
//   advanceOn  'cartChanged' | 'modalOpen:<name>' | 'next' (parent taps "Tiếp")
//   skipWhen   'cartNotEmpty' | 'cartEmpty' skips the step when already true
import { translations } from '../i18n/translations.js';

export const HELP_GROUPS = [
  { id: 'sell', label: 'Bán hàng' },
  { id: 'closing', label: 'Cuối ngày' },
  { id: 'problems', label: 'Khi có sự cố' }
];

export const tour = (name) => `[data-tour="${name}"]`;

export const HELP_LESSONS = [
  {
    id: 'sell-from-tile',
    group: 'sell',
    tab: 'register',
    requires: null,
    title: { vi: 'Bán một món hàng', cs: 'Prodej položky z dlaždice' },
    steps: [
      {
        target: tour('preset-tile'),
        text: { vi: 'Chạm vào món hàng khách mua.', cs: 'Klepněte na zboží, které zákazník kupuje.' },
        advanceOn: 'cartChanged'
      },
      {
        target: tour('preset-tile'),
        text: { vi: 'Món đã vào giỏ hàng. Chạm vào món đó thêm một lần để bán 2 cái.', cs: 'Zboží je v košíku. Dalším klepnutím přidáte kus.' },
        advanceOn: 'cartChanged'
      },
      {
        target: tour('pay-cash'),
        text: { vi: 'Khách trả tiền mặt: bấm {{payment.cash}}.', cs: 'Zákazník platí hotově: stiskněte Hotovost.' },
        advanceOn: 'modalOpen:payment'
      },
      {
        target: null,
        text: { vi: 'Màn hình thanh toán đã mở. Bài này xong.', cs: 'Platba je otevřená. Lekce končí.' },
        advanceOn: 'next'
      }
    ]
  },
  {
    id: 'sell-keypad-amount',
    group: 'sell',
    tab: 'register',
    requires: null,
    title: { vi: 'Bán món không có trên màn hình', cs: 'Prodej částky z klávesnice' },
    steps: [
      {
        target: tour('custom-item-btn'),
        text: { vi: 'Món không có trên màn hình: bấm {{custom_item.custom_btn}}.', cs: 'Zboží není na dlaždicích: stiskněte vlastní položku.' },
        advanceOn: 'modalOpen:custom'
      },
      {
        target: '[data-testid="amount-display"]',
        text: { vi: 'Gõ số tiền bằng các phím số.', cs: 'Zadejte částku číselnou klávesnicí.' },
        advanceOn: 'next'
      },
      {
        target: tour('keypad-enter'),
        text: { vi: 'Bấm {{keypad.add_to_cart}}.', cs: 'Stiskněte přidat do košíku.' },
        advanceOn: 'cartChanged'
      },
      {
        target: tour('cart-list'),
        text: { vi: 'Số tiền đã vào giỏ hàng. Bài này xong.', cs: 'Částka je v košíku. Lekce končí.' },
        advanceOn: 'next'
      }
    ]
  },
  {
    id: 'fix-cart',
    group: 'sell',
    tab: 'register',
    requires: null,
    title: { vi: 'Sửa giỏ hàng', cs: 'Úprava košíku' },
    steps: [
      {
        target: tour('preset-tile'),
        text: { vi: 'Giỏ hàng đang trống. Chạm vào một món hàng để thử.', cs: 'Košík je prázdný. Přidejte zboží.' },
        advanceOn: 'cartChanged',
        skipWhen: 'cartNotEmpty'
      },
      {
        target: tour('cart-qty-plus'),
        text: { vi: 'Bấm dấu + để tăng số lượng.', cs: 'Plus zvýší množství.' },
        advanceOn: 'cartChanged'
      },
      {
        target: tour('cart-qty-minus'),
        text: { vi: 'Bấm dấu − để giảm số lượng.', cs: 'Minus sníží množství.' },
        advanceOn: 'cartChanged'
      },
      {
        target: tour('cart-line-delete'),
        text: { vi: 'Bấm {{inspector.delete_item}} để bỏ cả dòng này.', cs: 'Smazat celý řádek.' },
        advanceOn: 'cartChanged'
      },
      {
        target: tour('preset-tile'),
        text: { vi: 'Chạm vào một món hàng để cho vào giỏ lại.', cs: 'Přidejte zboží znovu.' },
        advanceOn: 'cartChanged',
        skipWhen: 'cartNotEmpty'
      },
      {
        target: tour('cart-clear'),
        text: { vi: 'Muốn bỏ cả giỏ: bấm {{cart.clear}}.', cs: 'Vyprázdnit celý košík.' },
        advanceOn: 'cartChanged'
      },
      {
        target: tour('cart-restore'),
        text: { vi: 'Xóa nhầm? Trong 8 giây bấm {{cart.restore_cart}} để lấy lại.', cs: 'Smazáno omylem? Do 8 sekund vraťte košík.' },
        advanceOn: 'cartChanged'
      }
    ]
  }
];

export const getLesson = (id) => HELP_LESSONS.find((l) => l.id === id) || null;

// A lesson with a `requires` store-config flag shows only while that flag is on
export const isLessonAvailable = (lesson, storeConfig) => !lesson.requires || !!storeConfig?.[lesson.requires];

export const lessonsForGroup = (groupId, storeConfig) =>
  HELP_LESSONS.filter((l) => l.group === groupId && isLessonAvailable(l, storeConfig));

const lookupVi = (path) => path.split('.').reduce((o, k) => (o ? o[k] : undefined), translations.vi);

// "{{payment.cash}}" -> “Tiền mặt”. An unknown path stays visible so the test can catch it.
export const resolveText = (text) =>
  String(text).replace(/\{\{([\w.]+)\}\}/g, (m, path) => {
    const label = lookupVi(path);
    return typeof label === 'string' ? `“${label}”` : m;
  });
