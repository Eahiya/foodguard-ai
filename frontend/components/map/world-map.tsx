"use client";

import "maplibre-gl/dist/maplibre-gl.css";

import type { FeatureCollection, Geometry } from "geojson";
import { setWorkerUrl, type MapLayerMouseEvent, type StyleSpecification } from "maplibre-gl";
import { useTheme } from "next-themes";
import * as React from "react";
import Map, { Layer, Popup, Source, type MapRef } from "react-map-gl/maplibre";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import countries110m from "world-atlas/countries-110m.json";

import { formatMonth } from "@/lib/format";
import { alpsInfo, RISK_LABEL, riskLevel, spikeColor, STALE_FILL } from "@/lib/risk";

export type ColourBy = "spike" | "alps";

export interface MapItem {
  iso3: string;
  m49: number;
  name: string;
  spike_prob: number;
  alps_band: string;
  /** Last data far older than the newest: drawn grey, not as a current risk. */
  stale?: boolean;
  data_as_of?: string;
}

type Props = {
  name: string;
  iso3?: string;
  fill?: string;
  spike?: number;
  band?: string;
  staleSince?: string;
};

// Served from public/ (scripts/copy-maplibre-worker.mjs); see that script for why.
setWorkerUrl("/maplibre/maplibre-gl-worker.mjs");

const topo = countries110m as unknown as Topology<{
  countries: GeometryCollection<{ name: string }>;
}>;
/**
 * Rings that cross the antimeridian (Russia's Chukotka, Fiji) come out of world-atlas with
 * longitudes jumping from +180 to −180, which draws a band across the map. Shift the
 * western half of such rings east by 360° so each ring stays continuous. Antarctica is left
 * out: no forecasts, and its ring draws a line along the bottom edge.
 */
function unwrapRing(ring: number[][]): number[][] {
  const crosses = ring.some(([x]) => x > 150) && ring.some(([x]) => x < -150);
  return crosses ? ring.map(([x, y]) => [x < 0 ? x + 360 : x, y]) : ring;
}

function unwrap(g: Geometry): Geometry {
  if (g.type === "Polygon") return { ...g, coordinates: g.coordinates.map(unwrapRing) };
  if (g.type === "MultiPolygon")
    return { ...g, coordinates: g.coordinates.map((p) => p.map(unwrapRing)) };
  return g;
}

const RAW = feature(topo, topo.objects.countries) as unknown as FeatureCollection<Geometry, Props>;
const WORLD: FeatureCollection<Geometry, Props> = {
  ...RAW,
  features: RAW.features
    .filter((f) => String(f.id) !== "010")
    .map((f) => ({ ...f, geometry: unwrap(f.geometry) })),
};

function blankStyle(dark: boolean): StyleSpecification {
  return {
    version: 8,
    sources: {},
    layers: [
      {
        id: "ocean",
        type: "background",
        paint: { "background-color": dark ? "#0b1424" : "#eaf1f9" },
      },
    ],
  };
}

/**
 * Choropleth of spike probability (or ALPS band) on a blank style: no tile server, so it
 * works offline. Country shapes are Natural Earth 1:110m via world-atlas, joined on the
 * UN M49 code. Click a country to drill down.
 */
export const WorldMap = React.forwardRef<
  { toPng: () => string | null },
  {
    items: MapItem[];
    colourBy: ColourBy;
    onSelect: (iso3: string) => void;
    label: string;
  }
>(function WorldMap({ items, colourBy, onSelect, label }, ref) {
  const { resolvedTheme } = useTheme();
  const dark = resolvedTheme === "dark";
  const map = React.useRef<MapRef>(null);
  // A new style object makes MapLibre swap the whole style (and blank the map), so build it
  // only when the theme changes, not on every hover re-render.
  const style = React.useMemo(() => blankStyle(dark), [dark]);
  const box = React.useRef<HTMLDivElement>(null);

  // MapLibre falls back to 400×300 when its container measures 0 at creation (the card is
  // still laying out). Follow the container's real size and redraw whenever it changes.
  React.useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    let last = 0;
    const ro = new ResizeObserver(([entry]) => {
      const m = map.current?.getMap();
      const w = Math.round(entry.contentRect.width);
      if (!m || !w || w === last) return;
      last = w;
      m.resize();
      m.fitBounds([-170, -58, 180, 78], { padding: 8, animate: false });
      m.triggerRepaint();
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const [hover, setHover] = React.useState<{ lng: number; lat: number; p: Props } | null>(null);

  React.useImperativeHandle(ref, () => ({
    toPng: () => map.current?.getMap().getCanvas().toDataURL("image/png") ?? null,
  }));

  const data = React.useMemo(() => {
    const byM49 = new globalThis.Map(items.map((i) => [String(i.m49).padStart(3, "0"), i]));
    return {
      ...WORLD,
      features: WORLD.features.map((f) => {
        const item = f.id != null ? byM49.get(String(f.id)) : undefined;
        const fill = item
          ? item.stale
            ? STALE_FILL
            : colourBy === "spike"
              ? spikeColor(item.spike_prob)
              : (alpsInfo(item.alps_band)?.color ?? "#9aa7b8")
          : undefined;
        return {
          ...f,
          properties: {
            name: item?.name ?? f.properties.name,
            iso3: item?.iso3,
            fill,
            spike: item?.spike_prob,
            band: item?.alps_band,
            staleSince: item?.stale ? item.data_as_of : undefined,
          },
        };
      }),
    } as FeatureCollection<Geometry, Props>;
  }, [items, colourBy]);

  const onMove = React.useCallback((e: MapLayerMouseEvent) => {
    const f = e.features?.[0];
    if (f && f.properties?.iso3) {
      setHover({ lng: e.lngLat.lng, lat: e.lngLat.lat, p: f.properties as Props });
      e.target.getCanvas().style.cursor = "pointer";
    } else {
      setHover(null);
      e.target.getCanvas().style.cursor = "";
    }
  }, []);

  const onClick = React.useCallback(
    (e: MapLayerMouseEvent) => {
      const iso3 = e.features?.[0]?.properties?.iso3;
      if (iso3) onSelect(iso3);
    },
    [onSelect],
  );

  return (
    <div
      ref={box}
      role="group"
      aria-roledescription="map"
      aria-label={label}
      className="relative h-[420px] w-full overflow-hidden rounded-lg"
    >
      <Map
        ref={map}
        initialViewState={{ bounds: [-170, -58, 180, 78], fitBoundsOptions: { padding: 8 } }}
        onLoad={(e) => {
          // The card may still be laying out when the map starts: size the canvas to it.
          e.target.resize();
          e.target.fitBounds([-170, -58, 180, 78], { padding: 8, animate: false });
          e.target.triggerRepaint();
        }}
        mapStyle={style}
        interactiveLayerIds={["countries-fill"]}
        onMouseMove={onMove}
        onMouseLeave={() => setHover(null)}
        onClick={onClick}
        dragRotate={false}
        touchPitch={false}
        renderWorldCopies={false}
        attributionControl={{
          compact: true,
          customAttribution: "Boundaries: Natural Earth (public domain)",
        }}
        canvasContextAttributes={{ preserveDrawingBuffer: true }}
        style={{ width: "100%", height: "100%" }}
      >
        <Source id="countries" type="geojson" data={data}>
          <Layer
            id="countries-fill"
            type="fill"
            paint={{
              "fill-color": ["coalesce", ["get", "fill"], dark ? "#1b2a42" : "#d9e2ee"],
              "fill-opacity": ["case", ["has", "fill"], 0.92, 1],
            }}
          />
          <Layer
            id="countries-line"
            type="line"
            paint={{ "line-color": dark ? "#0b1424" : "#ffffff", "line-width": 0.6 }}
          />
        </Source>
        {hover && (
          <Popup
            longitude={hover.lng}
            latitude={hover.lat}
            closeButton={false}
            offset={12}
            maxWidth="240px"
          >
            <div className="text-sm text-[#1a2433]">
              <p className="font-semibold">{hover.p.name}</p>
              {hover.p.staleSince ? (
                <p>
                  Out of date: no prices since {formatMonth(hover.p.staleSince)}, so no current
                  forecast
                </p>
              ) : null}
              {!hover.p.staleSince && hover.p.spike != null && (
                <p>
                  Spike risk {Math.round(hover.p.spike * 100)}% (
                  {RISK_LABEL[riskLevel(hover.p.spike)]})
                </p>
              )}
              {!hover.p.staleSince && hover.p.band && (
                <p>ALPS band: {alpsInfo(hover.p.band)?.label}</p>
              )}
              <p className="text-xs text-[#56657a]">Click for details</p>
            </div>
          </Popup>
        )}
      </Map>
    </div>
  );
});
