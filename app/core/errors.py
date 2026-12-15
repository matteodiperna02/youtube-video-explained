"""Domain errors: one code per edge case of Phase 1, with a message in it and en.

`retryable` tells a node whether an exception in `exec` may be retried. Definitive
errors (retryable=False) must not be retried: e.g. retrying `youtube_blocked` would
send more requests to YouTube (requirement RNF-11).
"""

MESSAGES: dict[str, dict[str, str]] = {
    "invalid_url": {
        "it": "Il link non sembra un video YouTube.",
        "en": "The link does not look like a YouTube video.",
    },
    "unsupported_url": {
        "it": "Le playlist e i canali non sono supportati: incolla il link di un singolo video.",
        "en": "Playlists and channels are not supported: paste the link of a single video.",
    },
    "video_not_found": {
        "it": "Video non trovato: potrebbe essere stato rimosso o essere privato.",
        "en": "Video not found: it may have been removed or be private.",
    },
    "video_unplayable": {
        "it": "Il video non è riproducibile (per esempio una diretta in corso): riprova più tardi.",
        "en": "The video cannot be played (for example a live stream in progress): try later.",
    },
    "age_restricted": {
        "it": "Il video ha restrizioni di età e non è accessibile.",
        "en": "The video is age-restricted and cannot be accessed.",
    },
    "video_too_long": {
        "it": "Il video dura più di {max_hours} ore, il limite attuale.",
        "en": "The video is longer than {max_hours} hours, the current limit.",
    },
    "no_transcript": {
        "it": "Il video non ha sottotitoli, quindi non si può riassumere.",
        "en": "The video has no subtitles, so it cannot be summarized.",
    },
    "youtube_blocked": {
        "it": "YouTube non risponde in questo momento, riprova tra qualche minuto.",
        "en": "YouTube is not responding right now, try again in a few minutes.",
    },
    "youtube_unavailable": {
        "it": "YouTube non è raggiungibile, riprova più tardi.",
        "en": "YouTube cannot be reached, try again later.",
    },
    "summary_failed": {
        "it": "Il riassunto non è riuscito, riprova.",
        "en": "The summary failed, please try again.",
    },
    # Phase 6: web API jobs.
    "daily_limit": {
        "it": "Hai raggiunto il limite di {limit} nuove analisi in 24 ore: riprova più tardi. "
        "I video già analizzati restano disponibili.",
        "en": "You reached the limit of {limit} new analyses in 24 hours: try again later. "
        "Videos already analyzed are still available.",
    },
    "job_interrupted": {
        "it": "L'analisi è stata interrotta da un riavvio del server: riprova.",
        "en": "The analysis was interrupted by a server restart: please try again.",
    },
    "internal_error": {
        "it": "Errore imprevisto durante l'analisi, riprova.",
        "en": "Unexpected error during the analysis, please try again.",
    },
}


class AnalysisError(Exception):
    def __init__(self, code: str, *, retryable: bool = False, detail: str = "", **params):
        if code not in MESSAGES:
            raise ValueError(f"Unknown error code: {code}")
        self.code = code
        self.retryable = retryable
        self.detail = detail
        self.params = params
        super().__init__(f"{code}: {detail}" if detail else code)

    def message(self, language: str = "it") -> str:
        template = MESSAGES[self.code].get(language, MESSAGES[self.code]["it"])
        return template.format(**self.params)
