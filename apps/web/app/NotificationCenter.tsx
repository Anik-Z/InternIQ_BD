'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Bell, CheckCheck, Mail, MessageCircle, RefreshCw, Send, Settings2, X } from 'lucide-react';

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

const CATEGORY_LABELS: Record<string, string> = {
  application: 'Applications',
  interview: 'Interviews',
  messages: 'Messages',
  verification: 'University verification',
  assessment: 'Assessments',
  campus: 'Campus',
  general: 'General',
};

const DELIVERY_TONES: Record<string, string> = {
  sent: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  logged: 'border-sky-200 bg-sky-50 text-sky-700',
  failed: 'border-rose-200 bg-rose-50 text-rose-700',
  skipped: 'border-amber-200 bg-amber-50 text-amber-700',
  queued: 'border-slate-200 bg-slate-50 text-slate-600',
};

type PreferenceField =
  | 'email_enabled'
  | 'whatsapp_enabled'
  | 'application_updates'
  | 'interview_reminders'
  | 'recruiter_messages';

function Toggle({
  checked, onChange, label, description,
}: { checked: boolean; onChange: () => void; label: string; description: string }) {
  return (
    <div className="flex items-start justify-between gap-4 py-3 border-b border-slate-100 last:border-0">
      <div>
        <div className="text-xs font-extrabold text-slate-800">{label}</div>
        <div className="mt-1 text-[11px] leading-5 text-slate-500">{description}</div>
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        onClick={onChange}
        className={`relative mt-0.5 h-6 w-11 flex-none rounded-full transition ${checked ? 'bg-indigo-600' : 'bg-slate-300'}`}
      >
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${checked ? 'left-[22px]' : 'left-0.5'}`} />
      </button>
    </div>
  );
}

type Props = {
  token: string;
  notify: Notify;
  buttonClassName?: string;
  /** Return true when the URL was handled inside the current page (e.g. switched to an in-app section). */
  onNavigate?: (url: string) => boolean;
};

export default function NotificationCenter({ token, notify, buttonClassName, onNavigate }: Props) {
  const notifyRef = useRef(notify);
  notifyRef.current = notify;
  const popoverRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<'inbox' | 'preferences'>('inbox');
  const [summary, setSummary] = useState<any>({ total: 0, unread: 0, by_category: {} });
  const [items, setItems] = useState<any[]>([]);
  const [category, setCategory] = useState('');
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState('');
  const [prefs, setPrefs] = useState<any>(null);
  const [number, setNumber] = useState('');

  const loadSummary = useCallback(async () => {
    if (!token) return;
    try {
      const data = await request('/notifications/me/summary', token);
      setSummary(data);
    } catch {
      /* Header badge failures are silent; the inbox reports errors when opened. */
    }
  }, [token]);

  const loadList = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      const query = new URLSearchParams({ limit: '50' });
      if (category) query.set('category', category);
      if (unreadOnly) query.set('unread_only', 'true');
      const rows = await request(`/notifications/me?${query.toString()}`, token);
      setItems(Array.isArray(rows) ? rows : []);
    } catch (error: any) {
      notifyRef.current(error.message);
    } finally {
      setLoading(false);
    }
  }, [token, category, unreadOnly]);

  const loadPrefs = useCallback(async () => {
    if (!token) return;
    try {
      const data = await request('/notifications/preferences', token);
      setPrefs(data);
      setNumber(data.whatsapp_number || '');
    } catch (error: any) {
      notifyRef.current(error.message);
    }
  }, [token]);

  useEffect(() => {
    if (token) loadSummary();
  }, [token, loadSummary]);

  useEffect(() => {
    if (!token) return;
    const timer = window.setInterval(() => {
      if (!document.hidden) loadSummary();
    }, 60000);
    return () => window.clearInterval(timer);
  }, [token, loadSummary]);

  useEffect(() => {
    if (!open) return;
    loadSummary();
    loadList();
    loadPrefs();
  }, [open, loadSummary, loadList, loadPrefs]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false);
    };
    const onPointerDown = (event: PointerEvent) => {
      if (!popoverRef.current?.contains(event.target as Node)) setOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('pointerdown', onPointerDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('pointerdown', onPointerDown);
    };
  }, [open]);

  const markRead = async (item: any) => {
    if (item.is_read) return;
    try {
      const updated = await request(`/notifications/${item.id}/read`, token, { method: 'POST' });
      setItems((old) => old.map((row) => (row.id === item.id ? updated : row)));
      loadSummary();
    } catch (error: any) {
      notifyRef.current(error.message);
    }
  };

  const openItem = async (item: any) => {
    await markRead(item);
    const url: string = item.action_url || '';
    if (!url) return;
    const handled = onNavigate ? onNavigate(url) : false;
    if (handled) {
      setOpen(false);
      return;
    }
    if (url.startsWith('/')) {
      setOpen(false);
      window.location.href = url;
    }
  };

  const markAllRead = async () => {
    if (busy) return;
    setBusy('read-all');
    try {
      const path = category ? `/notifications/read-all?category=${encodeURIComponent(category)}` : '/notifications/read-all';
      const result = await request(path, token, { method: 'POST' });
      notifyRef.current(`Marked ${result.marked_read} notification(s) read.`);
      await Promise.all([loadList(), loadSummary()]);
    } catch (error: any) {
      notifyRef.current(error.message);
    } finally {
      setBusy('');
    }
  };

  const retryDelivery = async (item: any) => {
    if (busy) return;
    setBusy(`retry-${item.id}`);
    try {
      const updated = await request(`/notifications/${item.id}/retry`, token, { method: 'POST' });
      setItems((old) => old.map((row) => (row.id === item.id ? updated : row)));
      loadSummary();
      notifyRef.current(`Delivery retry finished - status: ${updated.status}.`);
    } catch (error: any) {
      notifyRef.current(error.message);
    } finally {
      setBusy('');
    }
  };

  const togglePref = (field: PreferenceField) => {
    setPrefs((old: any) => (old ? { ...old, [field]: !old[field] } : old));
  };

  const savePrefs = async () => {
    if (!prefs || busy) return;
    setBusy('prefs');
    try {
      const updated = await request('/notifications/preferences', token, {
        method: 'PATCH',
        body: JSON.stringify({
          email_enabled: !!prefs.email_enabled,
          application_updates: !!prefs.application_updates,
          interview_reminders: !!prefs.interview_reminders,
          recruiter_messages: !!prefs.recruiter_messages,
          whatsapp_enabled: !!prefs.whatsapp_enabled,
          whatsapp_number: number,
        }),
      });
      setPrefs(updated);
      setNumber(updated.whatsapp_number || '');
      notifyRef.current('Notification preferences saved.');
    } catch (error: any) {
      notifyRef.current(error.message);
    } finally {
      setBusy('');
    }
  };

  const unread = Number(summary?.unread || 0);
  const categories = Object.keys(summary?.by_category || {});

  return (
    <div ref={popoverRef} className="relative flex-none">
      <button
        type="button"
        aria-label={unread ? `Notifications (${unread} unread)` : 'Notifications'}
        aria-haspopup="dialog"
        aria-expanded={open}
        className={buttonClassName || 'relative inline-flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-600 hover:bg-slate-50'}
        onClick={() => setOpen((value) => !value)}
      >
        <Bell size={17} />
        {unread > 0 && (
          <span className="absolute -right-1 -top-1 grid h-[18px] min-w-[18px] place-items-center rounded-full bg-rose-500 px-1 text-[10px] font-extrabold text-white">
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Notifications"
          className="absolute right-0 top-full z-[120] mt-2 max-h-[min(80dvh,44rem)] w-[min(90vw,28rem)] overflow-y-auto overscroll-contain rounded-2xl border border-slate-200 bg-white shadow-2xl"
        >
            <div className="flex items-start justify-between gap-4 border-b border-slate-100 p-5">
              <div>
                <div className="text-[10px] font-extrabold uppercase tracking-[2px] text-indigo-600">Notification centre</div>
                <h2 className="mt-1 font-display text-xl font-extrabold text-slate-900">Your updates</h2>
                <p className="mt-1 text-[11px] text-slate-500">
                  {unread ? `${unread} unread of ${summary?.total || 0}` : `All caught up - ${summary?.total || 0} notification(s) in total`}
                </p>
              </div>
              <button
                type="button"
                aria-label="Close notifications"
                className="grid h-8 w-8 place-items-center rounded-lg border border-slate-200 text-slate-500 hover:bg-slate-50"
                onClick={() => setOpen(false)}
              >
                <X size={16} />
              </button>
            </div>

            <div className="flex gap-2 border-b border-slate-100 px-5 pt-4">
              {([
                ['inbox', 'Inbox', Bell],
                ['preferences', 'Preferences', Settings2],
              ] as const).map(([key, label, Icon]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setTab(key)}
                  className={`-mb-px inline-flex items-center gap-2 border-b-2 px-3 py-2 text-xs font-extrabold ${tab === key ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-slate-500 hover:text-slate-700'}`}
                >
                  <Icon size={14} /> {label}
                </button>
              ))}
            </div>

            {tab === 'inbox' && (
              <div className="p-5">
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    aria-label="Filter by category"
                    className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-xs text-slate-600"
                    value={category}
                    onChange={(event) => setCategory(event.target.value)}
                  >
                    <option value="">All categories</option>
                    {(categories.length ? categories : Object.keys(CATEGORY_LABELS)).map((key) => (
                      <option key={key} value={key}>{CATEGORY_LABELS[key] || key}</option>
                    ))}
                  </select>
                  <label className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-bold text-slate-600">
                    <input
                      type="checkbox"
                      checked={unreadOnly}
                      onChange={(event) => setUnreadOnly(event.target.checked)}
                    />
                    Unread only
                  </label>
                  <button
                    type="button"
                    className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-bold text-slate-600 hover:bg-slate-50"
                    onClick={() => { loadSummary(); loadList(); }}
                  >
                    <RefreshCw size={13} /> Refresh
                  </button>
                  <button
                    type="button"
                    disabled={busy === 'read-all' || unread === 0}
                    className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-extrabold text-white hover:bg-indigo-700 disabled:opacity-40"
                    onClick={markAllRead}
                  >
                    <CheckCheck size={14} /> Mark all read
                  </button>
                </div>

                <div className="mt-4 space-y-3">
                  {loading && <div className="py-10 text-center text-xs text-slate-400">Loading notifications...</div>}
                  {!loading && items.length === 0 && (
                    <div className="rounded-xl border border-dashed border-slate-200 py-10 text-center text-xs text-slate-400">
                      No notifications match this view.
                    </div>
                  )}
                  {!loading && items.map((item) => {
                    const deliveries: any[] = Array.isArray(item.deliveries) ? item.deliveries : [];
                    const canRetry = deliveries.some((delivery) => delivery.status === 'failed' || delivery.status === 'skipped');
                    return (
                      <article
                        key={item.id}
                        className={`rounded-xl border p-4 transition ${item.is_read ? 'border-slate-200 bg-white' : 'border-indigo-200 bg-indigo-50/40'}`}
                      >
                        <div className="flex items-start gap-3">
                          <span className={`mt-1.5 h-2 w-2 flex-none rounded-full ${item.is_read ? 'bg-slate-200' : 'bg-indigo-600'}`} />
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-extrabold text-slate-600">
                                {CATEGORY_LABELS[item.category] || item.category || 'General'}
                              </span>
                              <span className="text-[10px] text-slate-400">{formatWhen(item.created_at)}</span>
                              {!item.is_read && <span className="rounded-md bg-indigo-100 px-2 py-0.5 text-[10px] font-extrabold text-indigo-700">Unread</span>}
                            </div>
                            <h3 className="mt-2 text-sm font-extrabold text-slate-900">{item.subject}</h3>
                            <p className="mt-1 whitespace-pre-line text-[11px] leading-5 text-slate-600">{item.body}</p>

                            <div className="mt-3 flex flex-wrap items-center gap-2">
                              {deliveries.map((delivery) => (
                                <span
                                  key={delivery.id}
                                  title={delivery.last_error || undefined}
                                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-bold ${DELIVERY_TONES[delivery.status] || 'border-slate-200 bg-slate-50 text-slate-600'}`}
                                >
                                  {delivery.channel === 'email' ? <Mail size={11} /> : <MessageCircle size={11} />}
                                  {delivery.channel === 'email' ? 'Email' : 'WhatsApp'}: {delivery.status}
                                  {delivery.attempts > 1 ? ` (${delivery.attempts} tries)` : ''}
                                </span>
                              ))}
                              {item.status === 'in_app' && deliveries.length === 0 && (
                                <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-bold text-slate-500">
                                  In-app only
                                </span>
                              )}
                            </div>
                            {deliveries.some((delivery) => delivery.last_error) && (
                              <p className="mt-2 text-[10px] leading-4 text-amber-700">
                                {deliveries.filter((delivery) => delivery.last_error).map((delivery) => `${delivery.channel}: ${delivery.last_error}`).join(' | ')}
                              </p>
                            )}

                            <div className="mt-3 flex flex-wrap gap-2">
                              {item.action_url && (
                                <button
                                  type="button"
                                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-[11px] font-extrabold text-white hover:bg-indigo-700"
                                  onClick={() => openItem(item)}
                                >
                                  <Send size={12} /> Open
                                </button>
                              )}
                              {!item.is_read && (
                                <button
                                  type="button"
                                  className="rounded-lg border border-slate-200 px-3 py-1.5 text-[11px] font-bold text-slate-600 hover:bg-slate-50"
                                  onClick={() => markRead(item)}
                                >
                                  Mark read
                                </button>
                              )}
                              {canRetry && (
                                <button
                                  type="button"
                                  disabled={busy === `retry-${item.id}`}
                                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-200 px-3 py-1.5 text-[11px] font-bold text-amber-700 hover:bg-amber-50 disabled:opacity-50"
                                  onClick={() => retryDelivery(item)}
                                >
                                  <RefreshCw size={12} /> {busy === `retry-${item.id}` ? 'Retrying...' : 'Retry delivery'}
                                </button>
                              )}
                            </div>
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>
              </div>
            )}

            {tab === 'preferences' && (
              <div className="p-5">
                {!prefs && <div className="py-10 text-center text-xs text-slate-400">Loading preferences...</div>}
                {prefs && (
                  <>
                    <p className="mb-3 text-[11px] leading-5 text-slate-500">
                      In-app notifications are always kept. Email and WhatsApp copies follow these settings, and WhatsApp copies count toward your monthly plan quota. Failed deliveries can be retried from the inbox.
                    </p>
                    <div className="rounded-xl border border-slate-200 px-4">
                      <Toggle
                        checked={!!prefs.email_enabled}
                        onChange={() => togglePref('email_enabled')}
                        label="Email notifications"
                        description="Send an email copy for enabled notification categories."
                      />
                      <Toggle
                        checked={!!prefs.application_updates}
                        onChange={() => togglePref('application_updates')}
                        label="Application updates"
                        description="Application status changes and closing-soon reminders for saved or in-progress applications."
                      />
                      <Toggle
                        checked={!!prefs.interview_reminders}
                        onChange={() => togglePref('interview_reminders')}
                        label="Interview reminders"
                        description="Interview scheduling updates and upcoming-interview reminders (up to 24 hours before)."
                      />
                      <Toggle
                        checked={!!prefs.recruiter_messages}
                        onChange={() => togglePref('recruiter_messages')}
                        label="Message alerts"
                        description="Alerts when a recruiter or student sends you a new message. Message text is never copied into email or WhatsApp alerts."
                      />
                      <Toggle
                        checked={!!prefs.whatsapp_enabled}
                        onChange={() => togglePref('whatsapp_enabled')}
                        label="WhatsApp notifications"
                        description="Send enabled categories to your WhatsApp number. Requires a valid number and remaining monthly quota."
                      />
                    </div>

                    <label className="mt-4 block text-[10px] font-extrabold uppercase tracking-widest text-slate-500">
                      WhatsApp number
                      <input
                        className="mt-1.5 h-10 w-full rounded-lg border border-slate-200 px-3 text-sm text-slate-800 outline-none focus:border-indigo-400"
                        value={number}
                        onChange={(event) => setNumber(event.target.value)}
                        placeholder="+8801XXXXXXXXX"
                        inputMode="tel"
                      />
                    </label>
                    <p className="mt-1.5 text-[10px] text-slate-400">
                      Bangladesh local format (01XXXXXXXXX) or international format. Leave blank and turn WhatsApp off to remove it.
                      {prefs.whatsapp_opted_in_at ? ` Opted in ${formatWhen(prefs.whatsapp_opted_in_at)}.` : ''}
                    </p>

                    <div className="mt-4 flex items-center justify-between gap-3">
                      <span className="text-[10px] text-slate-400">{prefs.updated_at ? `Last updated ${formatWhen(prefs.updated_at)}` : ''}</span>
                      <button
                        type="button"
                        disabled={busy === 'prefs'}
                        className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-extrabold text-white hover:bg-indigo-700 disabled:opacity-50"
                        onClick={savePrefs}
                      >
                        {busy === 'prefs' ? 'Saving...' : 'Save preferences'}
                      </button>
                    </div>
                  </>
                )}
              </div>
            )}
        </div>
      )}
    </div>
  );
}
