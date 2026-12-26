'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { ArrowLeft } from 'lucide-react';
import MessagesPanel from '../MessagesPanel';
import NotificationCenter from '../NotificationCenter';

type Notify = (message: string) => void;

export default function MessagesPage() {
  const [token, setToken] = useState('');
  const [role, setRole] = useState<'student' | 'recruiter'>('student');
  const [threadId, setThreadId] = useState('');
  const [ready, setReady] = useState(false);
  const [toast, setToast] = useState('');

  const notify: Notify = (message) => {
    setToast(message);
    window.setTimeout(() => setToast(''), 3200);
  };

  useEffect(() => {
    const studentToken = localStorage.getItem('interniq_token') || '';
    const recruiterToken = localStorage.getItem('interniq_recruiter_token') || '';
    if (studentToken) {
      setToken(studentToken);
      setRole('student');
    } else if (recruiterToken) {
      setToken(recruiterToken);
      setRole('recruiter');
    }
    setThreadId(new URLSearchParams(window.location.search).get('thread') || '');
    setReady(true);
  }, []);

  return (
    <main className="mx-auto min-h-screen max-w-5xl p-5 md:p-10">
      <header className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link href={role === 'recruiter' ? '/company' : '/'} className="inline-flex items-center gap-1.5 text-xs font-bold text-indigo-600">
            <ArrowLeft size={13} /> Back to {role === 'recruiter' ? 'recruiter portal' : 'your workspace'}
          </Link>
          <h1 className="mt-2 font-display text-2xl font-extrabold text-slate-900">Your messages</h1>
          <p className="mt-1 text-xs text-slate-500">Application-scoped conversations between students and recruiters.</p>
        </div>
        {token && (
          <NotificationCenter
            token={token}
            notify={notify}
            buttonClassName="relative inline-flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
          />
        )}
      </header>

      {!ready && <p className="text-sm text-slate-500">Loading...</p>}
      {ready && !token && (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center">
          <p className="text-sm text-slate-600">Sign in to see your conversations.</p>
          <Link href="/" className="mt-3 inline-block rounded-lg bg-indigo-600 px-4 py-2 text-xs font-extrabold text-white">Open InternIQ BD</Link>
        </div>
      )}
      {ready && token && (
        <MessagesPanel token={token} role={role} notify={notify} initialThreadId={threadId} />
      )}
      {toast && <div className="toast">{toast}</div>}
    </main>
  );
}
