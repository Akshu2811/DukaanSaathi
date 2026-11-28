import type { LanguageCode } from '../api/types.ts'

// UI chrome strings only. Assistant responses come from backend templates (Phase 2).
// The Telugu and Hindi strings need review by a native speaker before the demo.
const en = {
  tagline: 'Voice assistant for your shop',
  language: 'Language',
  autoDetect: 'Auto-detect',
  assistant: 'Assistant',
  typePlaceholder: 'Type here, e.g. Ramesh took goods for 200, paid 50 cash',
  send: 'Send',
  mic: 'Speak',
  voiceUnavailable: 'Voice is not set up yet. Typing always works.',
  comingSoon: 'The assistant starts answering in Phase 2.',
  systemStatus: 'System status',
  backend: 'Backend',
  database: 'Database',
  connected: 'Connected',
  unavailable: 'Unavailable',
  needsMigration: 'Migrations pending',
  checking: 'Checking…',
  retry: 'Retry',
  speechInput: 'Speech input',
  speechOutput: 'Speech output',
  understanding: 'Language understanding',
  notConfigured: 'Not configured',
  ready: 'Ready',
}

export type UiStrings = typeof en

const hi: UiStrings = {
  tagline: 'आपकी दुकान का आवाज़ सहायक',
  language: 'भाषा',
  autoDetect: 'अपने-आप पहचानें',
  assistant: 'सहायक',
  typePlaceholder: 'यहाँ लिखें, जैसे: रमेश ने 200 का सामान लिया, 50 नकद दिए',
  send: 'भेजें',
  mic: 'बोलें',
  voiceUnavailable: 'आवाज़ अभी सेट नहीं है। टाइप करना हमेशा काम करता है।',
  comingSoon: 'सहायक चरण 2 से जवाब देना शुरू करेगा।',
  systemStatus: 'सिस्टम स्थिति',
  backend: 'बैकएंड',
  database: 'डेटाबेस',
  connected: 'जुड़ा हुआ',
  unavailable: 'उपलब्ध नहीं',
  needsMigration: 'माइग्रेशन बाकी है',
  checking: 'जाँच हो रही है…',
  retry: 'फिर से कोशिश करें',
  speechInput: 'आवाज़ इनपुट',
  speechOutput: 'आवाज़ आउटपुट',
  understanding: 'भाषा समझ',
  notConfigured: 'सेट नहीं है',
  ready: 'तैयार',
}

const te: UiStrings = {
  tagline: 'మీ దుకాణానికి వాయిస్ సహాయకుడు',
  language: 'భాష',
  autoDetect: 'ఆటోమేటిక్‌గా గుర్తించు',
  assistant: 'సహాయకుడు',
  typePlaceholder: 'ఇక్కడ టైప్ చేయండి, ఉదా: రమేష్ 200 సరుకు తీసుకున్నాడు, 50 నగదు ఇచ్చాడు',
  send: 'పంపండి',
  mic: 'మాట్లాడండి',
  voiceUnavailable: 'వాయిస్ ఇంకా సెటప్ కాలేదు. టైప్ చేయడం ఎప్పుడూ పనిచేస్తుంది.',
  comingSoon: 'సహాయకుడు దశ 2 నుండి సమాధానాలు ఇస్తాడు.',
  systemStatus: 'సిస్టమ్ స్థితి',
  backend: 'బ్యాకెండ్',
  database: 'డేటాబేస్',
  connected: 'కనెక్ట్ అయింది',
  unavailable: 'అందుబాటులో లేదు',
  needsMigration: 'మైగ్రేషన్ పెండింగ్‌లో ఉంది',
  checking: 'తనిఖీ చేస్తోంది…',
  retry: 'మళ్ళీ ప్రయత్నించండి',
  speechInput: 'వాయిస్ ఇన్‌పుట్',
  speechOutput: 'వాయిస్ అవుట్‌పుట్',
  understanding: 'భాషా అవగాహన',
  notConfigured: 'సెటప్ చేయలేదు',
  ready: 'సిద్ధంగా ఉంది',
}

export const UI_STRINGS: Record<LanguageCode, UiStrings> = { en, hi, te }
