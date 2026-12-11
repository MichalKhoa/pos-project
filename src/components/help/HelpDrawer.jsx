import React from 'react';
import { HELP_GROUPS, lessonsForGroup } from '../../data/helpLessons.js';
import { HELP_LABELS } from './helpLabels.js';
import './help.css';

/** Lesson list by group. A group with no lesson to show stays hidden. */
export default function HelpDrawer({ storeConfig, onPick, onClose }) {
  const groups = HELP_GROUPS
    .map((g) => ({ ...g, lessons: lessonsForGroup(g.id, storeConfig) }))
    .filter((g) => g.lessons.length > 0);

  return (
    <div className="help-drawer-backdrop" onClick={onClose}>
      <aside className="help-drawer" role="dialog" aria-label={HELP_LABELS.drawerTitle} data-testid="help-drawer" onClick={(e) => e.stopPropagation()}>
        <header className="help-drawer-head">
          <h2>{HELP_LABELS.drawerTitle}</h2>
          <button type="button" className="help-btn help-btn-stop" onClick={onClose}>{HELP_LABELS.close}</button>
        </header>
        <p className="help-drawer-hint">{HELP_LABELS.drawerHint}</p>
        {groups.map((g) => (
          <section key={g.id} className="help-group">
            <h3>{g.label}</h3>
            {g.lessons.map((l) => (
              <button key={l.id} type="button" className="help-lesson-btn" onClick={() => onPick(l.id)}>
                {l.title.vi}
              </button>
            ))}
          </section>
        ))}
      </aside>
    </div>
  );
}
