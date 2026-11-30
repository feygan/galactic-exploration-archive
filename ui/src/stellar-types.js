// Stellar classification and luminosity classes follow the Morgan–Keenan system.
// https://en.wikipedia.org/wiki/Stellar_classification#Morgan%E2%80%93Keenan_classification
const luminosityNames = new Map([
  ['0', 'hypergiant'], ['IA+', 'hypergiant'], ['I', 'supergiant'],
  ['IA', 'supergiant'], ['IAB', 'supergiant'], ['IB', 'supergiant'],
  ['II', 'bright giant'], ['III', 'giant'], ['IV', 'subgiant'],
  ['V', 'main-sequence star'], ['VI', 'subdwarf'],
]);

// Familiar names for combinations that have one in common use.
// https://en.wikipedia.org/wiki/Dwarf_star
// https://en.wikipedia.org/wiki/Red_dwarf
// https://en.wikipedia.org/wiki/Blue_giant
// https://en.wikipedia.org/wiki/Blue_supergiant
// https://en.wikipedia.org/wiki/Yellow_supergiant
// https://en.wikipedia.org/wiki/Red_giant
// https://en.wikipedia.org/wiki/Red_supergiant
const commonNames = {
  'main-sequence star': { G: 'Yellow dwarf', K: 'Orange dwarf', M: 'Red dwarf' },
  giant: { O: 'Blue giant', B: 'Blue giant', K: 'Red giant', M: 'Red giant' },
  supergiant: {
    O: 'Blue supergiant', B: 'Blue supergiant', F: 'Yellow supergiant', G: 'Yellow supergiant',
    K: 'Red supergiant', M: 'Red supergiant',
  },
};

// Aurora uses BH for black holes, and class VII for both white and brown dwarfs.
// The temperature letter distinguishes white dwarfs (D) from the game's brown
// dwarfs (M, L, T and Y), whose real spectral classes overlap other objects.
// https://en.wikipedia.org/wiki/Brown_dwarf
// https://en.wikipedia.org/wiki/White_dwarf
// https://en.wikipedia.org/wiki/Carbon_star
// https://en.wikipedia.org/wiki/S-type_star
// https://en.wikipedia.org/wiki/Wolf%E2%80%93Rayet_star
const specialTypes = [
  [/^BH(?:\d+V)?$/, 'Black hole'],
  [/^W(?:R|N|C|O)(?:\d+(?:\.\d+)?)?V?$/, 'Wolf–Rayet star'],
  [/^D[ABCOQXZ]*(?:\d+(?:\.\d+)?)?(?:VII)?$/, 'White dwarf'],
  [/^[MLTY]\d(?:\.\d+)?VII$/, 'Brown dwarf'],
  [/^C(?:\d[0-9.]*(?:IA|IB|II|III|IV|V|VI)?)?$/, 'Carbon star'],
  [/^S(?:\d[0-9.]*(?:II|III)?)?$/, 'S-type giant'],
];

export function starTypeName(spectralType) {
  const code = typeof spectralType === 'string' ? spectralType.replace(/\s+/g, '').toUpperCase() : '';
  for (const [pattern, label] of specialTypes) {
    if (pattern.test(code)) return label;
  }
  const dwarf = /^([LTY])(?:\d(?:\.\d+)?)?$/.exec(code);
  if (dwarf) return `${dwarf[1]}-type dwarf`;
  const regular = /^([OBAFGKM])(?:\d(?:\.\d+)?)?(I(?:A\+?|AB|B|II?|V)?|VI?|0)?$/.exec(code);
  if (!regular) return 'Unknown stellar type';
  const [, family, luminosity] = regular;
  const description = luminosityNames.get(luminosity);
  return commonNames[description]?.[family] || `${family}-type ${description || 'star'}`;
}
