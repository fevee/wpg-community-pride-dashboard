import React, { useEffect, useMemo, useRef } from 'react';
import { MapContainer, TileLayer, GeoJSON, useMap } from 'react-leaflet';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {
  getFeatureNeighbourhoodId,
  getFeatureNeighbourhoodName
} from '../utils/neighbourhoods';

function getFillColor(score) {
  if (score >= 15) return '#22c55e';
  if (score >= 10) return '#84cc16';
  if (score >= 5) return '#f59e0b';
  if (score > 0) return '#ef4444';
  return '#dbeafe';
}

function FitGeoJsonBounds({ geoJsonData, selectedId }) {
  const map = useMap();

  useEffect(() => {
    if (!geoJsonData) {
      return;
    }

    const layer = L.geoJSON(geoJsonData);
    const bounds = layer.getBounds();

    if (selectedId) {
      const selectedFeature = geoJsonData.features?.find(
        (feature) => getFeatureNeighbourhoodId(feature) === selectedId
      );

      if (selectedFeature) {
        const selectedLayer = L.geoJSON(selectedFeature);
        const selectedBounds = selectedLayer.getBounds();

        if (selectedBounds.isValid()) {
          map.fitBounds(selectedBounds, { padding: [20, 20] });
          return;
        }
      }
    }

    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [20, 20] });
    }
  }, [geoJsonData, selectedId, map]);

  return null;
}

export default function NeighbourhoodMap({
  geoJsonData,
  selectedId,
  metricsById,
  onSelect
}) {
  const geoJsonRef = useRef(null);

  const styleFeature = useMemo(() => {
    return (feature) => {
      const neighbourhoodId = getFeatureNeighbourhoodId(feature);
      const isSelected = neighbourhoodId === selectedId;
      const score = metricsById[neighbourhoodId]?.overall ?? null;

      return {
        color: isSelected ? '#6d28d9' : '#1f2937',
        weight: isSelected ? 3 : 1,
        fillColor: getFillColor(score),
        fillOpacity: isSelected ? 0.75 : 0.45
      };
    };
  }, [metricsById, selectedId]);

  const onEachFeature = useMemo(() => {
    return (feature, layer) => {
      const officialName = getFeatureNeighbourhoodName(feature);
      const neighbourhoodId = getFeatureNeighbourhoodId(feature);
      const metrics = metricsById[neighbourhoodId];

      layer.bindPopup(`
        <div>
          <strong>${officialName}</strong><br />
          Pride Index: ${metrics?.overall ?? 'N/A'}<br />
          Recreation: ${metrics?.recreation ?? 'N/A'}<br />
          Engagement: ${metrics?.engagement ?? 'N/A'}<br />
          Accessibility: ${metrics?.accessibility ?? 'N/A'}<br />
          Greenspace: ${metrics?.greenspace ?? 'N/A'}
        </div>
      `);

      layer.on({
        click: () => onSelect(neighbourhoodId)
      });
    };
  }, [metricsById, onSelect]);

  return (
    <div className="map-card">
      <h3>Neighbourhood Map</h3>
      <div className="map-container">
        <MapContainer
          center={[49.8951, -97.1384]}
          zoom={10}
          scrollWheelZoom={true}
          style={{ height: '100%', width: '100%' }}
        >
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {geoJsonData && (
            <>
              <FitGeoJsonBounds geoJsonData={geoJsonData} selectedId={selectedId} />
              <GeoJSON
                ref={geoJsonRef}
                data={geoJsonData}
                style={styleFeature}
                onEachFeature={onEachFeature}
              />
            </>
          )}
        </MapContainer>
      </div>
    </div>
  );
}