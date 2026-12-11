import React, { useMemo, useRef, useState } from 'react';
import { HELP_GROUPS, lessonsForGroup, getLesson } from '../../data/helpLessons.js';
import { makeSearcher, normalize } from '../../utils/helpSearch.js';
import { logHelpQuestion, updateHelpQuestion } from '../../api/posApi.js';
import { useOwnKeyboard } from '../../utils/keyboardOwner.js';
import { HELP_LABELS } from './helpLabels.js';
import './help.css';

/** Lesson list by group. A group with no lesson to show stays hidden. */
export default function HelpDrawer({ storeConfig, onPick, onClose, getContext }) {
  // The drawer is mounted only while open; typing here must not reach the register shortcuts
  useOwnKeyboard(true);
  const [query, setQuery] = useState('');
  const ask = useMemo(() => makeSearcher(storeConfig), [storeConfig]);
  const result = query.trim() ? ask(query) : null;
  // One log row per question: the row made on Enter (or on the first tap) is the one a later tap updates
  const logged = useRef({ norm: '', id: null });
  const screenName = () => {
    const c = getContext?.();
    return c ? (c.modal ? `${c.activeTab}:${c.modal}` : c.activeTab) : null;
  };
  const logQuestion = (outcome, lessonId) => {
    const norm = normalize(query);
    if (!result || !norm) return;
    const fields = { text: query, norm_text: norm, screen: screenName(), local_score: result.score, local_gap: result.gap };
    logged.current = { norm, id: logHelpQuestion({ ...fields, outcome, lesson_id: lessonId }) };
  };
  const submit = (e) => {
    e.preventDefault();
    if (!result) return;
    if (result.decision === 'direct') {
      logQuestion('local_direct', result.top);
      onPick(result.top);
    } else if (logged.current.norm !== normalize(query)) {
      logQuestion(result.decision === 'none' ? 'no_match' : 'local_shown', null);
    }
  };
  const pickResult = (id) => {
    const norm = normalize(query);
    if (logged.current.norm === norm && logged.current.id) {
      // the row may still be saving; wait for its id, then mark the pick
      Promise.resolve(logged.current.id).then((rowId) => rowId && updateHelpQuestion(rowId, { outcome: 'local_picked', lesson_id: id }));
    } else {
      logQuestion('local_picked', id);
    }
    onPick(id);
  };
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
        <form className="help-search" onSubmit={submit} role="search">
          <input
            type="text" className="help-search-input" data-testid="help-search"
            value={query} onChange={(e) => setQuery(e.target.value)}
            placeholder={HELP_LABELS.searchPlaceholder} aria-label={HELP_LABELS.searchLabel}
            maxLength={200} autoComplete="off" enterKeyHint="search"
          />
          <button type="submit" className="help-btn help-btn-next">{HELP_LABELS.searchButton}</button>
        </form>
        {result && result.candidates.length > 0 && (
          <section className="help-results" data-testid="help-results">
            <h3>{HELP_LABELS.didYouMean}</h3>
            {result.candidates.map((id) => (
              <button key={id} type="button" className="help-lesson-btn help-result-btn" onClick={() => pickResult(id)}>
                {getLesson(id).title.vi}
              </button>
            ))}
          </section>
        )}
        {result && result.candidates.length === 0 && (
          <p className="help-not-found" data-testid="help-not-found">{HELP_LABELS.notFound}</p>
        )}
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
