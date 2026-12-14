"""Convert in-memory frames to what each OCR library accepts."""

import io

from PIL import Image

# A file path, or a frame that must never reach the disk.
ImageSource = str | Image.Image


def to_bgr_array(source: ImageSource):
    """Return the BGR array OpenCV-based engines expect; paths pass through unchanged."""
    if isinstance(source, str):
        return source
    import numpy as np

    return np.ascontiguousarray(np.asarray(source.convert("RGB"))[:, :, ::-1])


def to_png_bytes(image: Image.Image) -> bytes:
    """Encode losslessly in memory, favouring speed over size."""
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", compress_level=1)
    return buffer.getvalue()
