import { LocateFixed, Minus, Plus } from "lucide-react";
import {
  KeepScale,
  TransformComponent,
  TransformWrapper,
  useControls,
  type ReactZoomPanPinchContentRef,
} from "react-zoom-pan-pinch";

import mapAsset from "@/assets/resort-map.jpg.asset.json";
import { Button } from "@/components/ui/button";

export const MAP_URL = mapAsset.url;

/** `label` is what the pin says, for example "Room 205" or "Dinner venue". */
type Pin = { label: string; x: number; y: number; rotation?: number };

/** `value` is the map page's select value, for example "room:205" or "place:<id>". */
export type OverviewPin = { label: string; x: number; y: number; value: string };

const PIN_ZOOM = 1.7;

function place(view: number, size: number, at: number): number {
  return size <= view ? (view - size) / 2 : Math.min(0, Math.max(view - size, view / 2 - at * size));
}

/** Centres the pin (zoomed in) or, without a pin, the whole map, keeping the map edge to edge. */
function focusMap(ref: ReactZoomPanPinchContentRef, pin: Pin | null, ms: number): void {
  const wrapper = ref.instance.wrapperComponent;
  const content = ref.instance.contentComponent;
  if (!wrapper || !content) return;
  const scale = pin ? PIN_ZOOM : 1;
  const width = content.offsetWidth * scale;
  const height = content.offsetHeight * scale;
  const x = place(wrapper.offsetWidth, width, pin ? pin.x / 100 : 0.5);
  const y = place(wrapper.offsetHeight, height, pin ? pin.y / 100 : 0.5);
  void ref.setTransform(x, y, scale, ms);
}

function Controls({ pin }: { pin: Pin | null }) {
  const controls = useControls();
  const { zoomIn, zoomOut } = controls;
  return (
    <div className="absolute right-3 top-3 z-10 flex flex-col items-end gap-2">
      <Button
        variant="outline"
        size="sm"
        className="glass rounded-full shadow-md"
        onClick={() => focusMap(controls, pin, 300)}
      >
        <LocateFixed aria-hidden />
        Reset view
      </Button>
      <div className="flex flex-col overflow-hidden rounded-full border border-border shadow-md">
        <Button variant="ghost" size="icon" className="glass rounded-none" aria-label="Zoom in" onClick={() => zoomIn(0.5, 200)}>
          <Plus aria-hidden />
        </Button>
        <Button variant="ghost" size="icon" className="glass rounded-none" aria-label="Zoom out" onClick={() => zoomOut(0.5, 200)}>
          <Minus aria-hidden />
        </Button>
      </div>
    </div>
  );
}

function PinMarker({ label, rotation }: { label: string; rotation: number }) {
  return (
    <div className="pointer-events-none absolute bottom-0 left-0 flex -translate-x-1/2 flex-col items-center" data-testid="map-pin">
      <div style={{ transform: `rotate(${rotation}deg)`, transformOrigin: "50% 100%" }}>
        <div className="pin-bob flex flex-col items-center">
          <span className="whitespace-nowrap rounded-full border-2 border-gold bg-primary px-3 py-1 text-base font-bold text-primary-foreground shadow-lg">
            {label}
          </span>
          <span className="h-3 w-1 bg-primary" />
        </div>
      </div>
      <span className="relative grid h-4 w-4 place-items-center">
        <span className="pin-pulse absolute h-6 w-6 rounded-full bg-gold" />
        <span className="relative h-4 w-4 rounded-full border-2 border-primary-foreground bg-primary shadow" />
      </span>
    </div>
  );
}

/** A small tappable marker for the all-pins overview. */
function SmallMarker({ pin, onPick }: { pin: OverviewPin; onPick: ((value: string) => void) | undefined }) {
  return (
    <div className="absolute bottom-0 left-0 flex -translate-x-1/2 flex-col items-center" data-testid="map-pin-small">
      <button
        type="button"
        onClick={() => onPick?.(pin.value)}
        className="whitespace-nowrap rounded-full border border-gold bg-primary px-2 py-0.5 text-xs font-bold text-primary-foreground shadow-md"
      >
        {pin.label}
      </button>
      <span className="h-1.5 w-0.5 bg-primary" />
      <span className="h-2 w-2 rounded-full border border-primary-foreground bg-primary" />
    </div>
  );
}

/** The resort map: pinch, scroll-wheel or drag to move around. Pins use percentages of the image. */
export function ResortMap({
  pin,
  pins = [],
  onPick,
}: {
  pin: Pin | null;
  /** Shown as small tappable markers when no single pin is chosen. */
  pins?: OverviewPin[];
  onPick?: (value: string) => void;
}) {
  return (
    <div className="panel relative overflow-hidden p-0">
      <TransformWrapper
        key={pin ? `${pin.label}-${pin.x}-${pin.y}-${pin.rotation ?? 0}` : "none"}
        minScale={0.4}
        maxScale={6}
        centerZoomedOut
        wheel={{ step: 0.08 }}
        pinch={{ step: 4 }}
        doubleClick={{ mode: "zoomIn", step: 0.7 }}
        onInit={(ref) => {
          window.requestAnimationFrame(() => focusMap(ref, pin, 0));
        }}
      >
        <Controls pin={pin} />
        <TransformComponent
          wrapperStyle={{ width: "100%", height: "min(68dvh, 720px)", touchAction: "none" }}
          contentStyle={{ height: "100%" }}
        >
          <div className="relative aspect-[16/9] h-full">
            <img
              src={MAP_URL}
              alt="Site map of Nihara Resort and Spa, Kadamakudy"
              width={1600}
              height={900}
              draggable={false}
              className="block h-full w-full select-none"
            />
            {pin ? (
              <div
                className="absolute h-0 w-0"
                style={{ left: `${pin.x}%`, top: `${pin.y}%` }}
              >
                <KeepScale style={{ width: 0, height: 0, position: "relative" }}>
                  <PinMarker label={pin.label} rotation={pin.rotation ?? 0} />
                </KeepScale>
              </div>
            ) : (
              pins.map((p) => (
                <div key={p.value} className="absolute h-0 w-0" style={{ left: `${p.x}%`, top: `${p.y}%` }}>
                  <KeepScale style={{ width: 0, height: 0, position: "relative" }}>
                    <SmallMarker pin={p} onPick={onPick} />
                  </KeepScale>
                </div>
              ))
            )}
          </div>
        </TransformComponent>
      </TransformWrapper>
    </div>
  );
}
