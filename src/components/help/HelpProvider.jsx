import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { HelpContext, isStepDone, shouldSkipStep } from '../../hooks/useHelp.js';
import { getLesson, isLessonAvailable } from '../../data/helpLessons.js';
import HelpDrawer from './HelpDrawer.jsx';
import CoachMark from './CoachMark.jsx';

const NO_SIGNALS = { activeTab: null, setActiveTab: null, cartSig: '', cartCount: 0, modal: null, storeConfig: null };

/**
 * Runs the lessons. App reports state through useHelpSignals; a step advances when the
 * real event it waits for happens. The AI helper later calls startLesson / currentContext.
 */
export default function HelpProvider({ children }) {
  const [signals, setSignals] = useState(NO_SIGNALS);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [run, setRun] = useState(null); // { lessonId, index, baseSig }
  const signalsRef = useRef(signals);
  signalsRef.current = signals;
  const runRef = useRef(run);
  runRef.current = run;

  const report = useCallback((next) => setSignals(next), []);
  const openDrawer = useCallback(() => setDrawerOpen(true), []);
  const closeDrawer = useCallback(() => setDrawerOpen(false), []);
  const stopLesson = useCallback(() => setRun(null), []);

  const startLesson = useCallback((id) => {
    const lesson = getLesson(id);
    const sig = signalsRef.current;
    if (!lesson || !isLessonAvailable(lesson, sig.storeConfig)) return false;
    setDrawerOpen(false);
    if (lesson.tab && sig.activeTab !== lesson.tab && sig.setActiveTab) sig.setActiveTab(lesson.tab);
    setRun({ lessonId: id, index: 0, baseSig: sig.cartSig });
    return true;
  }, []);

  // `from` guards against a double call skipping two steps
  const goNext = useCallback((from) => {
    setRun((r) => {
      if (!r || (from !== undefined && r.index !== from)) return r;
      const lesson = getLesson(r.lessonId);
      if (!lesson || r.index + 1 >= lesson.steps.length) return null;
      return { ...r, index: r.index + 1, baseSig: signalsRef.current.cartSig };
    });
  }, []);

  const currentContext = useCallback(() => ({
    activeTab: signalsRef.current.activeTab,
    modal: signalsRef.current.modal,
    lessonId: runRef.current?.lessonId ?? null,
    stepIndex: runRef.current?.index ?? null
  }), []);

  const lesson = run ? getLesson(run.lessonId) : null;
  const step = lesson ? lesson.steps[run.index] : null;

  // Advance on real events; skip steps that are already satisfied
  useEffect(() => {
    if (!step) return;
    if (shouldSkipStep(step, signals) || isStepDone(step, run.baseSig, signals)) goNext(run.index);
  }, [step, run, signals, goNext]);

  // Switching to another tab during a lesson ends it. Only a change counts, so starting a
  // lesson from another tab (startLesson switches to the lesson's tab) is not mistaken for leaving.
  const prevTabRef = useRef(null);
  useEffect(() => {
    const prev = prevTabRef.current;
    prevTabRef.current = signals.activeTab;
    if (lesson?.tab && prev && signals.activeTab !== prev && signals.activeTab !== lesson.tab) setRun(null);
  }, [lesson, signals.activeTab]);

  const value = useMemo(() => ({
    enabled: true,
    active: !!run,
    isDrawerOpen: drawerOpen,
    startLesson, stopLesson, currentContext, openDrawer, closeDrawer, report
  }), [run, drawerOpen, startLesson, stopLesson, currentContext, openDrawer, closeDrawer, report]);

  return (
    <HelpContext.Provider value={value}>
      {children}
      {drawerOpen && <HelpDrawer storeConfig={signals.storeConfig} onPick={startLesson} onClose={closeDrawer} getContext={currentContext} />}
      {step && <CoachMark step={step} index={run.index} total={lesson.steps.length} onNext={() => goNext(run.index)} onStop={stopLesson} />}
    </HelpContext.Provider>
  );
}
