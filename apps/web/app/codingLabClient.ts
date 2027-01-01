import { CODING_LAB_PROBLEMS, type PracticeLanguage, type PracticeProblem, type PracticeTest } from './codingLabProblems';
import { CODING_LAB_DETAILS, type CodingLabProblemDetails, type PracticeSignature } from './codingLabDetails';

export const CODING_API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';

export type ServerCodeLanguage = 'python' | 'java' | 'cpp';

export function serverLanguage(language: PracticeLanguage): ServerCodeLanguage | null {
  if (language === 'Python') return 'python';
  if (language === 'Java') return 'java';
  if (language === 'C++') return 'cpp';
  return null;
}

export type CodingLabOutcome = {
  index?: number;
  args?: unknown[];
  expected?: unknown;
  actual?: unknown;
  passed: boolean;
  error?: string | null;
  hidden?: boolean;
};

export type ServerProblemSummary = {
  id: string;
  number: number;
  title: string;
  topic: string;
  difficulty: string;
  function_name: string;
  parameters: string;
  signature: PracticeSignature;
  tags: string[];
  time_complexity: string;
  hints_total: number;
  examples_total: number;
  solved: boolean;
  attempts: number;
  accepted: number;
  last_status: string | null;
};

export type CodingLabProblemDetail = ServerProblemSummary & {
  prompt: string;
  examples: PracticeTest[];
  details: CodingLabProblemDetails;
  hints_total: number;
};

export type CodingLabProblemsResponse = {
  items: ServerProblemSummary[];
  meta: {
    total: number;
    page: number;
    page_size: number;
    pages: number;
    total_problems: number;
    solved_count: number;
    topics: string[];
    difficulties: string[];
  };
};

export type CodingLabHintResponse = {
  problem_id: string;
  index: number;
  total: number;
  hint: string;
};

export type CodingLabRunResponse = {
  problem_id: string;
  language: string;
  enabled: boolean;
  evaluated: boolean;
  status: string;
  passed: number;
  total: number;
  runtime_ms: number;
  error?: string | null;
  detail?: string;
  outcomes: CodingLabOutcome[];
};

export type CodingLabSubmissionSummary = {
  id: string;
  problem_id: string;
  problem_title: string;
  problem_number: number | null;
  topic: string;
  difficulty: string;
  language: string;
  status: string;
  passed: number;
  total: number;
  runtime_ms: number;
  error_category: string;
  created_at: string | null;
};

export type CodingLabSubmissionDetail = CodingLabSubmissionSummary & {
  code: string;
  results: { passed: boolean; error: string | null }[];
  timed_out: boolean;
};

export type CodingLabSubmitResponse = {
  problem_id: string;
  language: string;
  enabled: boolean;
  evaluated: boolean;
  status: string;
  passed: number;
  total: number;
  runtime_ms: number;
  error?: string | null;
  detail?: string;
  results: { passed: boolean; error: string | null }[];
  submission: CodingLabSubmissionSummary | null;
  solved: boolean;
  progress?: { solved_count: number; total_problems: number };
};

export type CodingLabSubmissionsResponse = {
  items: CodingLabSubmissionSummary[];
  page: number;
  page_size: number;
  total: number;
  pages: number;
};

export type CodingLabProgress = {
  total_problems: number;
  solved_count: number;
  solved_ids: string[];
  attempts_total: number;
  accepted_submissions: number;
  by_topic: { topic: string; total: number; solved: number }[];
  by_difficulty: { difficulty: string; total: number; solved: number }[];
  monthly_submissions: { plan_code: string; limit: number; used: number; remaining: number };
  recent_submissions: CodingLabSubmissionSummary[];
};

export class CodingApiError extends Error {
  status: number;
  code: string;
  retryAfterSeconds?: number;
  aborted: boolean;

  constructor(message: string, status = 0, code = '', options: { retryAfterSeconds?: number; aborted?: boolean } = {}) {
    super(message);
    this.name = 'CodingApiError';
    this.status = status;
    this.code = code;
    this.retryAfterSeconds = options.retryAfterSeconds;
    this.aborted = Boolean(options.aborted);
  }
}

export function isAbortedError(error: unknown): boolean {
  return error instanceof CodingApiError
    ? error.aborted
    : error instanceof Error && error.name === 'AbortError';
}

function errorMessage(detail: unknown, fallback: string): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((row: any) => row?.msg || JSON.stringify(row)).join('; ') || fallback;
  }
  if (detail && typeof detail === 'object') {
    const record = detail as Record<string, unknown>;
    if (typeof record.message === 'string') return record.message;
    if (typeof record.code === 'string') return record.code;
    return JSON.stringify(detail);
  }
  return fallback;
}

type RequestOptions = {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
};

export async function codingRequest<T>(path: string, token: string, options: RequestOptions = {}): Promise<T> {
  const controller = new AbortController();
  let timedOut = false;
  const timeout = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, options.timeoutMs ?? 15000);
  const forwardAbort = () => controller.abort();
  if (options.signal) {
    if (options.signal.aborted) controller.abort();
    else options.signal.addEventListener('abort', forwardAbort, { once: true });
  }
  try {
    const response = await fetch(`${CODING_API}${path}`, {
      method: options.method || 'GET',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: controller.signal,
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = (payload as any)?.detail;
      const code = detail && typeof detail === 'object' && typeof detail.code === 'string'
        ? detail.code
        : '';
      const retryAfter = detail && typeof detail === 'object' && typeof detail.retry_after_seconds === 'number'
        ? detail.retry_after_seconds
        : Number(response.headers.get('Retry-After')) || undefined;
      throw new CodingApiError(
        errorMessage(detail, `Request failed (${response.status})`),
        response.status,
        code,
        { retryAfterSeconds: retryAfter },
      );
    }
    return payload as T;
  } catch (error) {
    if (error instanceof CodingApiError) throw error;
    if (timedOut) {
      throw new CodingApiError('The request timed out. Please check your connection and try again.', 0, 'TIMEOUT');
    }
    if (options.signal?.aborted) {
      throw new CodingApiError('Request cancelled.', 0, 'ABORTED', { aborted: true });
    }
    throw new CodingApiError('Could not reach the server. Check your connection and try again.', 0, 'NETWORK');
  } finally {
    window.clearTimeout(timeout);
    options.signal?.removeEventListener('abort', forwardAbort);
  }
}

export function codingApiPath(path: string, query: Record<string, string | number | undefined> = {}): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && String(value) !== '') params.set(key, String(value));
  }
  const suffix = params.toString();
  return suffix ? `${path}?${suffix}` : path;
}

export const codingApi = {
  listProblems: (token: string, query: {
    search?: string; topic?: string; difficulty?: string; status?: string; page?: number; page_size?: number;
  }, signal?: AbortSignal) => codingRequest<CodingLabProblemsResponse>(
    codingApiPath('/coding-lab/problems', query), token, { signal }),

  getProblem: (token: string, problemId: string, signal?: AbortSignal) => codingRequest<CodingLabProblemDetail>(
    `/coding-lab/problems/${encodeURIComponent(problemId)}`, token, { signal }),

  getHint: (token: string, problemId: string, index: number, signal?: AbortSignal) => codingRequest<CodingLabHintResponse>(
    `/coding-lab/problems/${encodeURIComponent(problemId)}/hints/${index}`, token, { signal }),

  runCode: (token: string, problemId: string, language: ServerCodeLanguage, code: string, signal?: AbortSignal) => codingRequest<CodingLabRunResponse>(
    `/coding-lab/problems/${encodeURIComponent(problemId)}/run`, token, {
      method: 'POST', body: { language, code }, signal, timeoutMs: 25000,
    }),

  submitCode: (token: string, problemId: string, language: ServerCodeLanguage, code: string, signal?: AbortSignal) => codingRequest<CodingLabSubmitResponse>(
    `/coding-lab/problems/${encodeURIComponent(problemId)}/submit`, token, {
      method: 'POST', body: { language, code }, signal, timeoutMs: 30000,
    }),

  listSubmissions: (token: string, query: {
    problem_id?: string; status?: string; page?: number; page_size?: number;
  }, signal?: AbortSignal) => codingRequest<CodingLabSubmissionsResponse>(
    codingApiPath('/coding-lab/submissions', query), token, { signal }),

  getSubmission: (token: string, submissionId: string, signal?: AbortSignal) => codingRequest<CodingLabSubmissionDetail>(
    `/coding-lab/submissions/${encodeURIComponent(submissionId)}`, token, { signal }),

  getProgress: (token: string, signal?: AbortSignal) => codingRequest<CodingLabProgress>(
    '/coding-lab/progress', token, { signal }),
};

export function formatValue(value: unknown): string {
  if (value === undefined) return 'undefined';
  return JSON.stringify(value, null, 2) ?? String(value);
}

export function stableStringify(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(stableStringify).join(',')}]`;
  if (value && typeof value === 'object') {
    const record = value as Record<string, unknown>;
    return `{${Object.keys(record).sort().map((key) => `${JSON.stringify(key)}:${stableStringify(record[key])}`).join(',')}}`;
  }
  return JSON.stringify(value) ?? String(value);
}

export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

// --- Local fallback catalog (used when the API is unavailable) ---

const TOPIC_ORDER = ['Arrays', 'Strings', 'Hash maps', 'Stacks', 'Linked lists', 'Trees', 'Binary search', 'Graphs', 'Greedy', 'Dynamic programming'];
const DIFFICULTY_ORDER = ['Easy', 'Medium', 'Hard'];

function localDetail(problem: PracticeProblem) {
  return CODING_LAB_DETAILS[problem.id];
}

export function localProblemSummary(problem: PracticeProblem, solvedIds: string[]): ServerProblemSummary {
  const detail = localDetail(problem);
  return {
    id: problem.id,
    number: CODING_LAB_PROBLEMS.findIndex((item) => item.id === problem.id) + 1,
    title: problem.title,
    topic: problem.topic,
    difficulty: problem.difficulty,
    function_name: problem.functionName,
    parameters: problem.parameters,
    signature: problem.signature,
    tags: detail?.details.tags || [problem.topic],
    time_complexity: detail?.details.time_complexity || '',
    hints_total: detail?.hints.length || 1,
    examples_total: detail?.examples.length || Math.min(2, problem.tests.length),
    solved: solvedIds.includes(problem.id),
    attempts: 0,
    accepted: 0,
    last_status: null,
  };
}

export function localProblemDetail(problem: PracticeProblem, solvedIds: string[]): CodingLabProblemDetail {
  const detail = localDetail(problem);
  return {
    ...localProblemSummary(problem, solvedIds),
    prompt: problem.prompt,
    examples: detail?.examples || problem.tests.slice(0, 2),
    details: detail?.details || {
      approach: problem.hint,
      time_complexity: 'Not available offline',
      space_complexity: 'Not available offline',
      tags: [problem.topic],
      constraints: ['Review the prompt and test edge cases before submitting.'],
      edge_cases: ['Empty input', 'Single element', 'Boundary values'],
    },
    hints_total: detail?.hints.length || 1,
  };
}

export function localHints(problemId: string, fallbackHint = ''): string[] {
  const detail = CODING_LAB_DETAILS[problemId];
  if (detail?.hints.length) return detail.hints;
  const problem = CODING_LAB_PROBLEMS.find((item) => item.id === problemId);
  return [problem?.hint || fallbackHint].filter(Boolean);
}

export function localProblemsResponse(options: {
  solvedIds: string[];
  search?: string;
  topic?: string;
  difficulty?: string;
  status?: string;
  page?: number;
  page_size?: number;
}): CodingLabProblemsResponse {
  const pageSize = Math.max(1, Math.min(50, options.page_size || 25));
  const search = (options.search || '').trim().toLowerCase();
  const topic = (options.topic || '').trim();
  const difficulty = (options.difficulty || '').trim();
  const status = (options.status || '').trim();
  const filtered = CODING_LAB_PROBLEMS.filter((problem) => {
    const solved = options.solvedIds.includes(problem.id);
    if (topic && problem.topic !== topic) return false;
    if (difficulty && problem.difficulty !== difficulty) return false;
    if (status === 'solved' && !solved) return false;
    if (status === 'unsolved' && solved) return false;
    if (search) {
      const detail = localDetail(problem);
      const haystack = `${problem.id} ${problem.title} ${problem.topic} ${problem.prompt} ${(detail?.details.tags || []).join(' ')}`.toLowerCase();
      if (!haystack.includes(search)) return false;
    }
    return true;
  });
  const total = filtered.length;
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const page = Math.max(1, Math.min(pages, options.page || 1));
  const start = (page - 1) * pageSize;
  return {
    items: filtered.slice(start, start + pageSize).map((problem) => localProblemSummary(problem, options.solvedIds)),
    meta: {
      total,
      page,
      page_size: pageSize,
      pages,
      total_problems: CODING_LAB_PROBLEMS.length,
      solved_count: options.solvedIds.length,
      topics: TOPIC_ORDER.length ? TOPIC_ORDER : Array.from(new Set(CODING_LAB_PROBLEMS.map((item) => item.topic))),
      difficulties: DIFFICULTY_ORDER,
    },
  };
}

// --- Disposable local workers (JavaScript and Pyodide fallback) ---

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
  '      "_namespace = {\\"__name__\\": \\"__main__\\"}\\n" +',
  '      "exec(_lab_source, _namespace, _namespace)\\n" +',
  '      "_solution = _namespace.get(_lab_function_name)\\n" +',
  '      "if not callable(_solution): raise NameError(\\"Define the requested function: \\" + _lab_function_name)\\n" +',
  '      "_cases = _json.loads(_lab_cases_json)\\n" +',
  '      "_json.dumps([_solution(*case[\\"args\\"]) for case in _cases])"',
  '    );',
  '    self.postMessage({ id, actuals: JSON.parse(result) });',
  '  } catch (error) {',
  '    self.postMessage({ id, error: error && error.message ? error.message : String(error) });',
  '  }',
  '};',
].join('\n');

type WorkerRecord = { worker: Worker; url: string };
type WorkerMessage = { id: number; ready?: boolean; actuals?: unknown[]; error?: string };

type LocalLanguage = 'JavaScript' | 'Python';

export class LocalCodeRunner {
  private workers: Partial<Record<LocalLanguage, WorkerRecord>> = {};
  private runId = 0;

  private workerFor(language: LocalLanguage): WorkerRecord {
    const existing = this.workers[language];
    if (existing) return existing;
    const source = language === 'Python' ? PY_WORKER_SOURCE : JS_WORKER_SOURCE;
    const url = URL.createObjectURL(new Blob([source], { type: 'text/javascript' }));
    const worker = new Worker(url, { type: language === 'Python' ? 'module' : 'classic' });
    const record = { worker, url };
    this.workers[language] = record;
    return record;
  }

  private terminate(language: LocalLanguage) {
    const record = this.workers[language];
    if (!record) return;
    record.worker.terminate();
    URL.revokeObjectURL(record.url);
    delete this.workers[language];
  }

  execute(
    language: PracticeLanguage,
    problem: PracticeProblem,
    code: string,
    cases: PracticeTest[],
    signal?: AbortSignal,
  ): Promise<unknown[]> {
    if (signal?.aborted) return Promise.reject(new CodingApiError('Request cancelled.', 0, 'ABORTED', { aborted: true }));
    if (language !== 'JavaScript' && language !== 'Python') {
      return Promise.reject(new CodingApiError(`${language} requires the server runner and has no local fallback.`, 0, 'LOCAL_UNSUPPORTED'));
    }
    const record = this.workerFor(language);
    const id = ++this.runId;
    return new Promise((resolve, reject) => {
      let timeoutId = 0;
      let finished = false;
      const finish = (callback: () => void) => {
        if (finished) return;
        finished = true;
        window.clearTimeout(timeoutId);
        record.worker.removeEventListener('message', onMessage);
        record.worker.removeEventListener('error', onError);
        signal?.removeEventListener('abort', onAbort);
        callback();
      };
      const startTimeout = (duration: number, message: string) => {
        window.clearTimeout(timeoutId);
        timeoutId = window.setTimeout(() => {
          finish(() => {
            this.terminate(language);
            reject(new Error(message));
          });
        }, duration);
      };
      const onAbort = () => finish(() => {
        this.terminate(language);
        reject(new CodingApiError('Request cancelled.', 0, 'ABORTED', { aborted: true }));
      });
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
        this.terminate(language);
        reject(new Error(event.message || 'The browser worker could not start.'));
      });

      startTimeout(language === 'Python' ? 60000 : 8000, language === 'Python'
        ? 'Python is taking too long to start. Check your connection and try again.'
        : 'Execution exceeded the 8 second limit. The worker was stopped.');
      record.worker.addEventListener('message', onMessage);
      record.worker.addEventListener('error', onError);
      signal?.addEventListener('abort', onAbort, { once: true });
      try {
        record.worker.postMessage({
          id,
          code,
          functionName: problem.functionName,
          cases: cases.map(({ args }) => ({ args })),
        });
      } catch (error) {
        finish(() => reject(error));
      }
    });
  }

  dispose() {
    (['JavaScript', 'Python'] as const).forEach((language) => this.terminate(language));
  }
}
