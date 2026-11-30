import { bodyAtlasGroups, bodyAtlasSheetSize, bodyAtlasTileSize } from './body-atlas.js';
import { solImageSlugs } from './sol-images.js';

const bodyTypeIds = new Map([
  ['asteroid', 1], ['terrestrial', 2], ['dwarf planet', 3], ['gas giant', 4], ['superjovian', 5],
  ['small moon', 7], ['moon', 8], ['large moon', 9], ['small terrestrial', 10], ['terrestrial moon', 11], ['comet', 14],
]);
const knownBodyTypes = new Set(bodyTypeIds.values());
const fallbackBodyTypes = new Map([[1, 2], [2, 8], [3, 1], [5, 14]]);
const bodyOrbitSizes = new Map([[2, 20], [4, 22], [5, 24], [7, 15], [9, 19], [11, 19], [14, 21]]);
const astronomicalUnitKm = 149597870.7;
const solidTemperatures = [-125, -15, 55];
const coldBodyTemperatures = [-250, -205, -145];
const giantTemperatures = [-210, -165, -105];
const cometTemperatures = [-220, -165, -105];
const atmosphereBands = [0.001, 0.45, 1.75];
const smallColdBodies = new Set([1, 3, 7, 8, 9]);
const cryogenicTerrains = new Set([
  'hydrocarbon-dunes', 'ethane-lowlands', 'tholin-highlands', 'cryovolcanic-fields', 'nitrogen-ice-fields',
  'methane-frost-plains', 'methane-ice-mountains', 'glacial-ammonia-basin', 'cryogenic-rifts',
  'ammonia-frost-fields', 'ammonia-ice-ridges', 'hydrocarbon-forest',
]);
// Broad composition checks for stock bodies whose Aurora templates only store
// total pressure. Sources are NASA GISS's Characteristics of Four Planetary
// Atmospheres and NASA Science's Titan Facts.
const solAtmosphereMinimums = new Map([
  ['earth', [['n2', 55], ['o2', 12]]], ['venus', [['co2', 70]]],
  ['mars', [['co2', 70]]], ['titan', [['n2', 70]]],
]);

function slug(value) {
  return String(value ?? '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
}

function bodyType(body) {
  const id = Number(body.bodyTypeId);
  return knownBodyTypes.has(id) ? id : bodyTypeIds.get(String(body.bodyType ?? '').trim().toLowerCase()) ??
    fallbackBodyTypes.get(body.bodyClass) ?? 0;
}

function terrainSlug(body) {
  const name = slug(body.dominantTerrain);
  // Aurora may store Barren where the Sol template has no defined terrain.
  return name === 'barren' ? '' : name;
}

function temperatureChanged(body, baseline) {
  const actual = body.surfaceTemperatureC;
  const reference = baseline.surfaceTemperatureC;
  if (!Number.isFinite(actual) || !Number.isFinite(reference)) return false;
  const referenceKelvin = reference + 273.15;
  // The stock value is nominal. Allow ordinary orbital seasons and the variation
  // from recalculating exceptionally hot atmospheres such as the Venus template.
  const eccentricity = Math.max(0, Math.min(0.4, baseline.eccentricity || 0));
  const thermalTolerance = Math.max(22, referenceKelvin * Math.max(reference >= 300 ? 0.24 : 0.08, eccentricity * 0.7));
  return Math.abs(actual - reference) > thermalTolerance;
}

function changed(actual, reference, absoluteTolerance, relativeTolerance = 0) {
  return Number.isFinite(actual) && Number.isFinite(reference) &&
    Math.abs(actual - reference) > Math.max(absoluteTolerance, Math.abs(reference) * relativeTolerance);
}

function compositionChanged(body, solName) {
  const expected = solAtmosphereMinimums.get(solName);
  const gases = body.atmosphere?.gases;
  if (!expected || !gases?.length) return false;
  const fractions = new Map();
  for (const gas of gases) {
    if (gas.frozenOut || !gas.symbol || !Number.isFinite(gas.percentage)) continue;
    const symbol = gas.symbol.toLowerCase();
    fractions.set(symbol, (fractions.get(symbol) ?? 0) + gas.percentage);
  }
  const coverage = [...fractions.values()].reduce((sum, value) => sum + value, 0);
  return coverage >= 80 && expected.some(([symbol, minimum]) => (fractions.get(symbol) ?? 0) < minimum);
}

function matchesSolBaseline(body, type, solName) {
  const baseline = body.solBaseline;
  if (!baseline) return false;
  const terrain = terrainSlug(body);
  const referenceTerrain = terrainSlug(baseline);
  const terrainChanged = terrain !== referenceTerrain && Boolean(terrain || (referenceTerrain && body.dominantTerrain));
  const wet = body.hydrospherePercent >= 4 || baseline.hydrospherePercent >= 4;
  const hydroPhaseChanged = wet && Number.isInteger(body.hydrosphereTypeCode) &&
    Number.isInteger(baseline.hydrosphereTypeCode) && body.hydrosphereTypeCode !== baseline.hydrosphereTypeCode;
  return (!baseline.bodyTypeId || type === baseline.bodyTypeId) && !terrainChanged && !hydroPhaseChanged &&
    !changed(body.atmospherePressureAtm, baseline.atmospherePressureAtm, 0.02, 0.25) &&
    !changed(body.hydrospherePercent, baseline.hydrospherePercent, 4) &&
    !changed(body.orbitalDistance, baseline.orbitalDistance, 0.0001, 0.06) &&
    !changed(body.eccentricity, baseline.eccentricity, 0.06) && !temperatureChanged(body, baseline) && !compositionChanged(body, solName);
}

function band(value, thresholds, unknown = 1) {
  if (!Number.isFinite(value)) return unknown;
  return thresholds.filter(threshold => value >= threshold).length;
}

function atmosphereBand(body, giant) {
  const pressure = body.atmospherePressureAtm ?? body.atmosphere?.pressureAtm;
  // Giants have a cloud deck even when Aurora has no surface pressure. Use gravity
  // as an illustrative cue for the deck when the save supplies no pressure.
  if (giant && !(pressure > 0)) return band(body.gravityEarth, [0.65, 1.25, 2.6], 2);
  if (!(pressure > 0)) return band(pressure, atmosphereBands);
  const water = body.hydrosphereTypeCode === 3 ? body.hydrospherePercent : 0;
  const vapour = (body.atmosphere?.gases ?? []).some(gas => !gas.frozenOut && gas.partialPressureAtm >= 0.01 &&
    ['h2o', 'so2', 'h2so4'].includes(String(gas.symbol ?? '').toLowerCase()));
  // Water or abundant vapour makes a comparable atmosphere more visible.
  const haze = 1 + Math.min(Math.max(0, water || 0), 100) / 300 + (vapour ? 0.2 : 0);
  return band(pressure * haze, atmosphereBands);
}

function cometActivity(body, star) {
  const distance = body.distanceToStarKm;
  const luminosity = star?.luminositySolar;
  if (distance > 0 && luminosity > 0) {
    const equivalentSolarDistance = distance / astronomicalUnitKm / Math.sqrt(luminosity);
    return 3 - band(equivalentSolarDistance, [1.5, 3.5, 7]);
  }
  // A temperature-based estimate also works on saves without position data.
  return band(body.surfaceTemperatureC, [-165, -110, -55], 0);
}

function temperatureBand(body, type, terrain) {
  const coldBody = cryogenicTerrains.has(terrain) ||
    (smallColdBodies.has(type) && (!terrain || ['barren', 'ice-fields', 'regolith-plains', 'impact-craters', 'boulder-fields'].includes(terrain)));
  const thresholds = type === 4 || type === 5 ? giantTemperatures : type === 14 ? cometTemperatures :
    coldBody ? coldBodyTemperatures : solidTemperatures;
  return band(body.surfaceTemperatureC, thresholds);
}

function ringOrigin(body, isSol, solName) {
  if (isSol && (solName || slug(body.name)) === 'saturn') return 'Solar System reference';
  if (body.hasRings === true) return 'Recorded by Aurora';
  if (isSol || body.hasRings === false || !Number.isSafeInteger(body.bodyId)) return null;

  // Hash stable IDs so the one-in-four fallback does not depend on the name,
  // display order, current climate or most recent sync date.
  const key = `${body.systemId ?? ''}:${body.bodyId}`;
  let hash = 2166136261;
  for (const char of key) hash = Math.imul(hash ^ char.charCodeAt(0), 16777619);
  hash = Math.imul(hash ^ (hash >>> 16), 0x85ebca6b);
  hash = Math.imul(hash ^ (hash >>> 13), 0xc2b2ae35);
  return ((hash ^ (hash >>> 16)) >>> 0) < 0x40000000 ? 'Illustrative' : null;
}

export function bodyIcon(body, star, isSol) {
  const type = bodyType(body);
  const orbitSize = bodyOrbitSizes.get(type) ?? 17;
  const giant = type === 4 || type === 5;
  const solName = slug(body.canonicalSolName);
  const rings = giant ? ringOrigin(body, isSol, solName) : null;
  if (isSol && solImageSlugs.has(solName) && matchesSolBaseline(body, type, solName)) {
    return { url: `/assets/bodies/sol/${solName}.png`, orbitSize, rings };
  }

  const comet = type === 14;
  const terrain = slug(body.dominantTerrain);
  // Comets and gas giants carry a placeholder terrain. Small irregular bodies
  // with only the default Barren value retain their distinctive shapes.
  const group = !giant && !comet && !(terrain === 'barren' && (type === 1 || type === 7))
    ? bodyAtlasGroups.get(`terrain-${terrain}`) : null;
  const [sheet, x, y] = group ?? bodyAtlasGroups.get(rings ? `body-${type}-ringed` : `body-${type}`);
  const temperature = temperatureBand(body, type, terrain);
  const atmosphere = comet ? cometActivity(body, star) : atmosphereBand(body, giant);
  return {
    url: `/assets/bodies/spectra/sheet-${sheet}.webp`, orbitSize: rings ? Math.round(orbitSize * 1.35) : orbitSize, rings,
    tile: [x + atmosphere * bodyAtlasTileSize, y + temperature * bodyAtlasTileSize],
  };
}

export function bodyAtlasPortrait(art, attributes) {
  const [x, y] = art.tile;
  return `<svg ${attributes} viewBox="${x} ${y} ${bodyAtlasTileSize} ${bodyAtlasTileSize}" aria-hidden="true" focusable="false" overflow="hidden">
    <image href="${art.url}" width="${bodyAtlasSheetSize}" height="${bodyAtlasSheetSize}"/>
  </svg>`;
}
