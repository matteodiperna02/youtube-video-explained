/**
 * Labels of a report, in the language of the SUMMARY (not of the interface): an
 * Italian summary has Italian headings also when the interface is in English.
 * Copy of LABELS in backend/app/utils/render.py, which uses them for the Markdown
 * and HTML exports.
 */
export const REPORT_LABELS = {
  it: {
    channel: 'Canale',
    duration: 'Durata',
    watch: 'Guarda su YouTube',
    description: 'Descrizione',
    no_description: 'Descrizione non disponibile (richiede la YouTube Data API).',
    tldr: 'Sintesi',
    key_points: 'Punti chiave',
    sections: 'Sezioni',
    conclusions: 'Conclusioni',
    auto_subs: 'Sottotitoli generati automaticamente: possibili imprecisioni.',
    low_speech: 'Il video contiene poco parlato: il riassunto è breve.',
    generated: 'Generato con',
    contents: 'Indice',
    play_from_here: 'riproduci da qui',
  },
  en: {
    channel: 'Channel',
    duration: 'Duration',
    watch: 'Watch on YouTube',
    description: 'Description',
    no_description: 'Description not available (requires the YouTube Data API).',
    tldr: 'Summary',
    key_points: 'Key points',
    sections: 'Sections',
    conclusions: 'Conclusions',
    auto_subs: 'Auto-generated subtitles: there may be inaccuracies.',
    low_speech: 'The video contains little speech: the summary is short.',
    generated: 'Generated with',
    contents: 'Contents',
    play_from_here: 'play from here',
  },
} as const

export type SummaryLanguage = keyof typeof REPORT_LABELS

export const SUMMARY_LANGUAGE_NAMES: Record<SummaryLanguage, string> = {
  it: 'Italiano',
  en: 'English',
}
