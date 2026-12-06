import { useCallback, useEffect, useRef, useState } from 'react';
import { evaluateGpsPosition } from '../services/attendance';
import { getPosition } from '../services/utils';
import type { Employee, Site, VerifyResult } from '../types';

export type GpsValidationStatus = 'idle' | 'checking' | 'valid' | 'invalid' | 'error';

export interface GpsValidationState {
  status: GpsValidationStatus;
  isWithinRadius: boolean;
  coords: { lat: number; lng: number; accuracyM: number } | null;
  site: Site | null;
  distanceM: number | null;
  message: string | null;
  result: VerifyResult | null;
  lastCheckedAt: number | null;
  refresh: () => Promise<VerifyResult>;
}

const initialState = {
  status: 'idle' as GpsValidationStatus,
  isWithinRadius: false,
  coords: null as { lat: number; lng: number; accuracyM: number } | null,
  site: null as Site | null,
  distanceM: null as number | null,
  message: null as string | null,
  result: null as VerifyResult | null,
  lastCheckedAt: null as number | null,
};

function formatGeoError(err: GeolocationPositionError): string {
  return err.code === 1
    ? 'Location permission denied. Allow location for this app in browser settings.'
    : 'Could not get your location. Turn on GPS and try again.';
}

export function useGpsValidation(employee: Employee, sites: Site[], enabled: boolean): GpsValidationState {
  const [state, setState] = useState(initialState);
  const empRef = useRef(employee);
  const sitesRef = useRef(sites);
  empRef.current = employee;
  sitesRef.current = sites;

  const applyPosition = useCallback((pos: GeolocationPosition): VerifyResult | null => {
    const evalResult = evaluateGpsPosition(empRef.current, sitesRef.current, pos.coords);
    const now = Date.now();
    if (evalResult.valid && evalResult.result && evalResult.site) {
      const allowedM = evalResult.allowedRadiusM ?? evalResult.site.radiusM;
      setState({
        status: 'valid',
        isWithinRadius: true,
        coords: { lat: evalResult.lat, lng: evalResult.lng, accuracyM: evalResult.accuracyM },
        site: evalResult.site,
        distanceM: evalResult.distanceM ?? 0,
        message: `Inside ${evalResult.site.name} (${evalResult.distanceM ?? 0} m / ${allowedM} m allowed)`,
        result: evalResult.result,
        lastCheckedAt: now,
      });
      return evalResult.result;
    }

    setState({
      status: 'invalid',
      isWithinRadius: false,
      coords: { lat: evalResult.lat, lng: evalResult.lng, accuracyM: evalResult.accuracyM },
      site: evalResult.site ?? null,
      distanceM: evalResult.distanceM ?? null,
      message: evalResult.reason || 'Outside allowed site radius.',
      result: null,
      lastCheckedAt: now,
    });
    return null;
  }, []);

  const refresh = useCallback(async (): Promise<VerifyResult> => {
    setState((prev) => ({ ...prev, status: 'checking' }));
    let pos: GeolocationPosition;
    try {
      pos = await getPosition();
    } catch (e: any) {
      const text = e?.message || 'Could not verify GPS location.';
      setState({
        ...initialState,
        status: 'error',
        message: text,
        lastCheckedAt: Date.now(),
      });
      throw new Error(text);
    }

    const verified = applyPosition(pos);
    if (!verified) {
      const evalResult = evaluateGpsPosition(empRef.current, sitesRef.current, pos.coords);
      throw new Error(evalResult.reason || 'Outside allowed site radius.');
    }
    return verified;
  }, [applyPosition]);

  useEffect(() => {
    if (!enabled) {
      setState(initialState);
      return;
    }

    const assignedSites = sites.filter((s) => employee.siteIds.includes(s.id));
    if (!assignedSites.length) {
      setState({
        ...initialState,
        status: 'invalid',
        message: 'No work site is assigned to you. Please contact admin.',
        lastCheckedAt: Date.now(),
      });
      return;
    }

    const gpsSites = assignedSites.filter((s) => s.lat !== 0 || s.lng !== 0);
    if (!gpsSites.length) {
      setState({
        ...initialState,
        status: 'invalid',
        message: 'GPS location is not configured for your assigned site(s). Contact admin.',
        lastCheckedAt: Date.now(),
      });
      return;
    }

    if (!navigator.geolocation) {
      setState({
        ...initialState,
        status: 'error',
        message: 'Location is not supported on this device.',
        lastCheckedAt: Date.now(),
      });
      return;
    }

    setState((prev) => ({ ...prev, status: 'checking' }));

    const watchId = navigator.geolocation.watchPosition(
      (pos) => {
        applyPosition(pos);
      },
      (err) => {
        setState({
          ...initialState,
          status: 'error',
          message: formatGeoError(err),
          lastCheckedAt: Date.now(),
        });
      },
      { enableHighAccuracy: true, timeout: 20000, maximumAge: 5000 }
    );

    return () => {
      navigator.geolocation.clearWatch(watchId);
    };
  }, [enabled, employee.id, employee.siteIds.join(','), sites, applyPosition]);

  return {
    ...state,
    refresh,
  };
}
