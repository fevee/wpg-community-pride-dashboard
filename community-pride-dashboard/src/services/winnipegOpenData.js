const SOCRATA_BASE_URL = 'https://data.winnipeg.ca/resource';

async function fetchOpenDataGeoJson(resourceId, query = '') {
  const url = `${SOCRATA_BASE_URL}/${resourceId}.geojson${query ? `?${query}` : ''}`;
  const response = await fetch(url);

  if (!response.ok) {
    throw new Error(`Failed to fetch resource ${resourceId}`);
  }

  return response.json();
}

export async function fetchNeighbourhoodGeoJson() {
  return fetchOpenDataGeoJson('8k6x-xxsy');
}

export async function fetchRecreationFacilitiesGeoJson() {
  return fetchOpenDataGeoJson('bmi4-vvs2');
}

export async function fetchParksGeoJson() {
  return fetchOpenDataGeoJson('tx3d-pfxq');
}

export async function fetchTransitStopsGeoJson() {
  return fetchOpenDataGeoJson('gp3k-am4u');
}

export async function fetchLibrariesGeoJson() {
  return fetchOpenDataGeoJson('bt47-pkkm');
}