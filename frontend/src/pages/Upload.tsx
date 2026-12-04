import { useRef, useState } from 'react';
import type { ChangeEvent, DragEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { analyze } from '../api';
import { ConditionCard } from '../components/ConditionCard';
import { SafetyBanner } from '../components/SafetyBanner';
import { useAppState } from '../context/AppContext';

const MAX_BYTES = 8 * 1024 * 1024;
const ALLOWED_MIME_TYPES = new Set(['image/jpeg', 'image/jpg', 'image/png', 'image/webp']);

/** Photo upload, camera capture, and AI condition inspection page. */
export function Upload() {
  const navigate = useNavigate();
  const {
    sessionId,
    selectedFile,
    imagePreviewUrl,
    condition,
    hazard,
    retake,
    setSelectedFile,
    setImagePreviewUrl,
    setAnalysisResult,
    clearAnalysis,
  } = useAppState();

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const cameraInputRef = useRef<HTMLInputElement | null>(null);

  const [isDragging, setIsDragging] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function handleSelectFile(file: File | null | undefined) {
    if (!file) {
      return;
    }

    if (file.type && !ALLOWED_MIME_TYPES.has(file.type.toLowerCase()) && !file.type.startsWith('image/')) {
      setError('Please choose a valid JPEG, PNG, or WebP image.');
      return;
    }

    if (file.size > MAX_BYTES) {
      setError('Image is larger than 8 MB. Please pick a smaller photo.');
      return;
    }

    if (imagePreviewUrl && imagePreviewUrl.startsWith('blob:')) {
      URL.revokeObjectURL(imagePreviewUrl);
    }

    const objectUrl = URL.createObjectURL(file);
    setSelectedFile(file);
    setImagePreviewUrl(objectUrl);
    clearAnalysis();
    setError(null);
  }

  function onFileInputChange(event: ChangeEvent<HTMLInputElement>) {
    handleSelectFile(event.target.files?.[0]);
    event.target.value = '';
  }

  function onDragOver(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(true);
  }

  function onDragLeave(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    handleSelectFile(event.dataTransfer.files?.[0]);
  }

  function handleResetPhoto() {
    if (imagePreviewUrl && imagePreviewUrl.startsWith('blob:')) {
      URL.revokeObjectURL(imagePreviewUrl);
    }
    setSelectedFile(null);
    setImagePreviewUrl(null);
    clearAnalysis();
    setError(null);
  }

  async function handleAnalyze() {
    if (!selectedFile) {
      setError('Please select or capture a photo first.');
      return;
    }

    setIsAnalyzing(true);
    setError(null);
    try {
      const result = await analyze(selectedFile, sessionId);
      setAnalysisResult(result);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Something went wrong while analyzing the photo.';
      setError(message);
    } finally {
      setIsAnalyzing(false);
    }
  }

  const canContinue = Boolean(condition && hazard && hazard.level !== 'block');

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Inspect your item
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Upload or snap a clear photo of an old item. We&apos;ll detect its materials, damage,
          and safety before suggesting reuse ideas.
        </p>
      </div>

      {/* Upload / Dropzone card */}
      <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:p-6">
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          onChange={onFileInputChange}
          className="hidden"
          aria-label="Choose image file"
        />
        <input
          ref={cameraInputRef}
          type="file"
          accept="image/*"
          capture="environment"
          onChange={onFileInputChange}
          className="hidden"
          aria-label="Take photo with camera"
        />

        {!imagePreviewUrl ? (
          <div
            onDragOver={onDragOver}
            onDragLeave={onDragLeave}
            onDrop={onDrop}
            className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-4 py-10 text-center transition ${
              isDragging
                ? 'border-emerald-600 bg-emerald-50/70'
                : 'border-stone-300 bg-stone-50/70 hover:border-emerald-500'
            }`}
          >
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-100 text-emerald-800">
              <svg
                className="h-7 w-7"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <rect width="18" height="18" x="3" y="3" rx="2" ry="2" />
                <circle cx="9" cy="9" r="2" />
                <path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21" />
              </svg>
            </div>

            <p className="mt-4 text-base font-semibold text-stone-800">
              Drag and drop a photo here
            </p>
            <p className="mt-1 text-xs text-stone-500 sm:text-sm">
              JPEG, PNG, or WebP up to 8 MB
            </p>

            <div className="mt-5 flex w-full max-w-sm flex-col gap-2.5 sm:flex-row">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex min-h-[48px] flex-1 items-center justify-center rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-800 active:scale-[0.99]"
              >
                Choose Photo
              </button>
              <button
                type="button"
                onClick={() => cameraInputRef.current?.click()}
                className="inline-flex min-h-[48px] flex-1 items-center justify-center rounded-xl border border-emerald-700 bg-white px-4 py-2.5 text-sm font-semibold text-emerald-800 transition hover:bg-emerald-50 active:scale-[0.99]"
              >
                Take Photo
              </button>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="overflow-hidden rounded-2xl border border-stone-200 bg-stone-100">
              <img
                src={imagePreviewUrl}
                alt="Selected item preview"
                className="mx-auto max-h-80 w-full object-contain"
              />
            </div>

            <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={isAnalyzing}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-700 transition hover:bg-stone-50 disabled:opacity-50"
                >
                  Change Photo
                </button>
                <button
                  type="button"
                  onClick={() => cameraInputRef.current?.click()}
                  disabled={isAnalyzing}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-700 transition hover:bg-stone-50 disabled:opacity-50"
                >
                  Retake
                </button>
                <button
                  type="button"
                  onClick={handleResetPhoto}
                  disabled={isAnalyzing}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-xl px-3 py-2 text-sm font-medium text-stone-500 transition hover:bg-stone-100 hover:text-stone-800 disabled:opacity-50"
                >
                  Clear
                </button>
              </div>

              {selectedFile && (
                <button
                  type="button"
                  onClick={handleAnalyze}
                  disabled={isAnalyzing}
                  className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl bg-emerald-700 px-6 py-3 text-base font-semibold text-white shadow-sm transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-70"
                >
                  {isAnalyzing && (
                    <span
                      className="h-5 w-5 animate-spin rounded-full border-2 border-white border-t-transparent"
                      aria-hidden="true"
                    />
                  )}
                  {isAnalyzing ? 'Analysing...' : 'Analyse'}
                </button>
              )}
            </div>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-900"
          >
            {error}
          </div>
        )}
      </section>

      {/* Retake notice when image_quality is blurry/dark/no_object */}
      {retake && (
        <section
          role="status"
          className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-amber-950"
        >
          <p className="text-base font-bold">Photo not clear, please retake</p>
          <p className="mt-1 text-sm">
            Try moving to brighter lighting, holding the camera steady, and keeping the entire
            object centered in frame.
          </p>
        </section>
      )}

      {/* Safety gate banner */}
      {hazard && <SafetyBanner hazard={hazard} />}

      {/* Condition card */}
      {condition && <ConditionCard condition={condition} />}

      {/* Continue button (never shown when hazard.level === 'block') */}
      {canContinue && (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={() => navigate('/profile')}
            className="inline-flex min-h-[48px] w-full items-center justify-center rounded-xl bg-emerald-700 px-6 py-3 text-base font-semibold text-white shadow-sm transition hover:bg-emerald-800 sm:w-auto"
          >
            Continue to Profile →
          </button>
        </div>
      )}
    </div>
  );
}
