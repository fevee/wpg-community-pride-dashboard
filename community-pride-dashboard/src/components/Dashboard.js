import React, { useMemo, useState } from 'react';
import { neighbourhoods } from '../data/mockData';
import { calculateCommunityPrideIndex } from '../utils/metrics';
import MetricCard from './MetricCard';
import PrideRadarChart from './PrideRadarChart';
import NeighbourhoodBarChart from './NeighbourhoodBarChart';
import NeighbourhoodMap from './NeighbourhoodMap';

export default function Dashboard() {
  const [selectedId, setSelectedId] = useState(neighbourhoods[0].id);

  const metricsById = useMemo(() => {
    const result = {};
    neighbourhoods.forEach((neighbourhood) => {
      result[neighbourhood.id] = calculateCommunityPrideIndex(neighbourhood);
    });
    return result;
  }, []);

  const comparisonData = useMemo(() => {
    return neighbourhoods.map((neighbourhood) => ({
      id: neighbourhood.id,
      name: neighbourhood.name,
      ...metricsById[neighbourhood.id]
    }));
  }, [metricsById]);

  const selectedNeighbourhood =
    neighbourhoods.find((n) => n.id === selectedId) || neighbourhoods[0];

  const selectedMetrics = metricsById[selectedNeighbourhood.id];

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
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
          >
            {neighbourhoods.map((n) => (
              <option key={n.id} value={n.id}>
                {n.name}
              </option>
            ))}
          </select>
        </div>
      </header>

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

      <section className="map-section">
        <NeighbourhoodMap
          neighbourhoods={neighbourhoods}
          selectedId={selectedId}
          metricsById={metricsById}
          onSelect={setSelectedId}
        />
      </section>
    </div>
  );
}