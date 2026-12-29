from abc import ABC, abstractmethod

from PIL import Image
from PySide6.QtCore import QRect


class BaseScreenshot(ABC):
    @abstractmethod
    def capture_frame(
        self, rect: QRect, image_path: str, dpi_scale: float = 1.0
    ) -> str | Image.Image | None:
        """Capture a region, applying DPI scaling if needed; None means no frame yet.

        In-memory backends return the image and never touch image_path; Spectacle,
        which can only capture to a file, writes there and returns the path.
        """

    def set_target_window(self, window_id: int | None) -> None:
        """Restrict capture to one window; None captures everything on screen."""

    def set_permission_prompt_handler(self, handler) -> None:
        """Receive handler(True) before a system permission dialog opens, handler(False) after.

        Backends that never show such a dialog ignore it.
        """

    def close(self) -> None:
        """Release resources; stateless backends need no cleanup."""
