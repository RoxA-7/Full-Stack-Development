import type { Map as MapLibreMap, MapOptions, Marker } from 'maplibre-gl';

const STARTUP_TIMEOUT = 12_000;

type MapEvents = {
  ready: (map: MapLibreMap, marker: typeof Marker) => void;
  unavailable: () => void;
};

/** Mount a deferred MapLibre view and return its cleanup, even while the SDK is loading. */
export function mountArchiveMap(container: HTMLElement, options: Omit<MapOptions, 'container'>, events: MapEvents): () => void {
  let map: MapLibreMap | undefined;
  let pending = true;
  const finish = () => {
    if (!pending) return false;
    pending = false;
    clearTimeout(timer);
    return true;
  };
  const removeMap = () => {
    map?.remove();
    map = undefined;
  };
  const fail = () => {
    if (!finish()) return;
    removeMap();
    events.unavailable();
  };
  const timer = setTimeout(fail, STARTUP_TIMEOUT);

  void import('maplibre-gl').then(({ Map, Marker, setWorkerCount, setWorkerUrl }) => {
    if (!pending) return;
    // The worker is served as an Angular asset, not resolved against the lazy bundle.
    setWorkerCount(1);
    setWorkerUrl(new URL('maplibre/maplibre-gl-worker.mjs', container.ownerDocument.baseURI).href);
    const instance = map = new Map({ ...options, container });
    // Dispose outside MapLibre's own resource error callback.
    instance.on('error', () => { if (pending) queueMicrotask(fail); });
    instance.once('idle', () => { if (finish()) events.ready(instance, Marker); });
  }).catch(fail);

  return () => {
    finish();
    removeMap();
  };
}
