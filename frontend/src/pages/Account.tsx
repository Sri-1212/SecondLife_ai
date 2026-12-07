import { useState } from 'react';
import type { FormEvent } from 'react';
import { ApiError, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

/** Protected account page allowing signed-in users to change their password. */
export function Account() {
  const { user, changePassword, logout } = useAuth();
  const { showErrorToast, showToast } = useToast();

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setValidationError(null);
    setErrorInfo(null);
    setSuccessMessage(null);

    if (!currentPassword) {
      setValidationError('Please enter your current password.');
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
    if (newPassword === currentPassword) {
      setValidationError('New password must be different from your current password.');
      return;
    }

    setIsSubmitting(true);
    try {
      await changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      const msg = 'Your password has been updated. Other older sessions have been signed out.';
      setSuccessMessage(msg);
      showToast('Password updated successfully.', 'info', 'Password changed');
    } catch (err) {
      setErrorInfo(toFriendlyError(err, 'Could not change password.'));
      showErrorToast(err, 'Could not change password.');
      // Only log the user out on a genuine 401 (expired/invalid JWT); keep session on 400/429.
      if (err instanceof ApiError && err.status === 401) {
        logout();
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">Account</h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Manage your SecondLife AI account details and password.
        </p>
      </div>

      {user && (
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
          <dl className="grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs font-medium text-stone-500">Email</dt>
              <dd className="font-semibold text-stone-900">{user.email}</dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-stone-500">Role</dt>
              <dd className="font-semibold capitalize text-stone-900">{user.role}</dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-stone-500">City</dt>
              <dd className="font-semibold text-stone-900">{user.city || 'Not set'}</dd>
            </div>
            {user.role === 'partner' && (
              <div>
                <dt className="text-xs font-medium text-stone-500">Verification</dt>
                <dd className="font-semibold text-stone-900">
                  {user.verified ? 'Verified' : 'Pending verification'}
                </dd>
              </div>
            )}
          </dl>
        </section>
      )}

      <form
        onSubmit={handleSubmit}
        noValidate
        className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
      >
        <h2 className="text-lg font-bold text-stone-900">Change password</h2>

        <div>
          <label htmlFor="current-password" className="block text-sm font-semibold text-stone-800">
            Current password
          </label>
          <input
            id="current-password"
            type="password"
            autoComplete="current-password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            placeholder="Enter current password"
            className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
          />
        </div>

        <div>
          <label htmlFor="new-password" className="block text-sm font-semibold text-stone-800">
            New password
          </label>
          <input
            id="new-password"
            type="password"
            autoComplete="new-password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="At least 8 characters"
            className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
          />
        </div>

        <div>
          <label htmlFor="confirm-new-password" className="block text-sm font-semibold text-stone-800">
            Confirm new password
          </label>
          <input
            id="confirm-new-password"
            type="password"
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            placeholder="Re-enter new password"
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

        {successMessage && (
          <div
            role="status"
            className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm font-medium text-emerald-950"
          >
            {successMessage}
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
          {isSubmitting ? 'Updating…' : 'Update password'}
        </button>
      </form>
    </div>
  );
}
