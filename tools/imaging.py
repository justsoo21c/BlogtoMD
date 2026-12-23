"""사진 바이트를 읽고 크기를 재거나 AI에 보낼 크기로 줄인다. 창 없이 동작한다(QImage만 쓴다)."""

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QColor, QImage, QPainter


def _decode(data: bytes) -> QImage | None:
    image = QImage()
    return image if data and image.loadFromData(data) and not image.isNull() else None


def probe(data: bytes) -> tuple[int, int] | None:
    """그림 파일의 (가로, 세로). 그림이 아니면 None."""
    image = _decode(data)
    return (image.width(), image.height()) if image else None


def for_ai(data: bytes, max_side: int, quality: int) -> bytes:
    """AI에 보낼 JPEG. 긴 변이 max_side보다 크면 비율을 지키며 줄인다. 투명한 곳은 흰색으로 채운다."""
    image = _decode(data)
    if image is None:
        raise ValueError("그림으로 읽을 수 없는 파일입니다")
    if max(image.width(), image.height()) > max_side:
        image = image.scaled(
            max_side, max_side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
    flat = QImage(image.size(), QImage.Format.Format_RGB32)
    flat.fill(QColor("white"))
    painter = QPainter(flat)
    painter.drawImage(0, 0, image)
    painter.end()
    out = QByteArray()
    buffer = QBuffer(out)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not flat.save(buffer, "JPEG", quality):
        raise ValueError("JPEG로 저장하지 못했습니다")
    return bytes(out)


def mime_and_extension(data: bytes) -> tuple[str, str]:
    """파일 내용(앞부분)으로 형식을 알아낸다. 주소의 확장자는 믿지 않는다."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif", "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return "application/octet-stream", "bin"
