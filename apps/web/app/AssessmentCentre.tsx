'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, ChevronDown, ClipboardList, Clock3, Code2, FileText, Play, RefreshCw, RotateCcw, Send, XCircle } from 'lucide-react';
import CodingLab from './CodingLab';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';

type Notify = (message: string) => void;
type AnswerDraft = { selected_option?: number; answer?: string; code?: string };

function apiError(payload: any, fallback: string): string {
  const detail = payload?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((row: any) => row?.msg || JSON.stringify(row)).join('; ') || fallback;
  }
  if (detail && typeof detail === 'object') {
    return detail.message || detail.code || JSON.stringify(detail);
  }
  return payload?.message || fallback;
}

function isAbortError(error: unknown): boolean {
  return Boolean(error && typeof error === 'object' && (error as { name?: string }).name === 'AbortError');
}

async function request(path: string, token: string, options: RequestInit & { timeoutMs?: number } = {}) {
  const { timeoutMs = 20000, signal, ...fetchOptions } = options;
  const controller = new AbortController();
  let timedOut = false;
  const timer = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const forwardAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener('abort', forwardAbort, { once: true });
  }
  try {
    let response: Response;
    try {
      response = await fetch(`${API}${path}`, {
        ...fetchOptions,
        signal: controller.signal,
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
          ...(fetchOptions.headers || {}),
        },
      });
    } catch (error) {
      if (timedOut) throw new Error('The request timed out. Please check your connection and try again.');
      if (signal?.aborted || isAbortError(error)) throw error;
      throw new Error('Could not reach the server. Check your connection and try again.');
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(apiError(data, `Request failed (${response.status})`));
    return data;
  } finally {
    window.clearTimeout(timer);
    signal?.removeEventListener('abort', forwardAbort);
  }
}

function attemptDraftKey(userId: string, attemptId: string): string {
  return `interniq:assessment-draft:v1:${encodeURIComponent(userId)}:${encodeURIComponent(attemptId)}`;
}

function formatType(value: string): string {
  if (value === 'mcq') return 'MCQ';
  if (value === 'technical') return 'Technical';
  if (value === 'coding') return 'Coding';
  if (value === 'mixed') return 'Mixed';
  return value || 'Assessment';
}

function formatSeconds(total: number): string {
  const safe = Math.max(0, Math.floor(total));
  const hours = Math.floor(safe / 3600);
  const minutes = Math.floor((safe % 3600) / 60);
  const seconds = safe % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  return hours > 0 ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`;
}

function levelClass(level?: string): string {
  if (level === 'strong') return 'pill-green';
  if (level === 'passed') return 'pill-blue';
  return 'pill-amber';
}

export function AssessmentResultView({ result, answers = [] }: { result: any; answers?: any[] }) {
  if (!result) return null;
  const answerMap = new Map<string, any>((answers || []).map((row: any) => [String(row.question_id), row]));
  const breakdown: any[] = Array.isArray(result.breakdown) ? result.breakdown : [];
  const level = result.passed ? (result.level === 'strong' ? 'Strong' : 'Passed') : 'Needs practice';
  return (
    <div className="space-y-4">
      <section className="panel">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="tag">ASSESSMENT RESULT</div>
            <h3 className="font-display text-xl font-extrabold mt-1">{result.title || 'Assessment result'}</h3>
            <p className="text-xs text-slate-500 mt-1">
              {formatType(result.assessment_type)} · {result.difficulty || 'intermediate'} · deterministic rubric grading
            </p>
          </div>
          <div className="flex items-center gap-3">
            <div className="text-right">
              <div className="font-display text-3xl font-extrabold text-indigo-600">{result.percent ?? 0}%</div>
              <div className="text-[10px] text-slate-500">{result.score ?? 0} / {result.max_score ?? 0} points</div>
            </div>
            <span className={`pill ${levelClass(result.level)}`}>{level}</span>
          </div>
        </div>
        <p className="text-xs text-slate-600 mt-4">{result.summary}</p>
        <div className="flex flex-wrap gap-2 mt-3 text-[10px]">
          <span className="pill pill-gray">Pass mark: {result.pass_score ?? 60}%</span>
          <span className="pill pill-gray">Time spent: {formatSeconds(Number(result.time_spent_seconds || 0))}</span>
          {result.time_limit_exceeded && <span className="pill pill-amber"><AlertTriangle size={12} /> Time limit exceeded</span>}
          <span className="pill pill-blue">Auto-graded</span>
        </div>
      </section>

      <div className="space-y-3">
        {breakdown.map((row: any) => {
          const qtype = row.question_type;
          const review = row.review || {};
          const submitted = answerMap.get(String(row.question_id));
          return (
            <article key={row.question_id || row.order} className="panel">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex items-start gap-3 min-w-0">
                  <span className="h-7 w-7 rounded-lg bg-slate-100 text-slate-600 grid place-items-center text-[11px] font-extrabold flex-none">{row.order}</span>
                  <div className="min-w-0">
                    <div className="flex flex-wrap gap-2 mb-1">
                      <span className="pill pill-blue">{formatType(qtype)}</span>
                      <span className={`pill ${row.awarded === row.points ? 'pill-green' : row.awarded > 0 ? 'pill-amber' : 'pill-gray'}`}>
                        {row.awarded} / {row.points} pts
                      </span>
                    </div>
                    <p className="text-xs font-bold whitespace-pre-wrap">{row.prompt}</p>
                  </div>
                </div>
              </div>

              <p className={`text-xs mt-3 ${row.awarded === row.points ? 'text-emerald-700' : 'text-slate-600'}`}>{row.feedback}</p>

              {submitted && qtype !== 'mcq' && (
                <div className="mt-3 rounded-xl bg-slate-50 border border-slate-100 p-3">
                  <div className="text-[10px] font-extrabold text-slate-500">YOUR SUBMISSION</div>
                  <pre className="text-[11px] whitespace-pre-wrap break-words mt-1 font-mono text-slate-700 max-h-56 overflow-auto">{qtype === 'coding' ? submitted.code : submitted.answer}</pre>
                </div>
              )}

              {qtype === 'mcq' && (
                <div className="mt-3 text-[11px] text-slate-600 space-y-1">
                  <div>Your selection: <b>{typeof review.selected_option === 'number' ? `Option ${review.selected_option + 1}` : 'Not answered'}</b></div>
                  {review.correct_answer && <div>Correct answer: <b className="text-emerald-700">{review.correct_answer}</b></div>}
                  {review.model_answer && <div className="text-slate-500">Why: {review.model_answer}</div>}
                </div>
              )}

              {qtype === 'technical' && (
                <div className="mt-3 text-[11px] text-slate-600 space-y-2">
                  <div className="flex flex-wrap gap-1.5 items-center">
                    <span className="text-slate-500">Rubric keywords:</span>
                    {(review.expected_keywords || []).map((kw: string) => (
                      <span key={kw} className={`pill ${(review.matched_keywords || []).includes(kw) ? 'pill-green' : 'pill-amber'}`}>{kw}</span>
                    ))}
                  </div>
                  {review.model_answer && (
                    <details className="rounded-lg border border-slate-100 bg-slate-50 p-2">
                      <summary className="cursor-pointer font-bold text-slate-600 flex items-center gap-1"><ChevronDown size={12} /> Reference answer</summary>
                      <p className="mt-2 text-slate-600 whitespace-pre-wrap">{review.model_answer}</p>
                    </details>
                  )}
                </div>
              )}

              {qtype === 'coding' && (
                <div className="mt-3 text-[11px] text-slate-600 space-y-2">
                  <div className="flex flex-wrap gap-2">
                    <span className="pill pill-gray">Runner: {review.test_summary?.mode === 'python' ? 'Python sandbox' : 'Static review'}</span>
                    {review.test_summary?.mode === 'python' && typeof review.test_summary?.passed === 'number' && (
                      <span className={`pill ${review.test_summary?.passed === review.test_summary?.total ? 'pill-green' : 'pill-amber'}`}>
                        Hidden tests: {review.test_summary.passed}/{review.test_summary.total}
                      </span>
                    )}
                    {review.test_summary?.mode !== 'python' && (
                      <span className="pill pill-gray">Checks: {(review.test_summary?.checks_passed || []).length}/{review.test_summary?.checks_total || 3}</span>
                    )}
                  </div>
                  {review.test_summary?.error && <div className="text-amber-700">Runner note: {review.test_summary.error}</div>}
                  {Array.isArray(review.test_summary?.errors) && review.test_summary.errors.length > 0 && (
                    <div className="text-amber-700">Tests raised: {review.test_summary.errors.join(', ')}</div>
                  )}
                  {review.model_answer && (
                    <details className="rounded-lg border border-slate-100 bg-slate-50 p-2">
                      <summary className="cursor-pointer font-bold text-slate-600 flex items-center gap-1"><ChevronDown size={12} /> Reference solution</summary>
                      <pre className="mt-2 font-mono text-[11px] whitespace-pre-wrap text-slate-700">{review.model_answer}</pre>
                    </details>
                  )}
                </div>
              )}
            </article>
          );
        })}
      </div>
      {result.disclaimer && <p className="text-[10px] text-slate-400">{result.disclaimer}</p>}
    </div>
  );
}

export default function AssessmentCentre({ token, notify, userId }: { token: string; notify: Notify; userId: string }) {
  const [assessments, setAssessments] = useState<any[]>([]);
  const [attempts, setAttempts] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState('');
  const [activeAttempt, setActiveAttempt] = useState<any | null>(null);
  const [drafts, setDrafts] = useState<Record<string, AnswerDraft>>({});
  const [result, setResult] = useState<any | null>(null);
  const [reviewAnswers, setReviewAnswers] = useState<any[]>([]);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [showCodingLab, setShowCodingLab] = useState(false);
  const draftWarnedRef = useRef(false);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setLoadError('');
    try {
      const [list, history] = await Promise.all([
        request('/assessments', token, { signal }),
        request('/assessments/attempts', token, { signal }),
      ]);
      if (signal?.aborted) return;
      setAssessments(Array.isArray(list) ? list : []);
      setAttempts(Array.isArray(history) ? history : []);
    } catch (err: any) {
      if (signal?.aborted || isAbortError(err)) return;
      setLoadError(err?.message || 'Could not load assessments.');
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  useEffect(() => {
    if (!activeAttempt) return;
    setNowMs(Date.now());
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [activeAttempt]);

  // Warn before leaving while a timed attempt is open; answers are also cached locally.
  useEffect(() => {
    if (!activeAttempt || activeAttempt.status === 'completed') return undefined;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [activeAttempt]);

  // Persist answers per attempt so pause, navigating to the coding lab, or reload does not lose work.
  useEffect(() => {
    if (!activeAttempt || activeAttempt.status === 'completed') return;
    try {
      localStorage.setItem(attemptDraftKey(userId, activeAttempt.id), JSON.stringify({ drafts, savedAt: Date.now() }));
    } catch (err) {
      if (!draftWarnedRef.current) {
        draftWarnedRef.current = true;
        notify('Could not cache this attempt in your browser. Submit before closing the page.');
      }
    }
  }, [activeAttempt, drafts, notify, userId]);

  const beginAttempt = (attempt: any) => {
    if (!attempt) return;
    if (attempt.status === 'completed') {
      setActiveAttempt(null);
      setResult(attempt.result);
      setReviewAnswers(attempt.answers || []);
      return;
    }
    setResult(null);
    setReviewAnswers([]);
    setActiveAttempt(attempt);
    const nextDrafts: Record<string, AnswerDraft> = {};
    for (const question of attempt.questions || []) {
      if (question.question_type === 'mcq') nextDrafts[question.id] = { selected_option: undefined };
      else if (question.question_type === 'technical') nextDrafts[question.id] = { answer: '' };
      else nextDrafts[question.id] = { code: question.starter_code || '' };
    }
    if (attempt.id) {
      try {
        const savedRaw = localStorage.getItem(attemptDraftKey(userId, attempt.id));
        if (savedRaw) {
          const saved = JSON.parse(savedRaw);
          const savedDrafts = saved && typeof saved === 'object' ? saved.drafts : null;
          if (savedDrafts && typeof savedDrafts === 'object') {
            for (const question of attempt.questions || []) {
              const value = savedDrafts[question.id];
              if (!value || typeof value !== 'object') continue;
              if (question.question_type === 'mcq' && typeof value.selected_option === 'number') {
                nextDrafts[question.id] = { selected_option: value.selected_option };
              } else if (question.question_type === 'technical' && typeof value.answer === 'string') {
                nextDrafts[question.id] = { answer: value.answer };
              } else if (question.question_type === 'coding' && typeof value.code === 'string') {
                nextDrafts[question.id] = { code: value.code };
              }
            }
          }
        }
      } catch (err) {
        notify('Could not restore cached answers for this attempt; starting from a fresh draft.');
      }
    }
    setDrafts(nextDrafts);
  };

  const pauseAttempt = () => {
    if (!activeAttempt) return;
    setActiveAttempt(null);
    notify('Attempt paused. Your answers are saved on this device; resume from the assessment centre.');
  };

  const startAttempt = async (assessmentId: string) => {
    if (busy) return;
    setBusy(`start-${assessmentId}`);
    try {
      const data = await request(`/assessments/${assessmentId}/attempts`, token, { method: 'POST' });
      beginAttempt(data);
      notify(data?.status === 'in_progress' ? 'Attempt ready. Good luck.' : 'Attempt resumed.');
      await load();
    } catch (err: any) {
      notify(err?.message || 'Could not start the attempt.');
    } finally {
      setBusy('');
    }
  };

  const resumeAttempt = async (attemptId: string) => {
    if (busy) return;
    setBusy(`resume-${attemptId}`);
    try {
      const data = await request(`/assessments/attempts/${attemptId}`, token);
      beginAttempt(data);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err: any) {
      notify(err?.message || 'Could not load the attempt.');
    } finally {
      setBusy('');
    }
  };

  const openHistory = async (attemptId: string) => {
    if (busy) return;
    setBusy(`history-${attemptId}`);
    try {
      const data = await request(`/assessments/attempts/${attemptId}`, token);
      beginAttempt(data);
      if (data.status === 'completed') window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err: any) {
      notify(err?.message || 'Could not load the attempt.');
    } finally {
      setBusy('');
    }
  };

  const submitAttempt = async () => {
    if (!activeAttempt || busy) return;
    const questions: any[] = activeAttempt.questions || [];
    const payload: any[] = [];
    for (const question of questions) {
      const draft = drafts[question.id] || {};
      if (question.question_type === 'mcq') {
        if (draft.selected_option === undefined || draft.selected_option === null) {
          notify(`Select an option for question ${question.order} before submitting.`);
          return;
        }
        payload.push({ question_id: question.id, selected_option: draft.selected_option });
      } else if (question.question_type === 'technical') {
        const text = (draft.answer || '').trim();
        if (!text) {
          notify(`Write an answer for question ${question.order} before submitting.`);
          return;
        }
        payload.push({ question_id: question.id, answer: text });
      } else {
        const code = draft.code || '';
        if (!code.trim()) {
          notify(`Write code for question ${question.order} before submitting.`);
          return;
        }
        payload.push({ question_id: question.id, code });
      }
    }
    setBusy('submit');
    const submittedAttemptId = activeAttempt.id;
    try {
      const data = await request(`/assessments/attempts/${submittedAttemptId}/submit`, token, {
        method: 'POST',
        body: JSON.stringify({ answers: payload }),
        timeoutMs: 60000,
      });
      try { localStorage.removeItem(attemptDraftKey(userId, submittedAttemptId)); } catch {}
      setActiveAttempt(null);
      setResult(data.result);
      setReviewAnswers(data.answers || []);
      notify(`Assessment submitted · ${data.result?.percent ?? 0}%`);
      await load();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err: any) {
      notify(err?.message || 'Could not submit the attempt.');
    } finally {
      setBusy('');
    }
  };

  const updateDraft = (questionId: string, patch: AnswerDraft) => {
    setDrafts(prev => ({ ...prev, [questionId]: { ...(prev[questionId] || {}), ...patch } }));
  };

  const secondsLeft = activeAttempt?.expires_at
    ? Math.max(0, Math.floor((new Date(activeAttempt.expires_at).getTime() - nowMs) / 1000))
    : null;
  const timeUp = secondsLeft !== null && secondsLeft <= 0;
  const answeredCount = activeAttempt
    ? (activeAttempt.questions || []).filter((q: any) => {
        const d = drafts[q.id] || {};
        if (q.question_type === 'mcq') return d.selected_option !== undefined && d.selected_option !== null;
        if (q.question_type === 'technical') return Boolean((d.answer || '').trim());
        return Boolean((d.code || '').trim());
      }).length
    : 0;

  if (showCodingLab) {
    return <CodingLab userId={userId} token={token} notify={notify} onBack={() => setShowCodingLab(false)} />;
  }

  if (activeAttempt) {
    const questions: any[] = activeAttempt.questions || [];
    return (
      <div className="space-y-4">
        <section className="panel">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="tag">IN PROGRESS · {formatType(activeAttempt.assessment_type)}</div>
              <h2 className="font-display text-xl font-extrabold mt-1">{activeAttempt.assessment_title}</h2>
              <p className="text-[11px] text-slate-500 mt-1">
                Attempt started {activeAttempt.started_at ? new Date(activeAttempt.started_at).toLocaleString() : 'now'} · {answeredCount}/{questions.length} answered
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button className="secondary-btn" onClick={() => setShowCodingLab(true)}>
                <Code2 size={14} /> Coding lab
              </button>
              {secondsLeft !== null && (
                <span className={`pill ${timeUp ? 'pill-amber' : secondsLeft <= 60 ? 'pill-amber' : 'pill-blue'}`}>
                  <Clock3 size={12} /> {timeUp ? 'Time is up' : formatSeconds(secondsLeft)}
                </span>
              )}
              <button className="secondary-btn" onClick={pauseAttempt} disabled={busy === 'submit'}>
                Pause &amp; exit
              </button>
            </div>
          </div>
          {timeUp && (
            <p className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-[11px] text-amber-800 flex gap-2">
              <AlertTriangle size={15} className="flex-none" />
              The time limit has been reached. You can still submit; late submissions are accepted and flagged in the result.
            </p>
          )}
          <p className="text-[10px] text-slate-400 mt-3">
            Your answers are cached on this device as you type and graded only when you submit. You cannot change this assessment&apos;s questions, and attempts are limited.
          </p>
        </section>

        {questions.map((question: any) => {
          const draft = drafts[question.id] || {};
          return (
            <section key={question.id} className="panel">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex items-start gap-3 min-w-0">
                  <span className="h-7 w-7 rounded-lg bg-indigo-50 text-indigo-600 grid place-items-center text-[11px] font-extrabold flex-none">{question.order}</span>
                  <div className="min-w-0">
                    <div className="flex flex-wrap gap-2 mb-1">
                      <span className="pill pill-blue">{formatType(question.question_type)}</span>
                      <span className="pill pill-gray">{question.points} pts</span>
                    </div>
                    <p className="text-xs font-bold whitespace-pre-wrap">{question.prompt}</p>
                  </div>
                </div>
              </div>

              {question.question_type === 'mcq' && (
                <div className="mt-3 grid gap-2">
                  {(question.options || []).map((option: string, index: number) => {
                    const selected = draft.selected_option === index;
                    return (
                      <button
                        key={index}
                        type="button"
                        onClick={() => updateDraft(question.id, { selected_option: index })}
                        className={`flex items-start gap-3 rounded-xl border p-3 text-left text-xs transition ${selected ? 'border-indigo-400 bg-indigo-50 text-indigo-900' : 'border-slate-200 bg-white hover:border-indigo-200'}`}
                      >
                        <span className={`h-5 w-5 rounded-full border grid place-items-center text-[10px] font-extrabold flex-none ${selected ? 'border-indigo-500 bg-indigo-500 text-white' : 'border-slate-300 text-slate-500'}`}>
                          {String.fromCharCode(65 + index)}
                        </span>
                        <span className="pt-0.5">{option}</span>
                      </button>
                    );
                  })}
                </div>
              )}

              {question.question_type === 'technical' && (
                <div className="mt-3">
                  <textarea
                    className="field h-36 py-3"
                    placeholder="Write a clear, structured answer. Explain the concept and give a concrete example."
                    maxLength={6000}
                    value={draft.answer || ''}
                    onChange={e => updateDraft(question.id, { answer: e.target.value })}
                  />
                  <div className="text-[10px] text-slate-400 mt-1">{(draft.answer || '').length} / 6000 characters · graded against key concepts</div>
                </div>
              )}

              {question.question_type === 'coding' && (
                <div className="mt-3">
                  <div className="flex flex-wrap gap-2 mb-2 text-[10px]">
                    <span className="pill pill-gray"><Code2 size={12} /> Python 3</span>
                    {question.function_name && <span className="pill pill-blue">Implement {question.function_name}(...)</span>}
                  </div>
                  <textarea
                    className="field h-72 py-3 font-mono text-[12px] leading-5"
                    spellCheck={false}
                    maxLength={20000}
                    placeholder={question.starter_code || 'def solution(...):\n    pass'}
                    value={draft.code || ''}
                    onChange={e => updateDraft(question.id, { code: e.target.value })}
                  />
                  <div className="text-[10px] text-slate-400 mt-1">
                    Use plain Python only: imports, file access, dunder attributes and dynamic evaluation are blocked. Hidden test cases run on submit when the sandbox runner is enabled; otherwise static checks are used.
                  </div>
                </div>
              )}
            </section>
          );
        })}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <button className="secondary-btn" onClick={pauseAttempt} disabled={busy === 'submit'}>
            Pause &amp; exit
          </button>
          <button className="primary-btn" onClick={submitAttempt} disabled={busy === 'submit'}>
            {busy === 'submit' ? 'Grading attempt…' : 'Submit assessment'} <Send size={14} />
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <section className="panel">
        <div className="flex flex-wrap gap-3 items-center">
          <div className="h-11 w-11 rounded-2xl bg-indigo-100 text-indigo-600 grid place-items-center"><ClipboardList size={20} /></div>
          <div className="flex-1 min-w-[220px]">
            <div className="tag">ASSESSMENT CENTRE</div>
            <h3 className="font-display text-xl font-extrabold mt-1">Timed coding, technical and MCQ assessments.</h3>
            <p className="text-xs text-slate-500 mt-1">
              Assessments are created by verified recruiters. Linked assessments unlock after you apply to the internship.
              Grading is deterministic: MCQ answers are exact, technical answers use keyword rubrics, and code is tested in a restricted runner or reviewed statically.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button className="primary-btn" onClick={() => setShowCodingLab(true)}>
              <Code2 size={14} /> Open coding lab
            </button>
            <button className="secondary-btn" onClick={() => void load()} disabled={loading}>
              <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> Refresh
            </button>
          </div>
        </div>
      </section>

      {loadError && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[11px] text-rose-800" role="alert">
          <span><b>Could not load assessments.</b> {loadError}</span>
          <button type="button" className="secondary-btn bg-white" onClick={() => void load()} disabled={loading}>
            <RefreshCw size={12} className={loading ? 'animate-spin' : ''} /> Retry
          </button>
        </div>
      )}

      {result && (
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="font-display font-extrabold text-sm">Latest result</h3>
            <button className="secondary-btn" onClick={() => { setResult(null); setReviewAnswers([]); }}>
              <RotateCcw size={13} /> Back to assessments
            </button>
          </div>
          <AssessmentResultView result={result} answers={reviewAnswers} />
        </div>
      )}

      <section>
        <div className="section-head">
          <div><h3>Available assessments</h3><p>{loading ? 'Loading…' : `${assessments.length} published assessment${assessments.length === 1 ? '' : 's'} available to you`}</p></div>
        </div>
        {!loading && assessments.length === 0 && (
          <div className="empty panel">
            No published assessments are available yet. Assessments linked to an internship appear here after you apply.
          </div>
        )}
        <div className="grid gap-3 lg:grid-cols-2">
          {assessments.map((item: any) => {
            const state = item.my_attempts || {};
            const hasActive = Boolean(state.active_attempt_id);
            const canStart = Boolean(state.can_start);
            return (
              <article key={item.id} className="panel flex flex-col gap-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap gap-1.5 mb-2">
                      <span className="pill pill-blue">{formatType(item.assessment_type)}</span>
                      <span className="pill pill-gray">{item.difficulty}</span>
                      {item.internship_title && <span className="pill pill-green">Linked: {item.internship_title}</span>}
                    </div>
                    <h4 className="font-display font-extrabold text-sm">{item.title}</h4>
                    <p className="text-[11px] text-slate-500 mt-1">{item.company_name || 'InternIQ recruiter'}</p>
                  </div>
                  {state.best_score !== null && state.best_score !== undefined && (
                    <div className="text-right flex-none">
                      <div className="font-display text-xl font-extrabold text-indigo-600">{state.best_score}%</div>
                      <div className="text-[9px] text-slate-400">best score</div>
                    </div>
                  )}
                </div>
                {item.description && <p className="text-xs text-slate-600">{item.description}</p>}
                <div className="flex flex-wrap gap-2 text-[10px]">
                  <span className="pill pill-gray"><Clock3 size={11} /> {item.duration_minutes} min</span>
                  <span className="pill pill-gray"><FileText size={11} /> {item.question_count} questions</span>
                  <span className="pill pill-gray">{item.total_points} points</span>
                  <span className="pill pill-gray">Pass: {item.pass_score}%</span>
                  <span className="pill pill-gray">Attempts left: {state.attempts_remaining ?? item.max_attempts}</span>
                </div>
                {(item.skills || []).length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {item.skills.map((skill: string) => <span key={skill} className="pill pill-blue">{skill}</span>)}
                  </div>
                )}
                <div className="mt-auto flex flex-wrap gap-2 pt-1">
                  {hasActive ? (
                    <button className="primary-btn" disabled={!!busy} onClick={() => resumeAttempt(state.active_attempt_id)}>
                      {busy === `resume-${state.active_attempt_id}` ? 'Loading…' : 'Resume attempt'} <Play size={13} />
                    </button>
                  ) : canStart ? (
                    <button className="primary-btn" disabled={!!busy} onClick={() => startAttempt(item.id)}>
                      {busy === `start-${item.id}` ? 'Starting…' : state.attempts_used > 0 ? 'Retake assessment' : 'Start assessment'} <Play size={13} />
                    </button>
                  ) : (
                    <span className="pill pill-gray"><XCircle size={12} /> No attempts remaining</span>
                  )}
                  {state.latest_attempt?.status === 'completed' && state.latest_attempt?.id && (
                    <button className="secondary-btn" disabled={!!busy} onClick={() => openHistory(state.latest_attempt.id)}>
                      View latest result
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      </section>

      <section>
        <div className="section-head">
          <div><h3>My assessment history</h3><p>Completed and in-progress attempts</p></div>
        </div>
        {attempts.length === 0 && !loading && <div className="empty panel">You have not started an assessment yet.</div>}
        <div className="grid gap-2">
          {attempts.map((attempt: any) => (
            <article key={attempt.id} className="panel flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <b className="text-xs">{attempt.assessment_title}</b>
                  <span className="pill pill-gray">{formatType(attempt.assessment_type)}</span>
                  {attempt.status === 'completed' ? (
                    <span className={`pill ${attempt.passed ? 'pill-green' : 'pill-amber'}`}>
                      {attempt.passed ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                      {attempt.passed ? 'Passed' : 'Below pass mark'}
                    </span>
                  ) : (
                    <span className="pill pill-blue">In progress</span>
                  )}
                  {attempt.time_limit_exceeded && <span className="pill pill-amber"><AlertTriangle size={11} /> Late</span>}
                </div>
                <p className="text-[10px] text-slate-500 mt-1">
                  {attempt.status === 'completed'
                    ? `Submitted ${attempt.submitted_at ? new Date(attempt.submitted_at).toLocaleString() : ''}`
                    : `Started ${attempt.started_at ? new Date(attempt.started_at).toLocaleString() : ''}`}
                </p>
              </div>
              <div className="flex items-center gap-3">
                {attempt.status === 'completed' && (
                  <div className="text-right">
                    <div className="font-display font-extrabold text-indigo-600">{attempt.percent ?? 0}%</div>
                    <div className="text-[9px] text-slate-400">{attempt.score}/{attempt.max_score} pts</div>
                  </div>
                )}
                <button className="secondary-btn" disabled={!!busy} onClick={() => openHistory(attempt.id)}>
                  {busy === `history-${attempt.id}` ? 'Loading…' : attempt.status === 'completed' ? 'View result' : 'Resume'}
                </button>
              </div>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
