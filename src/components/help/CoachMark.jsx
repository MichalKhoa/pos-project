import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { HELP_LABELS } from './helpLabels.js';
import { placeCard } from './placeCard.js';
import { resolveText } from '../../data/helpLessons.js';
import './help.css';

const toList = (target) => (Array.isArray(target) ? target : target ? [target] : []);

// First selector that is on screen with a size
function findTarget(target) {
  for (const sel of toList(target)) {
    const el = document.querySelector(sel);
    if (!el) continue;
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0) return { el, rect: r };
  }
  return null;
}

// Full-screen dim with a rectangular hole (even-odd), so the target stays bright
const holePath = (r) => {
  const x = Math.max(0, r.left - 6);
  const y = Math.max(0, r.top - 6);
  return `path(evenodd, 'M0 0H${window.innerWidth}V${window.innerHeight}H0Z M${x} ${y}h${r.width + 12}v${r.height + 12}h-${r.width + 12}Z')`;
};

/**
 * Dim layer with a hole over the target, one sentence, an arrow and a stop button.
 * The layer itself ignores touches (pointer-events: none), so the register stays usable.
 * Missing target: the sentence shows in a centred card, with "Tiếp" so nobody gets stuck.
 */
export default function CoachMark({ step, index, total, onNext, onStop }) {
  const [rect, setRect] = useState(null);
  const [pos, setPos] = useState({ top: 0, left: 0, side: 'center' });
  const cardRef = useRef(null);

  // Bring a target that sits behind a scroll edge into view, once per step
  useEffect(() => {
    findTarget(step.target)?.el.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
  }, [step]);

  // Follow the target: layout changes, scrolling, modals opening
  useEffect(() => {
    const update = () => {
      const found = findTarget(step.target);
      const next = found ? found.rect : null;
      setRect((prev) => (prev && next && prev.top === next.top && prev.left === next.left && prev.width === next.width && prev.height === next.height) || (!prev && !next) ? prev : next);
    };
    update();
    const timer = setInterval(update, 250);
    window.addEventListener('resize', update);
    window.addEventListener('scroll', update, true);
    return () => {
      clearInterval(timer);
      window.removeEventListener('resize', update);
      window.removeEventListener('scroll', update, true);
    };
  }, [step]);

  useLayoutEffect(() => {
    const card = cardRef.current;
    if (!card) return;
    setPos(placeCard(
      rect,
      { width: card.offsetWidth, height: card.offsetHeight },
      { width: window.innerWidth, height: window.innerHeight }
    ));
  }, [rect, step]);

  const needsNext = step.advanceOn === 'next' || !rect;
  const isLast = index + 1 >= total;
  const text = resolveText(step.text.vi);

  return (
    <div className="help-layer" data-testid="help-coach">
      {rect ? (
        <>
          <div className="help-dim" style={{ clipPath: holePath(rect) }} />
          <div
            className="help-hole"
            style={{ top: rect.top - 6, left: rect.left - 6, width: rect.width + 12, height: rect.height + 12 }}
          />
        </>
      ) : (
        <div className="help-dim" />
      )}
      <div
        ref={cardRef}
        className={`help-card side-${pos.side}`}
        role="status"
        style={{ top: pos.top, left: pos.left }}
      >
        {pos.side !== 'center' && <span className="help-arrow" aria-hidden="true" />}
        <div className="help-step-count">{index + 1}/{total}</div>
        <p className="help-text">{text}</p>
        <div className="help-actions">
          <button type="button" className="help-btn help-btn-stop" onClick={onStop}>{HELP_LABELS.stop}</button>
          {needsNext && (
            <button type="button" className="help-btn help-btn-next" onClick={onNext}>
              {isLast ? HELP_LABELS.done : HELP_LABELS.next}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
