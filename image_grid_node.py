import math
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps

try:
    import folder_paths
except Exception:
    folder_paths = None


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


class ImageGridComposer:
    """
    Compose a ComfyUI IMAGE tensor into a grid.

    - When path loading is disabled, the input IMAGE is used. A single image is
      copied into every cell; a batch of images is placed cell by cell.
    - When path loading is enabled, images are read from a local folder and
      arranged into the grid.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "行数": ("INT", {"default": 2, "min": 1, "max": 20, "step": 1}),
                "列数": ("INT", {"default": 2, "min": 1, "max": 20, "step": 1}),
                "启用路径读取": ("BOOLEAN", {"default": False}),
                "图片文件夹路径": (
                    "STRING",
                    {
                        "default": "",
                        "multiline": False,
                        "placeholder": "关闭路径读取时可留空；相对路径默认从 ComfyUI/input 查找",
                    },
                ),
            },
            "optional": {
                "图像": ("IMAGE",),
                "递归读取子文件夹": ("BOOLEAN", {"default": False}),
                "排序方式": (["文件名升序", "文件名降序", "修改时间升序", "修改时间降序"],),
                "填充方式": (["等比适配", "等比裁剪", "拉伸填满"],),
                "背景颜色": (
                    "COLOR",
                    {
                        "default": "#000000",
                        "tooltip": "使用原生颜色条调色。",
                    },
                ),
                "背景透明度": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}),
                "横向间距": ("INT", {"default": 0, "min": 0, "max": 512, "step": 1}),
                "纵向间距": ("INT", {"default": 0, "min": 0, "max": 512, "step": 1}),
                "输出单格宽度": ("INT", {"default": 0, "min": 0, "max": 4096, "step": 8}),
                "输出单格高度": ("INT", {"default": 0, "min": 0, "max": 4096, "step": 8}),
            },
        }

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("多宫格图像",)
    FUNCTION = "compose"
    CATEGORY = "image/layout"

    def compose(
        self,
        行数,
        列数,
        启用路径读取,
        图片文件夹路径,
        图像=None,
        递归读取子文件夹=False,
        排序方式="文件名升序",
        填充方式="等比适配",
        背景颜色="#000000",
        背景透明度=1.0,
        横向间距=0,
        纵向间距=0,
        输出单格宽度=0,
        输出单格高度=0,
    ):
        rows = int(行数)
        columns = int(列数)
        gap_x = int(横向间距)
        gap_y = int(纵向间距)
        cell_count = rows * columns

        if 启用路径读取:
            images = self._load_images_from_path(图片文件夹路径, 递归读取子文件夹, 排序方式, cell_count)
        else:
            if 图像 is None:
                raise ValueError("关闭路径读取时，请连接一个 IMAGE 图像输入。")
            images = self._tensor_batch_to_pil(图像)

        if not images:
            raise ValueError("没有可用于生成多宫格的图片。请检查输入图像或本地图片文件夹路径。")

        if len(images) == 1 and not 启用路径读取:
            images = images * cell_count
        elif len(images) < cell_count:
            repeats = math.ceil(cell_count / len(images))
            images = (images * repeats)[:cell_count]
        else:
            images = images[:cell_count]

        tile_width, tile_height = self._resolve_cell_size(images[0], 输出单格宽度, 输出单格高度)
        background = self._parse_color(背景颜色, 背景透明度)
        canvas_width = columns * tile_width + (columns - 1) * gap_x
        canvas_height = rows * tile_height + (rows - 1) * gap_y
        canvas = Image.new("RGBA", (canvas_width, canvas_height), background)

        for index, image in enumerate(images):
            row = index // columns
            column = index % columns
            x = column * (tile_width + gap_x)
            y = row * (tile_height + gap_y)
            tile = self._fit_image(image, tile_width, tile_height, 填充方式, background)
            canvas.paste(tile, (x, y))

        return (self._pil_to_tensor(canvas),)

    def _load_images_from_path(self, raw_path, recursive, sort_mode, limit):
        folder = self._resolve_folder(raw_path)
        if not folder.exists() or not folder.is_dir():
            raise ValueError(f"图片文件夹路径不存在或不是文件夹: {folder}")

        pattern = "**/*" if recursive else "*"
        files = [path for path in folder.glob(pattern) if path.suffix.lower() in IMAGE_EXTENSIONS]
        files = self._sort_files(files, sort_mode)

        if not files:
            raise ValueError(f"文件夹中没有找到支持的图片文件: {folder}")

        images = []
        for file_path in files[:limit]:
            with Image.open(file_path) as image:
                images.append(ImageOps.exif_transpose(image).convert("RGB"))
        return images

    def _resolve_folder(self, raw_path):
        path_text = str(raw_path or "").strip().strip('"')
        if not path_text:
            raise ValueError("启用路径读取时，请填写图片文件夹路径。")

        folder = Path(path_text).expanduser()
        if folder.is_absolute():
            return folder

        candidates = []
        if folder_paths is not None:
            candidates.append(Path(folder_paths.get_input_directory()) / folder)
        candidates.append(Path.cwd() / folder)

        for candidate in candidates:
            if candidate.exists():
                return candidate
        return candidates[0]

    def _sort_files(self, files, sort_mode):
        reverse = sort_mode in {"文件名降序", "修改时间降序"}
        if sort_mode in {"修改时间升序", "修改时间降序"}:
            return sorted(files, key=lambda path: path.stat().st_mtime, reverse=reverse)
        return sorted(files, key=lambda path: path.name.lower(), reverse=reverse)

    def _tensor_batch_to_pil(self, image_tensor):
        tensor = image_tensor.detach().cpu().clamp(0, 1)
        images = []
        for item in tensor:
            array = (item.numpy() * 255.0).round().astype(np.uint8)
            if array.shape[-1] == 4:
                images.append(Image.fromarray(array, mode="RGBA"))
            else:
                images.append(Image.fromarray(array, mode="RGB"))
        return images

    def _pil_to_tensor(self, image):
        if image.mode == "RGBA":
            array = np.asarray(image).astype(np.float32) / 255.0
        else:
            array = np.asarray(image.convert("RGBA")).astype(np.float32) / 255.0
        return torch.from_numpy(array).unsqueeze(0)

    def _resolve_cell_size(self, first_image, width, height):
        source_width, source_height = first_image.size
        tile_width = int(width) if int(width) > 0 else source_width
        tile_height = int(height) if int(height) > 0 else source_height
        return max(1, tile_width), max(1, tile_height)

    def _fit_image(self, image, width, height, fit_mode, background):
        image = image.convert("RGBA")
        if fit_mode == "拉伸填满":
            return image.resize((width, height), Image.Resampling.LANCZOS)
        if fit_mode == "等比裁剪":
            return ImageOps.fit(image, (width, height), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))

        tile = Image.new("RGBA", (width, height), background)
        fitted = ImageOps.contain(image, (width, height), method=Image.Resampling.LANCZOS)
        x = (width - fitted.width) // 2
        y = (height - fitted.height) // 2
        tile.paste(fitted, (x, y), fitted)
        return tile

    def _parse_color(self, color_text, opacity=1.0):
        text = str(color_text or "#000000").strip()
        if not text.startswith("#"):
            text = f"#{text}"
        if len(text) == 4:
            text = "#" + "".join(char * 2 for char in text[1:])
        if len(text) == 8:
            text = text[:7]
        if len(text) != 7:
            raise ValueError("背景颜色请使用 #RRGGBB 格式，例如 #000000。")
        try:
            r = int(text[1:3], 16)
            g = int(text[3:5], 16)
            b = int(text[5:7], 16)
            a = int(max(0.0, min(1.0, float(opacity))) * 255)
            return r, g, b, a
        except ValueError as exc:
            raise ValueError("背景颜色请使用 #RRGGBB 格式，例如 #000000。") from exc
