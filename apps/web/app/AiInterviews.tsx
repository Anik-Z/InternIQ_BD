'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AlertTriangle, ArrowLeft, ArrowRight, CheckCircle2, ChevronDown, Clock3, FileText, Lightbulb, ListChecks, Loader2, Mic, MicOff, Play, RefreshCw, Send, Sparkles, Square, Target, Volume2, VolumeX } from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';

type Notify = (message: string) => void;
type InputMode = 'text' | 'voice';
type AnswerMeta = { input_mode: InputMode; duration_seconds?: number };

function apiError(payload: any, fallback: string): string {
  const detail = payload?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((row: any) => row?.msg || JSON.stringify(row)).join('; ') || fallback;
  }
  if (detail && typeof detail === 'object') {
    let message = detail.message || detail.code || JSON.stringify(detail);
    if (Array.isArray(detail.missing_question_numbers) && detail.missing_question_numbers.length) {
      message += ` Missing: Q${detail.missing_question_numbers.join(', Q')}.`;
    }
    return message;
  }
  return payload?.message || fallback;
}

async function request(path: string, token: string, options: RequestInit = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
      ...(options.headers || {}),
    },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(apiError(data, `Request failed (${response.status})`));
  return data;
}

function readinessLabel(level?: string): string {
  if (level === 'strong') return 'Strong';
  if (level === 'developing') return 'Developing';
  if (level === 'needs_practice') return 'Needs practice';
  return level || '—';
}

function readinessClass(level?: string): string {
  if (level === 'strong') return 'pill-green';
  if (level === 'developing') return 'pill-blue';
  return 'pill-amber';
}

function formatDuration(seconds?: number | null): string {
  const safe = Math.max(0, Math.round(Number(seconds || 0)));
  if (safe < 60) return `${safe}s`;
  const minutes = Math.floor(safe / 60);
  const rest = safe % 60;
  return `${minutes}m ${rest}s`;
}

function InterviewReportView({ report }: { report: any }) {
  const dimensions: any[] = Array.isArray(report.dimensions) ? report.dimensions : [];
  const delivery = report.delivery || {};
  return (
    <div className="space-y-4">
      <section className="panel">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="tag">MOCK INTERVIEW REPORT</div>
            <h3 className="font-display text-2xl font-extrabold mt-1">{report.role_title}</h3>
            <p className="text-[11px] text-slate-500 mt-1">
              {report.interview_type} interview · {report.difficulty} · {report.mode} mode · generated {report.generated_at ? new Date(report.generated_at).toLocaleString() : ''}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <div className="text-right">
              <div className="font-display text-4xl font-extrabold text-indigo-600">{report.overall_score ?? 0}</div>
              <div className="text-[10px] text-slate-400">out of 100</div>
            </div>
            <span className={`pill ${readinessClass(report.readiness_level)}`}>{readinessLabel(report.readiness_level)}</span>
          </div>
        </div>
        <p className="text-xs text-slate-600 mt-4">{report.recommendation}</p>
        {report.coach_note && (
          <div className="mt-3 rounded-xl border border-indigo-100 bg-indigo-50 p-3 flex gap-2">
            <Sparkles size={15} className="text-indigo-600 flex-none mt-0.5" />
            <div>
              <div className="text-[10px] font-extrabold text-indigo-600">COACH NOTE</div>
              <p className="text-xs text-slate-700 mt-1">{report.coach_note}</p>
            </div>
          </div>
        )}
        <div className="flex flex-wrap gap-2 mt-3 text-[10px]">
          <span className="pill pill-blue">Scoring: {report.evaluation_type === 'deterministic_rubric' ? 'Deterministic rubric' : report.evaluation_type}</span>
          <span className="pill pill-gray">Source: {report.source}</span>
        </div>
      </section>

      <section className="grid gap-3 md:grid-cols-2">
        {dimensions.map((dim: any) => (
          <article key={dim.name} className="panel">
            <div className="flex items-center justify-between gap-2">
              <div>
                <div className="text-xs font-extrabold">{dim.label}</div>
                <div className="text-[10px] text-slate-400">Weight {Math.round((dim.weight || 0) * 100)}%</div>
              </div>
              <div className="font-display text-xl font-extrabold text-indigo-600">{dim.score}<span className="text-xs text-slate-400">/100</span></div>
            </div>
            <div className="progress-track mt-3">
              <div className="progress-fill" style={{ width: `${Math.max(0, Math.min(100, dim.score || 0))}%` }} />
            </div>
            <p className="text-[11px] text-slate-600 mt-2">{dim.feedback}</p>
          </article>
        ))}
      </section>

      <section className="grid gap-3 lg:grid-cols-2">
        <article className="panel">
          <div className="flex items-center gap-2"><Volume2 size={15} className="text-indigo-600" /><h4 className="font-display font-extrabold text-sm">Voice &amp; delivery</h4></div>
          <div className="grid grid-cols-2 gap-2 mt-3 text-[11px]">
            <div className="rounded-xl bg-slate-50 p-3"><div className="text-slate-400 text-[10px]">VOICE ANSWERS</div><div className="font-extrabold text-base mt-1">{delivery.voice_answers ?? 0}</div></div>
            <div className="rounded-xl bg-slate-50 p-3"><div className="text-slate-400 text-[10px]">TYPED ANSWERS</div><div className="font-extrabold text-base mt-1">{delivery.text_answers ?? 0}</div></div>
            <div className="rounded-xl bg-slate-50 p-3"><div className="text-slate-400 text-[10px]">SPEAKING TIME</div><div className="font-extrabold text-base mt-1">{formatDuration(delivery.total_speaking_seconds)}</div></div>
            <div className="rounded-xl bg-slate-50 p-3"><div className="text-slate-400 text-[10px]">AVG WORDS / MIN</div><div className="font-extrabold text-base mt-1">{delivery.average_words_per_minute ?? '—'}</div></div>
          </div>
          <p className="text-[10px] text-slate-500 mt-3">{delivery.note || 'Browser voice input is transcribed in the browser; no audio is uploaded or saved.'}</p>
          <div className="flex flex-wrap gap-2 mt-2 text-[10px]">
            <span className="pill pill-green">Audio stored: {delivery.audio_stored ? 'Yes' : 'No'}</span>
            <span className="pill pill-gray">Comfortable pace: 80–180 WPM</span>
          </div>
        </article>

        <article className="panel">
          <div className="flex items-center gap-2"><Lightbulb size={15} className="text-amber-600" /><h4 className="font-display font-extrabold text-sm">Next steps</h4></div>
          <ul className="mt-3 space-y-2">
            {(report.next_steps || []).map((step: string, index: number) => (
              <li key={index} className="flex gap-2 text-[11px] text-slate-600"><span className="h-4 w-4 rounded-full bg-indigo-50 text-indigo-600 grid place-items-center text-[9px] font-extrabold flex-none">{index + 1}</span>{step}</li>
            ))}
          </ul>
        </article>
      </section>

      <section className="grid gap-3 lg:grid-cols-2">
        <article className="panel">
          <div className="flex items-center gap-2"><CheckCircle2 size={15} className="text-emerald-600" /><h4 className="font-display font-extrabold text-sm">Strengths</h4></div>
          <ul className="mt-3 space-y-2">
            {(report.strengths || []).map((item: string, index: number) => <li key={index} className="text-[11px] text-slate-600">• {item}</li>)}
          </ul>
        </article>
        <article className="panel">
          <div className="flex items-center gap-2"><Target size={15} className="text-amber-600" /><h4 className="font-display font-extrabold text-sm">Improvement areas</h4></div>
          <ul className="mt-3 space-y-2">
            {(report.improvement_areas || []).map((item: string, index: number) => <li key={index} className="text-[11px] text-slate-600">• {item}</li>)}
          </ul>
        </article>
      </section>

      <section>
        <div className="section-head">
          <div><h3>Question-by-question feedback</h3><p>How each answer matched the rubric and structure signals</p></div>
        </div>
        <div className="space-y-3">
          {(report.question_feedback || []).map((row: any) => (
            <article key={row.question_index} className="panel">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex flex-wrap gap-2 mb-1">
                    <span className="pill pill-blue">Q{(row.question_index ?? 0) + 1}</span>
                    <span className="pill pill-gray">{row.kind}</span>
                  </div>
                  <p className="text-xs font-bold whitespace-pre-wrap">{row.prompt}</p>
                </div>
                <span className={`pill ${row.score >= 75 ? 'pill-green' : row.score >= 50 ? 'pill-amber' : 'pill-gray'}`}>{row.score}/100</span>
              </div>
              <p className="text-[11px] text-slate-600 mt-2">{row.feedback}</p>
              {row.answer_excerpt && (
                <div className="mt-2 rounded-xl bg-slate-50 border border-slate-100 p-3">
                  <div className="text-[10px] font-extrabold text-slate-500">YOUR ANSWER (EXCERPT)</div>
                  <p className="text-[11px] text-slate-600 mt-1 whitespace-pre-wrap">{row.answer_excerpt}</p>
                </div>
              )}
              <div className="mt-3 flex flex-wrap gap-1.5 text-[10px]">
                {(row.matched_keywords || []).map((kw: string) => <span key={`m-${kw}`} className="pill pill-green">✓ {kw}</span>)}
                {(row.missing_keywords || []).map((kw: string) => <span key={`x-${kw}`} className="pill pill-amber">Missing: {kw}</span>)}
                {(row.structure_signals || []).map((signal: string) => <span key={signal} className="pill pill-blue">{signal}</span>)}
              </div>
              {row.sample_answer && (
                <details className="mt-3 rounded-lg border border-slate-100 bg-slate-50 p-2">
                  <summary className="cursor-pointer text-[11px] font-bold text-slate-600 flex items-center gap-1"><ChevronDown size={12} /> Sample answer</summary>
                  <p className="text-[11px] text-slate-600 mt-2 whitespace-pre-wrap">{row.sample_answer}</p>
                </details>
              )}
            </article>
          ))}
        </div>
      </section>

      {(report.recommended_resources || []).length > 0 && (
        <section className="panel">
          <div className="flex items-center gap-2"><FileText size={15} className="text-indigo-600" /><h4 className="font-display font-extrabold text-sm">Recommended learning resources</h4></div>
          <div className="grid gap-2 mt-3 md:grid-cols-2">
            {report.recommended_resources.map((resource: any) => (
              <a key={resource.id} href={resource.source_url} target="_blank" rel="noopener noreferrer" className="rounded-xl border border-slate-200 p-3 hover:border-indigo-300 transition block">
                <div className="flex items-start justify-between gap-2">
                  <b className="text-xs">{resource.title}</b>
                  <span className="pill pill-blue capitalize">{resource.access_level}</span>
                </div>
                <div className="text-[10px] text-slate-500 mt-1">{resource.category}{resource.matched_skills?.length ? ` · matches: ${resource.matched_skills.join(', ')}` : ''}</div>
              </a>
            ))}
          </div>
        </section>
      )}

      <p className="text-[10px] text-slate-400">{report.disclaimer || 'Practice feedback only; not a hiring decision or guarantee.'}</p>
    </div>
  );
}

export default function AiInterviews({ token, notify }: { token: string; notify: Notify }) {
  const [sessions, setSessions] = useState<any[]>([]);
  const [internships, setInternships] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [setup, setSetup] = useState({
    role_title: 'Software Engineer Intern',
    interview_type: 'Technical',
    difficulty: 'intermediate',
    mode: 'text',
    question_count: '5',
    internship_id: '',
  });
  const [active, setActive] = useState<any | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [drafts, setDrafts] = useState<Record<number, string>>({});
  const [meta, setMeta] = useState<Record<number, AnswerMeta>>({});
  const [report, setReport] = useState<any | null>(null);
  const [voiceSupported, setVoiceSupported] = useState(false);
  const [recording, setRecording] = useState(false);
  const [interim, setInterim] = useState('');
  const [speaking, setSpeaking] = useState(false);

  const recognitionRef = useRef<any>(null);
  const startedAtRef = useRef<number>(0);
  const baseAnswerRef = useRef<string>('');
  const speakingRef = useRef(false);

  const load = useCallback(async () => {
    try {
      const list = await request('/ai-interviews', token);
      setSessions(Array.isArray(list) ? list : []);
    } catch (err: any) {
      notify(err?.message || 'Could not load interview history.');
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const [list, jobs] = await Promise.all([
          request('/ai-interviews', token),
          request('/internships', token).catch(() => []),
        ]);
        if (cancelled) return;
        setSessions(Array.isArray(list) ? list : []);
        setInternships(Array.isArray(jobs) ? jobs : []);
      } catch (err: any) {
        if (!cancelled) notify(err?.message || 'Could not load interview history.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [token]);

  useEffect(() => {
    const Ctor = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    setVoiceSupported(Boolean(Ctor));
    return () => {
      try { recognitionRef.current?.stop(); } catch { /* ignore */ }
      try { window.speechSynthesis?.cancel(); } catch { /* ignore */ }
    };
  }, []);

  const stopSpeaking = () => {
    try {
      window.speechSynthesis?.cancel();
    } catch { /* ignore */ }
    speakingRef.current = false;
    setSpeaking(false);
  };

  const speakQuestion = (prompt: string) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
      notify('Read-aloud is not supported in this browser.');
      return;
    }
    stopSpeaking();
    const utterance = new SpeechSynthesisUtterance(prompt);
    utterance.lang = 'en-US';
    utterance.rate = 0.98;
    utterance.onend = () => { speakingRef.current = false; setSpeaking(false); };
    utterance.onerror = () => { speakingRef.current = false; setSpeaking(false); };
    speakingRef.current = true;
    setSpeaking(true);
    window.speechSynthesis.speak(utterance);
  };

  const openSession = (data: any, startAtFirstUnanswered = false) => {
    const answers: any[] = Array.isArray(data.answers) ? data.answers : [];
    const nextDrafts: Record<number, string> = {};
    const nextMeta: Record<number, AnswerMeta> = {};
    for (const answer of answers) {
      nextDrafts[answer.question_index] = answer.answer || '';
      nextMeta[answer.question_index] = {
        input_mode: answer.input_mode === 'voice' ? 'voice' : 'text',
        duration_seconds: answer.duration_seconds ?? undefined,
      };
    }
    let firstUnanswered = 0;
    for (let index = 0; index < (data.questions || []).length; index += 1) {
      if (!(nextDrafts[index] || '').trim()) { firstUnanswered = index; break; }
    }
    setActive(data);
    setDrafts(nextDrafts);
    setMeta(nextMeta);
    setCurrentIndex(startAtFirstUnanswered ? firstUnanswered : 0);
    setReport(data.status === 'completed' && data.report ? data.report : null);
    setInterim('');
  };

  const resetWorkspace = () => {
    if (recording) stopRecording();
    stopSpeaking();
    setActive(null);
    setReport(null);
    setDrafts({});
    setMeta({});
    setCurrentIndex(0);
    setInterim('');
  };

  const startInterview = async () => {
    if (busy) return;
    if (setup.role_title.trim().length < 2) {
      notify('Enter the role you are preparing for.');
      return;
    }
    setBusy('start');
    try {
      const payload: any = {
        role_title: setup.role_title.trim(),
        interview_type: setup.interview_type,
        difficulty: setup.difficulty,
        mode: setup.mode,
        question_count: Number(setup.question_count),
      };
      if (setup.internship_id) payload.internship_id = setup.internship_id;
      const data = await request('/ai-interviews', token, { method: 'POST', body: JSON.stringify(payload) });
      openSession(data);
      notify(data.notice || 'Interview session started.');
      await load();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err: any) {
      notify(err?.message || 'Could not start the interview.');
    } finally {
      setBusy('');
    }
  };

  const openHistory = async (sessionId: string) => {
    if (busy) return;
    setBusy(`open-${sessionId}`);
    try {
      const data = await request(`/ai-interviews/${sessionId}`, token);
      openSession(data, data.status === 'in_progress');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err: any) {
      notify(err?.message || 'Could not load the interview session.');
    } finally {
      setBusy('');
    }
  };

  const goToQuestion = (index: number) => {
    if (recording) stopRecording();
    if (speakingRef.current) stopSpeaking();
    setInterim('');
    setCurrentIndex(index);
  };

  const startRecording = () => {
    if (!active) return;
    const Ctor = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!Ctor) {
      notify('Voice input is not supported in this browser. Type your answer instead.');
      return;
    }
    if (recording) return;
    stopSpeaking();
    const index = currentIndex;
    const priorDuration = meta[index]?.duration_seconds || 0;
    let recognition: any;
    try {
      recognition = new Ctor();
    } catch {
      notify('Could not start voice input. Type your answer instead.');
      return;
    }
    recognition.lang = 'en-US';
    recognition.continuous = true;
    recognition.interimResults = true;
    baseAnswerRef.current = drafts[index] || '';
    startedAtRef.current = Date.now();
    recognition.onresult = (event: any) => {
      let finalText = '';
      let interimText = '';
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        const text = result[0]?.transcript || '';
        if (result.isFinal) finalText += `${text} `;
        else interimText += text;
      }
      if (finalText) {
        baseAnswerRef.current = `${baseAnswerRef.current} ${finalText}`.replace(/\s+/g, ' ').trimStart();
      }
      setInterim(interimText);
      setDrafts(prev => ({
        ...prev,
        [index]: `${baseAnswerRef.current} ${interimText}`.replace(/\s+/g, ' ').trimStart(),
      }));
    };
    recognition.onerror = (event: any) => {
      const code = event?.error;
      if (code === 'not-allowed' || code === 'service-not-allowed') {
        notify('Microphone permission was denied. Type your answer instead.');
      } else if (code && code !== 'no-speech' && code !== 'aborted') {
        notify(`Voice input stopped (${code}). You can type or try again.`);
      }
    };
    recognition.onend = () => {
      const elapsed = Math.max(0, (Date.now() - (startedAtRef.current || Date.now())) / 1000);
      setMeta(prev => ({
        ...prev,
        [index]: {
          input_mode: 'voice',
          duration_seconds: Math.round((priorDuration + elapsed) * 10) / 10,
        },
      }));
      setDrafts(prev => ({
        ...prev,
        [index]: (prev[index] || '').replace(/\s+/g, ' ').trimStart(),
      }));
      setRecording(false);
      setInterim('');
      recognitionRef.current = null;
    };
    recognitionRef.current = recognition;
    setMeta(prev => ({ ...prev, [index]: { input_mode: 'voice', duration_seconds: priorDuration || undefined } }));
    setRecording(true);
    try {
      recognition.start();
    } catch {
      setRecording(false);
      recognitionRef.current = null;
      notify('Could not start voice input. Type your answer instead.');
    }
  };

  const stopRecording = () => {
    try { recognitionRef.current?.stop(); } catch { /* ignore */ }
  };

  const updateDraft = (value: string) => {
    const index = currentIndex;
    setDrafts(prev => ({ ...prev, [index]: value }));
    setMeta(prev => {
      if (prev[index]) return prev;
      return { ...prev, [index]: { input_mode: 'text' } };
    });
  };

  const saveCurrent = async (advance = false): Promise<boolean> => {
    if (!active || busy) return false;
    const index = currentIndex;
    const text = (drafts[index] || '').trim();
    if (!text) {
      notify('Write or record an answer before saving.');
      return false;
    }
    const answerMeta = meta[index] || { input_mode: 'text' as InputMode };
    setBusy(`save-${index}`);
    try {
      const body: any = {
        question_index: index,
        answer: text,
        input_mode: answerMeta.input_mode || 'text',
      };
      if (answerMeta.duration_seconds && answerMeta.duration_seconds > 0) {
        body.duration_seconds = answerMeta.duration_seconds;
      }
      const data = await request(`/ai-interviews/${active.id}/answers`, token, {
        method: 'POST',
        body: JSON.stringify(body),
      });
      setActive((prev: any) => {
        if (!prev) return prev;
        const others = (prev.answers || []).filter((row: any) => row.question_index !== index);
        return { ...prev, answers: [...others, data.answer].sort((a: any, b: any) => a.question_index - b.question_index) };
      });
      if (advance) {
        const count = (active.questions || []).length;
        if (index < count - 1) goToQuestion(index + 1);
        notify('Answer saved.');
      } else {
        notify('Answer saved.');
      }
      return true;
    } catch (err: any) {
      notify(err?.message || 'Could not save the answer.');
      return false;
    } finally {
      setBusy('');
    }
  };

  const completeInterview = async () => {
    if (!active || busy) return;
    if (recording) stopRecording();
    stopSpeaking();
    setBusy('complete');
    try {
      const questions: any[] = active.questions || [];
      let answered = 0;
      for (let index = 0; index < questions.length; index += 1) {
        const text = (drafts[index] || '').trim();
        if (!text) continue;
        const existing = (active.answers || []).find((row: any) => row.question_index === index);
        if (existing && String(existing.answer || '').trim() === text) {
          answered += 1;
          continue;
        }
        const answerMeta = meta[index] || { input_mode: 'text' as InputMode };
        const body: any = {
          question_index: index,
          answer: text,
          input_mode: answerMeta.input_mode || 'text',
        };
        if (answerMeta.duration_seconds && answerMeta.duration_seconds > 0) {
          body.duration_seconds = answerMeta.duration_seconds;
        }
        const saved = await request(`/ai-interviews/${active.id}/answers`, token, {
          method: 'POST',
          body: JSON.stringify(body),
        });
        answered += 1;
        setActive((prev: any) => {
          if (!prev) return prev;
          const others = (prev.answers || []).filter((row: any) => row.question_index !== index);
          return { ...prev, answers: [...others, saved.answer].sort((a: any, b: any) => a.question_index - b.question_index) };
        });
      }
      if (answered < questions.length) {
        notify(`Answer all ${questions.length} questions before completing the interview (${answered} answered). You can type short notes if you prefer not to speak.`);
        setBusy('');
        return;
      }
      const data = await request(`/ai-interviews/${active.id}/complete`, token, { method: 'POST' });
      setReport(data);
      setActive((prev: any) => (prev ? { ...prev, status: 'completed', report: data, score: data.overall_score } : prev));
      notify(`Interview completed · ${data.overall_score}/100 (${readinessLabel(data.readiness_level)})`);
      await load();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err: any) {
      notify(err?.message || 'Could not complete the interview.');
    } finally {
      setBusy('');
    }
  };

  const questions: any[] = active?.questions || [];
  const savedByIndex = new Map<number, any>((active?.answers || []).map((row: any) => [row.question_index, row]));
  const hasDraft = (index: number) => Boolean((drafts[index] || '').trim());
  const isSaved = (index: number) => {
    const saved = savedByIndex.get(index);
    return Boolean(saved && String(saved.answer || '').trim()) && String(saved.answer || '').trim() === (drafts[index] || '').trim();
  };
  const answeredCount = questions.filter((_q: any, index: number) => hasDraft(index) || Boolean(savedByIndex.get(index))).length;

  return (
    <div className="space-y-5">
      <section className="panel">
        <div className="flex flex-wrap gap-3 items-center">
          <div className="h-11 w-11 rounded-2xl bg-sky-100 text-sky-700 grid place-items-center"><Mic size={20} /></div>
          <div className="flex-1 min-w-[220px]">
            <div className="tag">AI MOCK INTERVIEWS</div>
            <h3 className="font-display text-xl font-extrabold mt-1">Practise realistic interviews with instant structured feedback.</h3>
            <p className="text-xs text-slate-500 mt-1">
              Questions are generated deterministically for your role, type and difficulty. Voice mode uses your browser&apos;s speech recognition and stores transcript text only — no audio is uploaded or saved. Scoring covers relevance, depth, structure and delivery.
            </p>
          </div>
          {(active || report) && (
            <button className="secondary-btn" onClick={resetWorkspace}>
              <ArrowLeft size={14} /> New interview
            </button>
          )}
        </div>
      </section>

      {active && active.status === 'in_progress' && (
        <>
          <section className="panel">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex flex-wrap gap-2 mb-2">
                  <span className="pill pill-blue">{active.interview_type}</span>
                  <span className="pill pill-gray">{active.difficulty}</span>
                  <span className="pill pill-gray">{active.mode} mode</span>
                </div>
                <h3 className="font-display text-lg font-extrabold">{active.role_title}</h3>
                <p className="text-[11px] text-slate-500 mt-1">{answeredCount} of {questions.length} questions answered</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button className="secondary-btn" onClick={completeInterview} disabled={busy === 'complete' || recording}>
                  {busy === 'complete' ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
                  {busy === 'complete' ? 'Evaluating…' : 'Complete & get report'}
                </button>
              </div>
            </div>
            <p className="mt-3 rounded-xl bg-sky-50 border border-sky-100 p-3 text-[11px] text-sky-900">{active.notice || 'Questions and scoring are deterministic and rule-based.'}</p>
            <div className="flex flex-wrap gap-2 mt-3">
              {questions.map((_q: any, index: number) => {
                const done = isSaved(index) || (hasDraft(index) && index !== currentIndex);
                const current = index === currentIndex;
                return (
                  <button
                    key={index}
                    type="button"
                    onClick={() => goToQuestion(index)}
                    className={`h-8 min-w-8 rounded-lg px-2 text-[11px] font-extrabold border transition ${current ? 'bg-indigo-600 text-white border-indigo-600' : done ? 'bg-emerald-50 text-emerald-700 border-emerald-200' : 'bg-white text-slate-500 border-slate-200 hover:border-indigo-300'}`}
                  >
                    Q{index + 1}
                  </button>
                );
              })}
            </div>
          </section>

          {questions[currentIndex] && (
            <section className="panel">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap gap-2 mb-2">
                    <span className="pill pill-blue">Question {currentIndex + 1} of {questions.length}</span>
                    <span className="pill pill-gray">{questions[currentIndex].kind}</span>
                    <span className="pill pill-gray"><Clock3 size={11} /> suggested {questions[currentIndex].time_limit_seconds}s</span>
                  </div>
                  <h3 className="font-display text-lg font-extrabold whitespace-pre-wrap">{questions[currentIndex].prompt}</h3>
                  {questions[currentIndex].guidance && <p className="text-[11px] text-slate-500 mt-2">{questions[currentIndex].guidance}</p>}
                </div>
                <div className="flex flex-col gap-2">
                  {speaking ? (
                    <button className="secondary-btn" onClick={stopSpeaking}><VolumeX size={14} /> Stop audio</button>
                  ) : (
                    <button className="secondary-btn" onClick={() => speakQuestion(questions[currentIndex].prompt)}><Volume2 size={14} /> Read question aloud</button>
                  )}
                </div>
              </div>

              <div className="mt-4 rounded-2xl border border-slate-200 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-[10px] font-extrabold text-slate-500">VOICE ANSWER</div>
                  <span className="pill pill-green">Audio is never stored</span>
                </div>
                {voiceSupported ? (
                  <div className="flex flex-wrap items-center gap-2 mt-2">
                    {recording ? (
                      <button className="primary-btn !bg-rose-600 hover:!bg-rose-700" onClick={stopRecording} type="button">
                        <Square size={13} /> Stop recording
                      </button>
                    ) : (
                      <button className="secondary-btn" onClick={startRecording} type="button" disabled={busy === 'complete'}>
                        <Mic size={14} /> Start voice answer
                      </button>
                    )}
                    {recording && (
                      <span className="flex items-center gap-2 text-[11px] text-rose-600 font-bold">
                        <span className="h-2 w-2 rounded-full bg-rose-500 animate-pulse" /> Listening… speak clearly
                      </span>
                    )}
                    {!recording && <span className="text-[10px] text-slate-400">Speech is transcribed in your browser and inserted below. Edit or type instead if you prefer.</span>}
                  </div>
                ) : (
                  <p className="mt-2 flex items-start gap-2 text-[11px] text-amber-800 rounded-lg bg-amber-50 border border-amber-200 p-2">
                    <AlertTriangle size={14} className="flex-none mt-0.5" /> Voice input is not available in this browser. Type your answer below — it is scored exactly the same way.
                  </p>
                )}
                {recording && interim && <p className="text-[11px] text-slate-400 mt-2 italic">Listening: {interim}</p>}
                {meta[currentIndex]?.input_mode === 'voice' && !recording && (
                  <p className="mt-2 text-[10px] text-emerald-700">Voice answer captured{meta[currentIndex]?.duration_seconds ? ` · ${formatDuration(meta[currentIndex]?.duration_seconds)}` : ''}. You can edit the transcript below.</p>
                )}
              </div>

              <div className="mt-3">
                <div className="flex items-center justify-between">
                  <label className="text-[10px] font-extrabold text-slate-500">{voiceSupported && active.mode === 'voice' ? 'ANSWER TRANSCRIPT / TYPED ANSWER' : 'YOUR ANSWER'}</label>
                  <span className="text-[10px] text-slate-400">{(drafts[currentIndex] || '').length} / 6000</span>
                </div>
                <textarea
                  className="field h-44 py-3 mt-1"
                  maxLength={6000}
                  disabled={recording}
                  placeholder={voiceSupported ? 'Start voice input above or type your answer here. Use a clear structure: situation, action, result and what you learned.' : 'Type your answer here. Use a clear structure: situation, action, result and what you learned.'}
                  value={drafts[currentIndex] || ''}
                  onChange={e => updateDraft(e.target.value)}
                />
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
                <div className="flex gap-2">
                  <button className="secondary-btn" disabled={currentIndex === 0 || recording} onClick={() => goToQuestion(currentIndex - 1)}><ArrowLeft size={14} /> Previous</button>
                  {currentIndex < questions.length - 1 && (
                    <button className="secondary-btn" disabled={recording} onClick={() => goToQuestion(currentIndex + 1)}>Next <ArrowRight size={14} /></button>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button className="secondary-btn" disabled={!!busy || recording || !hasDraft(currentIndex)} onClick={() => saveCurrent(false)}>
                    {busy === `save-${currentIndex}` ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle2 size={14} />}
                    {isSaved(currentIndex) ? 'Saved' : 'Save answer'}
                  </button>
                  {currentIndex < questions.length - 1 && (
                    <button className="primary-btn" disabled={!!busy || recording || !hasDraft(currentIndex)} onClick={() => saveCurrent(true)}>
                      {busy === `save-${currentIndex}` ? 'Saving…' : 'Save & next'} <ArrowRight size={14} />
                    </button>
                  )}
                  {currentIndex === questions.length - 1 && (
                    <button className="primary-btn" disabled={busy === 'complete' || recording} onClick={completeInterview}>
                      {busy === 'complete' ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
                      {busy === 'complete' ? 'Evaluating…' : 'Complete & get report'}
                    </button>
                  )}
                </div>
              </div>
            </section>
          )}
        </>
      )}

      {report && !(active && active.status === 'in_progress') && (
        <InterviewReportView report={report} />
      )}

      {!active && !report && (
        <>
          <section className="panel">
            <div className="flex items-center gap-2">
              <Sparkles size={16} className="text-indigo-600" />
              <h4 className="font-display font-extrabold text-sm">Set up a mock interview</h4>
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 mt-4">
              <div>
                <label className="text-[10px] font-extrabold text-slate-500 block mb-1">ROLE / POSITION</label>
                <input className="field" value={setup.role_title} onChange={e => setSetup({ ...setup, role_title: e.target.value })} placeholder="e.g. Backend Developer Intern" />
              </div>
              <div>
                <label className="text-[10px] font-extrabold text-slate-500 block mb-1">INTERVIEW TYPE</label>
                <select className="field" value={setup.interview_type} onChange={e => setSetup({ ...setup, interview_type: e.target.value })}>
                  <option value="HR">HR</option>
                  <option value="Behavioral">Behavioral</option>
                  <option value="Technical">Technical</option>
                  <option value="Business">Business</option>
                </select>
              </div>
              <div>
                <label className="text-[10px] font-extrabold text-slate-500 block mb-1">DIFFICULTY</label>
                <select className="field" value={setup.difficulty} onChange={e => setSetup({ ...setup, difficulty: e.target.value })}>
                  <option value="beginner">Beginner</option>
                  <option value="intermediate">Intermediate</option>
                  <option value="advanced">Advanced</option>
                </select>
              </div>
              <div>
                <label className="text-[10px] font-extrabold text-slate-500 block mb-1">ANSWER MODE</label>
                <select className="field" value={setup.mode} onChange={e => setSetup({ ...setup, mode: e.target.value })}>
                  <option value="text">Text</option>
                  <option value="voice">Voice (with text fallback)</option>
                </select>
              </div>
              <div>
                <label className="text-[10px] font-extrabold text-slate-500 block mb-1">QUESTIONS</label>
                <select className="field" value={setup.question_count} onChange={e => setSetup({ ...setup, question_count: e.target.value })}>
                  {['3', '4', '5', '6', '7', '8'].map(n => <option key={n} value={n}>{n} questions</option>)}
                </select>
              </div>
              <div>
                <label className="text-[10px] font-extrabold text-slate-500 block mb-1">LINK TO INTERNSHIP (OPTIONAL)</label>
                <select className="field" value={setup.internship_id} onChange={e => setSetup({ ...setup, internship_id: e.target.value })}>
                  <option value="">General practice</option>
                  {internships.map((job: any) => <option key={job.id} value={job.id}>{job.title}{job.company?.name ? ` — ${job.company.name}` : ''}</option>)}
                </select>
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3 mt-4">
              <p className="text-[10px] text-slate-500 max-w-xl">
                Starting a session uses one mock-interview credit from your plan (shared with the classic Practice studio). Voice mode works in Chromium-based browsers; other browsers fall back to typing.
              </p>
              <button className="primary-btn" onClick={startInterview} disabled={!!busy}>
                {busy === 'start' ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
                {busy === 'start' ? 'Starting…' : 'Start mock interview'}
              </button>
            </div>
          </section>

          <section>
            <div className="section-head">
              <div><h3>Interview history</h3><p>{loading ? 'Loading…' : `${sessions.length} session${sessions.length === 1 ? '' : 's'}`}</p></div>
              <button className="secondary-btn" onClick={() => { setLoading(true); load(); }} disabled={loading}><RefreshCw size={13} className={loading ? 'animate-spin' : ''} /> Refresh</button>
            </div>
            {!loading && sessions.length === 0 && <div className="empty panel">No mock interviews yet. Start one above to get a structured feedback report.</div>}
            <div className="grid gap-2">
              {sessions.map((session: any) => (
                <article key={session.id} className="panel flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <b className="text-xs">{session.role_title}</b>
                      <span className="pill pill-blue">{session.interview_type}</span>
                      <span className="pill pill-gray">{session.difficulty}</span>
                      <span className="pill pill-gray">{session.mode}</span>
                      {session.status === 'completed' ? (
                        <span className={`pill ${readinessClass(session.readiness_level)}`}>{readinessLabel(session.readiness_level)}</span>
                      ) : (
                        <span className="pill pill-amber">In progress</span>
                      )}
                    </div>
                    <p className="text-[10px] text-slate-500 mt-1">
                      {session.answered_count}/{session.question_count} answered · {session.created_at ? new Date(session.created_at).toLocaleString() : ''}
                      {session.status === 'completed' && session.score !== null && session.score !== undefined ? ` · score ${session.score}/100` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {session.status === 'completed' && (
                      <div className="text-right mr-1">
                        <div className="font-display text-lg font-extrabold text-indigo-600">{session.score ?? '—'}</div>
                        <div className="text-[9px] text-slate-400">/100</div>
                      </div>
                    )}
                    <button className="secondary-btn" disabled={!!busy} onClick={() => openHistory(session.id)}>
                      {busy === `open-${session.id}` ? 'Loading…' : session.status === 'completed' ? 'View report' : 'Resume interview'}
                    </button>
                    {session.status !== 'completed' && <MicOff size={15} className="text-slate-300" />}
                  </div>
                </article>
              ))}
            </div>
          </section>
        </>
      )}

      {report && active && active.status === 'completed' && (
        <div className="flex justify-end">
          <button className="secondary-btn" onClick={resetWorkspace}><ListChecks size={14} /> Back to setup &amp; history</button>
        </div>
      )}
    </div>
  );
}
