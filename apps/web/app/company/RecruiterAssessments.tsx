'use client';
import { useCallback, useEffect, useState } from 'react';
import { Archive, ClipboardList, Code2, Eye, Loader2, Lock, Pencil, Plus, RefreshCw, Save, Send, Trash2, X } from 'lucide-react';
import { AssessmentResultView } from '../AssessmentCentre';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';

type Notify = (message: string) => void;
type ListingRef = { id: string; title: string };
type QuestionType = 'mcq' | 'technical' | 'coding';

type QuestionDraft = {
  key: string;
  question_type: QuestionType;
  prompt: string;
  points: string;
  options: string[];
  correct_option: number;
  expected_keywords: string;
  model_answer: string;
  starter_code: string;
  language: string;
  function_name: string;
  test_cases: string;
};

function apiError(payload: any, fallback: string): string {
  const detail = payload?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((row: any) => `${(row?.loc || []).slice(-1)[0] || 'field'}: ${row?.msg || 'invalid'}`).join('; ') || fallback;
  }
  if (detail && typeof detail === 'object') return detail.message || detail.code || JSON.stringify(detail);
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

function newKey(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function newQuestion(type: QuestionType): QuestionDraft {
  return {
    key: newKey(),
    question_type: type,
    prompt: '',
    points: type === 'coding' ? '20' : '10',
    options: type === 'mcq' ? ['', '', '', ''] : [],
    correct_option: 0,
    expected_keywords: '',
    model_answer: '',
    starter_code: type === 'coding' ? 'def solution(values):\n    pass' : '',
    language: 'python',
    function_name: '',
    test_cases: type === 'coding' ? '[\n  {"args": [[1, 2, 3]], "expected": [2, 4, 6]},\n  {"args": [[]], "expected": []}\n]' : '[]',
  };
}

function typeLabel(value: string): string {
  if (value === 'mcq') return 'MCQ';
  if (value === 'technical') return 'Technical';
  if (value === 'coding') return 'Coding';
  if (value === 'mixed') return 'Mixed';
  return value;
}

function statusPill(status: string): string {
  if (status === 'published') return 'bg-emerald-100 text-emerald-700';
  if (status === 'archived') return 'bg-slate-200 text-slate-600';
  return 'bg-amber-100 text-amber-700';
}

const EMPTY_FORM = {
  title: '',
  description: '',
  assessment_type: 'mixed',
  difficulty: 'intermediate',
  duration_minutes: '30',
  pass_score: '60',
  max_attempts: '1',
  skills: '',
  internship_id: '',
};

function toNumber(value: string, fallback: number): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? Math.round(parsed) : fallback;
}

export default function RecruiterAssessments({ token, listings, notify }: { token: string; listings: ListingRef[]; notify: Notify }) {
  const [assessments, setAssessments] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [showBuilder, setShowBuilder] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingAttempts, setEditingAttempts] = useState(0);
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [questions, setQuestions] = useState<QuestionDraft[]>([newQuestion('mcq')]);

  const [attemptsFor, setAttemptsFor] = useState<any | null>(null);
  const [attemptRows, setAttemptRows] = useState<any[]>([]);
  const [attemptDetail, setAttemptDetail] = useState<any | null>(null);
  const [attemptsLoading, setAttemptsLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await request('/recruiter/assessments', token);
      setAssessments(Array.isArray(data) ? data : []);
    } catch (err: any) {
      notify(err?.message || 'Could not load assessments.');
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const data = await request('/recruiter/assessments', token);
        if (!cancelled) setAssessments(Array.isArray(data) ? data : []);
      } catch (err: any) {
        if (!cancelled) notify(err?.message || 'Could not load assessments.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [token]);

  const resetBuilder = () => {
    setShowBuilder(false);
    setEditingId(null);
    setEditingAttempts(0);
    setForm({ ...EMPTY_FORM });
    setQuestions([newQuestion('mcq')]);
  };

  const openCreate = () => {
    setEditingId(null);
    setEditingAttempts(0);
    setForm({ ...EMPTY_FORM });
    setQuestions([newQuestion('mcq')]);
    setShowBuilder(true);
  };

  const changeType = (value: string) => {
    setForm(prev => ({ ...prev, assessment_type: value }));
    if (value !== 'mixed') {
      setQuestions(prev => {
        const matching = prev.filter(q => q.question_type === value);
        return matching.length ? matching : [newQuestion(value as QuestionType)];
      });
    }
  };

  const updateQuestion = (index: number, patch: Partial<QuestionDraft>) => {
    setQuestions(prev => prev.map((q, i) => (i === index ? { ...q, ...patch } : q)));
  };

  const changeQuestionType = (index: number, value: QuestionType) => {
    setQuestions(prev => prev.map((q, i) => {
      if (i !== index) return q;
      const base = newQuestion(value);
      return { ...base, key: q.key, prompt: q.prompt, points: q.points };
    }));
  };

  const addQuestion = (type: QuestionType) => {
    setQuestions(prev => [...prev, newQuestion(type)]);
    setShowBuilder(true);
  };

  const removeQuestion = (index: number) => {
    setQuestions(prev => (prev.length <= 1 ? prev : prev.filter((_q, i) => i !== index)));
  };

  const startEdit = async (id: string) => {
    if (busy) return;
    setBusy(`edit-${id}`);
    try {
      const detail = await request(`/recruiter/assessments/${id}`, token);
      setEditingId(id);
      setEditingAttempts(Number(detail.attempts_count || 0));
      setForm({
        title: detail.title || '',
        description: detail.description || '',
        assessment_type: detail.assessment_type || 'mixed',
        difficulty: detail.difficulty || 'intermediate',
        duration_minutes: String(detail.duration_minutes ?? 30),
        pass_score: String(detail.pass_score ?? 60),
        max_attempts: String(detail.max_attempts ?? 1),
        skills: (detail.skills || []).join(', '),
        internship_id: detail.internship_id || '',
      });
      setQuestions((detail.questions || []).map((q: any) => ({
        key: newKey(),
        question_type: q.question_type,
        prompt: q.prompt || '',
        points: String(q.points ?? 10),
        options: q.question_type === 'mcq' ? [...(q.options || [])] : [],
        correct_option: Number(q.correct_option ?? 0),
        expected_keywords: (q.expected_keywords || []).join(', '),
        model_answer: q.model_answer || '',
        starter_code: q.starter_code || '',
        language: q.language || 'python',
        function_name: q.function_name || '',
        test_cases: JSON.stringify(q.test_cases || [], null, 2),
      })));
      setShowBuilder(true);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err: any) {
      notify(err?.message || 'Could not load the assessment.');
    } finally {
      setBusy('');
    }
  };

  const buildQuestionsPayload = () => {
    return questions.map((q, index) => {
      const number = index + 1;
      const prompt = q.prompt.trim();
      if (prompt.length < 8) throw new Error(`Question ${number}: prompt must be at least 8 characters.`);
      const row: any = {
        question_type: q.question_type,
        prompt,
        points: toNumber(q.points, 10),
      };
      if (q.question_type === 'mcq') {
        if (q.options.some(option => !option.trim())) throw new Error(`Question ${number}: fill in every MCQ option or remove unused ones.`);
        if (q.options.length < 2) throw new Error(`Question ${number}: add at least two options.`);
        if (q.correct_option < 0 || q.correct_option >= q.options.length) throw new Error(`Question ${number}: select the correct option.`);
        row.options = q.options.map(option => option.trim());
        row.correct_option = q.correct_option;
        row.model_answer = q.model_answer.trim();
      } else if (q.question_type === 'technical') {
        const keywords = q.expected_keywords.split(',').map(item => item.trim()).filter(Boolean);
        if (!keywords.length) throw new Error(`Question ${number}: add at least one expected keyword.`);
        row.expected_keywords = keywords;
        row.model_answer = q.model_answer.trim();
      } else {
        if (!q.function_name.trim()) throw new Error(`Question ${number}: function name is required.`);
        let cases: any;
        try {
          cases = JSON.parse(q.test_cases || '[]');
        } catch {
          throw new Error(`Question ${number}: test cases must be valid JSON.`);
        }
        if (!Array.isArray(cases) || cases.length === 0) throw new Error(`Question ${number}: add at least one test case as a JSON array.`);
        row.language = 'python';
        row.function_name = q.function_name.trim();
        row.starter_code = q.starter_code;
        row.model_answer = q.model_answer.trim();
        row.test_cases = cases;
      }
      return row;
    });
  };

  const saveAssessment = async () => {
    if (busy) return;
    if (form.title.trim().length < 3) {
      notify('Assessment title must be at least 3 characters.');
      return;
    }
    let questionPayload: any[];
    try {
      questionPayload = buildQuestionsPayload();
    } catch (err: any) {
      notify(err.message);
      return;
    }
    if (form.assessment_type !== 'mixed' && questionPayload.some(q => q.question_type !== form.assessment_type)) {
      notify(`All questions must be ${typeLabel(form.assessment_type)} for this assessment type.`);
      return;
    }
    const payload: any = {
      title: form.title.trim(),
      description: form.description.trim(),
      assessment_type: form.assessment_type,
      difficulty: form.difficulty,
      duration_minutes: toNumber(form.duration_minutes, 30),
      pass_score: toNumber(form.pass_score, 60),
      max_attempts: toNumber(form.max_attempts, 1),
      skills: form.skills.split(',').map(item => item.trim()).filter(Boolean),
      internship_id: form.internship_id || null,
    };
    const locked = Boolean(editingId && editingAttempts > 0);
    if (!locked) payload.questions = questionPayload;
    setBusy('save');
    try {
      if (editingId) {
        await request(`/recruiter/assessments/${editingId}`, token, { method: 'PATCH', body: JSON.stringify(payload) });
        notify(locked ? 'Assessment details updated (questions stay locked after attempts exist).' : 'Assessment updated.');
      } else {
        await request('/recruiter/assessments', token, { method: 'POST', body: JSON.stringify(payload) });
        notify('Assessment draft created. Publish it when you are ready for students to see it.');
      }
      resetBuilder();
      await load();
    } catch (err: any) {
      notify(err?.message || 'Could not save the assessment.');
    } finally {
      setBusy('');
    }
  };

  const setStatus = async (id: string, status: string) => {
    if (busy) return;
    if (status === 'published' && !window.confirm('Publish this assessment? Eligible students will be able to start it.')) return;
    if (status === 'archived' && !window.confirm('Archive this assessment? Students will no longer see it.')) return;
    setBusy(`status-${id}`);
    try {
      await request(`/recruiter/assessments/${id}`, token, { method: 'PATCH', body: JSON.stringify({ status }) });
      notify(status === 'published' ? 'Assessment published to eligible students.' : status === 'archived' ? 'Assessment archived.' : 'Assessment moved to draft.');
      await load();
      if (editingId === id) resetBuilder();
    } catch (err: any) {
      notify(err?.message || 'Could not update assessment status.');
    } finally {
      setBusy('');
    }
  };

  const openAttempts = async (assessment: any) => {
    if (busy) return;
    setAttemptsFor(assessment);
    setAttemptRows([]);
    setAttemptDetail(null);
    setAttemptsLoading(true);
    try {
      const rows = await request(`/recruiter/assessments/${assessment.id}/attempts`, token);
      setAttemptRows(Array.isArray(rows) ? rows : []);
    } catch (err: any) {
      notify(err?.message || 'Could not load attempts.');
    } finally {
      setAttemptsLoading(false);
    }
  };

  const openAttemptDetail = async (attemptId: string) => {
    if (!attemptsFor) return;
    setDetailLoading(true);
    try {
      const detail = await request(`/recruiter/assessments/${attemptsFor.id}/attempts/${attemptId}`, token);
      setAttemptDetail(detail);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err: any) {
      notify(err?.message || 'Could not load the attempt.');
    } finally {
      setDetailLoading(false);
    }
  };

  const locked = Boolean(editingId && editingAttempts > 0);
  const allowedTypes: QuestionType[] = form.assessment_type === 'mixed'
    ? ['mcq', 'technical', 'coding']
    : [form.assessment_type as QuestionType];

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold tracking-wide text-indigo-600">ASSESSMENTS</p>
          <h2 className="text-xl font-semibold flex items-center gap-2"><ClipboardList size={19} /> Assessment builder</h2>
          <p className="text-sm text-slate-600 mt-1">Create MCQ, technical and coding assessments. Answer keys and hidden test cases stay private from students until after submission.</p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={() => { setLoading(true); load(); }} disabled={loading} className="rounded-lg border px-3 py-2 text-sm flex items-center gap-2">
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> Refresh
          </button>
          <button type="button" onClick={openCreate} className="rounded-lg bg-slate-900 px-3 py-2 text-sm text-white flex items-center gap-2">
            <Plus size={15} /> New assessment
          </button>
        </div>
      </div>

      {showBuilder && (
        <div className="rounded-2xl border p-5 space-y-4 bg-slate-50/60">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="text-lg font-semibold">{editingId ? 'Edit assessment' : 'Create assessment draft'}</h3>
              <p className="text-xs text-slate-500 mt-1">Drafts are private to your company until published.</p>
            </div>
            <button type="button" onClick={resetBuilder} className="rounded-lg border px-3 py-2 text-sm flex items-center gap-1"><X size={14} /> Close</button>
          </div>

          {locked && (
            <p className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
              <Lock size={15} className="flex-none mt-0.5" />
              Questions are locked because attempts already exist for this assessment. You can still update the title, description, timing, pass score, attempts limit, skills and linked internship. Archive or publish it from the list below.
            </p>
          )}

          <div className="grid gap-3 md:grid-cols-2">
            <label className="grid gap-1 text-sm md:col-span-2">Title
              <input className="rounded-lg border p-2 bg-white" value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} placeholder="e.g. Backend Intern Screening" maxLength={220} />
            </label>
            <label className="grid gap-1 text-sm md:col-span-2">Description
              <textarea className="rounded-lg border p-2 bg-white" rows={2} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} placeholder="What the assessment covers and any instructions for candidates." maxLength={5000} />
            </label>
            <label className="grid gap-1 text-sm">Assessment type
              <select className="rounded-lg border p-2 bg-white" value={form.assessment_type} onChange={e => changeType(e.target.value)}>
                <option value="mixed">Mixed</option>
                <option value="mcq">MCQ only</option>
                <option value="technical">Technical only</option>
                <option value="coding">Coding only</option>
              </select>
            </label>
            <label className="grid gap-1 text-sm">Difficulty
              <select className="rounded-lg border p-2 bg-white" value={form.difficulty} onChange={e => setForm({ ...form, difficulty: e.target.value })}>
                <option value="beginner">Beginner</option>
                <option value="intermediate">Intermediate</option>
                <option value="advanced">Advanced</option>
              </select>
            </label>
            <label className="grid gap-1 text-sm">Duration (minutes, 5–240)
              <input type="number" min={5} max={240} className="rounded-lg border p-2 bg-white" value={form.duration_minutes} onChange={e => setForm({ ...form, duration_minutes: e.target.value })} />
            </label>
            <label className="grid gap-1 text-sm">Pass score (%)
              <input type="number" min={0} max={100} className="rounded-lg border p-2 bg-white" value={form.pass_score} onChange={e => setForm({ ...form, pass_score: e.target.value })} />
            </label>
            <label className="grid gap-1 text-sm">Maximum attempts (1–5)
              <input type="number" min={1} max={5} className="rounded-lg border p-2 bg-white" value={form.max_attempts} onChange={e => setForm({ ...form, max_attempts: e.target.value })} />
            </label>
            <label className="grid gap-1 text-sm">Skills (comma separated)
              <input className="rounded-lg border p-2 bg-white" value={form.skills} onChange={e => setForm({ ...form, skills: e.target.value })} placeholder="SQL, Python, Problem Solving" />
            </label>
            <label className="grid gap-1 text-sm md:col-span-2">Linked internship listing (optional)
              <select className="rounded-lg border p-2 bg-white" value={form.internship_id} onChange={e => setForm({ ...form, internship_id: e.target.value })}>
                <option value="">Open to all students</option>
                {listings.map(listing => <option key={listing.id} value={listing.id}>{listing.title}</option>)}
              </select>
              <span className="text-xs text-slate-500">If linked, only students with a saved-then-applied / active application to that listing can see and start it.</span>
            </label>
          </div>

          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="font-semibold text-sm">Questions ({questions.length})</h4>
              <div className="flex flex-wrap gap-2">
                {allowedTypes.map(type => (
                  <button key={type} type="button" disabled={locked} onClick={() => addQuestion(type)} className="rounded-lg border px-3 py-1.5 text-xs flex items-center gap-1 disabled:opacity-40">
                    <Plus size={13} /> {typeLabel(type)}
                  </button>
                ))}
              </div>
            </div>

            {questions.map((q, index) => (
              <div key={q.key} className="rounded-xl border bg-white p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-sm font-semibold">
                    <span className="h-6 w-6 rounded-lg bg-slate-900 text-white grid place-items-center text-[11px]">{index + 1}</span>
                    Question {index + 1}
                    {form.assessment_type === 'mixed' ? (
                      <select disabled={locked} className="rounded-lg border p-1.5 text-xs font-normal" value={q.question_type} onChange={e => changeQuestionType(index, e.target.value as QuestionType)}>
                        <option value="mcq">MCQ</option>
                        <option value="technical">Technical</option>
                        <option value="coding">Coding</option>
                      </select>
                    ) : (
                      <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-[11px] font-semibold text-indigo-700">{typeLabel(q.question_type)}</span>
                    )}
                  </div>
                  <button type="button" disabled={locked || questions.length <= 1} onClick={() => removeQuestion(index)} className="rounded-lg border px-2.5 py-1.5 text-xs text-rose-600 flex items-center gap-1 disabled:opacity-40">
                    <Trash2 size={13} /> Remove
                  </button>
                </div>

                <label className="grid gap-1 text-sm">Prompt
                  <textarea disabled={locked} className="rounded-lg border p-2" rows={2} value={q.prompt} onChange={e => updateQuestion(index, { prompt: e.target.value })} placeholder="Write the question candidates should answer." maxLength={6000} />
                </label>

                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="grid gap-1 text-sm max-w-[180px]">Points (1–100)
                    <input disabled={locked} type="number" min={1} max={100} className="rounded-lg border p-2" value={q.points} onChange={e => updateQuestion(index, { points: e.target.value })} />
                  </label>
                </div>

                {q.question_type === 'mcq' && (
                  <div className="space-y-2">
                    <div className="text-xs font-semibold text-slate-500">Options (2–6) · select the correct answer</div>
                    {q.options.map((option, optionIndex) => (
                      <div key={optionIndex} className="flex items-center gap-2">
                        <input type="radio" name={`correct-${q.key}`} checked={q.correct_option === optionIndex} disabled={locked} onChange={() => updateQuestion(index, { correct_option: optionIndex })} aria-label={`Mark option ${optionIndex + 1} correct`} />
                        <input disabled={locked} className="flex-1 rounded-lg border p-2 text-sm" value={option} placeholder={`Option ${optionIndex + 1}`} onChange={e => {
                          const options = [...q.options];
                          options[optionIndex] = e.target.value;
                          updateQuestion(index, { options });
                        }} />
                        <button type="button" disabled={locked || q.options.length <= 2} onClick={() => {
                          const options = q.options.filter((_o, i) => i !== optionIndex);
                          const correct = q.correct_option === optionIndex ? Math.max(0, optionIndex - 1) : q.correct_option > optionIndex ? q.correct_option - 1 : q.correct_option;
                          updateQuestion(index, { options, correct_option: correct });
                        }} className="rounded-lg border p-2 text-slate-500 disabled:opacity-40"><Trash2 size={13} /></button>
                      </div>
                    ))}
                    <div className="flex flex-wrap gap-2">
                      <button type="button" disabled={locked || q.options.length >= 6} onClick={() => updateQuestion(index, { options: [...q.options, ''] })} className="rounded-lg border px-3 py-1.5 text-xs disabled:opacity-40">+ Add option</button>
                      <span className="text-xs text-slate-400 self-center">Correct: option {q.correct_option + 1}</span>
                    </div>
                    <label className="grid gap-1 text-sm">Explanation / model answer (optional, shown after grading)
                      <textarea disabled={locked} className="rounded-lg border p-2" rows={2} value={q.model_answer} onChange={e => updateQuestion(index, { model_answer: e.target.value })} />
                    </label>
                  </div>
                )}

                {q.question_type === 'technical' && (
                  <div className="space-y-2">
                    <label className="grid gap-1 text-sm">Expected keywords (comma separated)
                      <input disabled={locked} className="rounded-lg border p-2" value={q.expected_keywords} onChange={e => updateQuestion(index, { expected_keywords: e.target.value })} placeholder="normalization, primary key, foreign key" />
                      <span className="text-xs text-slate-500">Grading: 75% keyword coverage + 25% answer depth. Matching is case and punctuation insensitive.</span>
                    </label>
                    <label className="grid gap-1 text-sm">Reference answer (shown after grading)
                      <textarea disabled={locked} className="rounded-lg border p-2" rows={3} value={q.model_answer} onChange={e => updateQuestion(index, { model_answer: e.target.value })} />
                    </label>
                  </div>
                )}

                {q.question_type === 'coding' && (
                  <div className="space-y-2">
                    <div className="flex flex-wrap gap-2 text-xs text-slate-500 items-center"><Code2 size={13} /> Python 3 only · hidden tests run in a restricted sandbox when enabled, otherwise static review</div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <label className="grid gap-1 text-sm">Function name
                        <input disabled={locked} className="rounded-lg border p-2 font-mono text-xs" value={q.function_name} onChange={e => updateQuestion(index, { function_name: e.target.value })} placeholder="e.g. double_all" />
                      </label>
                      <label className="grid gap-1 text-sm">Starter code
                        <textarea disabled={locked} className="rounded-lg border p-2 font-mono text-xs" rows={3} value={q.starter_code} onChange={e => updateQuestion(index, { starter_code: e.target.value })} />
                      </label>
                    </div>
                    <label className="grid gap-1 text-sm">Hidden test cases (JSON array of args / expected)
                      <textarea disabled={locked} className="rounded-lg border p-2 font-mono text-xs" rows={4} value={q.test_cases} onChange={e => updateQuestion(index, { test_cases: e.target.value })} placeholder='[{"args": [[1,2]], "expected": [2,4]}]' />
                      <span className="text-xs text-slate-500">Each case calls <code>{q.function_name || 'function'}(*args)</code> and compares the JSON-serializable return value to expected. Students never see these cases.</span>
                    </label>
                    <label className="grid gap-1 text-sm">Reference solution (shown after grading)
                      <textarea disabled={locked} className="rounded-lg border p-2 font-mono text-xs" rows={3} value={q.model_answer} onChange={e => updateQuestion(index, { model_answer: e.target.value })} />
                    </label>
                  </div>
                )}
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2">
            <button type="button" onClick={resetBuilder} className="rounded-lg border px-4 py-2 text-sm">Cancel</button>
            <button type="button" onClick={saveAssessment} disabled={!!busy} className="rounded-lg bg-indigo-600 px-4 py-2 text-sm text-white flex items-center gap-2 disabled:opacity-50">
              {busy === 'save' ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
              {busy === 'save' ? 'Saving…' : editingId ? 'Save changes' : 'Create draft'}
            </button>
          </div>
        </div>
      )}

      <div className="space-y-3">
        <h3 className="text-lg font-semibold">Your assessments</h3>
        {loading && <p className="text-sm text-slate-500 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Loading assessments…</p>}
        {!loading && assessments.length === 0 && <p className="rounded-xl border p-4 text-sm text-slate-500">No assessments yet. Create a draft above, then publish it when ready.</p>}
        {assessments.map((assessment: any) => (
          <article key={assessment.id} className="rounded-xl border p-4 space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <b>{assessment.title}</b>
                  <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold capitalize ${statusPill(assessment.status)}`}>{assessment.status}</span>
                  <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-[11px] font-semibold text-indigo-700">{typeLabel(assessment.assessment_type)}</span>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">{assessment.difficulty}</span>
                </div>
                {assessment.description && <p className="text-sm text-slate-600 mt-1">{assessment.description}</p>}
                <p className="text-xs text-slate-500 mt-1">
                  {assessment.question_count} questions · {assessment.total_points} points · {assessment.duration_minutes} min · pass {assessment.pass_score}% · max {assessment.max_attempts} attempt{assessment.max_attempts === 1 ? '' : 's'}
                  {assessment.skills?.length ? ` · skills: ${assessment.skills.join(', ')}` : ''}
                  {assessment.internship_title ? ` · linked to ${assessment.internship_title}` : ' · open to all students'}
                </p>
              </div>
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{assessment.attempts_count} attempt{assessment.attempts_count === 1 ? '' : 's'}</span>
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={!!busy} onClick={() => startEdit(assessment.id)} className="rounded-lg border px-3 py-2 text-sm flex items-center gap-1.5">
                {busy === `edit-${assessment.id}` ? <Loader2 size={14} className="animate-spin" /> : <Pencil size={14} />} Edit
              </button>
              {assessment.status !== 'published' && (
                <button type="button" disabled={!!busy} onClick={() => setStatus(assessment.id, 'published')} className="rounded-lg bg-emerald-600 px-3 py-2 text-sm text-white flex items-center gap-1.5 disabled:opacity-50">
                  <Send size={14} /> {assessment.status === 'archived' ? 'Republish' : 'Publish'}
                </button>
              )}
              {assessment.status === 'published' && (
                <button type="button" disabled={!!busy} onClick={() => setStatus(assessment.id, 'draft')} className="rounded-lg border px-3 py-2 text-sm flex items-center gap-1.5 disabled:opacity-50">
                  Move to draft
                </button>
              )}
              {assessment.status !== 'archived' && (
                <button type="button" disabled={!!busy} onClick={() => setStatus(assessment.id, 'archived')} className="rounded-lg border px-3 py-2 text-sm flex items-center gap-1.5 disabled:opacity-50">
                  <Archive size={14} /> Archive
                </button>
              )}
              <button type="button" onClick={() => openAttempts(assessment)} disabled={attemptsLoading} className="rounded-lg border px-3 py-2 text-sm flex items-center gap-1.5">
                <Eye size={14} /> Attempts ({assessment.attempts_count})
              </button>
            </div>
          </article>
        ))}
      </div>

      {attemptsFor && (
        <div className="rounded-2xl border p-5 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="text-lg font-semibold">Attempts · {attemptsFor.title}</h3>
              <p className="text-xs text-slate-500 mt-1">Review candidate submissions and deterministic grading breakdowns.</p>
            </div>
            <button type="button" onClick={() => { setAttemptsFor(null); setAttemptRows([]); setAttemptDetail(null); }} className="rounded-lg border px-3 py-2 text-sm flex items-center gap-1"><X size={14} /> Close</button>
          </div>

          {attemptDetail && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <b>{attemptDetail.student_name}</b>
                  <span className="text-sm text-slate-500"> · {attemptDetail.student_email}</span>
                  <p className="text-xs text-slate-500">Status: {attemptDetail.status.replace('_', ' ')}{attemptDetail.submitted_at ? ` · submitted ${new Date(attemptDetail.submitted_at).toLocaleString()}` : ''}</p>
                </div>
                <button type="button" onClick={() => setAttemptDetail(null)} className="rounded-lg border px-3 py-2 text-sm">Back to attempts</button>
              </div>
              {attemptDetail.status === 'completed' && attemptDetail.result && Object.keys(attemptDetail.result).length > 0 ? (
                <AssessmentResultView result={attemptDetail.result} answers={attemptDetail.answers || []} />
              ) : (
                <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">This attempt is still in progress. Answers are graded when the student submits.</p>
              )}
            </div>
          )}

          {!attemptDetail && (
            attemptsLoading ? <p className="text-sm text-slate-500 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Loading attempts…</p> :
            attemptRows.length === 0 ? <p className="text-sm text-slate-500">No students have started this assessment yet.</p> :
            <div className="space-y-2">
              {attemptRows.map((row: any) => (
                <article key={row.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border p-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <b className="text-sm">{row.student_name}</b>
                      <span className="text-xs text-slate-500">{row.student_email}</span>
                      <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${row.status === 'completed' ? (row.passed ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700') : 'bg-sky-100 text-sky-700'}`}>
                        {row.status === 'completed' ? `${row.percent}% · ${row.passed ? 'Passed' : 'Below pass mark'}` : 'In progress'}
                      </span>
                      {row.time_limit_exceeded && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] text-amber-700">Time limit exceeded</span>}
                    </div>
                    <p className="text-xs text-slate-500 mt-1">
                      {row.status === 'completed' ? `Submitted ${row.submitted_at ? new Date(row.submitted_at).toLocaleString() : ''} · ${row.score}/${row.max_score} points · level ${row.level || '—'}` : `Started ${row.started_at ? new Date(row.started_at).toLocaleString() : ''}`}
                    </p>
                  </div>
                  <button type="button" onClick={() => openAttemptDetail(row.id)} disabled={detailLoading} className="rounded-lg border px-3 py-2 text-sm flex items-center gap-1.5">
                    {detailLoading ? <Loader2 size={14} className="animate-spin" /> : <Eye size={14} />} Review answers
                  </button>
                </article>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
