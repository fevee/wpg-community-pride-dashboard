import React, { useEffect, useMemo, useState } from 'react';
import MetricCard from './MetricCard';
import PrideRadarChart from './PrideRadarChart';
import NeighbourhoodBarChart from './NeighbourhoodBarChart';
import NeighbourhoodMap from './NeighbourhoodMap';

export default function Dashboard() {
  const [selectedId, setSelectedId] = useState('');
  const [communityPrideGeoJson, setCommunityPrideGeoJson] = useState(null);
  const [dataError, setDataError] = useState('');
  const [isLoadingData, setIsLoadingData] = useState(true);

  useEffect(() => {
    async function loadCommunityPrideData() {
      try {
        setIsLoadingData(true);
        setDataError('');

        const response = await fetch('/data/community_pride_neighbourhoods.geojson');

        if (!response.ok) {
          throw new Error('Failed to load community pride dataset.');
        }

        const data = await response.json();
        setCommunityPrideGeoJson(data);
      } catch (error) {
        console.error(error);
        setDataError('Unable to load the community pride dataset.');
      } finally {
        setIsLoadingData(false);
      }
    }

    loadCommunityPrideData();
  }, []);

  const mergedNeighbourhoods = useMemo(() => {
    if (!communityPrideGeoJson?.features) {
      return [];
    }

    return communityPrideGeoJson.features.map((feature) => ({
      id: feature.properties.id,
      name: feature.properties.name,
      metrics: {
        recreation: feature.properties.recreation ?? 0,
        engagement: feature.properties.engagement ?? 0,
        accessibility: feature.properties.accessibility ?? 0,
        greenspace: feature.properties.greenspace ?? 0,
        overall: feature.properties.overall ?? 0
      }
    }));
  }, [communityPrideGeoJson]);

  const mergedById = useMemo(() => {
    return mergedNeighbourhoods.reduce((accumulator, neighbourhood) => {
      accumulator[neighbourhood.id] = neighbourhood;
      return accumulator;
    }, {});
  }, [mergedNeighbourhoods]);

  useEffect(() => {
    if (!selectedId && mergedNeighbourhoods.length > 0) {
      setSelectedId(mergedNeighbourhoods[0].id);
    }
  }, [selectedId, mergedNeighbourhoods]);

  const selectedNeighbourhood = mergedById[selectedId] || mergedNeighbourhoods[0] || null;
  const selectedMetrics = selectedNeighbourhood?.metrics || null;

  const comparisonData = useMemo(() => {
    return mergedNeighbourhoods.map((neighbourhood) => ({
      id: neighbourhood.id,
      name: neighbourhood.name,
      ...neighbourhood.metrics
    }));
  }, [mergedNeighbourhoods]);

  const metricsById = useMemo(() => {
    return mergedNeighbourhoods.reduce((accumulator, neighbourhood) => {
      accumulator[neighbourhood.id] = neighbourhood.metrics;
      return accumulator;
    }, {});
  }, [mergedNeighbourhoods]);

  return (
    <div className="app-shell">
      <header className="app-header">
        <div>
          <h1>Community Pride Dashboard</h1>
          <p>Comparing Winnipeg neighbourhoods using open data</p>
        </div>

        <div className="selector-group">
          <label htmlFor="neighbourhood-select">Neighbourhood</label>
          <select
            id="neighbourhood-select"
            value={selectedNeighbourhood?.id || ''}
            onChange={(e) => setSelectedId(e.target.value)}
            disabled={!mergedNeighbourhoods.length}
          >
            {mergedNeighbourhoods.map((neighbourhood) => (
              <option key={neighbourhood.id} value={neighbourhood.id}>
                {neighbourhood.name}
              </option>
            ))}
          </select>
        </div>
      </header>

      {isLoadingData && <p>Loading community pride data...</p>}
      {dataError && <p>{dataError}</p>}

      {!isLoadingData && selectedNeighbourhood && selectedMetrics && (
        <>
          <section className="metrics-grid">
            <MetricCard title="Recreation" value={selectedMetrics.recreation} color="#22c55e" />
            <MetricCard title="Engagement" value={selectedMetrics.engagement} color="#f59e0b" />
            <MetricCard title="Accessibility" value={selectedMetrics.accessibility} color="#3b82f6" />
            <MetricCard title="Greenspace" value={selectedMetrics.greenspace} color="#10b981" />
            <MetricCard title="Pride Index" value={selectedMetrics.overall} color="#8b5cf6" />
          </section>

          <section className="content-grid">
            <PrideRadarChart
              metrics={selectedMetrics}
              neighbourhoodName={selectedNeighbourhood.name}
            />
            <NeighbourhoodBarChart comparisonData={comparisonData} />
          </section>
        </>
      )}

      <section className="map-section">
        {communityPrideGeoJson && (
          <NeighbourhoodMap
            geoJsonData={communityPrideGeoJson}
            selectedId={selectedNeighbourhood?.id || ''}
            metricsById={metricsById}
            onSelect={setSelectedId}
          />
        )}
      </section>
    </div>
  );
}