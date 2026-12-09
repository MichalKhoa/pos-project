import React from 'react';
import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent, act } from '@testing-library/react';
import { StoreConfigProvider, useStoreConfig, clampPercent, TEXT_SCALE_RANGE } from '../context/StoreConfigContext.jsx';

function Probe() {
  const { textScale, setTextScale, screenZoom, setScreenZoom } = useStoreConfig();
  return (
    <>
      <button onClick={() => setTextScale(133)}>text:{textScale}</button>
      <button onClick={() => setScreenZoom(500)}>zoom:{screenZoom}</button>
    </>
  );
}

const html = document.documentElement;

describe('screen size calibration', () => {
  beforeEach(() => {
    localStorage.clear();
    html.style.removeProperty('--text-scale');
    html.style.zoom = '';
    window.location.hash = '';
  });

  it('clamps to the range and rounds to the step', () => {
    expect(clampPercent(133, TEXT_SCALE_RANGE)).toBe(135);
    expect(clampPercent(10, TEXT_SCALE_RANGE)).toBe(70);
    expect(clampPercent(999, TEXT_SCALE_RANGE)).toBe(160);
    expect(clampPercent('abc', TEXT_SCALE_RANGE)).toBe(100);
  });

  it('applies and keeps the text scale and zoom', () => {
    const { unmount } = render(<StoreConfigProvider><Probe /></StoreConfigProvider>);
    expect(screen.getByText('text:100')).toBeTruthy();
    fireEvent.click(screen.getByText('text:100'));
    fireEvent.click(screen.getByText('zoom:100'));
    expect(html.style.getPropertyValue('--text-scale')).toBe('1.35');
    expect(html.style.zoom).toBe('1.5');
    unmount();
    render(<StoreConfigProvider><Probe /></StoreConfigProvider>);
    expect(screen.getByText('text:135')).toBeTruthy();
    expect(screen.getByText('zoom:150')).toBeTruthy();
  });

  it('drops the scale when the same window switches to the customer display', () => {
    localStorage.setItem('voltflow_text_scale', '150');
    localStorage.setItem('voltflow_screen_zoom', '120');
    render(<StoreConfigProvider><Probe /></StoreConfigProvider>);
    expect(html.style.getPropertyValue('--text-scale')).toBe('1.5');
    act(() => {
      window.location.hash = '#/customer-display';
      window.dispatchEvent(new HashChangeEvent('hashchange'));
    });
    expect(html.style.getPropertyValue('--text-scale')).toBe('');
    expect(html.style.zoom).toBe('');
  });

  it('leaves the customer display at its own size', () => {
    localStorage.setItem('voltflow_text_scale', '150');
    window.location.hash = '#/customer-display';
    render(<StoreConfigProvider><Probe /></StoreConfigProvider>);
    expect(html.style.getPropertyValue('--text-scale')).toBe('');
  });
});
