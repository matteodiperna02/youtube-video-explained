"""Profile pictures: checked, cropped and re-encoded before they are saved.

Every upload is opened with Pillow and written again as a 256×256 WebP. That
removes EXIF metadata (a phone photo can carry the GPS position of the user's home)
and anything that is not image data. File names are random, so a new picture
gets a new URL and browsers can cache it forever.
"""

import io
import re
import secrets
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000  # refuse "decompression bombs": small files that expand to huge images
SIZE = 256
FORMATS = {"PNG", "JPEG", "WEBP", "GIF"}
NAME_RE = re.compile(r"^[0-9a-f]{32}\.webp$")


class AvatarError(Exception):
    """The upload is not a usable picture; the message is shown to the user."""


class AvatarStore:
    def __init__(self, data_dir: Path):
        self.dir = data_dir / "avatars"

    def save(self, data: bytes) -> str:
        if not data:
            raise AvatarError("Choose a picture to upload.")
        if len(data) > MAX_BYTES:
            raise AvatarError("The picture is too large: the limit is 5 MB.")
        try:
            with Image.open(io.BytesIO(data)) as img:
                if img.format not in FORMATS:
                    raise AvatarError("Use a PNG, JPEG, WebP or GIF picture.")
                if img.width * img.height > MAX_PIXELS:
                    raise AvatarError("The picture is too large: the limit is 40 megapixels.")
                img = ImageOps.exif_transpose(img)  # phones save portraits rotated
                img = ImageOps.fit(img.convert("RGBA"), (SIZE, SIZE), Image.Resampling.LANCZOS)
                out = io.BytesIO()
                img.save(out, "WEBP", quality=85, method=4)
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
            raise AvatarError("This file is not a picture that can be read.") from None
        name = f"{secrets.token_hex(16)}.webp"
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / name).write_bytes(out.getvalue())
        return name

    def path(self, name: str) -> Path | None:
        """The file of a picture, only for names this store creates (no path tricks)."""
        if not NAME_RE.match(name):
            return None
        path = self.dir / name
        return path if path.is_file() else None

    def delete(self, name: str | None) -> None:
        if name and (path := self.path(name)):
            path.unlink(missing_ok=True)
