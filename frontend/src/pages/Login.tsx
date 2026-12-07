import { useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true';

/** Login screen for citizens and partners; redirects by role after authentication. */
export function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login } = useAuth();
  const { showErrorToast, showToast } = useToast();

  const returnTo = (location.state as { from?: string } | null)?.from;

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  function fillDemo(demoEmail: string) {
    setEmail(demoEmail);
    setPassword('password123');
    setValidationError(null);
    setErrorInfo(null);
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setValidationError(null);
    setErrorInfo(null);

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setValidationError('Please enter a valid email address.');
      return;
    }
    if (!password) {
      setValidationError('Please enter your password.');
      return;
    }

    setIsSubmitting(true);
    try {
      const signedInUser = await login({ email: trimmedEmail, password });
      const displayName = signedInUser.name || signedInUser.org_name || signedInUser.email;
      showToast(`Welcome back, ${displayName}!`, 'info', 'Signed in');
      if (signedInUser.role === 'partner') {
        navigate('/partner', { replace: true });
      } else if (returnTo && returnTo.startsWith('/')) {
        navigate(returnTo, { replace: true });
      } else {
        navigate('/', { replace: true });
      }
    } catch (err) {
      setErrorInfo(toFriendlyError(err, 'Could not log in.'));
      showErrorToast(err, 'Could not log in.');
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Sign in to SecondLife AI
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Log in as a citizen to publish listings or as a partner organisation to respond to items
          in your city.
        </p>
      </div>

      {USE_MOCK && (
        <section className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-950">
          <p className="font-bold">Mock mode active (VITE_USE_MOCK=true)</p>
          <p className="mt-0.5 text-emerald-900">
            Quick-fill a demo account (password: <code>password123</code>):
          </p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => fillDemo('citizen@demo.local')}
              className="rounded-lg border border-emerald-300 bg-white px-2.5 py-1.5 font-semibold text-emerald-900 hover:bg-emerald-100"
            >
              Citizen demo
            </button>
            <button
              type="button"
              onClick={() => fillDemo('partner@demo.local')}
              className="rounded-lg border border-emerald-300 bg-white px-2.5 py-1.5 font-semibold text-emerald-900 hover:bg-emerald-100"
            >
              Verified partner
            </button>
            <button
              type="button"
              onClick={() => fillDemo('pending@demo.local')}
              className="rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1.5 font-semibold text-amber-900 hover:bg-amber-100"
            >
              Unverified partner
            </button>
          </div>
        </section>
      )}

      <form
        onSubmit={handleSubmit}
        noValidate
        className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
      >
        <div>
          <label htmlFor="login-email" className="block text-sm font-semibold text-stone-800">
            Email
          </label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
          />
        </div>

        <div>
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="login-password" className="block text-sm font-semibold text-stone-800">
              Password
            </label>
            <Link
              to="/forgot-password"
              className="text-xs font-semibold text-emerald-800 underline hover:text-emerald-950"
            >
              Forgot password?
            </Link>
          </div>
          <input
            id="login-password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Enter your password"
            className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
          />
        </div>

        {validationError && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm font-medium text-red-900"
          >
            {validationError}
          </div>
        )}

        {errorInfo && (
          <ErrorState
            title={errorInfo.title}
            message={errorInfo.message}
            kind={errorInfo.kind}
          />
        )}

        <button
          type="submit"
          disabled={isSubmitting}
          className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl bg-emerald-700 px-5 py-3 text-base font-semibold text-white shadow-sm transition hover:bg-emerald-800 disabled:opacity-65"
        >
          {isSubmitting && (
            <span
              className="h-5 w-5 animate-spin rounded-full border-2 border-white border-t-transparent"
              aria-hidden="true"
            />
          )}
          {isSubmitting ? 'Signing in…' : 'Login'}
        </button>

        <p className="text-center text-sm text-stone-600">
          Don&apos;t have an account?{' '}
          <Link
            to="/register"
            state={location.state}
            className="font-semibold text-emerald-800 underline"
          >
            Register
          </Link>
        </p>
      </form>
    </div>
  );
}
