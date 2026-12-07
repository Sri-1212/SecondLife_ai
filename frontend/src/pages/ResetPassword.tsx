import { useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { resetPassword, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useToast } from '../context/ToastContext';

/** Reset-password page consuming ?token= from email/console link and redirecting to /login. */
export function ResetPassword() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { showErrorToast, showToast } = useToast();

  const token = (searchParams.get('token') || '').trim();
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setValidationError(null);
    setErrorInfo(null);

    if (!token) {
      setValidationError('Reset token is missing. Please request a new password reset link.');
      return;
    }
    if (newPassword.length < 8) {
      setValidationError('New password must be at least 8 characters long.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setValidationError('New password and confirmation do not match.');
      return;
    }

    setIsSubmitting(true);
    try {
      await resetPassword({ token, new_password: newPassword });
      showToast(
        'Your password has been updated. Please sign in with your new password.',
        'info',
        'Password reset',
      );
      navigate('/login', { replace: true });
    } catch (err) {
      setErrorInfo(toFriendlyError(err, 'Could not reset your password.'));
      showErrorToast(err, 'Could not reset your password.');
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Reset password
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Choose a new password of at least 8 characters for your SecondLife AI account.
        </p>
      </div>

      {!token ? (
        <div className="space-y-4 rounded-2xl border border-amber-200 bg-white p-5 shadow-sm sm:p-6">
          <div
            role="alert"
            className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-medium text-amber-950"
          >
            This reset link is missing a token. Please request a new password reset link.
          </div>
          <Link
            to="/forgot-password"
            className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
          >
            Request reset link
          </Link>
        </div>
      ) : (
        <form
          onSubmit={handleSubmit}
          noValidate
          className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
        >
          <div>
            <label htmlFor="reset-new-password" className="block text-sm font-semibold text-stone-800">
              New password
            </label>
            <input
              id="reset-new-password"
              type="password"
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="At least 8 characters"
              className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
            />
          </div>

          <div>
            <label
              htmlFor="reset-confirm-password"
              className="block text-sm font-semibold text-stone-800"
            >
              Confirm new password
            </label>
            <input
              id="reset-confirm-password"
              type="password"
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Re-enter your new password"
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
            {isSubmitting ? 'Resetting…' : 'Reset password'}
          </button>
        </form>
      )}
    </div>
  );
}
