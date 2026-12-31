SUPPORTED_MEDIA_EXTENSIONS = frozenset(
    {"jpg", "jpeg", "png", "gif", "webp", "mp4", "webm"}
)


def is_supported_media(path: str) -> bool:
    return (
        path.lower().rsplit(".", 1)[-1] in SUPPORTED_MEDIA_EXTENSIONS
        if "." in path.lower()
        else False
    )
