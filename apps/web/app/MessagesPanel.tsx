'use client';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { CheckCheck, MessageSquareText, Plus, RefreshCw, Send, X } from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
type Notify = (message: string) => void;

function errorText(payload: any, fallback: string): string {
  const detail = payload?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((row: any) => row?.msg || JSON.stringify(row)).join('; ') || fallback;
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
  if (!response.ok) throw new Error(errorText(data, `Request failed (${response.status})`));
  return data;
}

function formatWhen(value?: string | null): string {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}

const MESSAGEABLE_EXCLUDED = ['saved', 'preparing', 'withdrawn'];

const STATUS_TONES: Record<string, string> = {
  open: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  closed: 'bg-slate-100 text-slate-600 border-slate-200',
};

type Props = {
  token: string;
  role: 'student' | 'recruiter';
  notify: Notify;
  initialThreadId?: string;
};

export default function MessagesPanel({ token, role, notify, initialThreadId }: Props) {
  const notifyRef = useRef(notify);
  notifyRef.current = notify;

  const [threads, setThreads] = useState<any[]>([]);
  const [thread, setThread] = useState<any>(null);
  const [activeId, setActiveId] = useState(initialThreadId || '');
  const activeIdRef = useRef(initialThreadId || '');
  activeIdRef.current = activeId;
  const [applications, setApplications] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [threadLoading, setThreadLoading] = useState(false);
  const [busy, setBusy] = useState('');
  const [reply, setReply] = useState('');
  const [composerOpen, setComposerOpen] = useState(false);
  const [newAppId, setNewAppId] = useState('');
  const [newBody, setNewBody] = useState('');

  const loadThreads = useCallback(async () => {
    if (!token) return;
    try {
      const rows = await request('/messages/threads', token);
      const list: any[] = Array.isArray(rows) ? rows : [];
      setThreads(list);
      setActiveId((previous) => {
        if (previous && list.some((item) => item.id === previous)) return previous;
        if (initialThreadId && list.some((item) => item.id === initialThreadId)) return initialThreadId;
        return list[0]?.id || '';
      });
    } catch (error: any) {
      notifyRef.current(error.message);
    } finally {
      setLoading(false);
    }
  }, [token, initialThreadId]);

  const loadThread = useCallback(async (id: string) => {
    if (!id || !token) {
      setThread(null);
      return;
    }
    setThreadLoading(true);
    try {
      let data = await request(`/messages/threads/${id}`, token);
      if (data.unread_count > 0) {
        await request(`/messages/threads/${id}/read`, token, { method: 'POST' });
        data = await request(`/messages/threads/${id}`, token);
        setThreads((old) => old.map((item) => (item.id === id ? { ...item, unread_count: 0 } : item)));
      }
      setThread(data);
    } catch (error: any) {
      notifyRef.current(error.message);
      setThread(null);
    } finally {
      setThreadLoading(false);
    }
  }, [token]);

  const loadApplications = useCallback(async () => {
    if (!token) return;
    try {
      const path = role === 'student' ? '/applications' : '/recruiter/applications';
      const rows = await request(path, token);
      const list = (Array.isArray(rows) ? rows : []).filter(
        (item: any) => !MESSAGEABLE_EXCLUDED.includes(item.status),
      );
      setApplications(list);
    } catch {
      /* The composer is optional; thread viewing still works without the application list. */
    }
  }, [token, role]);

  useEffect(() => {
    loadThreads();
    loadApplications();
  }, [loadThreads, loadApplications]);

  useEffect(() => {
    if (initialThreadId) setActiveId(initialThreadId);
  }, [initialThreadId]);

  useEffect(() => {
    if (activeId) loadThread(activeId);
    else setThread(null);
  }, [activeId, loadThread]);

  useEffect(() => {
    const handler = (event: Event) => {
      const detail = (event as CustomEvent<string>).detail;
      if (!detail) return;
      if (activeIdRef.current === detail) {
        // The thread is already selected (for example, a notification opened while
        // viewing Messages): refresh it so a new reply is fetched and marked read.
        void loadThread(detail).then(() => loadThreads());
        return;
      }
      setReply('');
      setActiveId(detail);
    };
    window.addEventListener('interniq:open-thread', handler);
    return () => window.removeEventListener('interniq:open-thread', handler);
  }, [loadThread, loadThreads]);

  useEffect(() => {
    if (!token) return;
    const timer = window.setInterval(() => {
      if (!document.hidden) loadThreads();
    }, 45000);
    return () => window.clearInterval(timer);
  }, [token, loadThreads]);

  const selectThread = (id: string) => {
    if (id === activeId) {
      loadThread(id);
      return;
    }
    setReply('');
    setActiveId(id);
  };

  const startThread = async (event?: FormEvent) => {
    event?.preventDefault();
    if (busy) return;
    if (!newAppId) {
      notifyRef.current('Choose an application first.');
      return;
    }
    if (!newBody.trim()) {
      notifyRef.current('Write a message first.');
      return;
    }
    setBusy('start');
    try {
      const created = await request('/messages/threads', token, {
        method: 'POST',
        body: JSON.stringify({ application_id: newAppId, body: newBody.trim() }),
      });
      setNewBody('');
      setNewAppId('');
      setComposerOpen(false);
      setThreads((old) => {
        const exists = old.some((item) => item.id === created.id);
        return exists ? old.map((item) => (item.id === created.id ? { ...created, messages: undefined } : item)) : [{ ...created, messages: undefined }, ...old];
      });
      setThread((old: any) => (old && old.id === created.id ? created : created));
      setActiveId(created.id);
      await loadThreads();
      notifyRef.current('Message sent.');
    } catch (error: any) {
      notifyRef.current(error.message);
    } finally {
      setBusy('');
    }
  };

  const sendReply = async (event?: FormEvent) => {
    event?.preventDefault();
    if (!thread || busy) return;
    const body = reply.trim();
    if (!body) return;
    setBusy('reply');
    try {
      await request(`/messages/threads/${thread.id}/messages`, token, {
        method: 'POST',
        body: JSON.stringify({ body }),
      });
      setReply('');
      const detail = await request(`/messages/threads/${thread.id}`, token);
      setThread(detail);
      await loadThreads();
    } catch (error: any) {
      notifyRef.current(error.message);
    } finally {
      setBusy('');
    }
  };

  const setThreadStatus = async (status: 'open' | 'closed') => {
    if (!thread || busy) return;
    setBusy('status');
    try {
      const updated = await request(`/messages/threads/${thread.id}`, token, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      });
      setThread(updated);
      await loadThreads();
      notifyRef.current(status === 'closed' ? 'Conversation closed.' : 'Conversation reopened.');
    } catch (error: any) {
      notifyRef.current(error.message);
    } finally {
      setBusy('');
    }
  };

  const applicationLabel = (item: any) => role === 'student'
    ? `${item.title || 'Application'} - ${item.company || 'Employer'} (${item.status})`
    : `${item.student_name || 'Candidate'} - ${item.job_title || 'Listing'} (${item.status})`;

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="text-[10px] font-extrabold uppercase tracking-[2px] text-indigo-600">Recruiter-student messaging</div>
          <h2 className="mt-1 font-display text-xl font-extrabold text-slate-900">Messages</h2>
          <p className="mt-1 text-xs text-slate-500">
            {role === 'student'
              ? 'Conversations with employers are tied to an application you have submitted. Message content is never copied into email or WhatsApp alerts.'
              : 'Conversations are tied to a candidate application. Each recruiter message counts toward your monthly messaging quota.'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-bold text-slate-600 hover:bg-slate-50"
            onClick={() => { loadThreads(); if (activeId) loadThread(activeId); }}
          >
            <RefreshCw size={13} /> Refresh
          </button>
          <button
            type="button"
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-extrabold text-white hover:bg-indigo-700"
            onClick={() => setComposerOpen((value) => !value)}
          >
            {composerOpen ? <X size={14} /> : <Plus size={14} />} {composerOpen ? 'Cancel' : 'New message'}
          </button>
        </div>
      </div>

      {composerOpen && (
        <form onSubmit={startThread} className="space-y-3 rounded-xl border border-indigo-100 bg-indigo-50/40 p-4">
          <div className="text-xs font-extrabold text-slate-800">Start or continue a conversation</div>
          {applications.length === 0 ? (
            <p className="text-[11px] leading-5 text-slate-500">
              {role === 'student'
                ? 'You can message an employer once you have submitted an application (Applied, Assessment, Interview, Offered or Rejected).'
                : 'No messageable applications yet. Messaging opens for candidates who have submitted an application to your listings.'}
            </p>
          ) : (
            <>
              <label className="block text-[10px] font-extrabold uppercase tracking-widest text-slate-500">
                Application
                <select
                  className="mt-1.5 h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-800"
                  value={newAppId}
                  onChange={(event) => setNewAppId(event.target.value)}
                >
                  <option value="">Select an application...</option>
                  {applications.map((item: any) => (
                    <option key={item.id} value={item.id}>{applicationLabel(item)}</option>
                  ))}
                </select>
              </label>
              <label className="block text-[10px] font-extrabold uppercase tracking-widest text-slate-500">
                Message
                <textarea
                  className="mt-1.5 min-h-[88px] w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800"
                  maxLength={4000}
                  value={newBody}
                  onChange={(event) => setNewBody(event.target.value)}
                  placeholder="Write a clear, professional message..."
                />
              </label>
              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={busy === 'start'}
                  className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-extrabold text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  <Send size={13} /> {busy === 'start' ? 'Sending...' : 'Send message'}
                </button>
              </div>
            </>
          )}
        </form>
      )}

      <div className="grid gap-4 md:grid-cols-[290px_minmax(0,1fr)]">
        <div className="rounded-xl border border-slate-200 bg-white">
          <div className="border-b border-slate-100 px-4 py-3 text-[11px] font-extrabold uppercase tracking-widest text-slate-500">
            Conversations {threads.length ? `(${threads.length})` : ''}
          </div>
          {loading && <div className="p-6 text-center text-xs text-slate-400">Loading conversations...</div>}
          {!loading && threads.length === 0 && (
            <div className="p-6 text-center text-xs leading-5 text-slate-400">
              No conversations yet. Use New message to contact {role === 'student' ? 'an employer' : 'a candidate'} about an application.
            </div>
          )}
          <div className="max-h-[520px] overflow-y-auto">
            {threads.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => selectThread(item.id)}
                className={`block w-full border-b border-slate-100 px-4 py-3 text-left transition last:border-0 ${activeId === item.id ? 'bg-indigo-50/70' : 'hover:bg-slate-50'}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-xs font-extrabold text-slate-800">{item.counterpart?.name || 'Conversation'}</span>
                  {item.unread_count > 0 && (
                    <span className="rounded-full bg-rose-500 px-1.5 py-0.5 text-[10px] font-extrabold text-white">{item.unread_count}</span>
                  )}
                </div>
                <div className="mt-0.5 truncate text-[11px] text-slate-500">{item.job_title}</div>
                <div className="mt-1 line-clamp-2 text-[11px] leading-4 text-slate-400">
                  {item.last_sender_role === role ? 'You: ' : ''}{item.last_message_preview || 'No messages yet'}
                </div>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <span className={`rounded-md border px-1.5 py-0.5 text-[10px] font-bold ${STATUS_TONES[item.status] || STATUS_TONES.closed}`}>{item.status}</span>
                  <span className="text-[10px] text-slate-400">{formatWhen(item.last_message_at || item.created_at)}</span>
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="flex min-h-[320px] flex-col rounded-xl border border-slate-200 bg-white">
          {!thread && !threadLoading && (
            <div className="grid flex-1 place-items-center p-8 text-center">
              <div>
                <MessageSquareText className="mx-auto text-slate-300" size={30} />
                <p className="mt-3 text-xs text-slate-400">Select a conversation to read and reply.</p>
              </div>
            </div>
          )}
          {threadLoading && !thread && <div className="p-8 text-center text-xs text-slate-400">Loading conversation...</div>}
          {thread && (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-4 py-3">
                <div className="min-w-0">
                  <div className="truncate text-sm font-extrabold text-slate-900">{thread.counterpart?.name || 'Conversation'}</div>
                  <div className="mt-0.5 truncate text-[11px] text-slate-500">
                    {thread.job_title}{thread.company_name ? ` - ${thread.company_name}` : ''}{thread.application_status ? ` - application: ${thread.application_status}` : ''}
                  </div>
                  {thread.counterpart?.email && role === 'recruiter' && (
                    <div className="mt-0.5 truncate text-[11px] text-slate-400">{thread.counterpart.email}</div>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <span className={`rounded-md border px-2 py-0.5 text-[10px] font-bold ${STATUS_TONES[thread.status] || STATUS_TONES.closed}`}>{thread.status}</span>
                  {thread.status === 'open' ? (
                    <button
                      type="button"
                      disabled={busy === 'status'}
                      className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-[11px] font-bold text-slate-600 hover:bg-slate-50 disabled:opacity-50"
                      onClick={() => setThreadStatus('closed')}
                    >
                      Close
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={busy === 'status'}
                      className="rounded-lg border border-emerald-200 px-2.5 py-1.5 text-[11px] font-bold text-emerald-700 hover:bg-emerald-50 disabled:opacity-50"
                      onClick={() => setThreadStatus('open')}
                    >
                      Reopen
                    </button>
                  )}
                </div>
              </div>

              <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50/50 p-4" style={{ maxHeight: 420 }}>
                {(thread.messages || []).map((message: any) => {
                  const mine = message.sender_role === role;
                  return (
                    <div key={message.id} className={`flex ${mine ? 'justify-end' : 'justify-start'}`}>
                      <div className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-xs leading-5 shadow-sm ${mine ? 'bg-indigo-600 text-white' : 'border border-slate-200 bg-white text-slate-700'}`}>
                        <div className={`mb-1 text-[10px] font-extrabold uppercase tracking-wide ${mine ? 'text-indigo-100' : 'text-slate-400'}`}>
                          {mine ? 'You' : (message.sender_role === 'recruiter' ? 'Recruiter' : 'Student')} - {formatWhen(message.created_at)}
                        </div>
                        <div className="whitespace-pre-line break-words">{message.body}</div>
                      </div>
                    </div>
                  );
                })}
                {(!thread.messages || thread.messages.length === 0) && (
                  <div className="py-8 text-center text-xs text-slate-400">No messages in this conversation yet.</div>
                )}
              </div>

              {thread.status === 'open' ? (
                <form onSubmit={sendReply} className="border-t border-slate-100 p-3">
                  <textarea
                    className="min-h-[72px] w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800 outline-none focus:border-indigo-400"
                    maxLength={4000}
                    value={reply}
                    onChange={(event) => setReply(event.target.value)}
                    placeholder={role === 'recruiter' ? 'Reply to the candidate...' : 'Reply to the recruiter...'}
                  />
                  <div className="mt-2 flex items-center justify-between gap-2">
                    <span className="text-[10px] text-slate-400">
                      {role === 'recruiter' ? 'Each message counts toward your monthly messaging quota.' : 'Replies are always free.'}
                    </span>
                    <button
                      type="submit"
                      disabled={busy === 'reply' || !reply.trim()}
                      className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-extrabold text-white hover:bg-indigo-700 disabled:opacity-40"
                    >
                      <CheckCheck size={13} /> {busy === 'reply' ? 'Sending...' : 'Send reply'}
                    </button>
                  </div>
                </form>
              ) : (
                <div className="border-t border-slate-100 px-4 py-3 text-[11px] text-slate-500">
                  This conversation is closed. Reopen it to send another message.
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </section>
  );
}
