import React, { useEffect } from 'react';
import { CircleMarker, MapContainer, Popup, TileLayer, useMap, useMapEvents } from 'react-leaflet';

export interface MapPoint {
  lat: number;
  lng: number;
  label: string;
  sublabel?: string;
  count?: number;
  color?: string;
}

interface MapViewProps {
  center?: [number, number];
  zoom?: number;
  height?: number;
  points?: MapPoint[];
  selectable?: boolean;
  selectedPin?: [number, number] | null;
  onSelectPin?: (lat: number, lng: number) => void;
}

const ClickHandler: React.FC<{ onPick: (lat: number, lng: number) => void }> = ({ onPick }) => {
  useMapEvents({
    click(e) {
      onPick(Number(e.latlng.lat.toFixed(5)), Number(e.latlng.lng.toFixed(5)));
    },
  });
  return null;
};

const RecenterMap: React.FC<{ center: [number, number]; zoom: number }> = ({ center, zoom }) => {
  const map = useMap();
  useEffect(() => {
    map.setView(center, zoom, { animate: true });
  }, [center[0], center[1], zoom, map]);
  return null;
};

export const MapView: React.FC<MapViewProps> = ({
  center = [17.4486, 78.3908],
  zoom = 11,
  height = 300,
  points = [],
  selectable = false,
  selectedPin = null,
  onSelectPin,
}) => {
  return (
    <div style={{ height }} className="w-full rounded-[10px] overflow-hidden border border-[#E2E8F0]">
      <MapContainer center={center} zoom={zoom} style={{ height: '100%', width: '100%' }} scrollWheelZoom={false}>
        <RecenterMap center={center} zoom={zoom} />
        <TileLayer
          attribution='&copy; OpenStreetMap contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {selectable && onSelectPin && <ClickHandler onPick={onSelectPin} />}
        {selectedPin && (
          <CircleMarker center={selectedPin} radius={9} pathOptions={{ color: '#1D4ED8', fillColor: '#1D4ED8', fillOpacity: 0.75 }}>
            <Popup>Selected pin: {selectedPin[0]}, {selectedPin[1]}</Popup>
          </CircleMarker>
        )}
        {points.map((pt, i) => (
          <CircleMarker
            key={i}
            center={[pt.lat, pt.lng]}
            radius={pt.count ? Math.min(20, 6 + pt.count * 1.4) : 7}
            pathOptions={{
              color: pt.color || '#1D4ED8',
              fillColor: pt.color || '#1D4ED8',
              fillOpacity: 0.55,
              weight: 1.5,
            }}
          >
            <Popup>
              <div className="text-[12px]">
                <div className="font-semibold">{pt.label}</div>
                {pt.sublabel && <div className="text-slate-600">{pt.sublabel}</div>}
              </div>
            </Popup>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  );
};
