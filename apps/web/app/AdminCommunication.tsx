'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Activity, Mail, MessageCircle, Play, RefreshCw, Send } from 'lucide-react';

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
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}

const STATUS_TONES: Record<string, string> = {
  sent: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  logged: 'bg-sky-50 text-sky-700 border-sky-200',
  failed: 'bg-rose-50 text-rose-700 border-rose-200',
  skipped: 'bg-amber-50 text-amber-700 border-amber-200',
  queued: 'bg-slate-50 text-slate-600 border-slate-200',
};

const RUN_LABELS: Record<string, string> = {
  all: 'All sweeps',
  interview_reminders: 'Interview reminders',
  application_reminders: 'Application deadline reminders',
  scheduled_sweep: 'Scheduled worker sweep',
};

type Props = {
  token: string;
  notify: Notify;
  onChanged?: () => void;
};

export default function AdminCommunication({ token, notify, onChanged }: Props) {
  const notifyRef = useRef(notify);
  notifyRef.current = notify;
  const changedRef = useRef(onChanged);
  changedRef.current = onChanged;

  const [summary, setSummary] = useState<any>(null);
  const [runs, setRuns] = useState<any[]>([]);
  const [deliveries, setDeliveries] = useState<any[]>([]);
  const [deliveryStatus, setDeliveryStatus] = useState('');
  const [deliveryChannel, setDeliveryChannel] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      const query = new URLSearchParams({ limit: '100' });
      if (deliveryStatus) query.set('status', deliveryStatus);
      if (deliveryChannel) query.set('channel', deliveryChannel);
      const [summaryData, runRows, deliveryRows] = await Promise.all([
        request('/admin/communication/summary', token),
        request('/admin/automations/runs?limit=30', token),
        request(`/admin/notifications/deliveries?${query.toString()}`, token),
      ]);
      setSummary(summaryData);
      setRuns(Array.isArray(runRows) ? runRows : []);
      setDeliveries(Array.isArray(deliveryRows) ? deliveryRows : []);
    } catch (error: any) {
      notifyRef.current(error.message);
    } finally {
      setLoading(false);
    }
  }, [token, deliveryStatus, deliveryChannel]);

  useEffect(() => {
    load();
  }, [load]);

  const runAutomation = async (runType: 'all' | 'interview_reminders' | 'application_reminders') => {
    if (busy) return;
    setBusy(`run-${runType}`);
    try {
      const result = await request('/admin/automations/run', token, {
        method: 'POST',
        body: JSON.stringify({ run_type: runType }),
      });
      notifyRef.current(`${RUN_LABELS[runType] || runType}: scanned ${result.scanned}, sent ${result.sent}, skipped ${result.skipped}.`);
      await load();
      changedRef.current?.();
    } catch (error: any) {
      notifyRef.current(error.message);
    } finally {
      setBusy('');
    }
  };

  const retryDelivery = async (delivery: any) => {
    if (busy) return;
    setBusy(`retry-${delivery.id}`);
    try {
      const updated = await request(`/admin/notifications/deliveries/${delivery.id}/retry`, token, { method: 'POST' });
      notifyRef.current(`Delivery retry finished - ${updated.channel}: ${updated.status}.`);
      await load();
      changedRef.current?.();
    } catch (error: any) {
      notifyRef.current(error.message);
    } finally {
      setBusy('');
    }
  };

  const channelCounts: Record<string, Record<string, number>> = summary?.deliveries_by_channel || {};
  const cards = [
    { label: 'Notifications', value: summary?.notifications_total ?? 0, hint: `${summary?.notifications_unread ?? 0} unread` },
    { label: 'Failed deliveries', value: summary?.failed_deliveries ?? 0, hint: 'Retry from the list below' },
    { label: 'Message threads', value: summary?.threads_total ?? 0, hint: `${summary?.threads_open ?? 0} open` },
    { label: 'Messages sent', value: summary?.messages_total ?? 0, hint: 'Recruiter-student messaging' },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="text-[10px] font-extrabold uppercase tracking-[2px] text-indigo-600">Communication & automation</div>
          <h2 className="mt-1 font-display text-xl font-extrabold text-slate-900">Delivery, reminders and messaging operations</h2>
          <p className="mt-1 max-w-3xl text-xs leading-5 text-slate-500">
            Monitor email and WhatsApp delivery copies, inspect recruiter-student message volume, and trigger the deterministic reminder sweeps.
            Automated reminders use stable dedupe keys, so repeated runs never send the same reminder twice. Manual runs are recorded in the audit log.
          </p>
        </div>
        <button
          type="button"
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-bold text-slate-600 hover:bg-slate-50"
          onClick={() => load()}
        >
          <RefreshCw size={13} /> Refresh
        </button>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((card) => (
          <div key={card.label} className="rounded-2xl border border-slate-200 bg-white p-4">
            <div className="text-[10px] font-extrabold uppercase tracking-widest text-slate-400">{card.label}</div>
            <div className="mt-1 font-display text-2xl font-extrabold text-slate-900">{card.value}</div>
            <div className="mt-1 text-[11px] text-slate-500">{card.hint}</div>
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <div className="text-sm font-extrabold text-slate-900">Channel modes</div>
          <p className="mt-1 text-[11px] leading-5 text-slate-500">
            <code>dev_log</code> logs messages instead of sending them. Configure SMTP credentials for email and Meta WhatsApp Cloud API credentials for WhatsApp to deliver for real.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <span className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-bold ${summary?.email_mode === 'smtp' ? 'border-emerald-200 bg-emerald-50 text-emerald-700' : 'border-sky-200 bg-sky-50 text-sky-700'}`}>
              <Mail size={13} /> Email: {summary?.email_mode || '...'}
            </span>
            <span className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-bold ${summary?.whatsapp_mode === 'cloud_api' ? 'border-emerald-200 bg-emerald-50 text-emerald-700' : 'border-sky-200 bg-sky-50 text-sky-700'}`}>
              <MessageCircle size={13} /> WhatsApp: {summary?.whatsapp_mode || '...'}
            </span>
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            {Object.keys(channelCounts).length === 0 && (
              <div className="text-[11px] text-slate-400">No external delivery attempts recorded yet.</div>
            )}
            {Object.entries(channelCounts).map(([channel, counts]) => (
              <div key={channel} className="rounded-xl border border-slate-100 bg-slate-50/60 p-3">
                <div className="text-[11px] font-extrabold capitalize text-slate-700">{channel}</div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {Object.entries(counts).map(([status, count]) => (
                    <span key={status} className={`rounded-md border px-2 py-0.5 text-[10px] font-bold ${STATUS_TONES[status] || STATUS_TONES.queued}`}>
                      {status}: {count}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <div className="text-sm font-extrabold text-slate-900">Automated reminder sweeps</div>
          <p className="mt-1 text-[11px] leading-5 text-slate-500">
            Interview reminders look ahead {summary?.reminder_window_hours ?? 24} hour(s) for scheduled or confirmed interviews; application reminders look ahead {summary?.deadline_window_days ?? 3} day(s) for saved or in-progress applications on open listings. The single-instance <code>notification_worker</code> runs the same sweeps on a schedule.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!!busy}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-extrabold text-white hover:bg-indigo-700 disabled:opacity-50"
              onClick={() => runAutomation('all')}
            >
              <Play size={13} /> {busy === 'run-all' ? 'Running...' : 'Run all sweeps'}
            </button>
            <button
              type="button"
              disabled={!!busy}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-bold text-slate-600 hover:bg-slate-50 disabled:opacity-50"
              onClick={() => runAutomation('interview_reminders')}
            >
              <Send size={13} /> {busy === 'run-interview_reminders' ? 'Running...' : 'Interview reminders'}
            </button>
            <button
              type="button"
              disabled={!!busy}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-bold text-slate-600 hover:bg-slate-50 disabled:opacity-50"
              onClick={() => runAutomation('application_reminders')}
            >
              <Send size={13} /> {busy === 'run-application_reminders' ? 'Running...' : 'Deadline reminders'}
            </button>
          </div>
          <div className="mt-4 max-h-64 space-y-2 overflow-y-auto">
            {runs.length === 0 && !loading && <div className="text-[11px] text-slate-400">No automation runs recorded yet.</div>}
            {runs.map((run) => (
              <div key={run.id} className="rounded-xl border border-slate-100 bg-slate-50/60 px-3 py-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-[11px] font-extrabold text-slate-700">
                    <Activity size={12} /> {RUN_LABELS[run.run_type] || run.run_type}
                  </span>
                  <span className="text-[10px] text-slate-400">{formatWhen(run.created_at)}</span>
                </div>
                <div className="mt-1 text-[11px] text-slate-500">
                  Scanned {run.scanned} - sent {run.sent} - skipped {run.skipped}
                </div>
                {run.details?.sweeps && (
                  <div className="mt-1 text-[10px] text-slate-400">
                    {Object.entries(run.details.sweeps).map(([name, result]: any) => `${name}: sent ${result.sent}/${result.scanned}`).join(' | ')}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <div className="text-sm font-extrabold text-slate-900">Delivery attempts</div>
            <p className="mt-1 text-[11px] leading-5 text-slate-500">
              Per-channel delivery rows for email and WhatsApp copies. In-app notifications themselves are always stored. Retrying a failed delivery is audited.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <select
              aria-label="Filter deliveries by status"
              className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-xs text-slate-600"
              value={deliveryStatus}
              onChange={(event) => setDeliveryStatus(event.target.value)}
            >
              <option value="">All statuses</option>
              <option value="failed">Failed</option>
              <option value="skipped">Skipped (quota)</option>
              <option value="logged">Logged (dev)</option>
              <option value="sent">Sent</option>
              <option value="queued">Queued</option>
            </select>
            <select
              aria-label="Filter deliveries by channel"
              className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-xs text-slate-600"
              value={deliveryChannel}
              onChange={(event) => setDeliveryChannel(event.target.value)}
            >
              <option value="">All channels</option>
              <option value="email">Email</option>
              <option value="whatsapp">WhatsApp</option>
            </select>
          </div>
        </div>

        <div className="mt-4 space-y-2">
          {loading && deliveries.length === 0 && <div className="py-6 text-center text-xs text-slate-400">Loading deliveries...</div>}
          {!loading && deliveries.length === 0 && <div className="rounded-xl border border-dashed border-slate-200 py-8 text-center text-xs text-slate-400">No delivery attempts match this filter.</div>}
          {deliveries.map((delivery) => (
            <div key={delivery.id} className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/50 px-3 py-3">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-extrabold capitalize text-slate-600">{delivery.channel}</span>
                  <span className={`rounded-md border px-2 py-0.5 text-[10px] font-extrabold ${STATUS_TONES[delivery.status] || STATUS_TONES.queued}`}>{delivery.status}</span>
                  <span className="text-[11px] font-extrabold text-slate-700">{delivery.notification_type}</span>
                  <span className="text-[10px] text-slate-400">{formatWhen(delivery.created_at)} - attempts: {delivery.attempts}</span>
                </div>
                <div className="mt-1 truncate text-[11px] text-slate-600">{delivery.notification_subject}</div>
                <div className="mt-0.5 truncate text-[10px] text-slate-400">Recipient: {delivery.recipient_email || delivery.recipient_user_id || 'unknown'}</div>
                {delivery.last_error && <div className="mt-1 text-[10px] leading-4 text-amber-700">{delivery.last_error}</div>}
              </div>
              {(delivery.status === 'failed' || delivery.status === 'skipped') && (
                <button
                  type="button"
                  disabled={busy === `retry-${delivery.id}`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-200 bg-white px-3 py-1.5 text-[11px] font-bold text-amber-700 hover:bg-amber-50 disabled:opacity-50"
                  onClick={() => retryDelivery(delivery)}
                >
                  <RefreshCw size={12} /> {busy === `retry-${delivery.id}` ? 'Retrying...' : 'Retry'}
                </button>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
