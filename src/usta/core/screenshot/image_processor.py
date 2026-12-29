from PIL import Image, ImageOps


class ImageProcessor:
    @staticmethod
    def preprocess_for_tesseract(source: str | Image.Image) -> str | Image.Image:
        """Return a processed copy of an in-memory frame, or rewrite a file in place."""
        if isinstance(source, str):
            with Image.open(source) as img:
                processed = ImageProcessor._binarize(img)
            processed.save(source)
            return source
        return ImageProcessor._binarize(source)

    @staticmethod
    def _binarize(img: Image.Image) -> Image.Image:
        img = img.resize((img.width * 4, img.height * 4), Image.Resampling.NEAREST)
        img = ImageOps.grayscale(img)
        img = ImageOps.autocontrast(img)
        img = img.point(lambda x: 0 if x < 128 else 255, "1")
        img = ImageOps.invert(img.convert("L"))
        return ImageOps.expand(img, border=10, fill="white")
