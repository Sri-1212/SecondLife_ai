import { useEffect, useRef, useState } from 'react';

interface CameraCaptureProps {
  onCapture: (file: File) => void;
  onClose: () => void;
  onFallbackUpload?: () => void;
}

const MAX_IMAGE_SIDE = 1280;
const JPEG_QUALITY = 0.9;

function getCameraErrorMessage(err: unknown): string {
  if (err instanceof DOMException) {
    if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
      return 'Please allow camera access in your browser';
    }
    if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
      return 'No camera found on this device.';
    }
    if (err.name === 'NotReadableError' || err.name === 'TrackStartError') {
      return 'Camera is already in use by another application.';
    }
    if (err.name === 'SecurityError') {
      return 'Camera preview needs https. Use Upload photo instead';
    }
  }
  return 'Could not access the camera. Please try uploading a photo instead.';
}

/** Modal that captures a photo from the user's webcam using getUserMedia. */
export function CameraCapture({ onCapture, onClose, onFallbackUpload }: CameraCaptureProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const [facingMode, setFacingMode] = useState<'environment' | 'user'>('environment');
  const [hasMultipleCameras, setHasMultipleCameras] = useState(false);
  const [isStarting, setIsStarting] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isInsecureContext, setIsInsecureContext] = useState(false);
  const [capturedFile, setCapturedFile] = useState<File | null>(null);
  const [capturedPreviewUrl, setCapturedPreviewUrl] = useState<string | null>(null);

  function stopTracks() {
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  }

  // Start camera preview whenever modal opens, facingMode changes, or user retakes
  useEffect(() => {
    if (capturedPreviewUrl) {
      return;
    }

    let cancelled = false;

    async function startCamera() {
      setIsStarting(true);
      setErrorMessage(null);
      setIsInsecureContext(false);

      // getUserMedia requires HTTPS or localhost
      if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
        setIsInsecureContext(true);
        setErrorMessage('Camera preview needs https. Use Upload photo instead');
        setIsStarting(false);
        return;
      }

      stopTracks();

      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode },
        });

        if (cancelled) {
          for (const track of stream.getTracks()) {
            track.stop();
          }
          return;
        }

        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play().catch(() => {});
        }

        // Check if device has more than one camera for the switch button
        const devices = await navigator.mediaDevices.enumerateDevices();
        if (!cancelled) {
          const videoInputs = devices.filter((device) => device.kind === 'videoinput');
          setHasMultipleCameras(videoInputs.length > 1);
        }
      } catch (err) {
        if (!cancelled) {
          setErrorMessage(getCameraErrorMessage(err));
        }
      } finally {
        if (!cancelled) {
          setIsStarting(false);
        }
      }
    }

    void startCamera();

    return () => {
      cancelled = true;
      stopTracks();
    };
  }, [facingMode, capturedPreviewUrl]);

  // Revoke preview object URL on unmount or change
  useEffect(() => {
    return () => {
      if (capturedPreviewUrl) {
        URL.revokeObjectURL(capturedPreviewUrl);
      }
    };
  }, [capturedPreviewUrl]);

  function handleCapture() {
    const video = videoRef.current;
    if (!video || video.videoWidth === 0 || video.videoHeight === 0) {
      return;
    }

    // Scale down so the longest side is at most 1280px
    let width = video.videoWidth;
    let height = video.videoHeight;
    if (width > MAX_IMAGE_SIDE || height > MAX_IMAGE_SIDE) {
      if (width >= height) {
        height = Math.round((height * MAX_IMAGE_SIDE) / width);
        width = MAX_IMAGE_SIDE;
      } else {
        width = Math.round((width * MAX_IMAGE_SIDE) / height);
        height = MAX_IMAGE_SIDE;
      }
    }

    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;

    const ctx = canvas.getContext('2d');
    if (!ctx) {
      setErrorMessage('Could not capture photo from video.');
      return;
    }

    ctx.drawImage(video, 0, 0, width, height);

    canvas.toBlob(
      (blob) => {
        if (!blob) {
          setErrorMessage('Could not save captured photo.');
          return;
        }
        const file = new File([blob], `camera-photo-${Date.now()}.jpg`, {
          type: 'image/jpeg',
        });
        const previewUrl = URL.createObjectURL(blob);
        stopTracks();
        setCapturedFile(file);
        setCapturedPreviewUrl(previewUrl);
      },
      'image/jpeg',
      JPEG_QUALITY,
    );
  }

  function handleRetake() {
    setCapturedFile(null);
    setCapturedPreviewUrl(null);
  }

  function handleUsePhoto() {
    if (!capturedFile) {
      return;
    }
    stopTracks();
    onCapture(capturedFile);
  }

  function handleCancel() {
    stopTracks();
    onClose();
  }

  function handleSwitchCamera() {
    setFacingMode((prev) => (prev === 'environment' ? 'user' : 'environment'));
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Take a photo"
    >
      <div className="w-full max-w-lg overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-stone-200 px-4 py-3">
          <h2 className="text-base font-bold text-stone-900">Take a photo</h2>
          <button
            type="button"
            onClick={handleCancel}
            className="rounded-lg px-2 py-1 text-sm font-medium text-stone-500 hover:bg-stone-100 hover:text-stone-800"
            aria-label="Close camera"
          >
            Cancel
          </button>
        </div>

        <div className="p-4">
          {errorMessage ? (
            <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-center">
              <p className="text-sm font-semibold text-amber-950">{errorMessage}</p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {isInsecureContext && onFallbackUpload && (
                  <button
                    type="button"
                    onClick={() => {
                      stopTracks();
                      onFallbackUpload();
                    }}
                    className="inline-flex min-h-[40px] items-center justify-center rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
                  >
                    Upload photo
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleCancel}
                  className="inline-flex min-h-[40px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-700 hover:bg-stone-50"
                >
                  Close
                </button>
              </div>
            </div>
          ) : capturedPreviewUrl ? (
            <div className="space-y-4">
              <div className="overflow-hidden rounded-xl border border-stone-200 bg-stone-950">
                <img
                  src={capturedPreviewUrl}
                  alt="Captured preview"
                  className="mx-auto max-h-80 w-full object-contain"
                />
              </div>
              <div className="flex flex-wrap items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={handleCancel}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-700 hover:bg-stone-50"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleRetake}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-stone-800 hover:bg-stone-50"
                >
                  Retake
                </button>
                <button
                  type="button"
                  onClick={handleUsePhoto}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-emerald-700 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
                >
                  Use photo
                </button>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="relative overflow-hidden rounded-xl border border-stone-200 bg-stone-950">
                <video
                  ref={videoRef}
                  autoPlay
                  playsInline
                  muted
                  className="mx-auto max-h-80 w-full object-contain"
                />
                {isStarting && (
                  <div className="absolute inset-0 flex items-center justify-center bg-stone-950/60 text-sm font-medium text-white">
                    Starting camera...
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  {hasMultipleCameras && (
                    <button
                      type="button"
                      onClick={handleSwitchCamera}
                      disabled={isStarting}
                      className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-700 hover:bg-stone-50 disabled:opacity-50"
                    >
                      Switch camera
                    </button>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={handleCancel}
                    className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-700 hover:bg-stone-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleCapture}
                    disabled={isStarting}
                    className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-emerald-700 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                  >
                    Capture
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
