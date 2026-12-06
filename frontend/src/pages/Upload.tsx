import { useRef, useState } from 'react';
import type { ChangeEvent, DragEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { analyze, ApiError, toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { CameraCapture } from '../components/CameraCapture';
import { ConditionCard } from '../components/ConditionCard';
import { ErrorState } from '../components/ErrorState';
import { SafetyBanner } from '../components/SafetyBanner';
import { useAppState } from '../context/AppContext';
import { useToast } from '../context/ToastContext';

const MAX_BYTES = 8 * 1024 * 1024;
const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true';
const ALLOWED_MIME_TYPES = new Set(['image/jpeg', 'image/jpg', 'image/png', 'image/webp']);
const ALLOWED_EXTENSIONS = /\.(jpe?g|png|webp)$/i;

// Minimal valid 1x1 PNG used for one-click hazard demo in mock mode
const TINY_PNG_BYTES = new Uint8Array([
  137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82, 0, 0, 0, 1, 0, 0, 0, 1, 8, 2, 0,
  0, 0, 144, 119, 83, 222, 0, 0, 0, 12, 73, 68, 65, 84, 8, 215, 99, 248, 207, 192, 0, 0, 3, 1, 1,
  0, 24, 221, 141, 176, 0, 0, 0, 0, 73, 69, 78, 68, 174, 66, 96, 130,
]);

interface SampleItem {
  id: string;
  label: string;
  caption: string;
  url: string;
  filename: string;
}

const SAMPLE_ITEMS: SampleItem[] = [
  {
    id: 'wooden-box',
    label: 'Wooden Box',
    caption: 'Weathered pine crate',
    url: '/samples/wooden-box.jpg',
    filename: 'wooden-box.jpg',
  },
  {
    id: 'glass-jar',
    label: 'Glass Jar',
    caption: 'Empty mason jar',
    url: '/samples/glass-jar.jpg',
    filename: 'glass-jar.jpg',
  },
  {
    id: 'plastic-bottle',
    label: 'Plastic Bottle',
    caption: 'Clear PET bottle',
    url: '/samples/plastic-bottle.jpg',
    filename: 'plastic-bottle.jpg',
  },
];

function isSupportedImageFile(file: File): boolean {
  if (file.type) {
    return ALLOWED_MIME_TYPES.has(file.type.toLowerCase());
  }
  return ALLOWED_EXTENSIONS.test(file.name);
}

function isPhoneDevice(): boolean {
  return navigator.maxTouchPoints > 0 && window.innerWidth < 768;
}

/** Photo upload, camera capture, and AI condition inspection page. */
export function Upload() {
  const navigate = useNavigate();
  const { showErrorToast, showToast } = useToast();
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
  const [isCameraOpen, setIsCameraOpen] = useState(false);
  const [showSamples, setShowSamples] = useState(false);
  const [loadingSampleId, setLoadingSampleId] = useState<string | null>(null);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);

  function reportUploadError(err: ApiError) {
    const friendly = toFriendlyError(err);
    setErrorInfo(friendly);
    showToast(friendly.message, 'error', friendly.title);
  }

  function handleSelectFile(file: File | null | undefined) {
    if (!file) {
      return;
    }

    if (!isSupportedImageFile(file)) {
      reportUploadError(
        new ApiError(
          'That file is not a supported photo. Please upload a JPEG, PNG, or WebP image.',
          'invalid_image',
        ),
      );
      return;
    }

    if (file.size === 0) {
      reportUploadError(
        new ApiError('That image file appears to be empty. Please choose another photo.', 'invalid_image'),
      );
      return;
    }

    if (file.size > MAX_BYTES) {
      reportUploadError(
        new ApiError('Image is larger than 8 MB. Please pick a smaller photo.', 'invalid_image'),
      );
      return;
    }

    if (imagePreviewUrl && imagePreviewUrl.startsWith('blob:')) {
      URL.revokeObjectURL(imagePreviewUrl);
    }

    const objectUrl = URL.createObjectURL(file);
    setSelectedFile(file);
    setImagePreviewUrl(objectUrl);
    clearAnalysis();
    setErrorInfo(null);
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
    setErrorInfo(null);
  }

  function handlePreviewImageError() {
    handleResetPhoto();
    reportUploadError(
      new ApiError(
        'Could not open that file as an image. Please upload a valid JPEG, PNG, or WebP photo.',
        'invalid_image',
      ),
    );
  }

  async function handlePickSample(sample: SampleItem) {
    setLoadingSampleId(sample.id);
    setErrorInfo(null);
    try {
      const response = await fetch(sample.url);
      if (!response.ok) {
        throw new Error(`Could not load sample image (${sample.label}).`);
      }
      const blob = await response.blob();
      const file = new File([blob], sample.filename, {
        type: blob.type || 'image/jpeg',
      });
      handleSelectFile(file);
      setShowSamples(false);
    } catch (err) {
      const friendly = toFriendlyError(err, 'Could not load the sample image.');
      setErrorInfo(friendly);
      showToast(friendly.message, 'error', friendly.title);
    } finally {
      setLoadingSampleId(null);
    }
  }

  async function handleAnalyze() {
    if (!selectedFile) {
      const info = toFriendlyError(
        new ApiError('Please select or capture a photo first.', 'invalid_image'),
      );
      setErrorInfo(info);
      showToast(info.message, 'error', info.title);
      return;
    }

    setIsAnalyzing(true);
    setErrorInfo(null);
    try {
      const result = await analyze(selectedFile, sessionId);
      setAnalysisResult(result);
    } catch (err) {
      const info = toFriendlyError(err, 'Something went wrong while analyzing the photo.');
      setErrorInfo(info);
      showErrorToast(err, 'Something went wrong while analyzing the photo.');
    } finally {
      setIsAnalyzing(false);
    }
  }

  function handlePickHazardMockSample() {
    const file = new File([TINY_PNG_BYTES], 'power-bank-hazard.png', { type: 'image/png' });
    handleSelectFile(file);
    setShowSamples(false);
  }

  function handleTakePhotoClick() {
    if (isPhoneDevice()) {
      cameraInputRef.current?.click();
      return;
    }
    setIsCameraOpen(true);
  }

  function handleCameraCapture(file: File) {
    handleSelectFile(file);
    setIsCameraOpen(false);
  }

  const hasAnalysis = Boolean(condition && hazard);
  const isBlocked = hazard?.level === 'block';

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
          accept="image/jpeg,image/png,image/webp"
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

            <div className="mt-5 flex w-full max-w-md flex-col gap-2.5 sm:flex-row">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex min-h-[48px] flex-1 items-center justify-center rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-800 active:scale-[0.99]"
              >
                Choose Photo
              </button>
              <button
                type="button"
                onClick={handleTakePhotoClick}
                className="inline-flex min-h-[48px] flex-1 items-center justify-center rounded-xl border border-emerald-700 bg-white px-4 py-2.5 text-sm font-semibold text-emerald-800 transition hover:bg-emerald-50 active:scale-[0.99]"
              >
                Take Photo
              </button>
              <button
                type="button"
                onClick={() => setShowSamples((prev) => !prev)}
                aria-expanded={showSamples}
                className="inline-flex min-h-[48px] flex-1 items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-sm font-semibold text-stone-800 transition hover:border-emerald-600 hover:bg-emerald-50 active:scale-[0.99]"
              >
                Try a sample
              </button>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="overflow-hidden rounded-2xl border border-stone-200 bg-stone-100">
              <img
                src={imagePreviewUrl}
                alt="Selected item preview"
                onError={handlePreviewImageError}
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
                  onClick={handleTakePhotoClick}
                  disabled={isAnalyzing}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-700 transition hover:bg-stone-50 disabled:opacity-50"
                >
                  Retake
                </button>
                <button
                  type="button"
                  onClick={() => setShowSamples((prev) => !prev)}
                  disabled={isAnalyzing}
                  aria-expanded={showSamples}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-700 transition hover:bg-stone-50 disabled:opacity-50"
                >
                  Try a sample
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
            {USE_MOCK && (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-emerald-200/80 pt-3">
                <span className="text-xs text-stone-600">
                  Want to test safe-mode? Simulate a hazardous battery item:
                </span>
                <button
                  type="button"
                  onClick={handlePickHazardMockSample}
                  disabled={loadingSampleId !== null || isAnalyzing}
                  className="rounded-lg border border-red-300 bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-900 transition hover:bg-red-100 disabled:opacity-60"
                >
                  Load Power Bank (Hazard demo)
                </button>
              </div>
            )}
          </div>
        )}

        {showSamples && (
          <div className="mt-4 rounded-2xl border border-emerald-200 bg-emerald-50/50 p-4">
            <div className="flex items-center justify-between gap-2">
              <p className="text-sm font-bold text-stone-900">
                Demo mode — pick a sample item
              </p>
              <button
                type="button"
                onClick={() => setShowSamples(false)}
                className="text-xs font-semibold text-stone-600 hover:text-stone-900"
              >
                Close
              </button>
            </div>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
              {SAMPLE_ITEMS.map((sample) => (
                <button
                  key={sample.id}
                  type="button"
                  disabled={loadingSampleId !== null || isAnalyzing}
                  onClick={() => void handlePickSample(sample)}
                  className="flex flex-col overflow-hidden rounded-xl border border-stone-200 bg-white text-left shadow-xs transition hover:border-emerald-600 hover:shadow-sm disabled:opacity-60"
                >
                  <img
                    src={sample.url}
                    alt={sample.label}
                    className="h-32 w-full object-cover"
                  />
                  <div className="p-3">
                    <p className="text-sm font-bold text-stone-900">
                      {loadingSampleId === sample.id ? 'Loading…' : sample.label}
                    </p>
                    <p className="mt-0.5 text-xs text-stone-500">{sample.caption}</p>
                  </div>
                </button>
              ))}
            </div>
            {USE_MOCK && (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-emerald-200/80 pt-3">
                <span className="text-xs text-stone-600">
                  Want to test safe-mode? Simulate a hazardous battery item:
                </span>
                <button
                  type="button"
                  onClick={handlePickHazardMockSample}
                  disabled={loadingSampleId !== null || isAnalyzing}
                  className="rounded-lg border border-red-300 bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-900 transition hover:bg-red-100 disabled:opacity-60"
                >
                  Load Power Bank (Hazard demo)
                </button>
              </div>
            )}
          </div>
        )}

        {errorInfo && (
          <div className="mt-4">
            <ErrorState
              title={errorInfo.title}
              message={errorInfo.message}
              kind={errorInfo.kind}
              onRetry={
                selectedFile && errorInfo.kind !== 'invalid_image'
                  ? () => void handleAnalyze()
                  : undefined
              }
            />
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

      {/* Continue to Paths after analysis */}
      {hasAnalysis && (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={() => navigate('/paths')}
            className={`inline-flex min-h-[48px] w-full items-center justify-center rounded-xl px-6 py-3 text-base font-semibold text-white shadow-sm transition sm:w-auto ${
              isBlocked
                ? 'bg-red-700 hover:bg-red-800'
                : 'bg-emerald-700 hover:bg-emerald-800'
            }`}
          >
            {isBlocked ? 'See Safe Recycling Options →' : 'Choose your path →'}
          </button>
        </div>
      )}

      {isCameraOpen && (
        <CameraCapture
          onCapture={handleCameraCapture}
          onClose={() => setIsCameraOpen(false)}
          onFallbackUpload={() => {
            setIsCameraOpen(false);
            cameraInputRef.current?.click();
          }}
        />
      )}
    </div>
  );
}
