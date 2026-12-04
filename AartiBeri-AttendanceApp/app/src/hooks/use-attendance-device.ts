import { useCallback, useEffect, useState } from "react";

export type LocationState = "idle" | "requesting" | "ready" | "denied" | "unavailable";

export interface LocationReading {
  lat: number;
  lng: number;
  accuracy: number;
}

export class LocationError extends Error {
  readonly reason: "denied" | "unavailable";

  constructor(reason: "denied" | "unavailable") {
    super(reason === "denied" ? "Location permission was denied." : "Location is unavailable.");
    this.name = "LocationError";
    this.reason = reason;
  }
}

export function useAttendanceDevice() {
  const [deviceId, setDeviceId] = useState<string | null>(null);
  const [locationState, setLocationState] = useState<LocationState>("idle");

  useEffect(() => {
    try {
      let id = window.localStorage.getItem("ab_device_id");
      if (!id) {
        id = window.crypto.randomUUID();
        window.localStorage.setItem("ab_device_id", id);
      }
      setDeviceId(id);
    } catch {
      setDeviceId(null);
    }
  }, []);

  const requestLocation = useCallback(
    () =>
      new Promise<LocationReading>((resolve, reject) => {
        if (!navigator.geolocation) {
          setLocationState("unavailable");
          reject(new LocationError("unavailable"));
          return;
        }

        setLocationState("requesting");
        navigator.geolocation.getCurrentPosition(
          (position) => {
            setLocationState("ready");
            resolve({
              lat: position.coords.latitude,
              lng: position.coords.longitude,
              accuracy: position.coords.accuracy,
            });
          },
          (error) => {
            const reason = error.code === error.PERMISSION_DENIED ? "denied" : "unavailable";
            setLocationState(reason);
            reject(new LocationError(reason));
          },
          { enableHighAccuracy: true, timeout: 15_000 },
        );
      }),
    [],
  );

  return { deviceId, locationState, requestLocation };
}