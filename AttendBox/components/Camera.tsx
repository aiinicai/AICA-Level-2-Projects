import React, { useEffect, useRef, useState } from 'react';
import { Btn } from './ui';

// Front-camera selfie. Returns a small JPEG (about 20 KB) with date-time stamped on it.
export default function Camera({ onCapture, onCancel }: { onCapture: (dataUrl: string) => void; onCancel: () => void }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [error, setError] = useState('');
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let stream: MediaStream | null = null;
    navigator.mediaDevices
      ?.getUserMedia({ video: { facingMode: 'user', width: { ideal: 640 } }, audio: false })
      .then((s) => {
        stream = s;
        if (videoRef.current) {
          videoRef.current.srcObject = s;
          videoRef.current.play().catch(() => undefined);
        }
      })
      .catch(() => setError('Camera permission denied or no camera found. Allow camera access and retry.'));
    return () => stream?.getTracks().forEach((t) => t.stop());
  }, []);

  const snap = () => {
    const v = videoRef.current;
    if (!v || !v.videoWidth) return;
    const w = 320;
    const h = Math.round((v.videoHeight * w) / v.videoWidth);
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d')!;
    ctx.translate(w, 0);
    ctx.scale(-1, 1); // mirror like a selfie
    ctx.drawImage(v, 0, 0, w, h);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = 'rgba(0,0,0,0.55)';
    ctx.fillRect(0, h - 22, w, 22);
    ctx.fillStyle = '#fff';
    ctx.font = '13px sans-serif';
    ctx.fillText(new Date().toLocaleString('en-IN'), 8, h - 7);
    onCapture(canvas.toDataURL('image/jpeg', 0.6));
  };

  return (
    <div className="fixed inset-0 bg-black/90 z-50 flex flex-col items-center justify-center p-4">
      {error ? (
        <p className="text-white text-center mb-4">{error}</p>
      ) : (
        <video
          ref={videoRef}
          playsInline
          muted
          onLoadedData={() => setReady(true)}
          className="w-full max-w-sm rounded-xl -scale-x-100 bg-slate-800"
        />
      )}
      <p className="text-slate-300 text-sm mt-3">Keep your face clearly inside the frame</p>
      <div className="flex gap-3 mt-4">
        <Btn kind="ghost" onClick={onCancel}>
          Cancel
        </Btn>
        <Btn kind="success" onClick={snap} disabled={!ready || !!error}>
          Take selfie &amp; punch
        </Btn>
      </div>
    </div>
  );
}
