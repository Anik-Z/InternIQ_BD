'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent as ReactKeyboardEvent } from 'react';
import {
  ArrowLeft, BookOpen, Check, CheckCircle2, ChevronDown, CircleHelp, Code2,
  Filter, Lightbulb, Play, RotateCcw, Search, Send, Terminal, XCircle,
} from 'lucide-react';
import {
  CODING_LAB_PROBLEMS, starterCode, type PracticeLanguage, type PracticeProblem,
} from './codingLabProblems';

type Props = { userId: string; notify: (message: string) => void; onBack: () => void };
type WorkerRecord = { worker: Worker; url: string };
type TestOutcome = {
  args: unknown[];
  expected: unknown;
  actual?: unknown;
  passed: boolean;
  error?: string;
};
type RunResult = { outcomes: TestOutcome[]; submitted: boolean };
type WorkerMessage = { id: number; ready?: boolean; actuals?: unknown[]; error?: string };

const JS_WORKER_SOURCE = [
  'self.onmessage = (event) => {',
  '  const { id, code, functionName, cases } = event.data;',
  '  try {',
  '    const getFunction = new Function(code + "\\nreturn typeof " + functionName + " === \\"function\\" ? " + functionName + " : null;");',
  '    const solution = getFunction();',
  '    if (typeof solution !== "function") throw new Error("Define the requested function: " + functionName);',
  '    const actuals = cases.map((test) => solution(...test.args));',
  '    self.postMessage({ id, actuals });',
  '  } catch (error) {',
  '    self.postMessage({ id, error: error && error.message ? error.message : String(error) });',
  '  }',
  '};',
].join('\n');

const PY_WORKER_SOURCE = [
  'let pyodidePromise;',
  'self.onmessage = async (event) => {',
  '  const { id, code, functionName, cases } = event.data;',
  '  try {',
  '    const { loadPyodide } = await import("https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs");',
  '    if (!pyodidePromise) pyodidePromise = loadPyodide();',
  '    const pyodide = await pyodidePromise;',
  '    self.postMessage({ id, ready: true });',
  '    pyodide.globals.set("_lab_source", code);',
  '    pyodide.globals.set("_lab_function_name", functionName);',
  '    pyodide.globals.set("_lab_cases_json", JSON.stringify(cases));',
  '    const result = await pyodide.runPythonAsync(',
  '      "import json as _json\\n" +',
  '      "_namespace = {\\\"__name__\\\": \\\"__main__\\\"}\\n" +',
  '      "exec(_lab_source, _namespace, _namespace)\\n" +',
  '      "_solution = _namespace.get(_lab_function_name)\\n" +',
  '      "if not callable(_solution): raise NameError(\\\"Define the requested function: \\\" + _lab_function_name)\\n" +',
  '      "_cases = _json.loads(_lab_cases_json)\\n" +',
  '      "_json.dumps([_solution(*case[\\\"args\\\"]) for case in _cases])"',
  '    );',
  '    self.postMessage({ id, actuals: JSON.parse(result) });',
  '  } catch (error) {',
  '    self.postMessage({ id, error: error && error.message ? error.message : String(error) });',
  '  }',
  '};',
].join('\n');

function stableStringify(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(stableStringify).join(',')}]`;
  if (value && typeof value === 'object') {
    const record = value as Record<string, unknown>;
    return `{${Object.keys(record).sort().map((key) => `${JSON.stringify(key)}:${stableStringify(record[key])}`).join(',')}}`;
  }
  return JSON.stringify(value) ?? String(value);
}

function formatValue(value: unknown): string {
  if (value === undefined) return 'undefined';
  return JSON.stringify(value, null, 2) ?? String(value);
}

function getErrorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

export default function CodingLab({ userId, notify, onBack }: Props) {
  const [selectedId, setSelectedId] = useState(CODING_LAB_PROBLEMS[0].id);
  const [language, setLanguage] = useState<PracticeLanguage>('JavaScript');
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [solvedIds, setSolvedIds] = useState<string[]>([]);
  const [storageReady, setStorageReady] = useState(false);
  const [search, setSearch] = useState('');
  const [topicFilter, setTopicFilter] = useState('All topics');
  const [difficultyFilter, setDifficultyFilter] = useState('All levels');
  const [statusFilter, setStatusFilter] = useState('All problems');
  const [showHint, setShowHint] = useState(false);
  const [busy, setBusy] = useState<'run' | 'submit' | ''>('');
  const [result, setResult] = useState<RunResult | null>(null);
  const [runtimeError, setRuntimeError] = useState('');
  const editorRef = useRef<HTMLTextAreaElement>(null);
  const workersRef = useRef<Partial<Record<PracticeLanguage, WorkerRecord>>>({});
  const runIdRef = useRef(0);
  const userStorageKey = `interniq:coding-lab:v1:${encodeURIComponent(userId)}`;

  const selectedProblem = CODING_LAB_PROBLEMS.find((problem) => problem.id === selectedId) || CODING_LAB_PROBLEMS[0];
  const draftKey = `${selectedProblem.id}:${language}`;
  const code = drafts[draftKey] ?? starterCode(selectedProblem, language);
  const topics = useMemo(() => ['All topics', ...Array.from(new Set(CODING_LAB_PROBLEMS.map((problem) => problem.topic)))], []);
  const filteredProblems = useMemo(() => {
    const normalizedSearch = search.trim().toLowerCase();
    return CODING_LAB_PROBLEMS.filter((problem) => {
      if (topicFilter !== 'All topics' && problem.topic !== topicFilter) return false;
      if (difficultyFilter !== 'All levels' && problem.difficulty !== difficultyFilter) return false;
      if (statusFilter === 'Solved' && !solvedIds.includes(problem.id)) return false;
      if (statusFilter === 'Unsolved' && solvedIds.includes(problem.id)) return false;
      return !normalizedSearch || `${problem.title} ${problem.topic}`.toLowerCase().includes(normalizedSearch);
    });
  }, [difficultyFilter, search, solvedIds, statusFilter, topicFilter]);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(userStorageKey);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (parsed && typeof parsed === 'object') {
          if (parsed.drafts && typeof parsed.drafts === 'object') setDrafts(parsed.drafts);
          if (Array.isArray(parsed.solvedIds)) setSolvedIds(parsed.solvedIds.filter((id: unknown) => typeof id === 'string'));
          if (CODING_LAB_PROBLEMS.some((problem) => problem.id === parsed.selectedId)) setSelectedId(parsed.selectedId);
          if (parsed.language === 'Python' || parsed.language === 'JavaScript') setLanguage(parsed.language);
        }
      }
    } catch (error) {
      notify(`Could not restore coding lab progress: ${getErrorMessage(error)}`);
    } finally {
      setStorageReady(true);
    }
  }, [notify, userStorageKey]);

  useEffect(() => {
    if (!storageReady) return;
    try {
      localStorage.setItem(userStorageKey, JSON.stringify({ drafts, solvedIds, selectedId, language }));
    } catch (error) {
      notify(`Could not save coding lab progress: ${getErrorMessage(error)}`);
    }
  }, [drafts, language, selectedId, solvedIds, storageReady, userStorageKey, notify]);

  useEffect(() => () => {
    Object.values(workersRef.current).forEach((record) => {
      if (!record) return;
      record.worker.terminate();
      URL.revokeObjectURL(record.url);
    });
  }, []);

  const getWorker = (runnerLanguage: PracticeLanguage): WorkerRecord => {
    const existing = workersRef.current[runnerLanguage];
    if (existing) return existing;
    const source = runnerLanguage === 'Python' ? PY_WORKER_SOURCE : JS_WORKER_SOURCE;
    const url = URL.createObjectURL(new Blob([source], { type: 'text/javascript' }));
    const worker = new Worker(url, { type: runnerLanguage === 'Python' ? 'module' : 'classic' });
    const record = { worker, url };
    workersRef.current[runnerLanguage] = record;
    return record;
  };

  const terminateWorker = (runnerLanguage: PracticeLanguage) => {
    const record = workersRef.current[runnerLanguage];
    if (!record) return;
    record.worker.terminate();
    URL.revokeObjectURL(record.url);
    delete workersRef.current[runnerLanguage];
  };

  const execute = async (
    runnerLanguage: PracticeLanguage,
    problem: PracticeProblem,
    source: string,
    cases: PracticeProblem['tests'],
  ): Promise<unknown[]> => {
    const record = getWorker(runnerLanguage);
    const id = ++runIdRef.current;
    return new Promise((resolve, reject) => {
      let timeoutId = 0;
      let finished = false;
      const finish = (callback: () => void) => {
        if (finished) return;
        finished = true;
        window.clearTimeout(timeoutId);
        record.worker.removeEventListener('message', onMessage);
        record.worker.removeEventListener('error', onError);
        callback();
      };
      const startTimeout = (duration: number, message: string) => {
        window.clearTimeout(timeoutId);
        timeoutId = window.setTimeout(() => {
          finish(() => {
            terminateWorker(runnerLanguage);
            reject(new Error(message));
          });
        }, duration);
      };
      const onMessage = (event: MessageEvent<WorkerMessage>) => {
        if (event.data.id !== id) return;
        if (event.data.ready) {
          startTimeout(8000, 'Execution exceeded the 8 second limit. The worker was stopped.');
          return;
        }
        finish(() => {
          if (event.data.error) reject(new Error(event.data.error));
          else if (Array.isArray(event.data.actuals)) resolve(event.data.actuals);
          else reject(new Error('The runner returned an invalid result.'));
        });
      };
      const onError = (event: ErrorEvent) => finish(() => {
        terminateWorker(runnerLanguage);
        reject(new Error(event.message || 'The browser worker could not start.'));
      });

      startTimeout(runnerLanguage === 'Python' ? 60000 : 8000, runnerLanguage === 'Python'
        ? 'Python is taking too long to start. Check your connection and try again.'
        : 'Execution exceeded the 8 second limit. The worker was stopped.');
      record.worker.addEventListener('message', onMessage);
      record.worker.addEventListener('error', onError);
      try {
        record.worker.postMessage({
          id,
          code: source,
          functionName: problem.functionName,
          cases: cases.map(({ args }) => ({ args })),
        });
      } catch (error) {
        finish(() => reject(error));
      }
    });
  };

  const run = async (mode: 'run' | 'submit') => {
    if (busy) return;
    const tests = mode === 'run' ? selectedProblem.tests.slice(0, 2) : selectedProblem.tests;
    setBusy(mode);
    setResult(null);
    setRuntimeError('');
    try {
      const actuals = await execute(language, selectedProblem, code, tests);
      const outcomes = tests.map((testCase, index) => {
        const actual = actuals[index];
        return {
          args: testCase.args,
          expected: testCase.expected,
          actual,
          passed: stableStringify(actual) === stableStringify(testCase.expected),
        };
      });
      if (actuals.length !== tests.length) throw new Error('The runner returned an unexpected number of results.');
      setResult({ outcomes, submitted: mode === 'submit' });
      if (mode === 'submit' && outcomes.every((outcome) => outcome.passed)) {
        setSolvedIds((old) => old.includes(selectedProblem.id) ? old : [...old, selectedProblem.id]);
        notify('Accepted — all practice tests passed. Progress is saved on this browser.');
      }
    } catch (error) {
      setRuntimeError(getErrorMessage(error));
      if (mode === 'submit') setResult({ outcomes: [], submitted: true });
    } finally {
      setBusy('');
    }
  };

  const selectProblem = (problem: PracticeProblem) => {
    setSelectedId(problem.id);
    setShowHint(false);
    setResult(null);
    setRuntimeError('');
  };

  const updateCode = (value: string) => setDrafts((old) => ({ ...old, [draftKey]: value }));

  const indentAtCursor = (event: ReactKeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Tab') {
      event.preventDefault();
      const editor = event.currentTarget;
      const start = editor.selectionStart;
      const end = editor.selectionEnd;
      updateCode(`${code.slice(0, start)}    ${code.slice(end)}`);
      requestAnimationFrame(() => editor.setSelectionRange(start + 4, start + 4));
      return;
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'v' || event.shiftKey && event.key === 'Insert') {
      event.preventDefault();
      notify('Paste is disabled in this practice editor. Type your solution to build the habit.');
    }
  };

  return (
    <div className="space-y-4">
      <section className="panel bg-gradient-to-br from-slate-950 via-slate-900 to-indigo-950 text-white">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <button type="button" className="mb-3 inline-flex items-center gap-2 text-xs font-bold text-indigo-200 hover:text-white" onClick={onBack}>
              <ArrowLeft size={14} /> Back to assessments
            </button>
            <div className="flex items-center gap-2 text-[10px] font-extrabold uppercase tracking-[1.7px] text-indigo-200">
              <Code2 size={14} /> Coding practice lab
            </div>
            <h2 className="mt-2 font-display text-2xl font-extrabold tracking-tight sm:text-3xl">Build your problem-solving muscle.</h2>
            <p className="mt-2 max-w-2xl text-xs leading-5 text-slate-300">
              Work through 100 original DSA exercises, test your ideas, and keep a personal record of what you solve.
              JavaScript and Python run locally in a disposable browser worker.
            </p>
          </div>
          <div className="grid min-w-[150px] grid-cols-2 gap-2">
            <div className="rounded-xl border border-white/10 bg-white/5 p-3">
              <div className="text-xl font-extrabold">{solvedIds.length}</div>
              <div className="text-[10px] text-slate-300">Solved here</div>
            </div>
            <div className="rounded-xl border border-white/10 bg-white/5 p-3">
              <div className="text-xl font-extrabold">{CODING_LAB_PROBLEMS.length}</div>
              <div className="text-[10px] text-slate-300">Practice tasks</div>
            </div>
          </div>
        </div>
      </section>

      <div className="grid items-start gap-4 xl:grid-cols-[290px_minmax(0,1fr)]">
        <aside className="panel min-w-0">
          <div className="flex items-center justify-between gap-2">
            <h3 className="font-display text-sm font-extrabold">Problem set</h3>
            <span className="rounded-lg bg-indigo-50 px-2 py-1 text-[10px] font-extrabold text-indigo-700">{filteredProblems.length} / 100</span>
          </div>
          <label className="relative mt-3 block">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input aria-label="Search problems" className="field pl-9" placeholder="Search title or topic" value={search} onChange={(event) => setSearch(event.target.value)} />
          </label>
          <div className="mt-2 grid grid-cols-2 gap-2">
            <label className="relative">
              <Filter size={12} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
              <select aria-label="Filter by topic" className="field appearance-none pl-7 pr-6 text-[10px]" value={topicFilter} onChange={(event) => setTopicFilter(event.target.value)}>
                {topics.map((topic) => <option key={topic}>{topic}</option>)}
              </select>
              <ChevronDown size={12} className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-slate-400" />
            </label>
            <select aria-label="Filter by difficulty" className="field px-2 text-[10px]" value={difficultyFilter} onChange={(event) => setDifficultyFilter(event.target.value)}>
              {['All levels', 'Easy', 'Medium', 'Hard'].map((level) => <option key={level}>{level}</option>)}
            </select>
            <select aria-label="Filter by completion" className="field col-span-2 px-2 text-[10px]" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
              {['All problems', 'Unsolved', 'Solved'].map((status) => <option key={status}>{status}</option>)}
            </select>
          </div>
          <div className="mt-3 max-h-[55vh] space-y-1 overflow-y-auto pr-1">
            {filteredProblems.map((problem) => {
              const isSelected = selectedProblem.id === problem.id;
              const isSolved = solvedIds.includes(problem.id);
              return (
                <button
                  type="button"
                  key={problem.id}
                  aria-current={isSelected ? 'true' : undefined}
                  onClick={() => selectProblem(problem)}
                  className={`flex w-full items-start gap-2 rounded-xl border p-2.5 text-left transition ${isSelected ? 'border-indigo-200 bg-indigo-50' : 'border-transparent hover:border-slate-200 hover:bg-slate-50'}`}
                >
                  <span className={`mt-0.5 grid h-5 w-5 flex-none place-items-center rounded-md text-[9px] font-extrabold ${isSolved ? 'bg-emerald-100 text-emerald-700' : isSelected ? 'bg-indigo-100 text-indigo-700' : 'bg-slate-100 text-slate-500'}`}>
                    {isSolved ? <Check size={12} /> : String(CODING_LAB_PROBLEMS.indexOf(problem) + 1).padStart(2, '0')}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[11px] font-extrabold text-slate-800">{problem.title}</span>
                    <span className="mt-1 flex items-center justify-between gap-1">
                      <span className="truncate text-[9px] text-slate-500">{problem.topic}</span>
                      <span className={`text-[9px] font-bold ${problem.difficulty === 'Easy' ? 'text-emerald-600' : problem.difficulty === 'Medium' ? 'text-amber-600' : 'text-rose-600'}`}>{problem.difficulty}</span>
                    </span>
                  </span>
                </button>
              );
            })}
            {!filteredProblems.length && <div className="rounded-xl border border-dashed border-slate-200 p-5 text-center text-xs text-slate-400">No problems match these filters.</div>}
          </div>
        </aside>

        <main className="min-w-0 space-y-4">
          <section className="panel">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-lg bg-slate-100 px-2 py-1 text-[9px] font-extrabold text-slate-600">
                    {String(CODING_LAB_PROBLEMS.indexOf(selectedProblem) + 1).padStart(2, '0')} / 100
                  </span>
                  <span className="rounded-lg bg-indigo-50 px-2 py-1 text-[9px] font-extrabold text-indigo-700">{selectedProblem.topic}</span>
                  <span className={`rounded-lg px-2 py-1 text-[9px] font-extrabold ${selectedProblem.difficulty === 'Easy' ? 'bg-emerald-50 text-emerald-700' : selectedProblem.difficulty === 'Medium' ? 'bg-amber-50 text-amber-700' : 'bg-rose-50 text-rose-700'}`}>{selectedProblem.difficulty}</span>
                  {solvedIds.includes(selectedProblem.id) && <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-50 px-2 py-1 text-[9px] font-extrabold text-emerald-700"><CheckCircle2 size={11} /> Solved</span>}
                </div>
                <h3 className="mt-3 font-display text-xl font-extrabold text-slate-900">{selectedProblem.title}</h3>
                <p className="mt-2 whitespace-pre-line text-xs leading-5 text-slate-600">{selectedProblem.prompt}</p>
              </div>
              <button type="button" className="secondary-btn" onClick={() => setShowHint((value) => !value)} aria-expanded={showHint}>
                <Lightbulb size={14} /> {showHint ? 'Hide hint' : 'Show hint'}
              </button>
            </div>
            <div className="mt-4 grid gap-3 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                <div className="text-[10px] font-extrabold uppercase tracking-wide text-slate-500">Examples</div>
                <div className="mt-2 space-y-2">
                  {selectedProblem.tests.slice(0, 2).map((testCase, index) => (
                    <div className="rounded-lg bg-white p-2.5" key={`${selectedProblem.id}-example-${index}`}>
                      <div className="text-[9px] font-bold text-slate-500">Example {index + 1}</div>
                      <pre className="mt-1 whitespace-pre-wrap break-words text-[10px] leading-4 text-slate-700">Input: {formatValue(testCase.args)}{'\n'}Output: {formatValue(testCase.expected)}</pre>
                    </div>
                  ))}
                </div>
              </div>
              <div className="rounded-xl border border-indigo-100 bg-indigo-50/60 p-3">
                <div className="flex items-center gap-2 text-[10px] font-extrabold uppercase tracking-wide text-indigo-800"><BookOpen size={13} /> A useful routine</div>
                <ol className="mt-2 list-inside list-decimal space-y-1.5 text-[10px] leading-4 text-slate-600">
                  <li>Check empty input, duplicates, and boundary values.</li>
                  <li>Choose a data structure that matches the operations.</li>
                  <li>Explain why the approach covers every valid case.</li>
                  <li>Estimate time and extra-space costs before optimizing.</li>
                </ol>
                {showHint && <p className="mt-3 rounded-lg border border-indigo-100 bg-white p-2.5 text-[10px] leading-4 text-indigo-900"><b>Hint:</b> {selectedProblem.hint}</p>}
              </div>
            </div>
          </section>

          <section className="panel overflow-hidden p-0">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
              <div className="flex items-center gap-2">
                <Terminal size={15} className="text-indigo-600" />
                <span className="text-xs font-extrabold text-slate-800">Solution editor</span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="inline-flex rounded-lg bg-slate-100 p-1" role="group" aria-label="Programming language">
                  {(['JavaScript', 'Python'] as const).map((option) => (
                    <button
                      type="button"
                      key={option}
                      aria-pressed={language === option}
                      className={`rounded-md px-2.5 py-1.5 text-[10px] font-extrabold ${language === option ? 'bg-white text-indigo-700 shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}
                      onClick={() => { setLanguage(option); setResult(null); setRuntimeError(''); }}
                    >
                      {option}
                    </button>
                  ))}
                </div>
                <button type="button" className="secondary-btn px-2.5 py-2" onClick={() => { updateCode(starterCode(selectedProblem, language)); setResult(null); setRuntimeError(''); }}>
                  <RotateCcw size={12} /> Reset
                </button>
              </div>
            </div>
            <label className="sr-only" htmlFor="coding-lab-editor">Write your {language} solution</label>
            <textarea
              id="coding-lab-editor"
              ref={editorRef}
              aria-describedby="coding-lab-paste-note"
              className="block min-h-[330px] w-full resize-y border-0 bg-slate-950 px-4 py-4 font-mono text-[12px] leading-6 text-slate-100 outline-none placeholder:text-slate-500 focus:ring-2 focus:ring-inset focus:ring-indigo-400"
              spellCheck={false}
              maxLength={30000}
              value={code}
              onChange={(event) => updateCode(event.target.value)}
              onKeyDown={indentAtCursor}
              onPaste={(event) => {
                event.preventDefault();
                notify('Paste is disabled in this practice editor. Type your solution to build the habit.');
              }}
            />
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-4 py-3">
              <p id="coding-lab-paste-note" className="max-w-2xl text-[9px] leading-4 text-slate-500">
                <CircleHelp size={12} className="mr-1 inline-block align-[-2px]" />
                Paste is discouraged in this editor; this is only a learning aid, not a security control. Code runs on this device and is not submitted to the app server.
              </p>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="secondary-btn" disabled={!!busy} onClick={() => run('run')}>
                  <Play size={13} /> {busy === 'run' ? 'Running…' : 'Run examples'}
                </button>
                <button type="button" className="primary-btn" disabled={!!busy} onClick={() => run('submit')}>
                  <Send size={13} /> {busy === 'submit' ? 'Checking…' : 'Submit'}
                </button>
              </div>
            </div>
          </section>

          {(busy || runtimeError || result) && (
            <section className="panel" aria-live="polite">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="flex items-center gap-2 font-display text-sm font-extrabold">
                  <Code2 size={15} className="text-indigo-600" />
                  {busy ? 'Running your code…' : runtimeError ? 'Execution stopped' : result?.submitted ? 'Submission results' : 'Run results'}
                </h3>
                {result && <span className={`rounded-lg px-2 py-1 text-[10px] font-extrabold ${result.outcomes.every((outcome) => outcome.passed) ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'}`}>
                  {result.outcomes.filter((outcome) => outcome.passed).length} / {result.outcomes.length} tests passed
                </span>}
              </div>
              {busy && language === 'Python' && <p className="mt-2 text-[10px] text-slate-500">The first Python run downloads the open-source runtime from jsDelivr; later runs reuse it.</p>}
              {runtimeError && <p className="mt-3 whitespace-pre-wrap rounded-xl border border-rose-200 bg-rose-50 p-3 text-[11px] leading-5 text-rose-800">{runtimeError}</p>}
              {result && result.outcomes.length > 0 && (
                <div className="mt-3 space-y-2">
                  {result.outcomes.map((outcome, index) => (
                    <article key={`${selectedProblem.id}-result-${index}`} className={`rounded-xl border p-3 ${outcome.passed ? 'border-emerald-200 bg-emerald-50/50' : 'border-rose-200 bg-rose-50/50'}`}>
                      <div className={`flex items-center gap-2 text-[10px] font-extrabold ${outcome.passed ? 'text-emerald-800' : 'text-rose-800'}`}>
                        {outcome.passed ? <CheckCircle2 size={14} /> : <XCircle size={14} />}
                        Test {index + 1} · {outcome.passed ? 'Passed' : 'Failed'}
                      </div>
                      {!outcome.passed && <pre className="mt-2 whitespace-pre-wrap break-words text-[10px] leading-4 text-slate-700">Input: {formatValue(outcome.args)}{'\n'}Expected: {formatValue(outcome.expected)}{'\n'}Received: {formatValue(outcome.actual)}</pre>}
                    </article>
                  ))}
                </div>
              )}
              {result?.submitted && result.outcomes.length > 0 && result.outcomes.every((outcome) => outcome.passed) && (
                <div className="mt-3 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-[11px] font-extrabold text-emerald-800">
                  <CheckCircle2 size={15} /> Accepted — all local practice tests passed.
                </div>
              )}
            </section>
          )}
        </main>
      </div>
    </div>
  );
}
