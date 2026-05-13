try:
    from .image_grid_node import ImageGridComposer
except ImportError:
    from image_grid_node import ImageGridComposer

NODE_CLASS_MAPPINGS = {
    "ImageGridComposer": ImageGridComposer,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "ImageGridComposer": "图片多宫格 / Image Grid Composer",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
