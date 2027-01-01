'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent as ReactKeyboardEvent } from 'react';
import {
  ArrowLeft, BookOpen, Check, CheckCircle2, ChevronDown, ChevronLeft, ChevronRight,
  CircleHelp, Code2, Filter, History, Lightbulb, Play, RefreshCw, RotateCcw,
  Search, Send, Terminal, Trophy, XCircle,
} from 'lucide-react';
import {
  CODING_LAB_PROBLEMS, starterCode, type PracticeLanguage, type PracticeProblem, type PracticeTest,
} from './codingLabProblems';
import {
  CodingApiError, LocalCodeRunner, codingApi, errorText, formatValue, isAbortedError,
  localHints, localProblemDetail, localProblemsResponse, serverLanguage, stableStringify,
  type CodingLabOutcome, type CodingLabProblemDetail, type CodingLabProblemsResponse,
  type CodingLabProgress, type CodingLabRunResponse, type CodingLabSubmitResponse,
  type CodingLabSubmissionSummary, type ServerProblemSummary,
} from './codingLabClient';
import CodingLabProgressPanel from './CodingLabProgress';

type Props = { userId: string; token: string; notify: (message: string) => void; onBack: () => void };
type PanelView = 'practice' | 'progress';
type ResultState = {
  mode: 'run' | 'submit';
  source: 'server' | 'local';
  status: string;
  passed: number;
  total: number;
  runtime_ms?: number;
  outcomes: CodingLabOutcome[];
  detail?: string;
  error?: string | null;
  notice?: string;
  submissionId?: string;
};

const PAGE_SIZE = 25;
const DIFFICULTY_ORDER = ['Easy', 'Medium', 'Hard'];

function mergedIds(current: string[], incoming: string[]): string[] {
  const next = new Set(current);
  incoming.forEach((id) => next.add(id));
  return next.size === current.length ? current : Array.from(next);
}

function isLocalFallbackError(error: unknown): boolean {
  if (isAbortedError(error)) return false;
  if (!(error instanceof CodingApiError)) return false;
  return error.status === 0 || error.status === 404 || error.status >= 500;
}

function statusLabel(status: string): string {
  if (status === 'accepted') return 'Accepted';
  if (status === 'wrong_answer') return 'Wrong answer';
  if (status === 'runtime_error') return 'Runtime error';
  if (status === 'time_limit_exceeded') return 'Time limit exceeded';
  if (status === 'invalid_submission') return 'Invalid submission';
  if (status === 'runner_disabled') return 'Runner disabled';
  if (status === 'runner_busy') return 'Runner busy';
  if (status === 'runner_unavailable') return 'Runner unavailable';
  return status.replace(/_/g, ' ');
}

function statusTone(status: string): string {
  if (status === 'accepted') return 'bg-emerald-50 text-emerald-700 border-emerald-200';
  if (status === 'wrong_answer') return 'bg-rose-50 text-rose-700 border-rose-200';
  if (status === 'runner_disabled') return 'bg-amber-50 text-amber-800 border-amber-200';
  return 'bg-rose-50 text-rose-700 border-rose-200';
}

function difficultyTone(level: string): string {
  if (level === 'Easy') return 'bg-emerald-50 text-emerald-700';
  if (level === 'Medium') return 'bg-amber-50 text-amber-700';
  return 'bg-rose-50 text-rose-700';
}

function formatCompactValue(value: unknown): string {
  if (value === undefined) return 'undefined';
  return JSON.stringify(value) ?? String(value);
}

function formatExampleInput(problem: PracticeProblem, testCase: PracticeTest): string {
  const params = problem.signature?.params || [];
  if (!params.length || !Array.isArray(testCase.args)) return formatCompactValue(testCase.args);
  return testCase.args
    .map((arg, index) => `${params[index]?.name || `arg${index + 1}`} = ${formatCompactValue(arg)}`)
    .join(', ');
}

export default function CodingLab({ userId, token, notify, onBack }: Props) {
  const [view, setView] = useState<PanelView>('practice');
  const [selectedId, setSelectedId] = useState(CODING_LAB_PROBLEMS[0].id);
  const [language, setLanguage] = useState<PracticeLanguage>('JavaScript');
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [solvedIds, setSolvedIds] = useState<string[]>([]);
  const [storageReady, setStorageReady] = useState(false);
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [topicFilter, setTopicFilter] = useState('All topics');
  const [difficultyFilter, setDifficultyFilter] = useState('All levels');
  const [statusFilter, setStatusFilter] = useState('All problems');
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<ServerProblemSummary[]>([]);
  const [meta, setMeta] = useState<CodingLabProblemsResponse['meta'] | null>(null);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState('');
  const [detail, setDetail] = useState<CodingLabProblemDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [serverOffline, setServerOffline] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);
  const [progress, setProgress] = useState<CodingLabProgress | null>(null);
  const [progressLoading, setProgressLoading] = useState(false);
  const [progressError, setProgressError] = useState('');
  const [progressRefresh, setProgressRefresh] = useState(0);
  const [revealedHints, setRevealedHints] = useState<string[]>([]);
  const [hintsOpen, setHintsOpen] = useState(false);
  const [hintLoading, setHintLoading] = useState(false);
  const [hintError, setHintError] = useState('');
  const [busy, setBusy] = useState<'run' | 'submit' | ''>('');
  const [result, setResult] = useState<ResultState | null>(null);
  const [runtimeError, setRuntimeError] = useState('');

  const editorRef = useRef<HTMLTextAreaElement>(null);
  const runnerRef = useRef<LocalCodeRunner | null>(null);
  if (!runnerRef.current) runnerRef.current = new LocalCodeRunner();
  const runAbortRef = useRef<AbortController | null>(null);
  const runSeqRef = useRef(0);
  const selectedIdRef = useRef(selectedId);
  selectedIdRef.current = selectedId;
  const storageWarnedRef = useRef(false);
  const userStorageKey = `interniq:coding-lab:v1:${encodeURIComponent(userId)}`;

  const seedProblem = useMemo<PracticeProblem>(
    () => CODING_LAB_PROBLEMS.find((problem) => problem.id === selectedId) || CODING_LAB_PROBLEMS[0],
    [selectedId],
  );
  const shownDetail = useMemo(
    () => detail || localProblemDetail(seedProblem, solvedIds),
    [detail, seedProblem, solvedIds],
  );
  const hintTotal = Math.max(1, shownDetail.hints_total || localHints(selectedId, seedProblem.hint).length);
  const draftKey = `${seedProblem.id}:${language}`;
  const code = drafts[draftKey] ?? starterCode(seedProblem, language);
  const topics = meta?.topics?.length ? meta.topics : Array.from(new Set(CODING_LAB_PROBLEMS.map((problem) => problem.topic)));
  const isSolved = solvedIds.includes(seedProblem.id);

  const appendSolved = useCallback((problemId: string) => {
    setSolvedIds((old) => (old.includes(problemId) ? old : [...old, problemId]));
  }, []);

  // Restore local drafts, preferences and cached solved progress.
  useEffect(() => {
    try {
      const saved = localStorage.getItem(userStorageKey);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (parsed && typeof parsed === 'object') {
          if (parsed.drafts && typeof parsed.drafts === 'object') {
            const cleanDrafts: Record<string, string> = {};
            Object.entries(parsed.drafts as Record<string, unknown>).forEach(([key, value]) => {
              if (typeof value === 'string') cleanDrafts[key] = value;
            });
            setDrafts(cleanDrafts);
          }
          if (Array.isArray(parsed.solvedIds)) {
            const known = new Set(CODING_LAB_PROBLEMS.map((problem) => problem.id));
            setSolvedIds(Array.from(new Set(
              parsed.solvedIds.filter((id: unknown): id is string => typeof id === 'string' && known.has(id)),
            )));
          }
          if (typeof parsed.selectedId === 'string' && CODING_LAB_PROBLEMS.some((problem) => problem.id === parsed.selectedId)) {
            setSelectedId(parsed.selectedId);
          }
          if (parsed.language === 'Python' || parsed.language === 'JavaScript' || parsed.language === 'Java' || parsed.language === 'C++') setLanguage(parsed.language);
        }
      }
    } catch (error) {
      notify(`Could not restore coding lab progress: ${errorText(error)}`);
    } finally {
      setStorageReady(true);
    }
  }, [notify, userStorageKey]);

  // Persist drafts and local practice state in this browser.
  useEffect(() => {
    if (!storageReady) return;
    try {
      localStorage.setItem(userStorageKey, JSON.stringify({ drafts, solvedIds, selectedId, language }));
    } catch (error) {
      if (!storageWarnedRef.current) {
        storageWarnedRef.current = true;
        notify(`Could not save coding lab progress in this browser: ${errorText(error)}`);
      }
    }
  }, [drafts, language, notify, selectedId, serverOffline, solvedIds, storageReady, userStorageKey]);

  // Dispose browser workers and abort any in-flight request on unmount.
  useEffect(() => () => {
    runSeqRef.current += 1;
    runAbortRef.current?.abort();
    runnerRef.current?.dispose();
  }, []);

  // Debounce search and return to the first page when the query changes.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 280);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  // Catalog: server pagination/filtering with a local fallback when offline.
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setListLoading(true);
    setListError('');
    if (serverOffline) {
      const local = localProblemsResponse({
        solvedIds,
        search,
        topic: topicFilter === 'All topics' ? '' : topicFilter,
        difficulty: difficultyFilter === 'All levels' ? '' : difficultyFilter,
        status: statusFilter === 'Solved' ? 'solved' : statusFilter === 'Unsolved' ? 'unsolved' : '',
        page,
        page_size: PAGE_SIZE,
      });
      setItems(local.items);
      setMeta(local.meta);
      if (local.meta.page !== page) setPage(local.meta.page);
      setListLoading(false);
      return () => { active = false; controller.abort(); };
    }
    codingApi.listProblems(token, {
      search,
      topic: topicFilter === 'All topics' ? '' : topicFilter,
      difficulty: difficultyFilter === 'All levels' ? '' : difficultyFilter,
      status: statusFilter === 'Solved' ? 'solved' : statusFilter === 'Unsolved' ? 'unsolved' : '',
      page,
      page_size: PAGE_SIZE,
    }, controller.signal).then((data) => {
      if (!active) return;
      if (data.meta.pages < page) {
        setPage(data.meta.pages);
        return;
      }
      setItems(data.items);
      setMeta(data.meta);
      setListError('');
    }).catch((error) => {
      if (!active || isAbortedError(error)) return;
      const local = localProblemsResponse({
        solvedIds,
        search,
        topic: topicFilter === 'All topics' ? '' : topicFilter,
        difficulty: difficultyFilter === 'All levels' ? '' : difficultyFilter,
        status: statusFilter === 'Solved' ? 'solved' : statusFilter === 'Unsolved' ? 'unsolved' : '',
        page,
        page_size: PAGE_SIZE,
      });
      setItems(local.items);
      setMeta(local.meta);
      setListError(`Server catalog unavailable (${errorText(error)}). Showing local practice problems.`);
      setServerOffline(true);
    }).finally(() => {
      if (active) setListLoading(false);
    });
    return () => { active = false; controller.abort(); };
  }, [difficultyFilter, page, refreshTick, search, serverOffline, solvedIds, statusFilter, token, topicFilter]);

  // Problem detail, hints and examples: server detail with local fallback.
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const localSeed = CODING_LAB_PROBLEMS.find((problem) => problem.id === selectedId);
    setDetailError('');
    if (localSeed) setDetail(localProblemDetail(localSeed, solvedIds));
    if (!localSeed || !selectedId) return () => { active = false; controller.abort(); };
    if (serverOffline) {
      setDetailLoading(false);
      return () => { active = false; controller.abort(); };
    }
    setDetailLoading(true);
    codingApi.getProblem(token, selectedId, controller.signal).then((data) => {
      if (!active) return;
      setDetail(data);
    }).catch((error) => {
      if (!active || isAbortedError(error)) return;
      setDetail(localProblemDetail(localSeed, solvedIds));
      if (isLocalFallbackError(error)) setServerOffline(true);
      else setDetailError(errorText(error));
    }).finally(() => {
      if (active) setDetailLoading(false);
    });
    return () => { active = false; controller.abort(); };
    // Solved IDs only affect fallback metadata; do not refetch on local solving.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId, serverOffline, token]);

  // Progress summary; also merges accepted server problems into the local cache.
  useEffect(() => {
    if (serverOffline) {
      setProgress(null);
      setProgressError('');
      setProgressLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    setProgressLoading(true);
    setProgressError('');
    codingApi.getProgress(token, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      setProgress(data);
      setSolvedIds((old) => mergedIds(old, data.solved_ids));
    }).catch((error) => {
      if (controller.signal.aborted || isAbortedError(error)) return;
      if (isLocalFallbackError(error)) setServerOffline(true);
      else setProgressError(errorText(error));
    }).finally(() => {
      if (!controller.signal.aborted) setProgressLoading(false);
    });
    return () => controller.abort();
  }, [progressRefresh, serverOffline, token]);

  const abortActiveRun = useCallback(() => {
    runSeqRef.current += 1;
    runAbortRef.current?.abort();
    runAbortRef.current = null;
    setBusy('');
  }, []);

  const selectProblem = (problem: PracticeProblem) => {
    if (problem.id === selectedId) return;
    abortActiveRun();
    setSelectedId(problem.id);
    setDetail(null);
    setDetailError('');
    setRevealedHints([]);
    setHintsOpen(false);
    setHintLoading(false);
    setHintError('');
    setResult(null);
    setRuntimeError('');
  };

  const changeLanguage = (nextLanguage: PracticeLanguage) => {
    if (nextLanguage === language) return;
    abortActiveRun();
    setLanguage(nextLanguage);
    setResult(null);
    setRuntimeError('');
    setRevealedHints([]);
    setHintError('');
  };

  const resetEditor = () => {
    setDrafts((old) => ({ ...old, [draftKey]: starterCode(seedProblem, language) }));
    setResult(null);
    setRuntimeError('');
  };

  const updateCode = (value: string) => setDrafts((old) => ({ ...old, [draftKey]: value }));

  const revealNextHint = async () => {
    if (hintLoading) return;
    const index = revealedHints.length;
    if (index >= hintTotal) return;
    const problemId = selectedId;
    const fallback = () => {
      const hints = localHints(problemId, seedProblem.hint);
      const text = hints[index];
      if (text) setRevealedHints((old) => (old.length === index ? [...old, text] : old));
      else setHintError('That hint is not available.');
    };
    setHintLoading(true);
    setHintError('');
    try {
      if (serverOffline) {
        fallback();
        return;
      }
      const response = await codingApi.getHint(token, problemId, index);
      if (selectedIdRef.current !== problemId) return;
      setRevealedHints((old) => (old.length === index ? [...old, response.hint] : old));
    } catch (error) {
      if (isAbortedError(error) || selectedIdRef.current !== problemId) return;
      fallback();
      setHintError('Server hint unavailable; showing the offline hint.');
    } finally {
      if (selectedIdRef.current === problemId) setHintLoading(false);
    }
  };

  const toggleHints = () => {
    if (hintsOpen) {
      setHintsOpen(false);
      return;
    }
    setHintsOpen(true);
    if (revealedHints.length === 0 && !hintLoading) void revealNextHint();
  };

  const run = async (mode: 'run' | 'submit') => {
    if (busy) return;
    const controller = new AbortController();
    runAbortRef.current?.abort();
    runAbortRef.current = controller;
    const seq = ++runSeqRef.current;
    const problem = seedProblem;
    const source = code;
    const activeLanguage = language;
    const isCurrent = () => seq === runSeqRef.current && !controller.signal.aborted;
    setBusy(mode);
    setResult(null);
    setRuntimeError('');

    const runLocal = async (notice: string) => {
      if (activeLanguage !== 'JavaScript' && activeLanguage !== 'Python') {
        throw new Error(`${activeLanguage} requires the server runner and has no local fallback.`);
      }
      const tests = mode === 'run' ? problem.tests.slice(0, 2) : problem.tests;
      const actuals = await runnerRef.current!.execute(activeLanguage, problem, source, tests, controller.signal);
      if (!isCurrent()) return;
      if (actuals.length !== tests.length) throw new Error('The runner returned an unexpected number of results.');
      const outcomes: CodingLabOutcome[] = tests.map((testCase, index) => ({
        index,
        args: testCase.args,
        expected: testCase.expected,
        actual: actuals[index],
        passed: stableStringify(actuals[index]) === stableStringify(testCase.expected),
      }));
      const passed = outcomes.filter((outcome) => outcome.passed).length;
      const accepted = passed === outcomes.length;
      setResult({
        mode,
        source: 'local',
        status: accepted ? 'accepted' : 'wrong_answer',
        passed,
        total: outcomes.length,
        outcomes,
        notice,
      });
      if (mode === 'submit' && accepted) {
        appendSolved(problem.id);
        notify(activeLanguage === 'JavaScript'
          ? 'Accepted ? all local practice tests passed. Progress is saved on this browser.'
          : 'Accepted in local fallback ? all practice tests passed and progress is saved on this browser.');
      }
    };

    const applyServerSubmit = (response: CodingLabSubmitResponse) => {
      const accepted = response.status === 'accepted';
      const outcomes: CodingLabOutcome[] = (response.results || []).map((row, index) => ({
        index,
        passed: Boolean(row.passed),
        error: row.error || null,
        hidden: true,
      }));
      setResult({
        mode,
        source: 'server',
        status: response.status,
        passed: response.passed,
        total: response.total,
        runtime_ms: response.runtime_ms,
        outcomes,
        detail: response.detail,
        error: response.error,
        submissionId: response.submission?.id,
        notice: response.submission
          ? accepted
            ? 'Saved to your server submission history.'
            : 'Saved to your submission history. Hidden test inputs and outputs stay on the server.'
          : response.detail || 'The server runner did not evaluate this submission.',
      });
      if (response.submission) {
        setDetail((old) => (old ? {
          ...old,
          solved: response.solved || old.solved,
          attempts: (old.attempts || 0) + 1,
          accepted: (old.accepted || 0) + (accepted ? 1 : 0),
          last_status: response.status,
        } : old));
        if (accepted) {
          appendSolved(problem.id);
          notify('Accepted ? all server-side tests passed. Submission saved to your history.');
        }
        setProgressRefresh((value) => value + 1);
      }
    };

    try {
      if (activeLanguage === 'JavaScript') {
        await runLocal('JavaScript runs locally in a disposable browser worker and is not sent to the server.');
        return;
      }

      if (activeLanguage === 'Java' || activeLanguage === 'C++') {
        if (serverOffline) {
          throw new Error(`${activeLanguage} requires the server runner. Reconnect to the server to run or submit ${activeLanguage} code; it has no local fallback.`);
        }
        const apiLanguage = serverLanguage(activeLanguage);
        if (!apiLanguage) throw new Error(`${activeLanguage} is not a supported server language.`);
        if (mode === 'run') {
          const response: CodingLabRunResponse = await codingApi.runCode(token, problem.id, apiLanguage, source, controller.signal);
          if (!isCurrent()) return;
          setResult({
            mode,
            source: 'server',
            status: response.status,
            passed: response.passed,
            total: response.total,
            runtime_ms: response.runtime_ms,
            outcomes: response.outcomes || [],
            detail: response.detail,
            error: response.error,
            notice: response.enabled && response.evaluated
              ? 'Evaluated on the server against the public examples.'
              : response.detail || 'The server runner did not evaluate this run.',
          });
          return;
        }
        const response: CodingLabSubmitResponse = await codingApi.submitCode(token, problem.id, apiLanguage, source, controller.signal);
        if (!isCurrent()) return;
        applyServerSubmit(response);
        return;
      }

      if (serverOffline) {
        await runLocal('The server is offline; Python ran locally in a browser worker. This fallback result is not saved to server history.');
        return;
      }
      try {
        if (mode === 'run') {
          const response: CodingLabRunResponse = await codingApi.runCode(token, problem.id, 'python', source, controller.signal);
          if (!isCurrent()) return;
          if (!response.enabled || !response.evaluated) {
            await runLocal('The server Python runner is disabled; ran locally in a browser worker.');
            return;
          }
          setResult({
            mode,
            source: 'server',
            status: response.status,
            passed: response.passed,
            total: response.total,
            runtime_ms: response.runtime_ms,
            outcomes: response.outcomes || [],
            detail: response.detail,
            error: response.error,
            notice: 'Evaluated on the server against the public examples.',
          });
          return;
        }
        const response: CodingLabSubmitResponse = await codingApi.submitCode(token, problem.id, 'python', source, controller.signal);
        if (!isCurrent()) return;
        if (!response.enabled || !response.evaluated || !response.submission) {
          await runLocal('The server Python runner is disabled; ran locally in a browser worker. This fallback result is not saved to server history.');
          return;
        }
        applyServerSubmit(response);
        return;
      } catch (error) {
        if (!isCurrent() || isAbortedError(error)) return;
        if (!isLocalFallbackError(error)) throw error;
        if (error instanceof CodingApiError && (error.status === 0 || error.status >= 500)) {
          setServerOffline(true);
        }
        await runLocal('The server runner was unavailable; fell back to local browser execution. This fallback result is not saved to server history.');
      }
    } catch (error) {
      if (isCurrent() && !isAbortedError(error)) setRuntimeError(errorText(error));
    } finally {
      if (seq === runSeqRef.current) {
        setBusy('');
        if (runAbortRef.current === controller) runAbortRef.current = null;
      }
    }
  };

  const cancelRun = () => {
    if (!busy) return;
    abortActiveRun();
    setRuntimeError('Execution cancelled.');
  };

  const retryServer = () => {
    setServerOffline(false);
    setRefreshTick((value) => value + 1);
    setProgressRefresh((value) => value + 1);
  };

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
    const pasteShortcut = ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'v')
      || (event.shiftKey && event.key === 'Insert');
    if (pasteShortcut) {
      event.preventDefault();
      notify('Paste is discouraged in this practice editor. Type your solution to build the habit.');
    }
  };

  const selectedNumber = meta?.total_problems
    ? shownDetail.number
    : CODING_LAB_PROBLEMS.findIndex((problem) => problem.id === seedProblem.id) + 1;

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
              Work through 180 original DSA exercises with progressive hints and supporting details. Python, Java
              and C++ run and submit requests use the server runner when the required toolchain is available, with saved
              history and progress. JavaScript and offline/disabled Python fallback run locally in a disposable browser worker.
            </p>
            <div className="mt-4 inline-flex rounded-xl bg-white/10 p-1" role="tablist" aria-label="Coding lab sections">
              <button
                type="button"
                role="tab"
                aria-selected={view === 'practice'}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[10px] font-extrabold transition ${view === 'practice' ? 'bg-white text-indigo-800 shadow-sm' : 'text-indigo-100 hover:bg-white/10'}`}
                onClick={() => setView('practice')}
              >
                <Terminal size={12} /> Practice
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={view === 'progress'}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[10px] font-extrabold transition ${view === 'progress' ? 'bg-white text-indigo-800 shadow-sm' : 'text-indigo-100 hover:bg-white/10'}`}
                onClick={() => setView('progress')}
              >
                <History size={12} /> Progress &amp; history
              </button>
            </div>
          </div>
          <div className="grid min-w-[170px] grid-cols-2 gap-2">
            <div className="rounded-xl border border-white/10 bg-white/5 p-3">
              <div className="text-xl font-extrabold">{solvedIds.length}</div>
              <div className="text-[10px] text-slate-300">Solved</div>
            </div>
            <div className="rounded-xl border border-white/10 bg-white/5 p-3">
              <div className="text-xl font-extrabold">{meta?.total_problems ?? CODING_LAB_PROBLEMS.length}</div>
              <div className="text-[10px] text-slate-300">Practice tasks</div>
            </div>
          </div>
        </div>
      </section>

      {(serverOffline || listError) && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-[11px] text-amber-900" role="status">
          <span>
            <b>Local fallback active.</b>{' '}
            {listError || 'The server could not be reached. Catalog, drafts and solved progress remain available locally.'}
          </span>
          <button type="button" className="secondary-btn bg-white" onClick={retryServer}>
            <RefreshCw size={12} /> Retry server
          </button>
        </div>
      )}

      {view === 'progress' ? (
        <CodingLabProgressPanel
          token={token}
          serverOffline={serverOffline}
          solvedIds={solvedIds}
          progress={progress}
          progressLoading={progressLoading}
          progressError={progressError}
          onRefreshProgress={() => setProgressRefresh((value) => value + 1)}
          onRetryServer={retryServer}
        />
      ) : (
        <div className="grid items-start gap-4 xl:grid-cols-[290px_minmax(0,1fr)]">
          <aside className="panel min-w-0">
            <div className="flex items-center justify-between gap-2">
              <h3 className="font-display text-sm font-extrabold">Problem set</h3>
              <span className="rounded-lg bg-indigo-50 px-2 py-1 text-[10px] font-extrabold text-indigo-700">
                {meta ? `${meta.total} / ${meta.total_problems}` : CODING_LAB_PROBLEMS.length}
              </span>
            </div>
            <label className="relative mt-3 block">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <input aria-label="Search problems" className="field pl-9" placeholder="Search title, topic or tags" value={searchInput} onChange={(event) => setSearchInput(event.target.value)} />
            </label>
            <div className="mt-2 grid grid-cols-2 gap-2">
              <label className="relative">
                <Filter size={12} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
                <select
                  aria-label="Filter by topic"
                  className="field appearance-none pl-7 pr-6 text-[10px]"
                  value={topicFilter}
                  onChange={(event) => { setTopicFilter(event.target.value); setPage(1); }}
                >
                  <option>All topics</option>
                  {topics.map((topic) => <option key={topic}>{topic}</option>)}
                </select>
                <ChevronDown size={12} className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-slate-400" />
              </label>
              <select
                aria-label="Filter by difficulty"
                className="field px-2 text-[10px]"
                value={difficultyFilter}
                onChange={(event) => { setDifficultyFilter(event.target.value); setPage(1); }}
              >
                <option>All levels</option>
                {DIFFICULTY_ORDER.map((level) => <option key={level}>{level}</option>)}
              </select>
              <select
                aria-label="Filter by completion"
                className="field col-span-2 px-2 text-[10px]"
                value={statusFilter}
                onChange={(event) => { setStatusFilter(event.target.value); setPage(1); }}
              >
                <option>All problems</option>
                <option>Unsolved</option>
                <option>Solved</option>
              </select>
            </div>
            <div className={`mt-3 max-h-[55vh] space-y-1 overflow-y-auto pr-1 ${listLoading ? 'opacity-60' : ''}`} aria-busy={listLoading}>
              {listLoading && <div className="rounded-lg bg-slate-50 px-2 py-1 text-center text-[10px] text-slate-500" role="status">Loading problems…</div>}
              {items.map((problem) => {
                const active = seedProblem.id === problem.id;
                const solved = solvedIds.includes(problem.id) || problem.solved;
                return (
                  <button
                    type="button"
                    key={problem.id}
                    aria-current={active ? 'true' : undefined}
                    onClick={() => selectProblem(CODING_LAB_PROBLEMS.find((item) => item.id === problem.id) || seedProblem)}
                    className={`flex w-full items-start gap-2 rounded-xl border p-2.5 text-left transition ${active ? 'border-indigo-200 bg-indigo-50' : 'border-transparent hover:border-slate-200 hover:bg-slate-50'}`}
                  >
                    <span className={`mt-0.5 grid h-5 w-5 flex-none place-items-center rounded-md text-[9px] font-extrabold ${solved ? 'bg-emerald-100 text-emerald-700' : active ? 'bg-indigo-100 text-indigo-700' : 'bg-slate-100 text-slate-500'}`}>
                      {solved ? <Check size={12} /> : String(problem.number).padStart(2, '0')}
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
              {!listLoading && !items.length && (
                <div className="rounded-xl border border-dashed border-slate-200 p-5 text-center text-xs text-slate-400">No problems match these filters.</div>
              )}
            </div>
            {meta && meta.pages > 1 && (
              <div className="mt-3 flex items-center justify-between gap-2 border-t border-slate-100 pt-3">
                <button type="button" className="secondary-btn px-2 py-1.5 text-[10px]" disabled={meta.page <= 1 || listLoading} onClick={() => setPage((value) => Math.max(1, value - 1))} aria-label="Previous page">
                  <ChevronLeft size={12} />
                </button>
                <span className="text-[10px] font-bold text-slate-500">Page {meta.page} of {meta.pages}</span>
                <button type="button" className="secondary-btn px-2 py-1.5 text-[10px]" disabled={meta.page >= meta.pages || listLoading} onClick={() => setPage((value) => value + 1)} aria-label="Next page">
                  <ChevronRight size={12} />
                </button>
              </div>
            )}
          </aside>

          <main className="min-w-0 space-y-4">
            <section className="panel">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-lg bg-slate-100 px-2 py-1 text-[9px] font-extrabold text-slate-600">
                      {String(selectedNumber).padStart(2, '0')} / {meta?.total_problems ?? CODING_LAB_PROBLEMS.length}
                    </span>
                    <span className="rounded-lg bg-indigo-50 px-2 py-1 text-[9px] font-extrabold text-indigo-700">{shownDetail.topic}</span>
                    <span className={`rounded-lg px-2 py-1 text-[9px] font-extrabold ${difficultyTone(shownDetail.difficulty)}`}>{shownDetail.difficulty}</span>
                    {isSolved && <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-50 px-2 py-1 text-[9px] font-extrabold text-emerald-700"><CheckCircle2 size={11} /> Solved</span>}
                    {detailLoading && <span className="text-[9px] text-slate-400" role="status">Refreshing details…</span>}
                  </div>
                  <h3 className="mt-3 font-display text-xl font-extrabold text-slate-900">{shownDetail.title}</h3>
                  <p className="mt-2 whitespace-pre-line text-xs leading-5 text-slate-600">{shownDetail.prompt}</p>
                  {(shownDetail.attempts > 0 || shownDetail.accepted > 0) && (
                    <p className="mt-2 text-[10px] text-slate-500">
                      {shownDetail.attempts} server attempt{shownDetail.attempts === 1 ? '' : 's'} · {shownDetail.accepted} accepted
                    </p>
                  )}
                  {detailError && <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[10px] text-amber-800" role="alert">{detailError} Showing offline details.</p>}
                </div>
                <button
                  type="button"
                  className="secondary-btn"
                  onClick={toggleHints}
                  aria-expanded={hintsOpen}
                  aria-controls="coding-lab-hints"
                >
                  <Lightbulb size={14} /> {hintsOpen ? 'Hide hints' : 'Show hints'}
                </button>
              </div>

              <div className="mt-4 grid gap-3 lg:grid-cols-2">
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <div className="text-[10px] font-extrabold uppercase tracking-wide text-slate-500">Examples</div>
                  <div className="mt-2 space-y-2">
                    {(shownDetail.examples || seedProblem.tests.slice(0, 2)).map((testCase, index) => (
                      <div className="rounded-lg bg-white p-2.5" key={`${seedProblem.id}-example-${index}`}>
                        <div className="text-[9px] font-bold text-slate-500">Example {index + 1}</div>
                        <pre className="mt-1 whitespace-pre-wrap break-words text-[10px] leading-4 text-slate-700">
                          Input: {formatExampleInput(seedProblem, testCase)}{'\n'}Output: {formatCompactValue(testCase.expected)}
                          {testCase.explanation ? `\nExplanation: ${testCase.explanation}` : ''}
                        </pre>
                      </div>
                    ))}
                  </div>
                </div>

                <div id="coding-lab-hints" className="rounded-xl border border-indigo-100 bg-indigo-50/60 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-[10px] font-extrabold uppercase tracking-wide text-indigo-800">
                      <Lightbulb size={13} /> Progressive hints
                    </div>
                    <span className="text-[9px] font-bold text-indigo-600">{revealedHints.length}/{hintTotal} revealed</span>
                  </div>
                  {!hintsOpen && revealedHints.length === 0 && (
                    <p className="mt-2 text-[10px] leading-4 text-slate-600">
                      Reveal hints one at a time when you need a nudge. Try the problem first to get the most from each hint.
                    </p>
                  )}
                  {hintsOpen && (
                    <div className="mt-2 space-y-2">
                      {revealedHints.map((hint, index) => (
                        <p key={`${seedProblem.id}-hint-${index}`} className="rounded-lg border border-indigo-100 bg-white p-2.5 text-[10px] leading-4 text-slate-700">
                          <b className="text-indigo-800">Hint {index + 1}:</b> {hint}
                        </p>
                      ))}
                      {hintError && <p className="text-[10px] text-amber-800" role="alert">{hintError}</p>}
                      {revealedHints.length < hintTotal ? (
                        <button type="button" className="secondary-btn bg-white px-2.5 py-1.5 text-[10px]" onClick={() => void revealNextHint()} disabled={hintLoading}>
                          <Lightbulb size={12} /> {hintLoading ? 'Loading hint…' : `Reveal hint ${revealedHints.length + 1}`}
                        </button>
                      ) : (
                        <p className="text-[10px] font-bold text-indigo-800">All {hintTotal} hints revealed. You can hide this panel and return to the problem.</p>
                      )}
                    </div>
                  )}
                </div>
              </div>

              <div className="mt-3 rounded-xl border border-slate-200 bg-white p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-[10px] font-extrabold uppercase tracking-wide text-slate-500">
                    <BookOpen size={13} /> Approach &amp; supporting details
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <span className="pill pill-gray">Time: {shownDetail.details.time_complexity || '—'}</span>
                    <span className="pill pill-gray">Space: {shownDetail.details.space_complexity || '—'}</span>
                  </div>
                </div>
                <p className="mt-2 text-[11px] leading-5 text-slate-600">{shownDetail.details.approach}</p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {(shownDetail.details.tags || []).map((tag) => <span key={tag} className="pill pill-blue">{tag}</span>)}
                </div>
                <div className="mt-3 grid gap-2 text-[10px] text-slate-600 sm:grid-cols-2">
                  <details className="rounded-lg border border-slate-100 bg-slate-50 p-2.5" open>
                    <summary className="cursor-pointer font-extrabold text-slate-700">Constraints ({shownDetail.details.constraints.length})</summary>
                    <ul className="mt-2 list-inside list-disc space-y-1 leading-4">
                      {shownDetail.details.constraints.map((item, index) => <li key={index}>{item}</li>)}
                    </ul>
                  </details>
                  <details className="rounded-lg border border-slate-100 bg-slate-50 p-2.5" open>
                    <summary className="cursor-pointer font-extrabold text-slate-700">Edge cases ({shownDetail.details.edge_cases.length})</summary>
                    <ul className="mt-2 list-inside list-disc space-y-1 leading-4">
                      {shownDetail.details.edge_cases.map((item, index) => <li key={index}>{item}</li>)}
                    </ul>
                  </details>
                </div>
              </div>
            </section>

            <section className="panel overflow-hidden p-0">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
                <div className="flex items-center gap-2">
                  <Terminal size={15} className="text-indigo-600" />
                  <span className="text-xs font-extrabold text-slate-800">Solution editor</span>
                  <span className="text-[9px] text-slate-400">{shownDetail.function_name}({shownDetail.parameters})</span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="inline-flex rounded-lg bg-slate-100 p-1" role="group" aria-label="Programming language">
                    {(['JavaScript', 'Python', 'Java', 'C++'] as const).map((option) => (
                      <button
                        type="button"
                        key={option}
                        aria-pressed={language === option}
                        className={`rounded-md px-2.5 py-1.5 text-[10px] font-extrabold ${language === option ? 'bg-white text-indigo-700 shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}
                        onClick={() => changeLanguage(option)}
                      >
                        {option}
                      </button>
                    ))}
                  </div>
                  <button type="button" className="secondary-btn px-2.5 py-2" onClick={resetEditor} disabled={!!busy}>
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
                maxLength={20000}
                value={code}
                onChange={(event) => updateCode(event.target.value)}
                onKeyDown={indentAtCursor}
                onPaste={(event) => {
                  event.preventDefault();
                  notify('Paste is discouraged in this practice editor. Type your solution to build the habit.');
                }}
              />
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-4 py-3">
                <p id="coding-lab-paste-note" className="max-w-2xl text-[9px] leading-4 text-slate-500">
                  <CircleHelp size={12} className="mr-1 inline-block align-[-2px]" />
                  {language === 'Python'
                    ? 'Python run and submit use the server runner when available, with an in-browser Pyodide fallback. Submit runs hidden tests; hidden inputs and outputs are never returned or saved.'
                    : language === 'JavaScript'
                      ? 'JavaScript runs only in a disposable browser worker on this device and is not submitted to the server.'
                      : `${language} run and submit use the server runner when the required toolchain is installed. ${language} has no local browser fallback; submit saves accepted solutions to your history.`}
                  {' '}Paste is discouraged as a learning aid, not a security control.
                </p>
                <div className="flex flex-wrap gap-2">
                  {busy && (
                    <button type="button" className="secondary-btn" onClick={cancelRun}>
                      Cancel
                    </button>
                  )}
                  <button type="button" className="secondary-btn" disabled={!!busy} onClick={() => void run('run')}>
                    <Play size={13} /> {busy === 'run' ? 'Running…' : 'Run examples'}
                  </button>
                  <button type="button" className="primary-btn" disabled={!!busy} onClick={() => void run('submit')}>
                    <Send size={13} /> {busy === 'submit' ? 'Submitting…' : 'Submit'}
                  </button>
                </div>
              </div>
            </section>

            {(busy || runtimeError || result) && (
              <section className="panel" aria-live="polite" aria-busy={!!busy}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="flex items-center gap-2 font-display text-sm font-extrabold">
                    <Code2 size={15} className="text-indigo-600" />
                    {busy ? (busy === 'run' ? 'Running your code…' : 'Submitting your solution…') : runtimeError ? 'Execution stopped' : result?.mode === 'submit' ? 'Submission results' : 'Run results'}
                  </h3>
                  {result && !runtimeError && (
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`rounded-lg border px-2 py-1 text-[10px] font-extrabold ${statusTone(result.status)}`}>
                        {statusLabel(result.status)}
                      </span>
                      <span className="rounded-lg bg-slate-100 px-2 py-1 text-[10px] font-extrabold text-slate-600">
                        {result.passed} / {result.total} tests passed
                      </span>
                      {typeof result.runtime_ms === 'number' && result.runtime_ms > 0 && (
                        <span className="rounded-lg bg-slate-100 px-2 py-1 text-[10px] font-extrabold text-slate-600">{result.runtime_ms} ms</span>
                      )}
                    </div>
                  )}
                </div>
                {busy && language !== 'JavaScript' && (
                  <p className="mt-2 text-[10px] text-slate-500">
                    {language === 'Python'
                      ? serverOffline
                        ? 'Running in the in-browser Pyodide fallback; the first load can take a few seconds.'
                        : 'Sending your code to the server runner. The first local fallback run may download Python in the background.'
                      : `Sending your ${language} code to the server runner.`}
                  </p>
                )}
                {runtimeError && <p className="mt-3 whitespace-pre-wrap rounded-xl border border-rose-200 bg-rose-50 p-3 text-[11px] leading-5 text-rose-800" role="alert">{runtimeError}</p>}
                {result && (
                  <>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-[10px] text-slate-500">
                      <span className={`pill ${result.source === 'server' ? 'pill-green' : 'pill-blue'}`}>
                        {result.source === 'server' ? 'Server runner' : language === 'JavaScript' ? 'Browser worker' : 'Local fallback'}
                      </span>
                      {result.notice && <span>{result.notice}</span>}
                      {result.submissionId && <span className="font-mono text-[9px] text-slate-400">Submission {result.submissionId.slice(0, 8)}</span>}
                    </div>
                    {result.detail && result.status !== 'accepted' && (
                      <p className="mt-3 whitespace-pre-wrap rounded-xl border border-amber-200 bg-amber-50 p-3 text-[11px] leading-5 text-amber-900" role="status">{result.detail}</p>
                    )}
                    {result.outcomes.length > 0 && (
                      <div className="mt-3 space-y-2">
                        {result.outcomes.map((outcome, index) => (
                          <article key={`${seedProblem.id}-result-${index}`} className={`rounded-xl border p-3 ${outcome.passed ? 'border-emerald-200 bg-emerald-50/50' : 'border-rose-200 bg-rose-50/50'}`}>
                            <div className={`flex items-center gap-2 text-[10px] font-extrabold ${outcome.passed ? 'text-emerald-800' : 'text-rose-800'}`}>
                              {outcome.passed ? <CheckCircle2 size={14} /> : <XCircle size={14} />}
                              {outcome.hidden ? `Hidden test ${(outcome.index ?? index) + 1}` : `Test ${(outcome.index ?? index) + 1}`} · {outcome.passed ? 'Passed' : 'Failed'}
                            </div>
                            {outcome.error && <p className="mt-1 whitespace-pre-wrap text-[10px] text-rose-700">{outcome.error}</p>}
                            {outcome.hidden && !outcome.error && !outcome.passed && (
                              <p className="mt-1 text-[10px] text-rose-700">Hidden test inputs and expected output are not shown.</p>
                            )}
                            {!outcome.hidden && !outcome.passed && (
                              <pre className="mt-2 whitespace-pre-wrap break-words text-[10px] leading-4 text-slate-700">
                                Input: {formatValue(outcome.args)}{'\n'}Expected: {formatValue(outcome.expected)}{'\n'}Received: {formatValue(outcome.actual)}
                              </pre>
                            )}
                          </article>
                        ))}
                      </div>
                    )}
                    {result.mode === 'submit' && result.status === 'accepted' && (
                      <div className="mt-3 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-[11px] font-extrabold text-emerald-800">
                        <CheckCircle2 size={15} />
                        {result.source === 'server'
                          ? 'Accepted — all server-side tests passed and saved to your history.'
                          : `Accepted — all local practice tests passed. ${language === 'JavaScript' ? 'JavaScript practice stays on this device.' : 'Progress is saved on this browser.'}`}
                      </div>
                    )}
                  </>
                )}
              </section>
            )}
          </main>
        </div>
      )}
    </div>
  );
}
