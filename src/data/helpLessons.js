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
//   advanceOn  'cartChanged' | 'modalOpen:<name>' | 'tabOpen:<tab>' | 'next' (parent taps "Tiếp")
//   skipWhen   'cartNotEmpty' | 'cartEmpty' skips the step when already true
//
// Lesson `requires`: a store-config flag name (shown while it is on), or an object of exact values
// such as { registerLayout: 'three_column' } for features that exist in one layout only.
//
// SAFETY: a lesson never makes the parent finish a real action (sale, print, drawer, refund, shift
// close, shutdown). Final-confirm buttons are never a `target`, see FINAL_CONFIRM_ANCHORS; a lesson
// that opens such a window explains it and ends by closing it.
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
        target: tour('payment-close'),
        text: { vi: 'Màn hình thanh toán đã mở. Đóng cửa sổ, chưa thanh toán thật: bấm dấu ✕.', cs: 'Platba je otevřená. Zavřete okno, platba se neprovede.' },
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
  },
  {
    id: 'discount',
    group: 'sell',
    tab: 'register',
    requires: null,
    title: { vi: 'Giảm giá', cs: 'Sleva' },
    steps: [
      { target: tour('preset-tile'), text: { vi: 'Giỏ hàng đang trống. Chạm vào một món hàng.' }, advanceOn: 'cartChanged', skipWhen: 'cartNotEmpty' },
      { target: tour('cart-discount'), text: { vi: 'Giảm giá cả giỏ: bấm nút dấu % trên giỏ hàng.' }, advanceOn: 'modalOpen:discount' },
      { target: tour('discount-presets'), text: { vi: 'Chọn mức giảm: bấm một số, hoặc gõ số bằng bàn phím.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Rồi bấm {{discount.apply_discount}}. Giá trong giỏ hàng sẽ giảm. Bài này chưa cần bấm.' }, advanceOn: 'next' },
      { target: tour('discount-close'), text: { vi: 'Đóng cửa sổ: bấm dấu ✕.' }, advanceOn: 'next' },
      { target: tour('cart-line'), text: { vi: 'Giảm giá cho một món: chạm vào dòng món đó trong giỏ hàng.' }, advanceOn: 'next' },
      { target: tour('inspector-discount'), text: { vi: 'Chọn mức giảm ở mục {{inspector.discount}}. Bài này xong.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'take-payment',
    group: 'sell',
    tab: 'register',
    requires: null,
    title: { vi: 'Thanh toán', cs: 'Platba' },
    steps: [
      { target: tour('preset-tile'), text: { vi: 'Giỏ hàng đang trống. Chạm vào một món hàng.' }, advanceOn: 'cartChanged', skipWhen: 'cartNotEmpty' },
      { target: tour('pay-cash'), text: { vi: 'Khách trả tiền mặt: bấm {{payment.cash}}.' }, advanceOn: 'modalOpen:payment' },
      { target: tour('cash-notes'), text: { vi: 'Bấm tờ tiền khách đưa. Hoặc gõ số tiền bằng bàn phím.' }, advanceOn: 'next' },
      { target: tour('cash-change'), text: { vi: 'Ở đây hiện {{payment.change_due}}. Thối lại đúng số tiền này cho khách.' }, advanceOn: 'next' },
      { target: tour('pay-methods'), text: { vi: 'Khách trả bằng thẻ: bấm {{payment.card}}. Bằng mã QR: bấm {{payment.qr}}. Vừa tiền mặt vừa thẻ: bấm {{payment.split}}.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Trả bằng thẻ: chờ máy quẹt thẻ báo đã thu tiền, rồi mới xác nhận.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Bài này chưa thanh toán thật. Đừng bấm {{payment.finish_with_print}} hay {{payment.finish_no_print}}.' }, advanceOn: 'next' },
      { target: tour('payment-close'), text: { vi: 'Đóng cửa sổ, chưa thanh toán thật: bấm dấu ✕.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'receipt-print-or-skip',
    group: 'sell',
    tab: 'register',
    requires: null,
    title: { vi: 'In hóa đơn hoặc không in', cs: 'Tisk účtenky nebo bez tisku' },
    steps: [
      { target: tour('preset-tile'), text: { vi: 'Giỏ hàng đang trống. Chạm vào một món hàng.' }, advanceOn: 'cartChanged', skipWhen: 'cartNotEmpty' },
      { target: tour('pay-cash'), text: { vi: 'Bấm {{payment.cash}} để mở cửa sổ thanh toán.' }, advanceOn: 'modalOpen:payment' },
      { target: null, text: { vi: 'Cuối cửa sổ có hai nút. {{payment.finish_with_print}}: in hóa đơn cho khách. {{payment.finish_no_print}}: khách không cần hóa đơn.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Bài này đừng bấm hai nút đó, vì sẽ bán thật.' }, advanceOn: 'next' },
      { target: tour('payment-close'), text: { vi: 'Đóng cửa sổ, chưa thanh toán thật: bấm dấu ✕.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'receipt-reprint',
    group: 'sell',
    requires: null,
    title: { vi: 'In lại hóa đơn cũ', cs: 'Opakovaný tisk účtenky' },
    steps: [
      { target: tour('nav-history'), text: { vi: 'Bấm {{nav.history}}.' }, advanceOn: 'tabOpen:history' },
      { target: tour('history-row'), text: { vi: 'Chạm vào hóa đơn cần in lại.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Hóa đơn hiện ở bên trái. Bấm {{receipt.print}} để in lại. Bài này đừng bấm, vì máy sẽ in thật.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'park-cart',
    group: 'sell',
    tab: 'register',
    requires: null,
    title: { vi: 'Khách đợi: tạm giữ đơn', cs: 'Odložení nákupu' },
    steps: [
      { target: tour('preset-tile'), text: { vi: 'Giỏ hàng đang trống. Chạm vào một món hàng.' }, advanceOn: 'cartChanged', skipWhen: 'cartNotEmpty' },
      { target: tour('cart-park'), text: { vi: 'Khách đợi: bấm nút tạm dừng trên giỏ hàng ({{parked_carts.park_btn}}).' }, advanceOn: 'cartChanged' },
      { target: null, text: { vi: 'Giỏ hàng đã được cất. Bây giờ bạn phục vụ khách khác.' }, advanceOn: 'next' },
      { target: tour('cart-parked-open'), text: { vi: 'Khách quay lại: bấm {{parked_carts.restore_btn}} trên giỏ hàng.' }, advanceOn: 'modalOpen:parked' },
      { target: tour('parked-restore'), text: { vi: 'Bấm {{parked_carts.restore_btn}} ở đơn của khách.' }, advanceOn: 'cartChanged' },
      { target: tour('cart-list'), text: { vi: 'Đơn đã trở lại giỏ hàng. Bài này xong.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'refund',
    group: 'sell',
    requires: null,
    title: { vi: 'Khách trả hàng', cs: 'Vrácení zboží' },
    steps: [
      { target: tour('nav-history'), text: { vi: 'Khách trả hàng: bấm {{nav.history}}.' }, advanceOn: 'tabOpen:history' },
      { target: tour('history-row'), text: { vi: 'Tìm hóa đơn của khách và chạm vào dòng đó.' }, advanceOn: 'next' },
      { target: tour('history-refund'), text: { vi: 'Bấm {{history.refund_short}}.' }, advanceOn: 'modalOpen:refund' },
      { target: tour('refund-items'), text: { vi: 'Chọn món khách trả và số lượng.' }, advanceOn: 'next' },
      { target: tour('refund-reason'), text: { vi: 'Chọn {{refund.reason}}.' }, advanceOn: 'next' },
      { target: tour('refund-method'), text: { vi: 'Chọn {{refund.return_method}}: tiền mặt hoặc thẻ.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Nút cuối cùng, {{refund.confirm_btn}}, sẽ trả tiền thật. Bài này đừng bấm.' }, advanceOn: 'next' },
      { target: tour('refund-close'), text: { vi: 'Đóng cửa sổ, chưa trả hàng thật: bấm dấu ✕.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'cash-movement',
    group: 'closing',
    tab: 'register',
    requires: { registerLayout: 'three_column' },
    title: { vi: 'Ngăn kéo tiền: thu chi', cs: 'Pokladní zásuvka: vklad a výběr' },
    steps: [
      { target: null, text: { vi: 'Nút {{cart.open_drawer}} dưới giỏ hàng mở ngăn kéo ngay. Chỉ bấm khi cần lấy tiền. Bài này đừng bấm.' }, advanceOn: 'next' },
      { target: tour('cash-movement-btn'), text: { vi: 'Cho tiền vào hoặc lấy tiền ra: bấm {{cash.cash_btn}}.' }, advanceOn: 'modalOpen:cash' },
      { target: tour('cash-types'), text: { vi: 'Chọn loại: {{cash.float_in}}, {{cash.payout}} hoặc {{cash.safe_drop}}.' }, advanceOn: 'next' },
      { target: tour('cash-amount'), text: { vi: 'Gõ số tiền bằng bàn phím.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Cuối cùng bấm {{cash.submit_movement}} để ghi lại. Bài này đừng bấm.' }, advanceOn: 'next' },
      { target: tour('cash-close'), text: { vi: 'Đóng cửa sổ, chưa ghi gì: bấm nút đóng ở góc.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'end-of-day',
    group: 'closing',
    tab: 'register',
    requires: null,
    title: { vi: 'Cuối ngày: chốt ca và tắt máy', cs: 'Konec dne: uzávěrka a vypnutí' },
    steps: [
      { target: null, text: { vi: 'Nút {{shift_stats.print_daily_summary}} in tổng kết ngày và mở ngăn kéo thật. Bài này đừng bấm.' }, advanceOn: 'next' },
      { target: tour('zreport-open'), text: { vi: 'Chốt ca cuối ngày: bấm {{z_report.button}}.' }, advanceOn: 'modalOpen:zreport' },
      { target: tour('zreport-count'), text: { vi: 'Đếm tiền trong ngăn kéo, rồi gõ số tiền đã đếm vào đây.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Nút {{z_report.confirm_and_print}} sẽ chốt ca thật. Bài này đừng bấm.' }, advanceOn: 'next' },
      { target: tour('zreport-close'), text: { vi: 'Đóng cửa sổ, chưa chốt ca: bấm dấu ✕.' }, advanceOn: 'next' },
      { target: tour('nav-shutdown'), text: { vi: 'Tắt máy: bấm nút nguồn đỏ ({{nav.shutdown}}).' }, advanceOn: 'modalOpen:shutdown' },
      { target: null, text: { vi: 'Nút {{shutdown.confirm}} sẽ tắt máy thật. Bài này đừng bấm.' }, advanceOn: 'next' },
      { target: tour('shutdown-cancel'), text: { vi: 'Đóng cửa sổ: bấm {{shutdown.keep_selling}}.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'trouble-printer',
    group: 'problems',
    requires: null,
    title: { vi: 'Máy in không in', cs: 'Tiskárna netiskne' },
    steps: [
      { target: null, text: { vi: 'Kiểm tra máy in còn giấy và đã bật nguồn.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Hóa đơn chưa in được: bấm {{nav.history}}, chạm vào hóa đơn, bấm {{receipt.print}}.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Vẫn không in: gọi chủ.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'trouble-unsent',
    group: 'problems',
    requires: null,
    title: { vi: 'Báo “giao dịch chưa lưu”', cs: 'Hlášení o neuložených prodejích' },
    steps: [
      { target: null, text: { vi: 'Khách đã trả tiền rồi. Giao dịch đang chờ gửi lên máy chủ. Máy sẽ tự gửi.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Muốn xem: bấm vào nút đỏ có số trên thanh trên cùng. Cửa sổ {{unsent_sales.title}} sẽ mở ra.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Thấy chữ {{unsent_sales.state_rejected}}: gọi chủ, đừng xóa gì.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'trouble-card-terminal',
    group: 'problems',
    requires: null,
    title: { vi: 'Máy quẹt thẻ không trả lời', cs: 'Platební terminál neodpovídá' },
    steps: [
      { target: null, text: { vi: 'Kiểm tra máy quẹt thẻ đã bật nguồn và có kết nối.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Chỉ khi máy quẹt thẻ đã báo thu tiền: bấm {{payment.card_manual_override}}.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Máy chưa thu tiền: nhờ khách trả tiền mặt, hoặc gọi chủ.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'trouble-wrong-sale',
    group: 'problems',
    requires: null,
    title: { vi: 'Bán nhầm', cs: 'Chybný prodej' },
    steps: [
      { target: null, text: { vi: 'Chưa thanh toán: sửa giỏ hàng hoặc bấm {{cart.clear}}.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Đã thanh toán: bấm {{nav.history}}, chạm vào hóa đơn, bấm {{history.refund_short}}. Làm như bài “Khách trả hàng”.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'trouble-locked',
    group: 'problems',
    requires: 'lockScreenEnabled',
    title: { vi: 'Màn hình bị khóa', cs: 'Zamčená obrazovka' },
    steps: [
      { target: null, text: { vi: 'Nhập mã PIN rồi bấm {{lock_screen.confirm_pin}}.' }, advanceOn: 'next' },
      { target: null, text: { vi: 'Quên mã PIN: gọi chủ.' }, advanceOn: 'next' }
    ]
  },
  {
    id: 'trouble-text-size',
    group: 'problems',
    requires: null,
    title: { vi: 'Chữ nhỏ quá', cs: 'Příliš malé písmo' },
    steps: [
      { target: tour('nav-font-size'), text: { vi: 'Bấm nút {{nav.font_size_cycle}} (chữ T trên cùng) đến khi chữ dễ đọc.' }, advanceOn: 'next' }
    ]
  }
];

export const getLesson = (id) => HELP_LESSONS.find((l) => l.id === id) || null;

// Config values that apply when the setting was never saved
const CONFIG_DEFAULTS = { registerLayout: 'two_column' };

// `requires`: flag name (on = shown) or { key: exactValue } (e.g. a layout-only button)
export const isLessonAvailable = (lesson, storeConfig) => {
  const req = lesson.requires;
  if (!req) return true;
  if (typeof req === 'string') return !!storeConfig?.[req];
  return Object.entries(req).every(([key, value]) => (storeConfig?.[key] ?? CONFIG_DEFAULTS[key]) === value);
};

// Buttons that finish something real (sale, card charge, print, drawer, refund, shift close, shutdown).
// A lesson step must never point at one; help_lessons.test.jsx scans for it.
export const FINAL_CONFIRM_ANCHORS = [
  'pay-finish-print', 'pay-finish-noprint', 'pay-finish-terminal', 'refund-confirm', 'cash-submit',
  'zreport-confirm', 'shutdown-confirm', 'receipt-print', 'cart-drawer', 'nav-drawer', 'daily-summary-print'
];

export const lessonsForGroup = (groupId, storeConfig) =>
  HELP_LESSONS.filter((l) => l.group === groupId && isLessonAvailable(l, storeConfig));

const lookupVi = (path) => path.split('.').reduce((o, k) => (o ? o[k] : undefined), translations.vi);

// "{{payment.cash}}" -> “Tiền mặt”. An unknown path stays visible so the test can catch it.
export const resolveText = (text) =>
  String(text).replace(/\{\{([\w.]+)\}\}/g, (m, path) => {
    const label = lookupVi(path);
    return typeof label === 'string' ? `“${label}”` : m;
  });
