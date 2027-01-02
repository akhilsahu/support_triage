import { Camera, Coins, Disc3, GraduationCap, Instagram, MapPin, Mountain, PenTool, Search, Utensils, type LucideIcon } from 'lucide-react'

export type Example = {
  id: string
  name: string
  role: string
  icon: LucideIcon
  intro: string
  prompts: string[]
  source?: { label: string; url: string }
}

export const profiles: Example[] = [
  { id: 'studio', name: 'Northstar Studio', role: 'Photographer', icon: Camera,
    intro: 'Outdoor portraits and team photos in London.',
    prompts: ['What does a shoot for four cost?', 'When will we get our photos?'] },
  { id: 'student', name: 'Mira Chen', role: 'Student', icon: GraduationCap,
    intro: 'Mira worked with two classmates on a campus navigation app.',
    prompts: ['Which part did Mira build?', 'What tools did she use?'] },
  { id: 'designer', name: 'Alex Rivera', role: 'Designer', icon: PenTool,
    intro: 'Alex redesigned how readers renew books in a library app.',
    prompts: ['How did Alex test the design?', 'What’s in a usability review?'] },
]

export const guideProfiles: Example[] = [
  { id: 'creator', name: 'Nia Kapoor', role: 'Creator', icon: Instagram,
    intro: 'Nia shares street style reels and links to the pieces she wears.',
    prompts: ['Where’s that jacket from?', 'How did Nia style it?'] },
  { id: 'restaurant', name: 'Olive Terrace', role: 'Restaurant', icon: Utensils,
    intro: 'Rooftop and indoor dining in Lucknow.',
    prompts: ['What’s on the menu?', 'Can we sit on the rooftop?'] },
  ...profiles,
  { id: 'traveller', name: 'Kai', role: 'Traveller', icon: MapPin,
    intro: 'Kai shares the places and photographs from his three days on Milos.',
    prompts: ['Where’s that rocky beach?', 'What was Kai’s itinerary?'] },
]

export const topics: Example[] = [
  { id: 'search-guide', name: 'Google Search tips', role: 'Search tips', icon: Search,
    intro: 'An independent guide by Yullo. Unaffiliated with Google.',
    source: { label: 'Google Search Help', url: 'https://support.google.com/websearch/answer/2466433?hl=en' },
    prompts: ['How do I search one website?', 'How do I exclude a word?'] },
  { id: 'scrooge-mcduck', name: 'Uncle Scrooge McDuck', role: 'Scrooge', icon: Coins,
    intro: 'Meet the Scottish duck behind Duckburg’s Money Bin, from his first comic to DuckTales.',
    source: { label: 'Wikipedia', url: 'https://en.wikipedia.org/wiki/Scrooge_McDuck' },
    prompts: ['How is Scrooge related to Donald Duck?', 'Where did Scrooge first appear?'] },
  { id: 'mount-everest', name: 'Mount Everest', role: 'Everest', icon: Mountain,
    intro: 'Two countries share the summit. A question about who reached it first still lingers.',
    source: { label: 'Wikipedia', url: 'https://en.wikipedia.org/wiki/Mount_Everest' },
    prompts: ['Why is the 1924 climb a mystery?', 'How high is the summit?'] },
  { id: 'voyager-golden-record', name: 'Voyager Golden Record', role: 'Voyager', icon: Disc3,
    intro: 'In 1977, two spacecraft left Earth with a musical introduction to our planet.',
    source: { label: 'Wikipedia', url: 'https://en.wikipedia.org/wiki/Voyager_Golden_Record' },
    prompts: ['Why send whale songs into space?', 'Who chose what went on the record?'] },
]
