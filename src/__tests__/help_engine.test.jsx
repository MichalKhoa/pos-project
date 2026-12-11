import React, { useState } from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, act, within } from '@testing-library/react';
import { isKeyboardOwned } from '../utils/keyboardOwner';
import HelpProvider from '../components/help/HelpProvider';
import HelpButton from '../components/help/HelpButton';
import { useHelp, useHelpSignals } from '../hooks/useHelp';
import { placeCard } from '../components/help/placeCard';
import { logHelpQuestion, updateHelpQuestion } from '../api/posApi';

vi.mock('../api/posApi', () => ({
  logHelpQuestion: vi.fn(() => Promise.resolve(7)),
  updateHelpQuestion: vi.fn(() => Promise.resolve())
}));

// Fake register: one tile, a pay button, and the signals App would send.
let api;
function Register({ storeConfig = {} }) {
  const [cartItems, setCart] = useState([]);
  const [modal, setModal] = useState(null);
  const [activeTab, setActiveTab] = useState('register');
  const help = useHelp();
  api = { help, setCart, setModal, setActiveTab };
  useHelpSignals({ activeTab, setActiveTab, cartItems, modal, storeConfig });
  return (
    <div>
      <HelpButton />
      <button data-tour="preset-tile" onClick={() => setCart([{ id: 1, quantity: cartItems.length + 1 }])}>tile</button>
      <button data-tour="pay-cash" onClick={() => setModal('payment')}>pay</button>
    </div>
  );
}

const mount = (props) => render(<HelpProvider><Register {...props} /></HelpProvider>);
const text = () => screen.getByTestId('help-coach').textContent;

beforeEach(() => {
  // jsdom has no layout: give every element a box so targets count as "on screen"
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(() => ({
    top: 100, left: 100, width: 80, height: 40, right: 180, bottom: 140, x: 100, y: 100, toJSON() {}
  }));
});

afterEach(() => vi.restoreAllMocks());

describe('help engine', () => {
  it('advances when the cart changes, not before', () => {
    mount();
    act(() => { api.help.startLesson('sell-from-tile'); });
    expect(text()).toContain('Chạm vào món hàng khách mua.');
    fireEvent.click(screen.getByText('tile'));
    expect(text()).toContain('thêm một lần');
    fireEvent.click(screen.getByText('tile'));
    expect(text()).toContain('Tiền mặt');
  });

  it('advances on a modal opening and ends with a Xong step', () => {
    mount();
    act(() => { api.help.startLesson('sell-from-tile'); });
    fireEvent.click(screen.getByText('tile'));
    fireEvent.click(screen.getByText('tile'));
    fireEvent.click(screen.getByText('pay'));
    expect(text()).toContain('chưa thanh toán thật');
    fireEvent.click(screen.getByText('Xong'));
    expect(screen.queryByTestId('help-coach')).toBeNull();
  });

  it('skips a step that is already true (cart not empty)', () => {
    mount();
    fireEvent.click(screen.getByText('tile'));
    act(() => { api.help.startLesson('fix-cart'); });
    expect(text()).toContain('dấu +'); // skipped "cart is empty" step
  });

  it('missing target shows the sentence in a centred card with Tiếp, and never blocks', () => {
    mount();
    act(() => { api.help.startLesson('fix-cart'); }); // cart-qty-plus is not in this fake register
    fireEvent.click(screen.getByText('tile'));
    expect(text()).toContain('dấu +');
    const card = screen.getByRole('status');
    expect(card.className).toContain('side-center');
    expect(screen.getByTestId('help-coach').querySelector('.help-hole')).toBeNull();
    fireEvent.click(screen.getByText('Tiếp'));
    expect(text()).toContain('dấu −');
  });

  it('Dừng stops the lesson', () => {
    mount();
    act(() => { api.help.startLesson('sell-from-tile'); });
    fireEvent.click(screen.getByText('Dừng'));
    expect(screen.queryByTestId('help-coach')).toBeNull();
  });

  it('currentContext reports tab, modal and lesson', () => {
    mount();
    act(() => { api.help.startLesson('sell-from-tile'); });
    fireEvent.click(screen.getByText('pay'));
    expect(api.help.currentContext()).toEqual({ activeTab: 'register', modal: 'payment', lessonId: 'sell-from-tile', stepIndex: 0 });
  });

  it('leaving the register tab ends the lesson', () => {
    mount();
    act(() => { api.help.startLesson('sell-from-tile'); });
    act(() => { api.setActiveTab('history'); });
    expect(screen.queryByTestId('help-coach')).toBeNull();
  });

  it('starting a lesson from another tab switches to the lesson tab and keeps it running', () => {
    mount();
    act(() => { api.setActiveTab('history'); });
    act(() => { api.help.startLesson('sell-from-tile'); });
    expect(api.help.currentContext().activeTab).toBe('register');
    expect(text()).toContain('Chạm vào món hàng khách mua.');
  });

  it('the overlay never takes touches; only the card does', () => {
    mount();
    act(() => { api.help.startLesson('sell-from-tile'); });
    // css is not loaded in jsdom, so check the class contract the stylesheet relies on
    expect(screen.getByTestId('help-coach').className).toBe('help-layer');
  });

  it('drawer lists lessons and starts one', () => {
    mount();
    fireEvent.click(screen.getByTestId('help-button'));
    expect(screen.getByText('Bán hàng')).toBeInTheDocument();
    expect(screen.getByText('Cuối ngày')).toBeInTheDocument();
    expect(screen.queryByText('Ngăn kéo tiền: thu chi')).toBeNull(); // 3-column only, hidden with the default layout
    fireEvent.click(screen.getByText('Bán một món hàng'));
    expect(screen.queryByTestId('help-drawer')).toBeNull();
    expect(text()).toContain('Chạm vào món hàng khách mua.');
  });

  it('drawer search: a strong match starts its lesson on Enter', () => {
    mount();
    fireEvent.click(screen.getByTestId('help-button'));
    const box = screen.getByTestId('help-search');
    fireEvent.change(box, { target: { value: 'tam giu don' } });
    expect(screen.getByTestId('help-results')).toBeInTheDocument();
    fireEvent.submit(box.closest('form'));
    expect(screen.queryByTestId('help-drawer')).toBeNull();
    expect(api.help.currentContext().lessonId).toBe('park-cart');
  });

  it('drawer search: a vague question shows choices and starts nothing on Enter', () => {
    mount();
    fireEvent.click(screen.getByTestId('help-button'));
    const box = screen.getByTestId('help-search');
    fireEvent.change(box, { target: { value: 'hóa đơn' } });
    fireEvent.submit(box.closest('form'));
    expect(screen.getByTestId('help-drawer')).toBeInTheDocument();
    expect(api.help.currentContext().lessonId).toBeNull();
    fireEvent.click(within(screen.getByTestId('help-results')).getByText('In lại hóa đơn cũ'));
    expect(api.help.currentContext().lessonId).toBe('receipt-reprint');
  });

  it('drawer search: an unknown question says so and keeps the lesson list', () => {
    mount();
    fireEvent.click(screen.getByTestId('help-button'));
    fireEvent.change(screen.getByTestId('help-search'), { target: { value: 'xin chào' } });
    expect(screen.getByTestId('help-not-found')).toBeInTheDocument();
    expect(screen.getByText('Bán hàng')).toBeInTheDocument();
  });

  it('drawer search takes the keyboard away from the register shortcuts while open', () => {
    mount();
    fireEvent.click(screen.getByTestId('help-button'));
    expect(isKeyboardOwned()).toBe(true);
    fireEvent.click(screen.getByText('Đóng'));
    expect(isKeyboardOwned()).toBe(false);
  });

  it('drawer log: Enter on a strong match logs local_direct with the screen', () => {
    vi.clearAllMocks();
    mount();
    fireEvent.click(screen.getByTestId('help-button'));
    const box = screen.getByTestId('help-search');
    fireEvent.change(box, { target: { value: 'Tạm giữ đơn' } });
    fireEvent.submit(box.closest('form'));
    expect(logHelpQuestion).toHaveBeenCalledTimes(1);
    expect(logHelpQuestion).toHaveBeenCalledWith(expect.objectContaining({
      text: 'Tạm giữ đơn', norm_text: 'tam giu don', outcome: 'local_direct', lesson_id: 'park-cart', screen: 'register'
    }));
  });

  it('drawer log: choices are logged once, and a tap updates that row', async () => {
    vi.clearAllMocks();
    mount();
    fireEvent.click(screen.getByTestId('help-button'));
    const box = screen.getByTestId('help-search');
    fireEvent.change(box, { target: { value: 'hóa đơn' } });
    fireEvent.submit(box.closest('form'));
    fireEvent.submit(box.closest('form'));
    expect(logHelpQuestion).toHaveBeenCalledTimes(1);
    expect(logHelpQuestion.mock.calls[0][0].outcome).toBe('local_shown');
    await act(async () => { fireEvent.click(within(screen.getByTestId('help-results')).getByText('In lại hóa đơn cũ')); });
    expect(updateHelpQuestion).toHaveBeenCalledWith(7, { outcome: 'local_picked', lesson_id: 'receipt-reprint' });
  });

  it('drawer log: an unknown question logs no_match; picking from the plain list logs nothing', () => {
    vi.clearAllMocks();
    mount();
    fireEvent.click(screen.getByTestId('help-button'));
    const box = screen.getByTestId('help-search');
    fireEvent.change(box, { target: { value: 'xin chào' } });
    fireEvent.submit(box.closest('form'));
    expect(logHelpQuestion.mock.calls[0][0].outcome).toBe('no_match');
    vi.clearAllMocks();
    fireEvent.change(box, { target: { value: '' } });
    fireEvent.click(screen.getByText('Bán một món hàng'));
    expect(logHelpQuestion).not.toHaveBeenCalled();
  });

  it('startLesson returns false for an unknown lesson', () => {
    mount();
    expect(api.help.startLesson('nope')).toBe(false);
  });
});

describe('placeCard', () => {
  const vp = { width: 1000, height: 800 };
  const card = { width: 300, height: 120 };
  it('sits below when it fits, above when not', () => {
    expect(placeCard({ top: 100, bottom: 140, left: 400, right: 500, width: 100, height: 40 }, card, vp).side).toBe('below');
    expect(placeCard({ top: 650, bottom: 690, left: 400, right: 500, width: 100, height: 40 }, card, vp).side).toBe('above');
  });
  it('centres with no target', () => {
    expect(placeCard(null, card, vp).side).toBe('center');
  });
});
