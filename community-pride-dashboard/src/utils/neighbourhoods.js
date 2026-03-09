export function normaliseOfficialNeighbourhoodName(name) {
    return String(name || '')
      .trim()
      .toLowerCase()
      .replace(/&/g, ' and ')
      .replace(/[.']/g, '')
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '');
  }
  
  export function getFeatureNeighbourhoodName(feature) {
    const properties = feature?.properties || {};
  
    return (
      properties.name ||
      properties.Name ||
      properties.area_name ||
      properties.AREA_NAME ||
      properties.neighbourhood ||
      properties.NEIGHBOURHOOD ||
      properties.neighborhood ||
      properties.NEIGHBORHOOD ||
      'Unknown'
    );
  }
  
  export function getFeatureNeighbourhoodId(feature) {
    return normaliseOfficialNeighbourhoodName(getFeatureNeighbourhoodName(feature));
  }