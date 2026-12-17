'use client';

import { useState, useRef, useCallback } from 'react';
import { Button } from '@/components/ui/button';
import { Slider } from '@/components/ui/slider';
import { Eye, Maximize2, RotateCcw, ZoomIn, ZoomOut, AlertCircle } from 'lucide-react';

interface RetinalViewerProps {
  originalUrl: string;
  gradcamUrl?: string | null;
  hasGradcam: boolean;
  patientName?: string;
}

export function RetinalViewer({
  originalUrl,
  gradcamUrl,
  hasGradcam,
  patientName,
}: RetinalViewerProps) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragStartRef = useRef({ x: 0, y: 0 });
  const [showGradcam, setShowGradcam] = useState(false);
  const [opacity, setOpacity] = useState(65);
  const [originalError, setOriginalError] = useState(false);
  const [gradcamError, setGradcamError] = useState(false);

  const handleZoomIn = useCallback(() => {
    setZoom((z) => Math.min(4, Number((z + 0.25).toFixed(2))));
  }, []);

  const handleZoomOut = useCallback(() => {
    setZoom((z) => {
      const next = Math.max(1, Number((z - 0.25).toFixed(2)));
      if (next === 1) setPan({ x: 0, y: 0 });
      return next;
    });
  }, []);

  const handleReset = useCallback(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }, []);

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (zoom <= 1) return;
    setDragging(true);
    dragStartRef.current = { x: e.clientX - pan.x, y: e.clientY - pan.y };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    setPan({
      x: e.clientX - dragStartRef.current.x,
      y: e.clientY - dragStartRef.current.y,
    });
  };

  const handlePointerUp = () => {
    setDragging(false);
  };

  const gradcamAvailable = hasGradcam && !!gradcamUrl && !gradcamError;

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1.5" role="group" aria-label="Image zoom and pan controls">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleZoomOut}
            disabled={zoom <= 1}
            aria-label="Zoom out"
          >
            <ZoomOut className="w-4 h-4" />
          </Button>
          <span className="text-xs font-mono w-12 text-center text-muted-foreground">
            {Math.round(zoom * 100)}%
          </span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleZoomIn}
            disabled={zoom >= 4}
            aria-label="Zoom in"
          >
            <ZoomIn className="w-4 h-4" />
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleReset}
            disabled={zoom === 1 && pan.x === 0 && pan.y === 0}
            aria-label="Fit to screen and reset view"
            className="gap-1"
          >
            <Maximize2 className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Fit</span>
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={handleReset}
            aria-label="Reset pan and zoom"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </Button>
        </div>

        {/* Original / Grad-CAM toggle */}
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant={!showGradcam ? 'default' : 'outline'}
            size="sm"
            onClick={() => setShowGradcam(false)}
          >
            Original
          </Button>
          <Button
            type="button"
            variant={showGradcam ? 'default' : 'outline'}
            size="sm"
            disabled={!gradcamAvailable}
            onClick={() => setShowGradcam(true)}
            className="gap-1.5"
            title={
              gradcamAvailable
                ? 'Toggle Grad-CAM explainability overlay'
                : 'Grad-CAM overlay is not available for this case'
            }
          >
            <Eye className="w-3.5 h-3.5" />
            Grad-CAM
          </Button>
        </div>
      </div>

      {/* Opacity Slider when Grad-CAM is active */}
      {showGradcam && gradcamAvailable && (
        <div className="flex items-center gap-4 px-3 py-2 rounded-md border border-[#E2E8F0] bg-[#F8FAFC]">
          <label htmlFor="gradcam-opacity" className="text-xs font-medium text-[#172B4D] whitespace-nowrap">
            Grad-CAM Opacity: {opacity}%
          </label>
          <Slider
            id="gradcam-opacity"
            aria-label="Grad-CAM overlay opacity"
            min={0}
            max={100}
            step={5}
            value={[opacity]}
            onValueChange={(vals) => setOpacity(vals[0] ?? 65)}
            className="flex-1"
          />
        </div>
      )}

      {/* Viewport */}
      <div
        className={`relative w-full h-80 sm:h-96 bg-slate-950 border border-[#E2E8F0] rounded-md overflow-hidden select-none ${
          zoom > 1 ? (dragging ? 'cursor-grabbing' : 'cursor-grab') : 'cursor-default'
        }`}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
      >
        {originalError ? (
          <div className="w-full h-full flex flex-col items-center justify-center text-muted-foreground gap-2 p-4 text-center">
            <AlertCircle className="w-8 h-8 text-destructive" />
            <p className="text-sm">Unable to load retinal fundus image.</p>
          </div>
        ) : (
          <div
            className="w-full h-full flex items-center justify-center transition-transform duration-75"
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
              transformOrigin: 'center center',
            }}
          >
            <img
              src={originalUrl}
              alt={`Retinal fundus photograph${patientName ? ` for ${patientName}` : ''}`}
              className="max-w-full max-h-full object-contain pointer-events-none"
              onError={() => setOriginalError(true)}
            />
            {showGradcam && gradcamAvailable && gradcamUrl && (
              <img
                src={gradcamUrl}
                alt="Grad-CAM explainability heatmap overlay"
                className="absolute inset-0 w-full h-full object-contain pointer-events-none"
                style={{ opacity: opacity / 100 }}
                onError={() => setGradcamError(true)}
              />
            )}
          </div>
        )}
      </div>

      {!hasGradcam && (
        <p className="text-xs text-muted-foreground">
          Grad-CAM overlay will appear here once a valid DR-trained model runs inference on this image.
        </p>
      )}
    </div>
  );
}
