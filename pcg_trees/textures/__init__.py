"""Procedural textures.

Currently includes a wood diffuse texture generator (PNG output).
"""

from .bark import generate_young_apple_bark_rgb, write_png_rgb

__all__ = ["generate_young_apple_bark_rgb", "write_png_rgb"]