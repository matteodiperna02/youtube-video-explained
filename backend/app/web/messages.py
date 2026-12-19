"""Messages the API returns, in the language of the request.

The frontend owns the texts of the interface; the backend owns the error messages it
returns, so every message has one source. The language comes from the request's
`Accept-Language` header (the frontend sends its interface language). Without it,
analysis errors keep the language of the summary and the others are in English.

The English text is the key, as in the frontend; a missing translation shows the
English text. Analysis errors have their own translations (app/core/errors.py).
"""

from fastapi import Request

LANGUAGES = ("en", "it")


def request_language(request: Request) -> str | None:
    """First of `it` / `en` in Accept-Language, or None if the client named neither."""
    for part in request.headers.get("accept-language", "").split(","):
        code = part.split(";")[0].strip()[:2].lower()
        if code in LANGUAGES:
            return code
    return None


def translate(message: str, language: str | None) -> str:
    if language == "it":
        return IT.get(message, message)
    return message


IT: dict[str, str] = {
    # Sessions and requests
    "You are not logged in.": "Non hai effettuato l'accesso.",
    "Missing or wrong CSRF token: read it from GET /api/auth/csrf and send it in the "
    "X-CSRF-Token header.": "Token CSRF mancante o errato: leggilo da GET /api/auth/csrf e "
    "invialo nell'header X-CSRF-Token.",
    "The database is not reachable, try again later.": "Il database non è raggiungibile, "
    "riprova più tardi.",
    "No analysis with this id among yours.": "Nessuna analisi con questo id tra le tue.",
    "This report is not in your history.": "Questo report non è nella tua cronologia.",
    "This picture does not exist.": "Questa immagine non esiste.",
    # Names and projects (TODO item 7)
    "The name can have at most 200 characters.": "Il nome può avere al massimo 200 caratteri.",
    "No project with this id among yours.": "Nessun progetto con questo id tra i tuoi.",
    "The name of a project must have 1 to 60 characters.": "Il nome di un progetto deve "
    "avere da 1 a 60 caratteri.",
    "You already have a project with this name.": "Hai già un progetto con questo nome.",
    "Not found.": "Non trovato.",
    # Accounts
    "Wrong email or password.": "Email o password errate.",
    "Invalid email address.": "Indirizzo email non valido.",
    "The password must have at least 8 characters.": "La password deve avere almeno 8 caratteri.",
    "The password must have at most 128 characters.": "La password può avere al massimo 128 "
    "caratteri.",
    "An account with this email already exists.": "Esiste già un account con questa email.",
    "The current password is wrong.": "La password attuale è errata.",
    "The new password must be different from the current one.": "La nuova password deve "
    "essere diversa da quella attuale.",
    # Profile picture
    "Choose a picture to upload.": "Scegli un'immagine da caricare.",
    "The picture is too large: the limit is 5 MB.": "L'immagine è troppo grande: il limite è 5 MB.",
    "Use a PNG, JPEG, WebP or GIF picture.": "Usa un'immagine PNG, JPEG, WebP o GIF.",
    "The picture is too large: the limit is 40 megapixels.": "L'immagine è troppo grande: "
    "il limite è 40 megapixel.",
    "This file is not a picture that can be read.": "Questo file non è un'immagine leggibile.",
}
