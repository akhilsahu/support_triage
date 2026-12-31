const NODE_COLORS = [
  { background: '#2563EB', foreground: '#FFFFFF' },
  { background: '#7C3AED', foreground: '#FFFFFF' },
  { background: '#06B6D4', foreground: '#000000' },
  { background: '#10B981', foreground: '#000000' },
  { background: '#F97316', foreground: '#000000' },
  { background: '#EC4899', foreground: '#000000' },
];

function stableHash(value: string) {
  return Array.from(value).reduce((hash, character) => Math.imul(hash, 31) + character.charCodeAt(0) | 0, 0) >>> 0;
}

export function nodeColor(id: string) {
  return NODE_COLORS[stableHash(id) % NODE_COLORS.length];
}

export function initials(name: string) {
  const words = name.trim().split(/\s+/).filter(Boolean);
  return (words.length > 1 ? words.slice(0, 2).map(word => word[0]).join('') : words[0]?.slice(0, 2) || '?').toUpperCase();
}

// The centre of each silhouette stays clear for the Space's initials or uploaded logo.
const shapes = {
  circle: 'M6 32a26 26 0 1 0 52 0 26 26 0 1 0-52 0Z',
  square: 'M8 18Q8 8 18 8H46Q56 8 56 18V46Q56 56 46 56H18Q8 56 8 46Z',
  flower: 'M32 9C42 0 50 9 49 16 60 15 63 28 55 33 63 41 55 51 47 49 46 60 35 62 30 55 20 63 11 54 14 46 3 44 3 32 10 29 3 19 13 10 21 14 22 7 28 5 32 9Z',
  hexagon: 'M23 8Q32 3 41 8L53 16Q58 20 58 29V40Q58 47 51 51L39 57Q32 61 25 57L13 51Q6 47 6 40V26Q6 19 13 15Z',
  arch: 'M7 31a25 25 0 0 1 50 0v19q0 7-7 7H14q-7 0-7-7Z',
  camera: 'M6 22q0-6 6-6h7l4-7h18l4 7h7q6 0 6 6v25q0 6-6 6H12q-6 0-6-6Z M48 22h3',
  pin: 'M32 60C26 55 8 43 8 28a24 23 0 1 1 48 0C56 43 38 55 32 60Z',
  ticket: 'M6 17q0-6 6-6h40q6 0 6 6v9a6 6 0 0 0 0 12v9q0 6-6 6H12q-6 0-6-6v-9a6 6 0 0 0 0-12Z',
  book: 'M6 12q13-6 26 1 13-7 26-1v41q-13-5-26 2-13-7-26-2ZM32 13v5m0 28v9',
  tag: 'M7 17q0-6 6-6h31l16 21-16 21H13q-6 0-6-6Z M50 30a2 2 0 1 0 0 4 2 2 0 1 0 0-4Z',
  shield: 'M32 5Q44 12 56 12V31Q56 49 32 59Q8 49 8 31V12Q20 12 32 5Z',
  chef: 'M13 39C-3 32 6 10 19 14 24 2 40 2 45 14 58 10 67 32 51 39V56H13ZM13 49h38',
  case: 'M6 21q0-6 6-6h9V9q0-3 4-3h14q4 0 4 3v6h9q6 0 6 6v28q0 6-6 6H12q-6 0-6-6ZM21 15h22',
  group: 'M15 19a18 18 0 0 1 34 0c15 0 15 30-1 30-8 12-24 12-32 0C0 49 0 19 15 19Z',
  disc: 'M5 32a27 27 0 1 0 54 0 27 27 0 1 0-54 0ZM16 18Q26 6 40 12M24 52q14 6 24-6',
  character: 'M7 32 9 9Q9 3 14 7l11 8q7-2 14 0L50 7q5-4 5 2l2 23c2 18-9 25-25 25S5 50 7 32Z',
};

// Specific categories take precedence over general terms such as “creator” and “business”.
const categoryShapes: [RegExp, keyof typeof shapes][] = [
  [/\b(photo\w*|videograph\w*|film\w*|cinema)\b/, 'camera'],
  [/\b(travel\w*|geograph\w*|mountain\w*|outdoors?|tourism|hospitality|location|places?|destinations?)\b/, 'pin'],
  [/\b(music\w*|audio|dj|podcast\w*|records?)\b/, 'disc'],
  [/\b(fictional|character\w*|comics?|cartoon\w*|pets?)\b/, 'character'],
  [/\b(event\w*|festival\w*|concert\w*|conference\w*|entertainment)\b/, 'ticket'],
  [/\b(food|chef|restaurants?|cafe|dining|culinary|bakery|beverage)\b/, 'chef'],
  [/\b(fashion|style|beauty|apparel|retail|shopping|e ?commerce)\b/, 'tag'],
  [/\b(fitness|sports?|wellness|health\w*|medical|doctor|gaming|coach)\b/, 'shield'],
  [/\b(education\w*|student\w*|educator|learner|school|university|writer|author|guide|journalist)\b/, 'book'],
  [/\b(scien\w*|astronom\w*|space exploration|aerospace|research\w*|tech\w*|developer|engineering|software|ai|saas|open source|cybersecurity|cleantech|energy|telecom\w*|biotech\w*|agritech)\b/, 'hexagon'],
  [/\b(community|organi[sz]ation|association|club|non profit|ngo|charity|collective|coalition|think tank)\b/, 'group'],
  [/\b(art|artist|creator|creative|design\w*|illustrator|animator|artisan|influencer|work)\b/, 'flower'],
  [/\b(architect\w*|construction|real estate)\b/, 'arch'],
  [/\b(business|company|professional|brand|consult\w*|founder|finance|marketing|legal|agency|job|product manager|executive|investor|lawyer|manufacturing|logistics|automotive)\b/, 'case'],
  [/\b(person|personal|myself)\b/, 'circle'],
];

const abstractShapes = [shapes.arch, shapes.square, shapes.circle, shapes.hexagon, shapes.flower];

export function stampShape(label: string) {
  const key = label.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  if (!key) return shapes.square;
  const match = categoryShapes.find(([pattern]) => pattern.test(key));
  // Custom categories share a stable silhouette across accounts, locales and list order.
  return match ? shapes[match[1]] : abstractShapes[stableHash(key) % abstractShapes.length];
}
