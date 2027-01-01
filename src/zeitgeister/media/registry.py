"""Registry of the media types zeitgeister understands."""

from dataclasses import dataclass

from zeitgeister.models import MediaKind


@dataclass(frozen=True)
class MediaType:
    name: str
    kind: MediaKind
    extensions: tuple[str, ...]  # lower case, without the dot
    mime_type: str


_by_extension: dict[str, MediaType] = {}


def register_media_type(media_type: MediaType) -> None:
    for extension in media_type.extensions:
        _by_extension[extension.lower()] = media_type


def media_type_for(path: str) -> MediaType | None:
    _, dot, extension = path.rpartition(".")
    return _by_extension.get(extension.lower()) if dot else None


def is_supported_media(path: str) -> bool:
    return media_type_for(path) is not None


for _type in (
    MediaType("JPEG", MediaKind.IMAGE, ("jpg", "jpeg"), "image/jpeg"),
    MediaType("PNG", MediaKind.IMAGE, ("png",), "image/png"),
    MediaType("GIF", MediaKind.IMAGE, ("gif",), "image/gif"),
    MediaType("WebP", MediaKind.IMAGE, ("webp",), "image/webp"),
    MediaType("MP4", MediaKind.VIDEO, ("mp4",), "video/mp4"),
    MediaType("WebM", MediaKind.VIDEO, ("webm",), "video/webm"),
):
    register_media_type(_type)
