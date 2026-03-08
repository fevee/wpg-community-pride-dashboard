import React from 'react';
import { MapContainer, TileLayer, Marker, Popup } from 'react-leaflet';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';

delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png',
  iconUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
  shadowUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png'
});

export default function NeighbourhoodMap({ neighbourhoods, selectedId, metricsById, onSelect }) {
  const selectedNeighbourhood =
    neighbourhoods.find((n) => n.id === selectedId) || neighbourhoods[0];

  return (
    <div className="map-card">
      <h3>Neighbourhood Map</h3>
      <div className="map-container">
        <MapContainer center={[49.8951, -97.1384]} zoom={11} scrollWheelZoom={true}>
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {neighbourhoods.map((neighbourhood) => (
            <Marker
              key={neighbourhood.id}
              position={neighbourhood.center}
              eventHandlers={{
                click: () => onSelect(neighbourhood.id)
              }}
            >
              <Popup>
                <div>
                  <strong>{neighbourhood.name}</strong>
                  <br />
                  CPI: {metricsById[neighbourhood.id]?.overall ?? 'N/A'}
                </div>
              </Popup>
            </Marker>
          ))}
        </MapContainer>
      </div>
      <p className="map-selected">
        Selected: <strong>{selectedNeighbourhood.name}</strong>
      </p>
    </div>
  );
}