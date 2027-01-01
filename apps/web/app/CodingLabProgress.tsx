'use client';

import { useEffect, useMemo, useState } from 'react';
import {
  CheckCircle2, ChevronLeft, ChevronRight, Clock3, Code2, RefreshCw, Trophy, XCircle,
} from 'lucide-react';
import { CODING_LAB_PROBLEMS } from './codingLabProblems';
import {
  codingApi, errorText, isAbortedError,
  type CodingLabProgress, type CodingLabSubmissionDetail, type CodingLabSubmissionsResponse,
} from './codingLabClient';

type Props = {
  token: string;
  serverOffline: boolean;
  solvedIds: string[];
  progress: CodingLabProgress | null;
  progressLoading: boolean;
  progressError: string;
  onRefreshProgress: () => void;
  onRetryServer: () => void;
};

const HISTORY_PAGE_SIZE = 5;
const STATUS_FILTERS = [
  { value: '', label: 'All statuses' },
  { value: 'accepted', label: 'Accepted' },
  { value: 'wrong_answer', label: 'Wrong answer' },
  { value: 'runtime_error', label: 'Runtime error' },
  { value: 'time_limit_exceeded', label: 'Time limit exceeded' },
  { value: 'invalid_submission', label: 'Invalid submission' },
];

function friendlyStatus(status: string): string {
  if (status === 'accepted') return 'Accepted';
  if (status === 'wrong_answer') return 'Wrong answer';
  if (status === 'runtime_error') return 'Runtime error';
  if (status === 'time_limit_exceeded') return 'Time limit exceeded';
  if (status === 'invalid_submission') return 'Invalid submission';
  return status.replace(/_/g, ' ');
}

function statusTone(status: string): string {
  if (status === 'accepted') return 'pill pill-green';
  if (status === 'wrong_answer' || status === 'invalid_submission') return 'pill pill-amber';
  return 'pill pill-amber';
}

function languageLabel(language: string): string {
  if (language === 'cpp') return 'C++';
  if (language === 'python') return 'Python';
  if (language === 'java') return 'Java';
  return language;
}

function formatDate(value: string | null): string {
  if (!value) return 'Just now';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

export default function CodingLabProgressPanel({
  token, serverOffline, solvedIds, progress, progressLoading, progressError,
  onRefreshProgress, onRetryServer,
}: Props) {
  const [historyPage, setHistoryPage] = useState(1);
  const [historyStatus, setHistoryStatus] = useState('');
  const [historyRefresh, setHistoryRefresh] = useState(0);
  const [history, setHistory] = useState<CodingLabSubmissionsResponse | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState('');
  const [selectedSubmissionId, setSelectedSubmissionId] = useState<string | null>(null);
  const [submissionDetail, setSubmissionDetail] = useState<CodingLabSubmissionDetail | null>(null);
  const [submissionLoading, setSubmissionLoading] = useState(false);
  const [submissionError, setSubmissionError] = useState('');
  const [detailRefresh, setDetailRefresh] = useState(0);

  const localProgress = useMemo(() => {
    const topicOrder: string[] = [];
    const byTopic = new Map<string, { topic: string; total: number; solved: number }>();
    const byDifficulty = new Map<string, { difficulty: string; total: number; solved: number }>();
    CODING_LAB_PROBLEMS.forEach((problem) => {
      if (!byTopic.has(problem.topic)) {
        topicOrder.push(problem.topic);
        byTopic.set(problem.topic, { topic: problem.topic, total: 0, solved: 0 });
      }
      const topicRow = byTopic.get(problem.topic)!;
      topicRow.total += 1;
      if (solvedIds.includes(problem.id)) topicRow.solved += 1;
      if (!byDifficulty.has(problem.difficulty)) {
        byDifficulty.set(problem.difficulty, { difficulty: problem.difficulty, total: 0, solved: 0 });
      }
      const diffRow = byDifficulty.get(problem.difficulty)!;
      diffRow.total += 1;
      if (solvedIds.includes(problem.id)) diffRow.solved += 1;
    });
    return {
      total_problems: CODING_LAB_PROBLEMS.length,
      solved_count: solvedIds.filter((id) => CODING_LAB_PROBLEMS.some((problem) => problem.id === id)).length,
      by_topic: topicOrder.map((topic) => byTopic.get(topic)!),
      by_difficulty: ['Easy', 'Medium', 'Hard']
        .map((level) => byDifficulty.get(level))
        .filter((row): row is { difficulty: string; total: number; solved: number } => Boolean(row)),
    };
  }, [solvedIds]);

  useEffect(() => {
    if (serverOffline) {
      setHistory(null);
      setHistoryLoading(false);
      setHistoryError('');
      setSelectedSubmissionId(null);
      setSubmissionDetail(null);
      return undefined;
    }
    const controller = new AbortController();
    setHistoryLoading(true);
    setHistoryError('');
    codingApi.listSubmissions(token, {
      status: historyStatus,
      page: historyPage,
      page_size: HISTORY_PAGE_SIZE,
    }, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      setHistory(data);
    }).catch((error) => {
      if (controller.signal.aborted || isAbortedError(error)) return;
      setHistoryError(errorText(error));
    }).finally(() => {
      if (!controller.signal.aborted) setHistoryLoading(false);
    });
    return () => controller.abort();
  }, [historyPage, historyRefresh, historyStatus, serverOffline, token]);

  useEffect(() => {
    if (serverOffline || !selectedSubmissionId) {
      setSubmissionDetail(null);
      setSubmissionError('');
      setSubmissionLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    setSubmissionLoading(true);
    setSubmissionError('');
    codingApi.getSubmission(token, selectedSubmissionId, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      setSubmissionDetail(data);
    }).catch((error) => {
      if (controller.signal.aborted || isAbortedError(error)) return;
      setSubmissionDetail(null);
      setSubmissionError(errorText(error));
    }).finally(() => {
      if (!controller.signal.aborted) setSubmissionLoading(false);
    });
    return () => controller.abort();
  }, [detailRefresh, selectedSubmissionId, serverOffline, token]);

  const refreshAll = () => {
    if (serverOffline) {
      onRetryServer();
      return;
    }
    onRefreshProgress();
    setHistoryRefresh((value) => value + 1);
    setDetailRefresh((value) => value + 1);
  };

  const active = progress || localProgress;
  const totalProblems = progress?.total_problems ?? localProgress.total_problems;
  const solvedCount = progress?.solved_count ?? localProgress.solved_count;
  const monthly = progress?.monthly_submissions;

  const toggleSubmission = (submissionId: string) => {
    setSelectedSubmissionId((current) => (current === submissionId ? null : submissionId));
  };

  return (
    <div className="space-y-4" role="tabpanel" aria-label="Progress and submission history">
      <section className="panel">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="tag">CODING PROGRESS</div>
            <h3 className="mt-1 font-display text-lg font-extrabold">Practice record and submissions</h3>
            <p className="mt-1 text-[11px] text-slate-500">
              {serverOffline
                ? 'Server progress is unavailable; showing solved problems cached on this browser.'
                : 'Accepted server-run submissions (Python, Java, C++) are saved on the server; local JavaScript practice counts until synced.'}
            </p>
          </div>
          <button type="button" className="secondary-btn" onClick={refreshAll} disabled={progressLoading || historyLoading}>
            <RefreshCw size={13} className={progressLoading || historyLoading ? 'animate-spin' : ''} />
            {serverOffline ? 'Retry server' : 'Refresh progress'}
          </button>
        </div>

        {progressError && (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-[11px] text-rose-800" role="alert">
            <span>Could not refresh server progress: {progressError}</span>
            <button type="button" className="secondary-btn bg-white px-2.5 py-1 text-[10px]" onClick={onRefreshProgress}>Retry</button>
          </div>
        )}

        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-indigo-100 bg-indigo-50/60 p-3">
            <div className="flex items-center gap-1.5 text-[10px] font-extrabold uppercase tracking-wide text-indigo-700"><Trophy size={13} /> Solved</div>
            <div className="mt-1 font-display text-2xl font-extrabold text-indigo-900">{solvedCount}<span className="text-sm text-indigo-500"> / {totalProblems}</span></div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white">
              <div className="h-full rounded-full bg-indigo-500" style={{ width: `${Math.min(100, Math.round((solvedCount / Math.max(1, totalProblems)) * 100))}%` }} />
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center gap-1.5 text-[10px] font-extrabold uppercase tracking-wide text-slate-500"><Code2 size={13} /> Server attempts</div>
            <div className="mt-1 font-display text-2xl font-extrabold text-slate-800">{progress ? progress.attempts_total : '—'}</div>
            <div className="mt-1 text-[10px] text-slate-500">{progress ? `${progress.accepted_submissions} accepted submission${progress.accepted_submissions === 1 ? '' : 's'}` : 'Available when server is online'}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center gap-1.5 text-[10px] font-extrabold uppercase tracking-wide text-slate-500"><Clock3 size={13} /> Monthly submissions</div>
            <div className="mt-1 font-display text-2xl font-extrabold text-slate-800">
              {monthly ? `${monthly.used} / ${monthly.limit}` : '—'}
            </div>
            <div className="mt-1 text-[10px] text-slate-500">
              {monthly
                ? `${monthly.remaining} remaining on ${monthly.plan_code.toUpperCase()}`
                : 'Server quota unavailable offline'}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
            <div className="text-[10px] font-extrabold uppercase tracking-wide text-slate-500">Connection</div>
            <div className={`mt-2 inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-[10px] font-extrabold ${serverOffline ? 'bg-amber-50 text-amber-800' : 'bg-emerald-50 text-emerald-700'}`}>
              {serverOffline ? 'Local fallback' : progressLoading ? 'Syncing…' : 'Server connected'}
            </div>
            <div className="mt-1 text-[10px] text-slate-500">
              {serverOffline ? 'Drafts and local solved state stay in this browser.' : 'Server-run submissions persist to your account.'}
            </div>
          </div>
        </div>

        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-200 p-3">
            <h4 className="text-[10px] font-extrabold uppercase tracking-wide text-slate-500">Progress by topic</h4>
            <div className="mt-3 space-y-2.5">
              {active.by_topic.map((row) => {
                const percent = Math.round((row.solved / Math.max(1, row.total)) * 100);
                return (
                  <div key={row.topic}>
                    <div className="flex items-center justify-between gap-2 text-[10px]">
                      <span className="font-bold text-slate-700">{row.topic}</span>
                      <span className="text-slate-500">{row.solved}/{row.total}</span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full rounded-full bg-indigo-500" style={{ width: `${percent}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 p-3">
            <h4 className="text-[10px] font-extrabold uppercase tracking-wide text-slate-500">Progress by difficulty</h4>
            <div className="mt-3 space-y-3">
              {active.by_difficulty.map((row) => {
                const percent = Math.round((row.solved / Math.max(1, row.total)) * 100);
                return (
                  <div key={row.difficulty}>
                    <div className="flex items-center justify-between gap-2 text-[10px]">
                      <span className="font-bold text-slate-700">{row.difficulty}</span>
                      <span className="text-slate-500">{row.solved}/{row.total}</span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100">
                      <div className={`h-full rounded-full ${row.difficulty === 'Easy' ? 'bg-emerald-500' : row.difficulty === 'Medium' ? 'bg-amber-500' : 'bg-rose-500'}`} style={{ width: `${percent}%` }} />
                    </div>
                  </div>
                );
              })}
              {!progress && (
                <p className="text-[10px] leading-4 text-slate-500">
                  Offline counts include solved problems cached in this browser. Reconnect to reconcile with your server history.
                </p>
              )}
            </div>
          </div>
        </div>
      </section>

      <section className="panel">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="font-display text-sm font-extrabold">Submission history</h3>
            <p className="mt-1 text-[10px] text-slate-500">Server-persisted coding submissions (Python, Java, C++), newest first. Hidden test inputs and outputs are never stored in history.</p>
          </div>
          <select
            aria-label="Filter submissions by status"
            className="field w-auto min-w-[170px] px-2 py-1.5 text-[10px]"
            value={historyStatus}
            disabled={serverOffline}
            onChange={(event) => {
              setHistoryStatus(event.target.value);
              setHistoryPage(1);
              setSelectedSubmissionId(null);
            }}
          >
            {STATUS_FILTERS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
          </select>
        </div>

        {serverOffline ? (
          <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-[11px] text-amber-900">
            <p>Submission history is stored on the server and is unavailable in local fallback mode. Local drafts and solved progress remain in this browser.</p>
            <button type="button" className="secondary-btn mt-3 bg-white" onClick={onRetryServer}>
              <RefreshCw size={12} /> Retry server
            </button>
          </div>
        ) : (
          <>
            {historyError && (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-[11px] text-rose-800" role="alert">
                <span>Could not load submission history: {historyError}</span>
                <button type="button" className="secondary-btn bg-white px-2.5 py-1 text-[10px]" onClick={() => setHistoryRefresh((value) => value + 1)}>Retry history</button>
              </div>
            )}
            {historyLoading && !history && (
              <p className="mt-4 text-[11px] text-slate-500" role="status">Loading submissions…</p>
            )}
            {history && history.items.length === 0 && (
              <div className="mt-4 rounded-xl border border-dashed border-slate-200 p-6 text-center text-[11px] text-slate-500">
                No submissions match this filter yet. Submit a Python, Java or C++ solution from the practice tab to see it here.
              </div>
            )}
            {history && history.items.length > 0 && (
              <div className={`mt-4 space-y-2 ${historyLoading ? 'opacity-60' : ''}`} aria-busy={historyLoading}>
                {history.items.map((item) => {
                  const selected = selectedSubmissionId === item.id;
                  return (
                    <article key={item.id} className="rounded-xl border border-slate-200 p-3">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <b className="text-[11px] text-slate-800">{item.problem_title}</b>
                            {item.problem_number && <span className="text-[9px] text-slate-400">#{item.problem_number}</span>}
                            <span className={`rounded-lg border px-2 py-0.5 text-[9px] font-extrabold ${item.status === 'accepted' ? 'border-emerald-200 bg-emerald-50 text-emerald-700' : 'border-amber-200 bg-amber-50 text-amber-800'}`}>
                              {friendlyStatus(item.status)}
                            </span>
                          </div>
                          <p className="mt-1 text-[10px] text-slate-500">
                            {item.topic} · {item.difficulty} · {item.passed}/{item.total} tests · {item.runtime_ms} ms · {formatDate(item.created_at)}
                          </p>
                        </div>
                        <button type="button" className="secondary-btn px-2.5 py-1.5 text-[10px]" onClick={() => toggleSubmission(item.id)} aria-expanded={selected}>
                          <Code2 size={12} /> {selected ? 'Hide code' : 'View details'}
                        </button>
                      </div>
                      {selected && (
                        <div className="mt-3 rounded-lg border border-slate-100 bg-slate-50 p-3">
                          {submissionLoading && <p className="text-[10px] text-slate-500" role="status">Loading submission details…</p>}
                          {submissionError && (
                            <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-rose-700" role="alert">
                              <span>{submissionError}</span>
                              <button type="button" className="secondary-btn bg-white px-2 py-1 text-[10px]" onClick={() => setDetailRefresh((value) => value + 1)}>Retry</button>
                            </div>
                          )}
                          {!submissionLoading && !submissionError && submissionDetail?.id === item.id && (
                            <div className="space-y-3">
                              <div>
                                <div className="text-[9px] font-extrabold uppercase tracking-wide text-slate-500">Submitted code</div>
                                <pre className="mt-1 max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-950 p-3 font-mono text-[10px] leading-4 text-slate-100">{submissionDetail.code || '(empty)'}</pre>
                              </div>
                              {submissionDetail.results.length > 0 && (
                                <div>
                                  <div className="text-[9px] font-extrabold uppercase tracking-wide text-slate-500">Test results</div>
                                  <div className="mt-1 grid gap-1.5 sm:grid-cols-2">
                                    {submissionDetail.results.map((row, index) => (
                                      <div key={index} className={`flex items-start gap-2 rounded-lg border px-2.5 py-2 text-[10px] ${row.passed ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-rose-200 bg-rose-50 text-rose-800'}`}>
                                        {row.passed ? <CheckCircle2 size={13} className="mt-0.5 flex-none" /> : <XCircle size={13} className="mt-0.5 flex-none" />}
                                        <span>
                                          <b>Hidden test {index + 1}:</b> {row.passed ? 'Passed' : 'Failed'}
                                          {row.error && <span className="mt-0.5 block break-words text-[9px]">{row.error}</span>}
                                        </span>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              )}
                              {submissionDetail.timed_out && <p className="text-[10px] text-amber-800">The runner timed out on this submission.</p>}
                            </div>
                          )}
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
            {history && history.pages > 1 && (
              <div className="mt-3 flex items-center justify-between gap-2 border-t border-slate-100 pt-3">
                <button type="button" className="secondary-btn px-2 py-1.5 text-[10px]" disabled={historyPage <= 1 || historyLoading} onClick={() => { setHistoryPage((value) => Math.max(1, value - 1)); setSelectedSubmissionId(null); }} aria-label="Previous submission page">
                  <ChevronLeft size={12} /> Previous
                </button>
                <span className="text-[10px] font-bold text-slate-500">Page {history.page} of {history.pages} · {history.total} total</span>
                <button type="button" className="secondary-btn px-2 py-1.5 text-[10px]" disabled={historyPage >= history.pages || historyLoading} onClick={() => { setHistoryPage((value) => value + 1); setSelectedSubmissionId(null); }} aria-label="Next submission page">
                  Next <ChevronRight size={12} />
                </button>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
