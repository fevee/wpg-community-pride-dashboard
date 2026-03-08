function clampScore(value) {
    return Math.max(0, Math.min(100, Math.round(value)));
  }
  
  export function calculateRecreation(neighbourhood) {
    const score = (neighbourhood.recreationFacilities / 12) * 100;
    return clampScore(score);
  }
  
  export function calculateEngagement(neighbourhood) {
    const score = (neighbourhood.communityEvents / 25) * 100;
    return clampScore(score);
  }
  
  export function calculateAccessibility(neighbourhood) {
    const transitScore = (neighbourhood.transitStops / 55) * 60;
    const sidewalkScore = neighbourhood.sidewalkCoverage * 40;
    return clampScore(transitScore + sidewalkScore);
  }
  
  export function calculateGreenspace(neighbourhood) {
    const parkScore = (neighbourhood.parkAreaHectares / 55) * 65;
    const canopyScore = (neighbourhood.treeCanopyPercent / 40) * 35;
    return clampScore(parkScore + canopyScore);
  }
  
  export function calculateCommunityPrideIndex(neighbourhood) {
    const recreation = calculateRecreation(neighbourhood);
    const engagement = calculateEngagement(neighbourhood);
    const accessibility = calculateAccessibility(neighbourhood);
    const greenspace = calculateGreenspace(neighbourhood);
  
    const overall = (recreation + engagement + accessibility + greenspace) / 4;
  
    return {
      recreation,
      engagement,
      accessibility,
      greenspace,
      overall: clampScore(overall)
    };
  }