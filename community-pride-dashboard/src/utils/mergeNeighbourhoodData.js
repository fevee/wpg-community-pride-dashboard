import {
    getFeatureNeighbourhoodId,
    getFeatureNeighbourhoodName
  } from './neighbourhoods';
  import { calculateCommunityPrideIndex } from './metrics';
  
  export function mergeNeighbourhoodData(geoJsonData, neighbourhoodData) {
    if (!geoJsonData?.features) {
      return [];
    }
  
    const localDataById = neighbourhoodData.reduce((accumulator, neighbourhood) => {
      accumulator[neighbourhood.id] = neighbourhood;
      return accumulator;
    }, {});
  
    return geoJsonData.features.map((feature) => {
      const id = getFeatureNeighbourhoodId(feature);
      const officialName = getFeatureNeighbourhoodName(feature);
      const localMatch = localDataById[id] || null;
  
      const metrics = localMatch
        ? calculateCommunityPrideIndex(localMatch)
        : null;
  
      return {
        id,
        name: officialName,
        feature,
        geometry: feature.geometry,
        properties: feature.properties,
        sourceData: localMatch,
        metrics
      };
    });
  }