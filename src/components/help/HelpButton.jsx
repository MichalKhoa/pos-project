import React from 'react';
import { useHelp } from '../../hooks/useHelp.js';
import { HELP_LABELS } from './helpLabels.js';
import './help.css';

/** Big "?" in the navbar. Hidden when no HelpProvider is mounted. */
export default function HelpButton() {
  const { enabled, openDrawer } = useHelp();
  if (!enabled) return null;
  return (
    <button
      type="button"
      className="help-fab"
      onClick={openDrawer}
      title={HELP_LABELS.buttonTitle}
      aria-label={HELP_LABELS.buttonTitle}
      data-testid="help-button"
    >
      {HELP_LABELS.button}
    </button>
  );
}
