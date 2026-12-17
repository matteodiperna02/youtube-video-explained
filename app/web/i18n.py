"""Language of the interface (English or Italian) and the user's display preferences.

The English text is the key: templates read `{{ _("Log in") }}`, and IT maps it to
Italian. A missing translation shows the English text, never a broken key.
The summary language of a report is a separate choice (app/utils/render.py LABELS).

Preferences live in cookies, so the server renders the right language, theme and
sidebar at once, without a flash, also for visitors who are not logged in:
`lang` (en|it), `theme` (light|dark, absent = follow the system), `sidebar` (collapsed).
"""

from collections.abc import Callable

from fastapi import Request

LANGUAGES = {"en": "English", "it": "Italiano"}
LANG_COOKIE = "lang"
THEME_COOKIE = "theme"
SIDEBAR_COOKIE = "sidebar"
THEMES = ("light", "dark")
PREF_MAX_AGE = 365 * 86400

Translate = Callable[..., str]


def ui_language(request: Request) -> str:
    """Cookie first, then the browser's Accept-Language, then English."""
    chosen = request.cookies.get(LANG_COOKIE)
    if chosen in LANGUAGES:
        return chosen
    for part in request.headers.get("accept-language", "").split(","):
        code = part.split(";")[0].strip()[:2].lower()
        if code in LANGUAGES:
            return code
    return "en"


def ui_theme(request: Request) -> str | None:
    theme = request.cookies.get(THEME_COOKIE)
    return theme if theme in THEMES else None


def translator(lang: str) -> Translate:
    table = IT if lang == "it" else {}

    def _(text: str, **values) -> str:
        text = table.get(text, text)
        return text.format(**values) if values else text

    return _


IT: dict[str, str] = {}  # filled below, grouped by page

IT.update(
    {
        # Layout, header, sidebar, account menu
        "Skip to content": "Vai al contenuto",
        "Open the menu": "Apri il menu",
        "Account menu": "Menu dell'account",
        "Signed in as": "Accesso effettuato come",
        "Settings": "Impostazioni",
        "Dark mode": "Tema scuro",
        "Language": "Lingua",
        "Log out": "Esci",
        "Log in": "Accedi",
        "Sign up": "Registrati",
        "Sidebar": "Barra laterale",
        "Main": "Principale",
        "New analysis": "Nuova analisi",
        "History": "Cronologia",
        "Recent": "Recenti",
        "Collapse": "Riduci",
        "Collapse the sidebar": "Riduci la barra laterale",
        "Expand the sidebar": "Espandi la barra laterale",
        "Summaries are written by an AI model from the video's subtitles: check the important "
        "details in the video.": "I riassunti sono scritti da un modello di IA a partire dai "
        "sottotitoli del video: verifica i dettagli importanti nel video.",
        # Landing
        "Understand a YouTube video in a minute": "Capisci un video YouTube in un minuto",
        "AI summaries of YouTube videos": "Riassunti di video YouTube con l'IA",
        "Paste a link and get a clear report: an overview, the key points, sections with "
        "clickable timestamps and the conclusions, in Italian or English.": "Incolla un link e "
        "ricevi un report chiaro: una sintesi, i punti chiave, le sezioni con i minuti "
        "cliccabili e le conclusioni, in italiano o in inglese.",
        "Create a free account": "Crea un account gratuito",
        "Up to {limit} new videos a day. You only need an email and a password.": "Fino a "
        "{limit} nuovi video al giorno. Bastano un'email e una password.",
        "Example of a report: a short summary and three sections with timestamps": "Esempio di "
        "report: una breve sintesi e tre sezioni con i minuti",
        "How the immune system remembers": "Come ricorda il sistema immunitario",
        "Science channel": "Canale di scienza",
        "Summary": "Sintesi",
        "Sections": "Sezioni",
        "Memory cells keep a record of past infections, so the body answers faster the second "
        "time.": "Le cellule della memoria conservano traccia delle infezioni passate, così la "
        "seconda volta il corpo risponde più in fretta.",
        "Two lines of defence": "Due linee di difesa",
        "What a memory cell is": "Che cos'è una cellula della memoria",
        "Why vaccines work": "Perché i vaccini funzionano",
        "Every timestamp starts the video at that point.": "Ogni minuto fa partire il video da "
        "quel punto.",
        "How it works": "Come funziona",
        "Paste a link": "Incolla un link",
        "Any YouTube video with subtitles, up to 3 hours long.": "Qualsiasi video YouTube con i "
        "sottotitoli, fino a 3 ore.",
        "Wait a few seconds": "Attendi qualche secondo",
        "The app reads the transcript and writes the summary, usually in less than a minute.": ""
        "L'app legge la trascrizione e scrive il riassunto, di solito in meno di un minuto.",
        "Read and keep it": "Leggilo e conservalo",
        "Jump to any part of the video from the summary. Every report stays in your history.": ""
        "Dal riassunto salti a qualsiasi punto del video. Ogni report resta nella tua cronologia.",
        "Ready to save time?": "Pronto a risparmiare tempo?",
        # Home
        "Analyze a video": "Analizza un video",
        "Your account is ready. Paste the link of a YouTube video below to get your first "
        "report.": "Il tuo account è pronto. Incolla qui sotto il link di un video YouTube per "
        "ricevere il primo report.",
        "Paste a YouTube link: you get an overview, key points, sections with timestamps and "
        "conclusions.": "Incolla un link di YouTube: ricevi una sintesi, i punti chiave, le "
        "sezioni con i minuti e le conclusioni.",
        "YouTube link": "Link di YouTube",
        "Analyze": "Analizza",
        "Links from youtube.com, youtu.be, Shorts and live videos that have ended. Up to {hours} "
        "hours.": "Link di youtube.com, youtu.be, Shorts e dirette concluse. Fino a {hours} ore.",
        "Summary language": "Lingua del riassunto",
        "{remaining} of {limit} new analyses left in the next 24 hours.": "Ti restano "
        "{remaining} nuove analisi su {limit} nelle prossime 24 ore.",
        "You used your {limit} new analyses for the last 24 hours.": "Hai usato le tue {limit} "
        "nuove analisi delle ultime 24 ore.",
        "Videos already analyzed by anyone open at once and do not count.": "I video già "
        "analizzati da qualcuno si aprono subito e non contano.",
        "Recent videos": "Video recenti",
        "All your videos": "Tutti i tuoi video",
        "The videos you analyze will appear here.": "Qui compariranno i video che analizzi.",
        "Paste the link of a YouTube video.": "Incolla il link di un video YouTube.",
        "YouTube video recognized. Choose the language and press Analyze.": "Video YouTube "
        "riconosciuto. Scegli la lingua e premi Analizza.",
        # History and lists
        "Your videos": "I tuoi video",
        "Search by title": "Cerca per titolo",
        "Search": "Cerca",
        "Removed from your history.": "Rimosso dalla cronologia.",
        "1 video": "1 video",
        "{n} videos": "{n} video",
        "matching “{q}”": "per “{q}”",
        "No videos match “{q}”.": "Nessun video per “{q}”.",
        "Show all": "Mostra tutti",
        "You have not analyzed any video yet.": "Non hai ancora analizzato nessun video.",
        "Analyze your first video": "Analizza il tuo primo video",
        # Job
        "Analyzing a video": "Analisi di un video",
        "Analyzing your video": "Stiamo analizzando il tuo video",
        "Analysis failed": "Analisi non riuscita",
        "Summary in {language}": "Riassunto in {language}",
        "Progress": "Avanzamento",
        "In the queue": "In coda",
        "Reading and summarizing": "Lettura e riassunto",
        "Report ready": "Report pronto",
        "Analysis in progress": "Analisi in corso",
        "Waiting to start…": "In attesa di partire…",
        "Another analysis of this video, or other analyses, are finishing first.": "Prima "
        "stanno finendo un'altra analisi di questo video o altre analisi.",
        "Reading the transcript and writing the summary…": "Lettura della trascrizione e "
        "scrittura del riassunto…",
        "It usually takes 10-60 seconds, up to 3 minutes for very long videos.": "Di solito "
        "servono 10-60 secondi, fino a 3 minuti per i video molto lunghi.",
        "You can leave this page: the report will be in your history.": "Puoi lasciare questa "
        "pagina: il report sarà nella tua cronologia.",
        "Open the history": "Apri la cronologia",
        "elapsed": "trascorsi",
        "The analysis did not succeed.": "L'analisi non è riuscita.",
        "Try again": "Riprova",
        "Analyze another video": "Analizza un altro video",
        # Report
        "Copy summary (Markdown)": "Copia il riassunto (Markdown)",
        "Download": "Scarica",
        "Play the video": "Riproduci il video",
        "Remove": "Rimuovi",
        "Remove from history": "Rimuovi dalla cronologia",
        "Remove this video from your history? The report stays available if you analyze the "
        "video again.": "Rimuovere questo video dalla cronologia? Il report resta disponibile se "
        "analizzi di nuovo il video.",
        "The report stays available if you analyze the video again.": "Il report resta "
        "disponibile se analizzi di nuovo il video.",
        "Copied to the clipboard.": "Copiato negli appunti.",
        "Copy not allowed by the browser: use Download.": "Il browser non permette di copiare: "
        "usa Scarica.",
        # Login and sign-up
        "Welcome back: your reports are waiting in your history.": "Bentornato: i tuoi report "
        "ti aspettano nella cronologia.",
        "Email": "Email",
        "Password": "Password",
        "No account yet?": "Non hai un account?",
        ", it takes a minute.": ": basta un minuto.",
        "Create your account": "Crea il tuo account",
        "Only an email and a password. Your analyzed videos stay in your history.": "Solo "
        "un'email e una password. I video che analizzi restano nella tua cronologia.",
        "At least 8 characters.": "Almeno 8 caratteri.",
        "Repeat the password": "Ripeti la password",
        "Create account": "Crea l'account",
        "Already have an account?": "Hai già un account?",
        "Show password": "Mostra la password",
        "Wrong email or password.": "Email o password errate.",
        "Invalid email address.": "Indirizzo email non valido.",
        "The password must have at least 8 characters.": "La password deve avere almeno 8 "
        "caratteri.",
        "The password must have at most 128 characters.": "La password può avere al massimo 128 "
        "caratteri.",
        "An account with this email already exists.": "Esiste già un account con questa email.",
        "The two passwords do not match.": "Le due password non coincidono.",
        # Settings
        "Your profile, your password and how the app looks.": "Il tuo profilo, la password e "
        "l'aspetto dell'app.",
        "Password updated. Other devices have been logged out.": "Password aggiornata. Gli "
        "altri dispositivi sono stati disconnessi.",
        "Profile picture updated.": "Immagine del profilo aggiornata.",
        "Profile picture removed.": "Immagine del profilo rimossa.",
        "Preferences saved.": "Preferenze salvate.",
        "Profile": "Profilo",
        "Only you see your picture.": "La tua immagine la vedi solo tu.",
        "Choose a picture": "Scegli un'immagine",
        "Upload": "Carica",
        "PNG, JPEG, WebP or GIF, up to 5 MB. It is cropped to a square.": "PNG, JPEG, WebP o "
        "GIF, fino a 5 MB. Viene ritagliata in un quadrato.",
        "After the change, you stay logged in here and are logged out on other devices.": ""
        "Dopo la modifica resti connesso qui e vieni disconnesso dagli altri dispositivi.",
        "Current password": "Password attuale",
        "New password": "Nuova password",
        "Repeat the new password": "Ripeti la nuova password",
        "Update password": "Aggiorna la password",
        "Preferences": "Preferenze",
        "Saved in this browser.": "Salvate in questo browser.",
        "Appearance": "Aspetto",
        "System": "Sistema",
        "Light": "Chiaro",
        "Dark": "Scuro",
        "Language of the interface": "Lingua dell'interfaccia",
        "Save preferences": "Salva le preferenze",
        "The current password is wrong.": "La password attuale è errata.",
        "The new password must be different from the current one.": "La nuova password deve "
        "essere diversa da quella attuale.",
        "Choose a picture to upload.": "Scegli un'immagine da caricare.",
        "The picture is too large: the limit is 5 MB.": "L'immagine è troppo grande: il limite "
        "è 5 MB.",
        "Use a PNG, JPEG, WebP or GIF picture.": "Usa un'immagine PNG, JPEG, WebP o GIF.",
        "The picture is too large: the limit is 40 megapixels.": "L'immagine è troppo grande: "
        "il limite è 40 megapixel.",
        "This file is not a picture that can be read.": "Questo file non è un'immagine leggibile.",
        # Errors
        "Not found": "Non trovato",
        "This report is not in your account.": "Questo report non è nel tuo account.",
        "This analysis is not in your account.": "Questa analisi non è nel tuo account.",
        "Page not found": "Pagina non trovata",
        "This page does not exist.": "Questa pagina non esiste.",
        "Request refused": "Richiesta rifiutata",
        "The form has expired. Go back, reload the page and try again.": "Il modulo è scaduto. "
        "Torna indietro, ricarica la pagina e riprova.",
        "Temporarily unavailable": "Temporaneamente non disponibile",
        "The service is temporarily unavailable, try again in a minute.": "Il servizio è "
        "temporaneamente non disponibile, riprova tra un minuto.",
        "Back to the home page": "Torna alla home",
    }
)
