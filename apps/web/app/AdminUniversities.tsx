'use client';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Building2, CheckCircle2, Clock3, ExternalLink, GraduationCap, Plus, RefreshCw, ShieldCheck, XCircle } from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
type Notify = (message: string) => void;

function errorText(payload: any, fallback: string): string {
  const detail = payload?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((row: any) => row?.msg || JSON.stringify(row)).join('; ') || fallback;
  if (detail && typeof detail === 'object') return detail.message || detail.code || JSON.stringify(detail);
  return payload?.message || fallback;
}

export default function AdminUniversities({ token, notify, onChanged }: {
  token: string; notify: Notify; onChanged?: () => void;
}) {
  const [rows, setRows] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState({
    name: '',
    location: 'Dhaka, Bangladesh',
    website: 'https://',
    description: '',
    owner_full_name: '',
    owner_email: '',
    owner_password: '',
    approved: true,
  });

  const load = useCallback(async () => {
    try {
      const response = await fetch(`${API}/admin/universities`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(data, `Request failed (${response.status})`));
      setRows(Array.isArray(data) ? data : []);
    } catch (error: any) {
      notify(error?.message || 'Could not load universities.');
    } finally {
      setLoading(false);
    }
  }, [token, notify]);

  useEffect(() => { load(); }, [load]);

  const decide = async (university: any, approved: boolean) => {
    if (busy) return;
    const reason = window.prompt(
      approved
        ? `Approve ${university.name}? Optional note for the audit log:`
        : `Revoke ${university.name}? This hides its campus content and blocks management. Reason:`,
      '',
    );
    if (reason === null) return;
    if (!approved && !reason.trim()) {
      notify('A reason is required when revoking a university.');
      return;
    }
    setBusy(university.id);
    try {
      const response = await fetch(`${API}/admin/universities/${university.id}/verification`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ approved, reason: reason.trim() }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(data, `Request failed (${response.status})`));
      await load();
      onChanged?.();
      notify(approved ? `${university.name} approved for campus operations.` : `${university.name} verification revoked.`);
    } catch (error: any) {
      notify(error?.message || 'Could not update university verification.');
    } finally {
      setBusy('');
    }
  };

  const addUniversity = async (event: FormEvent) => {
    event.preventDefault();
    if (adding) return;
    if (!form.name.trim() || !form.website.trim() || !form.description.trim()
      || !form.owner_full_name.trim() || !form.owner_email.trim() || !form.owner_password) {
      notify('Complete all university and representative fields.');
      return;
    }
    if (form.description.trim().length < 30) {
      notify('Description must be at least 30 characters.');
      return;
    }
    if (form.owner_password.length < 10) {
      notify('Temporary password must be at least 10 characters.');
      return;
    }
    setAdding(true);
    try {
      const response = await fetch(`${API}/admin/universities`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          name: form.name.trim(),
          location: form.location.trim() || 'Dhaka, Bangladesh',
          website: form.website.trim(),
          description: form.description.trim(),
          owner_full_name: form.owner_full_name.trim(),
          owner_email: form.owner_email.trim(),
          owner_password: form.owner_password,
          approved: form.approved,
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(data, `Request failed (${response.status})`));
      setForm({
        name: '', location: 'Dhaka, Bangladesh', website: 'https://', description: '',
        owner_full_name: '', owner_email: '', owner_password: '', approved: true,
      });
      setShowAdd(false);
      await load();
      onChanged?.();
      notify(`${data.name} added${data.approval_status === 'approved' ? ' and approved' : ' for review'}. Representative sign-in: ${data.owner_email}.`);
    } catch (error: any) {
      notify(error?.message || 'Could not add university.');
    } finally {
      setAdding(false);
    }
  };

  const approvedCount = rows.filter((row) => row.is_verified && row.is_active).length;
  const pendingCount = rows.length - approvedCount;

  if (loading) return <div className="panel empty">Loading university accounts...</div>;

  return (
    <div className="space-y-4">
      <div className="grid sm:grid-cols-3 gap-3">
        <div className="stat-card">
          <div className="stat-icon" style={{ background: '#eaf0ff', color: '#526be4' }}><GraduationCap size={18} /></div>
          <div><div className="stat-value">{rows.length}</div><div className="stat-label">University accounts</div></div>
        </div>
        <div className="stat-card">
          <div className="stat-icon" style={{ background: '#e6f8ef', color: '#27966a' }}><CheckCircle2 size={18} /></div>
          <div><div className="stat-value">{approvedCount}</div><div className="stat-label">Approved</div></div>
        </div>
        <div className="stat-card">
          <div className="stat-icon" style={{ background: '#fff2df', color: '#bd7d26' }}><Clock3 size={18} /></div>
          <div><div className="stat-value">{pendingCount}</div><div className="stat-label">Pending / revoked</div></div>
        </div>
      </div>

      <div className="panel">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="tag">UNIVERSITY VERIFICATION</div>
            <h3 className="font-display text-base font-extrabold mt-1">University &amp; campus accounts</h3>
            <p className="text-xs text-slate-500 mt-1 max-w-2xl">
              Approve university representatives before they can verify students, publish career services,
              submit campus-only listings or run campus recruitment programs. Revoking blocks management
              and hides campus content from students immediately.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button className="primary-btn" onClick={() => setShowAdd((open) => !open)}>
              <Plus size={13} /> {showAdd ? 'Close form' : 'Add university'}
            </button>
            <button className="secondary-btn" onClick={load}><RefreshCw size={13} /> Refresh</button>
          </div>
        </div>
      </div>

      {showAdd && (
        <form className="panel" onSubmit={addUniversity}>
          <div className="tag">ADD UNIVERSITY</div>
          <h3 className="font-display text-base font-extrabold mt-1">Add a university &amp; representative account</h3>
          <p className="text-xs text-slate-500 mt-1 max-w-3xl">
            Creates the university profile and its representative login (university portal role).
            Approved universities appear immediately in the student campus hub and can review affiliation requests.
          </p>
          <div className="grid sm:grid-cols-2 gap-3 mt-4">
            <div>
              <label className="block text-[10px] font-bold text-slate-600 mb-1">University name</label>
              <input className="field" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. University of Dhaka" required />
            </div>
            <div>
              <label className="block text-[10px] font-bold text-slate-600 mb-1">Location</label>
              <input className="field" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} placeholder="City, country" />
            </div>
            <div>
              <label className="block text-[10px] font-bold text-slate-600 mb-1">Website</label>
              <input className="field" type="url" value={form.website} onChange={(e) => setForm({ ...form, website: e.target.value })} placeholder="https://university.edu.bd" required />
            </div>
            <div>
              <label className="block text-[10px] font-bold text-slate-600 mb-1">Representative full name</label>
              <input className="field" value={form.owner_full_name} onChange={(e) => setForm({ ...form, owner_full_name: e.target.value })} placeholder="Career services officer" required />
            </div>
            <div>
              <label className="block text-[10px] font-bold text-slate-600 mb-1">Representative email</label>
              <input className="field" type="email" value={form.owner_email} onChange={(e) => setForm({ ...form, owner_email: e.target.value })} placeholder="careers@university.edu.bd" required />
            </div>
            <div>
              <label className="block text-[10px] font-bold text-slate-600 mb-1">Temporary password (10+ characters)</label>
              <input className="field" type="password" value={form.owner_password} onChange={(e) => setForm({ ...form, owner_password: e.target.value })} minLength={10} placeholder="Share securely with the representative" required autoComplete="new-password" />
            </div>
          </div>
          <div className="mt-3">
            <label className="block text-[10px] font-bold text-slate-600 mb-1">Description (30+ characters)</label>
            <textarea className="field h-20 py-3" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} minLength={30} placeholder="Brief description of the university and its career services." required />
          </div>
          <label className="flex items-start gap-2 text-xs text-slate-600 mt-3">
            <input type="checkbox" className="mt-0.5" checked={form.approved} onChange={(e) => setForm({ ...form, approved: e.target.checked })} />
            <span>Approve immediately — the representative can sign in and manage campus operations right away. Leave unchecked to keep the account pending review.</span>
          </label>
          <div className="flex flex-wrap gap-2 mt-4">
            <button type="submit" className="primary-btn" disabled={adding}>
              <Plus size={13} /> {adding ? 'Adding...' : 'Add university'}
            </button>
            <button type="button" className="secondary-btn" onClick={() => setShowAdd(false)}>Cancel</button>
          </div>
        </form>
      )}

      {rows.map((university) => {
        const approved = Boolean(university.is_verified && university.is_active);
        return (
          <article key={university.id} className="panel">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex items-start gap-3 min-w-0">
                <div className="company-logo">{university.logo_text || 'UN'}</div>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-display text-sm font-extrabold">{university.name}</h3>
                    <span className={`pill ${approved ? 'pill-green' : 'pill-amber'}`}>
                      {approved ? <><ShieldCheck size={11} /> Approved</> : <><Clock3 size={11} /> Pending review</>}
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-500 mt-1">{university.location}</div>
                  <div className="text-[10px] text-slate-500 mt-1">
                    <Building2 size={11} className="inline mr-1" />
                    {university.owner_name || 'No owner'} · {university.owner_email || 'No email'}
                  </div>
                  <div className="flex flex-wrap gap-3 mt-2 text-[10px] text-slate-500">
                    <span><b>{university.verified_students}</b> verified students</span>
                    <span><b>{university.pending_verifications}</b> pending</span>
                    <span><b>{university.career_services}</b> services</span>
                    <span><b>{university.campus_listings}</b> campus listings</span>
                    <span><b>{university.programs}</b> programs</span>
                  </div>
                  {university.website && (
                    <a className="text-[10px] font-bold text-indigo-600 inline-flex items-center gap-1 mt-2"
                       href={university.website} target="_blank" rel="noreferrer">
                      {university.website} <ExternalLink size={10} />
                    </a>
                  )}
                </div>
              </div>
              <div className="flex gap-2">
                {approved ? (
                  <button className="secondary-btn text-rose-600" disabled={busy === university.id}
                          onClick={() => decide(university, false)}>
                    <XCircle size={13} /> {busy === university.id ? 'Working...' : 'Revoke'}
                  </button>
                ) : (
                  <button className="primary-btn" disabled={busy === university.id}
                          onClick={() => decide(university, true)}>
                    <ShieldCheck size={13} /> {busy === university.id ? 'Working...' : 'Approve university'}
                  </button>
                )}
              </div>
            </div>
          </article>
        );
      })}
      {!rows.length && <div className="panel empty">No university accounts yet. Use Add university to create one.</div>}
    </div>
  );
}
