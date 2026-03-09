function clampScore(value) {
    return Math.max(0, Math.min(100, Math.round(value)));
  }
  
  export function calculateCommunityPrideIndex(neighbourhood) {
    const recreationFacilities = neighbourhood.recreationFacilities || 0;
    const libraries = neighbourhood.libraries || 0;
    const communityEvents = neighbourhood.communityEvents || 0;
    const transitStops = neighbourhood.transitStops || 0;
    const sidewalkCoverage = neighbourhood.sidewalkCoverage || 0;
    const parkAreaHectares = neighbourhood.parkAreaHectares || 0;
    const treeCanopyPercent = neighbourhood.treeCanopyPercent || 0;
  
    const recreation = clampScore(
      recreationFacilities * 8 + libraries * 15
    );
  
    const engagement = clampScore(
      communityEvents * 10
    );
  
    const accessibility = clampScore(
      transitStops * 2 + sidewalkCoverage * 100
    );
  
    const greenspace = clampScore(
      parkAreaHectares * 8 + treeCanopyPercent * 1.5
    );
  
    const overall = clampScore(
      recreation * 0.3 +
      engagement * 0.2 +
      accessibility * 0.25 +
      greenspace * 0.25
    );
  
    return {
      recreation,
      engagement,
      accessibility,
      greenspace,
      overall
    };
  }