from zeitgeister.media import is_supported_media


def test_supported_extensions_are_case_insensitive():
    assert is_supported_media("photo.JPG")
    assert is_supported_media("clip.webm")
    assert not is_supported_media("notes.txt")
