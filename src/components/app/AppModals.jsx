import React from 'react';
import PaymentModal from '../PaymentModal';
import ReceiptModal from '../ReceiptModal';
import RefundModal from '../RefundModal';
import CalendarModal from '../CalendarModal';
import DiscountModal from '../DiscountModal';
import PendingSyncModal from '../PendingSyncModal';
import UnsentSalesModal from '../UnsentSalesModal';
import ShutdownModal from '../ShutdownModal';
import LockScreenModal from '../LockScreenModal';
import ToastUndo from '../ToastUndo';
import CheckoutFlashBanner from '../CheckoutFlashBanner';
import UnknownBarcodeModal from '../UnknownBarcodeModal';
import PriceCheckModal from '../PriceCheckModal';
import CustomItemModal from '../CustomItemModal';
import ParkedCartsDrawer from '../keypad/ParkedCartsDrawer';
import CashDrawerMovementModal from '../cash/CashDrawerMovementModal';
import ZReportModal from '../cash/ZReportModal';
import WeightEntryModal from '../presets/WeightEntryModal';

// The receipt after a sale closes itself when nobody touches it
const RECEIPT_AUTO_CLOSE_MS = 20000;

export default function AppModals({
  // Weight Entry Modal (Váhové zboží)
  weightModalPreset = null,
  setWeightModalPreset = null,
  onAddToCartFromWeightModal = null,

  // Custom Item Modal (2-column mode / quick action)
  isCustomItemModalOpen = false,
  setIsCustomItemModalOpen = null,
  onAddToCartFromCustomItem = null,

  // Parked Carts Modal
  isParkedModalOpen = false,
  setIsParkedModalOpen = null,
  parkedCarts = [],
  onParkCart = null,
  onRestoreParkedCart = null,
  onDeleteParkedCart = null,
  onUpdateParkedCartNote = null,

  // Discount Modal
  isDiscountModalOpen,
  setIsDiscountModalOpen,
  cartItems,
  cartDiscountPercent,
  discountModalSelectedItem,
  onApplyCustomDiscount,

  // Payment Modal
  paymentModalMethod,
  setPaymentModalMethod,
  storeConfig,
  onPinsRecovered,
  onCompleteSale,
  onOpenCashDrawer,

  // Refund Modal
  refundTargetSale,
  setRefundTargetSale,
  onProcessRefund,

  // Calendar Modal
  isCalendarModalOpen,
  setIsCalendarModalOpen,
  salesHistory,
  onNavigateToHistory,

  // Receipt Modal
  currentReceiptData,
  setCurrentReceiptData,

  // Unsent sales (not stored on the server yet)
  showUnsentModal = false,
  unsentSales = [],
  isFlushingUnsent = false,
  onSendUnsent = null,
  onCloseUnsent = null,
  onOpenUnsent = null,
  onShutdownConfirmed = null,
  onShutdownCancelled = null,

  // Sync Modal
  showSyncModal,
  pendingSyncCount,
  isSyncingQueue,
  onSyncQueueNow,
  onSnoozeSync,

  // Shutdown Modal
  showShutdownModal,
  setShowShutdownModal,

  // Lock Screen Modal
  isAppLocked,
  onUnlockApp,

  // Unknown Barcode Quick-Add Modal
  unknownBarcode,
  onCloseUnknownBarcode,
  categories,
  itemMultiplier,
  onSaveAndAddUnknownBarcode,

  // Toast & Flash Banners
  undoToast,
  onUndoLastAction,
  onDismissUndoToast,
  flashBanner,
  onDismissFlashBanner,
  lastChange,
  onDismissLastChange,

  // Price Check Modal (Kontrola ceny / Cenovka)
  priceCheckItem,
  setPriceCheckItem,
  unknownPriceCheckBarcode,
  setUnknownPriceCheckBarcode,
  onAddToCartFromPriceCheck,
  onCreateProductFromPriceCheck,

  // Cash Drawer Movement Modal
  isCashMovementModalOpen = false,
  setIsCashMovementModalOpen = null,
  onMovementRecorded = null,

  // Z-Report Modal
  unsentSummary = null,
  isZReportModalOpen = false,
  setIsZReportModalOpen = null,
  onShiftClosed = null,
  currentShift = null
}) {
  const computedTotal = Math.round((cartItems.reduce((sum, item) => {
    const disc = item.discountPercent || 0;
    return sum + (item.price * (1 - disc / 100) * item.quantity);
  }, 0) * (1 - cartDiscountPercent / 100) + Number.EPSILON) * 100) / 100;

  return (
    <>
      {/* Price Check Modal (Kontrola ceny / Cenovka) */}
      {(priceCheckItem || unknownPriceCheckBarcode) && (
        <PriceCheckModal
          item={priceCheckItem}
          unknownBarcode={unknownPriceCheckBarcode}
          categories={categories}
          storeConfig={storeConfig}
          onAddToCart={onAddToCartFromPriceCheck}
          onCreateProduct={onCreateProductFromPriceCheck}
          onClose={() => {
            if (setPriceCheckItem) setPriceCheckItem(null);
            if (setUnknownPriceCheckBarcode) setUnknownPriceCheckBarcode(null);
          }}
        />
      )}

      {/* Custom Discount Modal */}
      <DiscountModal
        isOpen={isDiscountModalOpen}
        onClose={() => setIsDiscountModalOpen(false)}
        totalAmount={cartItems.reduce((sum, item) => {
          const disc = item.discountPercent || 0;
          return sum + (item.price * (1 - disc / 100) * item.quantity);
        }, 0)}
        cartItems={cartItems}
        selectedItem={discountModalSelectedItem}
        onApplyDiscount={onApplyCustomDiscount}
      />

      {/* Payment Modal */}
      {paymentModalMethod && (
        <PaymentModal
          method={paymentModalMethod}
          storeConfig={storeConfig}
          totalAmount={computedTotal}
          onClose={() => setPaymentModalMethod(null)}
          onCompleteSale={onCompleteSale}
          onOpenCashDrawer={onOpenCashDrawer}
        />
      )}

      {/* Refund / Storno Modal */}
      {refundTargetSale && (
        <RefundModal
          sale={refundTargetSale}
          storeConfig={storeConfig}
          onClose={() => setRefundTargetSale(null)}
          onConfirmRefund={onProcessRefund}
        />
      )}

      {/* Calendar & Shift Overview Modal */}
      {isCalendarModalOpen && (
        <CalendarModal
          salesHistory={salesHistory}
          onClose={() => setIsCalendarModalOpen(false)}
          onNavigateToHistory={onNavigateToHistory}
        />
      )}

      {/* Printable Receipt Modal */}
      {currentReceiptData && (
        <ReceiptModal
          saleData={currentReceiptData}
          storeConfig={storeConfig}
          onClose={() => setCurrentReceiptData(null)}
          onNewSale={() => setCurrentReceiptData(null)}
          autoCloseMs={RECEIPT_AUTO_CLOSE_MS}
        />
      )}

      {/* Sales the server has not accepted yet */}
      {showUnsentModal && (
        <UnsentSalesModal
          sales={unsentSales}
          isFlushing={isFlushingUnsent}
          onSend={onSendUnsent}
          onSendAll={onSendUnsent}
          onClose={onCloseUnsent}
        />
      )}

      {/* Pending Offline Sales Sync Modal */}
      {showSyncModal && pendingSyncCount > 0 && (
        <PendingSyncModal
          pendingCount={pendingSyncCount}
          isLoading={isSyncingQueue}
          onSync={onSyncQueueNow}
          onSnooze={onSnoozeSync}
        />
      )}

      {/* End-of-Shift Shutdown Modal */}
      {showShutdownModal && (
        <ShutdownModal
          pendingCount={pendingSyncCount}
          unsent={unsentSummary}
          onConfirmed={onShutdownConfirmed}
          onOpenUnsent={() => {
            setShowShutdownModal(false);
            if (onShutdownCancelled) onShutdownCancelled();
            if (onOpenUnsent) onOpenUnsent();
          }}
          onClose={() => {
            setShowShutdownModal(false);
            if (onShutdownCancelled) onShutdownCancelled();
          }}
        />
      )}

      {/* Unknown Barcode Quick-Add Modal */}
      {unknownBarcode && (
        <UnknownBarcodeModal
          scannedBarcode={unknownBarcode}
          categories={categories}
          defaultVat={storeConfig?.defaultVat}
          itemMultiplier={itemMultiplier}
          onSaveAndAdd={onSaveAndAddUnknownBarcode}
          onClose={onCloseUnknownBarcode}
        />
      )}

      {/* Cashier Lock Screen Modal Overlay */}
      {isAppLocked && (
        <LockScreenModal
          storeConfig={storeConfig}
          onUnlock={onUnlockApp}
          onRecovered={onPinsRecovered}
        />
      )}

      {/* Toast Undo Notification Overlay */}
      <ToastUndo
        undoToast={paymentModalMethod ? null : undoToast}
        onUndo={onUndoLastAction}
        onDismiss={onDismissUndoToast}
      />

      {/* Visual Scan & Checkout Flash Banner */}
      <CheckoutFlashBanner
        flashBanner={flashBanner}
        onDismiss={onDismissFlashBanner}
        change={lastChange}
        onDismissChange={onDismissLastChange}
      />

      {/* Custom Item Modal (2-column layout or toolbar trigger) */}
      {isCustomItemModalOpen && (
        <CustomItemModal
          isOpen={isCustomItemModalOpen}
          onClose={() => {
            if (setIsCustomItemModalOpen) setIsCustomItemModalOpen(false);
          }}
          onAddToCart={(item) => {
            if (onAddToCartFromCustomItem) onAddToCartFromCustomItem(item);
            if (setIsCustomItemModalOpen) setIsCustomItemModalOpen(false);
          }}
          defaultVat={storeConfig?.defaultVat}
          initialMultiplier={itemMultiplier}
          autoOpenTouchKeyboard={storeConfig?.autoOpenTouchKeyboard}
          storeConfig={storeConfig}
        />
      )}

      {/* Standalone Parked Carts Modal Dialog */}
      {isParkedModalOpen && (
        <ParkedCartsDrawer
          modalOnly={true}
          isOpen={isParkedModalOpen}
          onOpenChange={setIsParkedModalOpen}
          parkedCarts={parkedCarts}
          onParkCart={onParkCart}
          onRestoreParkedCart={onRestoreParkedCart}
          onDeleteParkedCart={onDeleteParkedCart}
          onUpdateParkedCartNote={onUpdateParkedCartNote}
        />
      )}

      {/* Cash Drawer Movement Modal (Vklad / Výběr) */}
      {isCashMovementModalOpen && (
        <CashDrawerMovementModal
          isOpen={isCashMovementModalOpen}
          onClose={() => {
            if (setIsCashMovementModalOpen) setIsCashMovementModalOpen(false);
          }}
          onMovementRecorded={(res) => {
            if (onMovementRecorded) onMovementRecorded(res);
          }}
          currentShift={currentShift}
          storeConfig={storeConfig}
        />
      )}

      {/* Z-Report Modal (Denní Z-Uzávěrka) */}
      {isZReportModalOpen && (
        <ZReportModal
          isOpen={isZReportModalOpen}
          onClose={() => {
            if (setIsZReportModalOpen) setIsZReportModalOpen(false);
          }}
          onShiftClosed={(res) => {
            if (onShiftClosed) onShiftClosed(res);
          }}
          storeConfig={storeConfig}
          unsent={unsentSummary}
        />
      )}

      {/* Weight Entry Modal (Váhové zboží) */}
      {weightModalPreset && (
        <WeightEntryModal
          isOpen={!!weightModalPreset}
          preset={weightModalPreset}
          onClose={() => {
            if (setWeightModalPreset) setWeightModalPreset(null);
          }}
          onAddToCart={(item) => {
            if (onAddToCartFromWeightModal) {
              onAddToCartFromWeightModal(item);
            }
            if (setWeightModalPreset) setWeightModalPreset(null);
          }}
        />
      )}
    </>
  );
}
