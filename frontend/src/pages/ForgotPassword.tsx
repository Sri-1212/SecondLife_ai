import { useState } from 'react';
import type { FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { forgotPassword, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useToast } from '../context/ToastContext';

const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true';

/** Forgot-password request page that always displays a generic confirmation message. */
export function ForgotPassword() {
  const { showErrorToast, showToast } = useToast();
  const [email, setEmail] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);
  const [confirmation, setConfirmation] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setValidationError(null);
    setErrorInfo(null);

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setValidationError('Please enter a valid email address.');
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await forgotPassword({ email: trimmedEmail });
      setConfirmation(res.message);
      showToast(res.message, 'info', 'Reset link requested');
    } catch (err) {
      setErrorInfo(toFriendlyError(err, 'Could not request a password reset.'));
      showErrorToast(err, 'Could not request a password reset.');
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Forgot password
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Enter your account email and we will generate a password reset link if the account
          exists.
        </p>
      </div>

      {USE_MOCK && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-950">
          <p className="font-bold">Mock mode active (VITE_USE_MOCK=true)</p>
          <p className="mt-0.5 text-emerald-900">
            For demo accounts like <code>citizen@demo.local</code>, check the browser console for
            the generated reset link.
          </p>
        </div>
      )}

      {confirmation ? (
        <div className="space-y-4 rounded-2xl border border-emerald-200 bg-white p-5 shadow-sm sm:p-6">
          <div
            role="status"
            className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-950"
          >
            {confirmation}
          </div>
          <p className="text-xs text-stone-600">
            The reset link expires in 15 minutes. If you do not see an email, ask your backend
            administrator or check the backend logs in local development.
          </p>
          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <Link
              to="/login"
              className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
            >
              Back to Login
            </Link>
            <button
              type="button"
              onClick={() => setConfirmation(null)}
              className="text-sm font-semibold text-emerald-800 underline"
            >
              Try another email
            </button>
          </div>
        </div>
      ) : (
        <form
          onSubmit={handleSubmit}
          noValidate
          className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
        >
          <div>
            <label htmlFor="forgot-email" className="block text-sm font-semibold text-stone-800">
              Email
            </label>
            <input
              id="forgot-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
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
            {isSubmitting ? 'Sending link…' : 'Send reset link'}
          </button>

          <p className="text-center text-sm text-stone-600">
            Remembered your password?{' '}
            <Link to="/login" className="font-semibold text-emerald-800 underline">
              Login
            </Link>
          </p>
        </form>
      )}
    </div>
  );
}
