import { calculateCommunityPrideIndex } from './metrics';
import {
  aggregateCountByNeighbourhood,
  buildNeighbourhoodBaseData
} from './aggregateOpenDataByNeighbourhood';

export function buildCommunityPrideDataset({
  neighbourhoodGeoJson,
  recreationGeoJson,
  parksGeoJson,
  transitStopsGeoJson,
  librariesGeoJson
}) {
  const neighbourhoods = buildNeighbourhoodBaseData(neighbourhoodGeoJson);

  const recreationCounts = recreationGeoJson
    ? aggregateCountByNeighbourhood(neighbourhoodGeoJson, recreationGeoJson)
    : {};

  const parkCounts = parksGeoJson
    ? aggregateCountByNeighbourhood(neighbourhoodGeoJson, parksGeoJson)
    : {};

  const transitStopCounts = transitStopsGeoJson
    ? aggregateCountByNeighbourhood(neighbourhoodGeoJson, transitStopsGeoJson)
    : {};

  const libraryCounts = librariesGeoJson
    ? aggregateCountByNeighbourhood(neighbourhoodGeoJson, librariesGeoJson)
    : {};

  return neighbourhoods.map((neighbourhood) => {
    const merged = {
      id: neighbourhood.id,
      name: neighbourhood.name,
      feature: neighbourhood.feature,
      geometry: neighbourhood.geometry,
      properties: neighbourhood.properties,
      recreationFacilities: recreationCounts[neighbourhood.id] || 0,
      libraries: libraryCounts[neighbourhood.id] || 0,
      communityEvents: 0,
      transitStops: transitStopCounts[neighbourhood.id] || 0,
      sidewalkCoverage: 0,
      parkAreaHectares: parkCounts[neighbourhood.id] || 0,
      treeCanopyPercent: 0
    };

    return {
      ...merged,
      metrics: calculateCommunityPrideIndex(merged)
    };
  });
}