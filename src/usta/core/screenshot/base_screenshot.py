from abc import ABC, abstractmethod

from PySide6.QtCore import QRect


class BaseScreenshot(ABC):
    @abstractmethod
    def capture(self, rect: QRect, output_path: str, dpi_scale: float = 1.0) -> bool:
        """Captures a screenshot of the specified region, applying DPI scaling if needed."""
        pass

    def set_target_window(self, window_id: int | None) -> None:
        """Restrict capture to one window; None captures everything on screen."""

    def close(self) -> None:
        """Release resources; stateless backends need no cleanup."""
