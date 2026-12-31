// Keep the public copy available to both React and the HTML build, without browser imports.
export const yulloOrigin = 'https://yullo.co'

export const yulloHome = {
  heroLead: 'A world of things',
  heroEnding: 'you can talk to',
  subtitle: 'Discover people, places, businesses and ideas through conversation. Create your own Space and let others discover yours.',
  steps: [
    ['Choose what to share', 'Add a project, a price list or a link to your work. You choose which files visitors can open.'],
    ['Preview the answers', 'Choose what Aura, your AI assistant, can use. Ask a question a client or recruiter would ask and review the answer before you publish.'],
    ['Share your link', 'Add your Yullo link to your résumé, bio or email signature. Visitors can ask questions as guests.'],
  ],
} as const

export const yulloExplore = {
  title: 'A world of people, one conversation away.',
  description: 'Search public Yullo profiles by name or handle. Open a profile and ask a question about someone’s work, projects or services as a guest.',
}

const guides = {
  'custom-spaces': {
    label: 'Custom Spaces',
    title: 'How to set up a custom Space for your work',
    description: 'Build a branded Yullo profile with your own link, logo and colors. Give each service, event or project a page people can share directly.',
    example: {
      title: 'A travel photographer’s Space',
      rows: [
        ['Introduction', 'I photograph mountain towns and teach weekend photo walks.'],
        ['Project', 'A photo essay from the Spiti Valley'],
        ['Service', 'A private portfolio review'],
        ['Event', 'Saturday sunrise photo walk'],
      ],
    },
    sections: [
      { title: 'Choose a name and profile link', body: 'Start with the name people already know you by. Choose an available handle for your yullo.co link. Add a short introduction that tells a visitor what you do and what they can ask. If you already have a portfolio, add it as your official website or channel.' },
      { title: 'Give each offer its own page', body: 'Use Add to your Space to create a service or event. For a project, open More options. Put the details and files for each item on its own page. A follower coming from a photo walk announcement can go straight to the meeting point, while a client can open your portfolio review.' },
      { title: 'Match your brand', body: 'Add a logo to your Space. In Appearance, pick an accent color and preview the design on mobile and desktop. Check that visitors can read the introduction and find the next step on a small screen.' },
      { title: 'Decide how people find it', body: 'Publish the main Space and the items you want people to visit. Put the main link in your bio and share individual pages in posts. Anyone with a live link can open it. Turn on Discoverable if you also want the profile listed in Explore and the search sitemap.' },
    ],
  },
  'service-pricing': {
    label: 'Service pricing',
    title: 'How to publish a service price list with custom packages',
    description: 'Set a price and currency for each service, show what the package includes and add a booking link. See how to handle work that needs a custom quote.',
    example: {
      title: 'A family portrait package',
      rows: [
        ['Price', 'INR 4,500 per session'],
        ['Duration', '45 minutes'],
        ['Group size', 'Up to four people'],
        ['What’s included', '12 edited digital photos'],
        ['Delivery', 'Within seven days'],
      ],
    },
    sections: [
      { title: 'Set a price for each service', body: 'In your Space, add a Service. Give the package a name, then open Pricing & additional details and select Include pricing. Enter the amount and choose the currency. Use a separate service for each package so you can share a direct link to the one a client asked about.' },
      { title: 'Make the unit clear', body: 'Explain whether the amount covers one person, a whole group, an hour or the entire job. Choose Duration or What’s included, then use Custom detail for anything specific to your work, such as delivery time or travel fees. You can add up to eight details.' },
      { title: 'What if every job costs a different amount?', body: 'Leave Include pricing off and explain how to request a quote in the service overview. For example, ask for the shoot date, location and group size. Entering zero displays “Free”. If you take consultations, add your scheduling link in Booking URL.' },
      { title: 'Check the price clients will see', body: 'Publish the service and open its link as a visitor. To help Aura answer “Is that price for all four of us?”, add the rate and group rule to the service’s Q&A. When you change your rates, update those answers and any older price lists too.' },
    ],
  },
  'event-details': {
    label: 'Event setup and details',
    title: 'How to create an event page with custom details',
    description: 'Set up a workshop or meetup with a schedule, location, entry fee and registration deadline. Add custom fields for the questions guests ask most.',
    example: {
      title: 'A sunrise photography walk',
      rows: [
        ['Meeting point', 'East gate, beside the ticket counter'],
        ['Duration', '90 minutes'],
        ['Fee', 'GBP 15 per person'],
        ['What to bring', 'A phone or camera and walking shoes'],
        ['Registration deadline', 'Friday at 6 pm London time'],
      ],
    },
    sections: [
      { title: 'Set the date, time and venue', body: 'Add an Event to your Space. Enter the start and end times in your local time zone. Choose whether to show the schedule on the event page and your main Space. For an in-person meetup, select a venue and check the map pin. For a virtual session, choose Online.' },
      { title: 'Add the details a map can’t show', body: 'Choose a quick field such as Age guidance or Registration deadline. Use Custom detail to name a field yourself. “East gate, beside the ticket counter” helps someone who has already found the park. Keep access codes and private meeting instructions off the public page.' },
      { title: 'Explain the fee', body: 'Turn on Include pricing and select the currency. Say whether the fee is per guest or per group, and list what’s included. If guests can join at no cost, enter zero. If you’re still deciding the fee, leave pricing off.' },
      { title: 'Share the event link', body: 'Make sure your Space and the event are live. Open the event link on your phone and check the date, time zone, venue and fee before posting it. Share that link in the invitation so guests can find the latest details in one place.' },
    ],
  },
  'chat-with-your-data': {
    label: 'Chat with your data',
    title: 'How to let visitors ask AI about your own data',
    description: 'Use PDFs, website links, notes and FAQs to build an AI assistant for your profile. Choose what Aura can use and which original files visitors can open.',
    example: {
      title: 'A project portfolio',
      rows: [
        ['Source', 'A project summary with the team’s roles'],
        ['Note', 'I designed the route map. Two teammates built the search feature.'],
        ['Question to try', 'Which part did you design yourself?'],
        ['Check for gaps', 'Ask when the app launched if the summary gives no date.'],
      ],
    },
    sections: [
      { title: 'Start with one useful source', body: 'Pick a question you get often. In the relevant Space, add a website link, paste a note or upload a PDF, DOCX, TXT or Markdown file. For a short answer you already know, choose Add Q&A in Knowledge. Remove confidential details before adding anything visitors may ask about.' },
      { title: 'Choose what the assistant can use', body: 'Select Use as knowledge if Aura should use the source in answers. A project and a service can have different information. Add the source to the page where you want people to ask about it.' },
      { title: 'Can visitors download the original file?', body: 'Available to visitors controls access to the original. Leave it off if visitors should only get answers. A hidden file can still supply facts for an answer when Use as knowledge is on. Check the contents of the file itself before publishing.' },
      { title: 'Try two questions before sharing', body: 'Wait for processing to finish and review the extracted details. Ask a question with a known answer, then ask about a detail you left out. If the answer is wrong or too confident, check for conflicting sources, correct the information and ask again.' },
    ],
  },
} as const

export const guideLinks = (Object.keys(guides) as (keyof typeof guides)[]).map(key => ({
  key, path: `/yullo/features/${key}`, label: guides[key].label,
}))

export const profileGuidePath = '/yullo/features/profile-guides'
export const landingGuides = [{ key: 'profiles', path: profileGuidePath, label: 'Interactive profile guides' }, ...guideLinks]

export const yulloPublicPages = {
  ...guides,
  about: {
    title: 'What can you do with a Yullo profile?',
    label: 'About Yullo',
    description: 'Yullo gives you one link for your bio, portfolio or résumé. Visitors can ask Aura, your AI assistant, about the work you choose to share.',
    sections: [
      { title: 'Give followers a way back to an old post', body: 'Someone remembers the rain on your mountain ride but can’t remember the route. Add your ride notes and the original post to your profile so they can ask, “Where was that waterfall?”' },
      { title: 'Show what you did on a team project', body: 'Add a project to your portfolio and describe the part you built. Put your Yullo link on your résumé so a recruiter can ask, “Which parts did you design yourself?”' },
      { title: 'Answer a client’s first question', body: 'A photographer can share a price list and explain what each package includes. A client can then ask, “What would a shoot for four people cost?” without signing in.' },
      { title: 'Choose who can find you', body: 'Try a question before publishing. Anyone with your live link can visit. Turn on Discoverable to appear in Explore and let search engines find your page, or keep it off to share the link yourself.' },
    ],
  },
  manifesto: {
    title: 'Behind every link, there’s a person.',
    label: 'The Yullo manifesto',
    description: 'The internet should help us find each other, understand each other and start something meaningful.',
    sections: [
      { title: 'Let people see what you care about', body: 'Your work has a story. Your ideas have a reason. You deserve a place where those things can be understood together.' },
      { title: 'Make room for a conversation', body: 'Finding someone should be the beginning. A question, an answer or a shared interest can be the first step toward something that matters.' },
      { title: 'Keep the choice yours', body: 'You decide what belongs in your Space and what you share. Connection starts with trust and the freedom to show up as yourself.' },
    ],
  },
  contact: {
    title: 'We’d love to hear from you.',
    label: 'Contact Yullo',
    description: 'Have a question, an idea or something that needs fixing? Get in touch with the Yullo team.',
    sections: [
      { title: 'Talk to our team', body: 'Email hello@yullo.co for help with Yullo, feedback, partnerships or questions about your account. Include the link to your Space if it helps explain the issue. Never send passwords or verification codes.' },
      { title: 'Questions about a Space?', body: 'Open the Space and ask its Aura, or use the contact details its owner has chosen to share. Each Space is managed by its owner.' },
    ],
  },
  privacy: {
    title: 'Your privacy on Yullo.',
    label: 'Privacy Policy',
    description: 'Learn how Yullo handles account data, public profiles, conversations with Aura and site analytics, and how to contact us about your data.',
    sections: [
      { title: 'Your account and Space', body: 'Yullo processes the account details used to sign in, such as your email, phone number or connected Google identity. We also store the information and sources you add to manage your Space and provide its features.' },
      { title: 'What becomes public', body: 'Anyone with a live link can visit the Space. When you turn on Discoverable, we list the live Space in Explore and include its link in our public sitemap for search engines. Turning it off removes the listing and keeps the link working. Search results may take time to update. Make the Space private to stop public access.' },
      { title: 'Conversations and Aura', body: 'Messages sent to an Aura are processed to generate replies and may be stored as conversation history. Relevant messages and authorized Space information may be processed by the AI providers configured for the service. Avoid sharing sensitive personal information in chat.' },
      { title: 'Cookies and local storage', body: 'Yullo uses session cookies to keep you signed in and browser storage for preferences and chat continuity. Some browser settings may prevent these features from working.' },
      { title: 'Site analytics', body: 'We measure page visits and visible time using a random tab identifier in session storage. Analytics includes referring domains, browser, operating system, device category, approximate location and a masked IP network for both anonymous and signed-in visits, including the landing page. Admins can review the pages you visit, dates, times and durations. Signed-in visits are linked to your account ID and display name. We exclude URL queries and raw IP addresses from these records. Reports cover up to 90 days. Older records are removed in batches as visits arrive. We respect Do Not Track and Global Privacy Control.' },
      { title: 'Questions about your data', body: 'Contact hello@yullo.co about access, corrections, deletion or other privacy questions. Include enough detail to identify your account or Space without sharing passwords or verification codes.' },
    ],
  },
  terms: {
    title: 'Using Yullo, together.',
    label: 'Terms of Service',
    description: 'Read the terms for creating a Yullo profile, sharing your content, using Aura and reporting misuse.',
    sections: [
      { title: 'Use Yullo responsibly', body: 'Use Yullo lawfully and respect other people. Do not impersonate others, publish content you have no right to share, distribute harmful material or attempt to access another person’s private information.' },
      { title: 'Your account and content', body: 'Keep access to your account secure. You are responsible for the content you add and the information you choose to publish. Adding content allows Yullo to store and process it to provide your Space and its features.' },
      { title: 'Aura replies', body: 'Aura generates responses from the information available to it and can make mistakes. Check important information with the Space owner or an appropriate professional before acting on it.' },
      { title: 'Spaces and availability', body: 'A handle availability check does not reserve a name. Availability can change before you claim it. Space owners manage their own information, and access to a Space may change when it is updated, unpublished or removed.' },
      { title: 'Contact', body: 'For questions about these terms or to report misuse, contact hello@yullo.co. Include the relevant Space link and a brief explanation.' },
    ],
  },
} as const

export type YulloPublicPage = keyof typeof yulloPublicPages
