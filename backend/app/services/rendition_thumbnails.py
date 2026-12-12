"""Bounded previews of immutable, authenticated saved JPEGs, never source photos.

The caller authorizes the rendition before entering this helper. Every request,
including a disk-cache hit, verifies the saved bytes against the rendition's
persisted digest. Original uploads keep their existing 20MB decode contract;
rendered outputs use their own existing 128MB limit and unchanged pixel limits.
"""

import hashlib
import os
import warnings
from io import BytesIO
from threading import BoundedSemaphore
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import settings
from app.core.exceptions import AppException, ValidationException
from app.services import thumbnails as cache
from app.services.customer_media import source_stream
from app.services.image_editor import render_slot
from app.services.photo_renditions import MAX_OUTPUT_BYTES
from app.services.storage import LocalStorage, get_storage

RECIPE = "saved-rendition-srgb-jpeg90-lanczos-v1"
thumbnail_slots = BoundedSemaphore(2)


def integrity_failed():
    raise AppException(
        "RENDITION_INTEGRITY_FAILED", "Stored asset integrity check failed", status_code=503
    )


def verify_saved_stream(stream, row):
    if row.size_bytes > MAX_OUTPUT_BYTES:
        raise AppException("IMAGE_TOO_LARGE", "Rendered JPEG exceeds byte limit", status_code=413)
    if not row.width or not row.height or row.width < 1 or row.height < 1:
        integrity_failed()
    if (
        row.width * row.height > settings.image_max_pixels
        or max(row.width, row.height) > settings.image_max_dimension
    ):
        raise AppException(
            "IMAGE_TOO_LARGE", "Rendered image exceeds pixel/dimension limit", status_code=413
        )
    digest, length = hashlib.sha256(), 0
    while chunk := stream.read(64 * 1024):
        length += len(chunk)
        if length > row.size_bytes or length > MAX_OUTPUT_BYTES:
            integrity_failed()
        digest.update(chunk)
    if length != row.size_bytes or digest.hexdigest() != row.sha256:
        integrity_failed()
    stream.seek(0)


def encode_thumbnail(stream, row, size):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(stream) as source:
                if source.format != "JPEG" or source.mode not in ("RGB", "L"):
                    raise AppException(
                        "INVALID_JPEG", "Saved rendition is not an RGB JPEG", status_code=422
                    )
                width, height = source.size
                if (width, height) != (row.width, row.height):
                    integrity_failed()
                if (
                    width * height > settings.image_max_pixels
                    or max(width, height) > settings.image_max_dimension
                ):
                    raise AppException(
                        "IMAGE_TOO_LARGE",
                        "Rendered image exceeds pixel/dimension limit",
                        status_code=413,
                    )
                # JPEG decoder reduction bounds the working image before Lanczos.
                # Saved renditions are already oriented, sRGB exports; do not rerun edits.
                source.draft("RGB", (size, size))
                source.load()
                with ImageOps.exif_transpose(source) as oriented:
                    with oriented.convert("RGB") as image:
                        image.thumbnail((size, size), Image.Resampling.LANCZOS)
                        with BytesIO() as output:
                            image.save(
                                output, format="JPEG", quality=90, subsampling=0,
                                icc_profile=cache.stable_profile(), exif=b"",
                            )
                            return output.getvalue()
    except (Image.DecompressionBombWarning, Image.DecompressionBombError):
        raise AppException(
            "IMAGE_TOO_LARGE", "Rendered image exceeds safety limit", status_code=413
        ) from None
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise AppException("INVALID_JPEG", "Invalid saved JPEG", status_code=422) from None


def rendition_thumbnail(row, size):
    if size not in (256, 512):
        raise ValidationException("Unsupported rendition thumbnail size")
    if settings.storage_type != "local":
        raise AppException(
            "THUMBNAIL_STORAGE_UNSUPPORTED",
            "Thumbnails require local binary storage",
            status_code=503,
        )
    try:
        storage = get_storage()
    except (OSError, ImportError):
        cache.unavailable()
    if not isinstance(storage, LocalStorage):
        cache.unavailable()
    if not thumbnail_slots.acquire(blocking=False):
        raise AppException("THUMBNAIL_BUSY", "Saved thumbnail readers busy", status_code=429)
    try:
        with source_stream(row.storage_key) as stream:
            verify_saved_stream(stream, row)
            key = hashlib.sha256(
                f"{row.id}:{row.sha256}:{row.size_bytes}:{row.width}:{row.height}:{size}:{RECIPE}".encode()
            ).hexdigest()
            root = cache.cache_root(storage)
            path = cache.cache_entry(root, key)
            content = cache.read_cache(path, size)
            if content is not None:
                return content, "HIT"
            # Share existing cache locks/budgets with original-image thumbnails.
            lock = cache._locks[int(key[:8], 16) % len(cache._locks)]
            if not lock.acquire(blocking=False):
                raise AppException("THUMBNAIL_BUSY", "Thumbnail generation busy", status_code=429)
            try:
                content = cache.read_cache(path, size)
                if content is not None:
                    return content, "HIT"
                # Preserve the existing global expensive-render admission limit.
                with render_slot():
                    content = encode_thumbnail(stream, row, size)
                if not cache._maintenance.acquire(blocking=False):
                    raise AppException(
                        "THUMBNAIL_BUSY", "Thumbnail cache publication busy", status_code=429
                    )
                temporary = root / f".{key}.{uuid4().hex}.tmp"
                try:
                    cache.prune_cache(root, len(content))
                    with temporary.open("xb") as output:
                        output.write(content)
                        output.flush()
                        os.fsync(output.fileno())
                    os.replace(temporary, path)
                finally:
                    temporary.unlink(missing_ok=True)
                    cache._maintenance.release()
                return content, "MISS"
            finally:
                lock.release()
    except OSError:
        cache.unavailable()
    finally:
        thumbnail_slots.release()
