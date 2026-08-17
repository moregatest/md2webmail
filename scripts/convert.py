#!/usr/bin/env python3
"""將 Markdown 轉成 Gmail 可貼上的 inline-style HTML，並寫入 macOS 剪貼簿。"""

from __future__ import annotations

import argparse
import base64
import html
from html.parser import HTMLParser
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from typing import NamedTuple
from urllib.parse import urlsplit


ROOT_STYLE = (
    "font-family:Arial,'Noto Sans TC','PingFang TC',sans-serif;"
    "font-size:14px;line-height:1.65;color:#202124;word-wrap:break-word"
)

TAG_STYLES = {
    "h1": "font-size:24px;line-height:1.3;margin:24px 0 12px;color:#202124;font-weight:700",
    "h2": "font-size:20px;line-height:1.35;margin:22px 0 10px;color:#202124;font-weight:700",
    "h3": "font-size:17px;line-height:1.4;margin:18px 0 8px;color:#202124;font-weight:700",
    "h4": "font-size:15px;line-height:1.45;margin:16px 0 8px;color:#202124;font-weight:700",
    "h5": "font-size:14px;line-height:1.45;margin:14px 0 6px;color:#3c4043;font-weight:700",
    "h6": "font-size:13px;line-height:1.45;margin:14px 0 6px;color:#5f6368;font-weight:700",
    "p": "margin:0 0 12px",
    "ul": "margin:0 0 12px;padding-left:28px;list-style-position:outside",
    "ol": "margin:0 0 12px;padding-left:28px;list-style-position:outside",
    "li": "margin:3px 0",
    "blockquote": (
        "margin:12px 0;padding:8px 14px;border-left:4px solid #dadce0;"
        "background-color:#f8f9fa;color:#5f6368"
    ),
    "table": (
        "width:100%;border-collapse:collapse;table-layout:auto;margin:14px 0 18px;"
        "font-size:13px"
    ),
    "thead": "background-color:#f1f3f4",
    "th": (
        "border:1px solid #dadce0;padding:8px 10px;text-align:left;vertical-align:top;"
        "font-weight:700;word-break:break-word;word-wrap:break-word"
    ),
    "td": (
        "border:1px solid #dadce0;padding:8px 10px;text-align:left;vertical-align:top;"
        "word-break:break-word;word-wrap:break-word"
    ),
    "pre": (
        "margin:12px 0 16px;padding:12px 14px;border:1px solid #dadce0;"
        "border-radius:6px;background-color:#f6f8fa;color:#202124;"
        "font-family:SFMono-Regular,Consolas,'Liberation Mono',Menlo,monospace;"
        "font-size:12px;line-height:1.55;white-space:pre-wrap;word-break:break-word;"
        "word-wrap:break-word;overflow-wrap:anywhere"
    ),
    "hr": "border:0;border-top:1px solid #dadce0;margin:20px 0",
    "a": "color:#1a73e8;text-decoration:underline",
    "strong": "font-weight:700",
    "b": "font-weight:700",
    "em": "font-style:italic",
    "img": "max-width:100%;height:auto;border:0",
}

INLINE_CODE_STYLE = (
    "font-family:SFMono-Regular,Consolas,'Liberation Mono',Menlo,monospace;"
    "font-size:12px;background-color:#f1f3f4;border-radius:3px;padding:1px 4px;"
    "word-break:break-word"
)

SAFE_LINK_SCHEMES = {"http", "https", "mailto", "tel"}
DEFAULT_MAX_WIDTH = 600
DEFAULT_MAX_HEIGHT = 720
DEFAULT_RETINA_SCALE = 2.0
MIN_READABLE_WIDTH = 260


class ConversionResult(NamedTuple):
    html: str
    plain_text: str
    mermaid_count: int


class InlineStyler(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self.stack: list[str] = []

    def _inside_pre(self) -> bool:
        return "pre" in self.stack

    @staticmethod
    def _safe_href(value: str) -> bool:
        if value.startswith("#"):
            return True
        return urlsplit(value).scheme.lower() in SAFE_LINK_SCHEMES

    @staticmethod
    def _safe_img_src(value: str) -> bool:
        if urlsplit(value).scheme.lower() in {"http", "https"}:
            return True
        if not value.startswith("data:image/png;base64,"):
            return False
        encoded = value.removeprefix("data:image/png;base64,")
        return bool(encoded) and re.fullmatch(r"[A-Za-z0-9+/=]+", encoded) is not None

    def _attrs(self, tag: str, attrs: list[tuple[str, str | None]]) -> str:
        kept: list[tuple[str, str]] = []
        existing_style = ""
        for key, value in attrs:
            key = key.lower()
            value = value or ""
            if key == "style":
                existing_style = value.strip().rstrip(";")
                continue
            if key in {"class", "id"} or key.startswith("data-") or key.startswith("on"):
                continue
            if key == "href" and not self._safe_href(value):
                continue
            if key == "src" and tag == "img":
                if not self._safe_img_src(value):
                    continue
            if key in {
                "href", "src", "alt", "title", "width", "height", "colspan", "rowspan",
                "role", "aria-label", "start", "reversed",
            }:
                kept.append((key, value))

        style = TAG_STYLES.get(tag, "")
        if tag == "code" and not self._inside_pre():
            style = INLINE_CODE_STYLE
        merged = ";".join(part for part in (style, existing_style) if part)
        if merged:
            kept.append(("style", merged))
        return "".join(
            f' {key}="{html.escape(value, quote=True)}"' for key, value in kept
        )

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        self.parts.append(f"<{tag}{self._attrs(tag, attrs)}>")
        self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        self.parts.append(f"<{tag}{self._attrs(tag, attrs)}>")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        self.parts.append(f"</{tag}>")
        if tag in self.stack:
            index = len(self.stack) - 1 - self.stack[::-1].index(tag)
            del self.stack[index:]

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_entityref(self, name: str) -> None:
        self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.parts.append(f"&#{name};")


def extract_mermaid(source: str) -> tuple[str, list[str]]:
    lines = source.splitlines(keepends=True)
    output: list[str] = []
    diagrams: list[str] = []
    index = 0
    start_pattern = re.compile(r"^([ \t]*)(`{3,}|~{3,})[ \t]*mermaid(?:[ \t].*)?\r?\n?$")
    while index < len(lines):
        match = start_pattern.match(lines[index])
        if not match:
            output.append(lines[index])
            index += 1
            continue
        indent, fence = match.groups()
        body: list[str] = []
        index += 1
        closing = re.compile(rf"^{re.escape(indent)}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*\r?\n?$")
        while index < len(lines) and not closing.match(lines[index]):
            body.append(lines[index])
            index += 1
        if index >= len(lines):
            raise ValueError("Mermaid 程式碼區塊缺少結束 fence")
        diagrams.append("".join(body).strip() + "\n")
        output.append(f'\n<div data-md2webmail-mermaid="{len(diagrams) - 1}"></div>\n')
        index += 1
    return "".join(output), diagrams


def run_pandoc(markdown: str, target: str) -> str:
    pandoc = shutil.which("pandoc")
    if not pandoc:
        raise RuntimeError("找不到 pandoc；請先執行 brew install pandoc")
    completed = subprocess.run(
        [pandoc, "--from=gfm+raw_html", f"--to={target}", "--wrap=none"],
        input=markdown,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"pandoc 轉換失敗：{completed.stderr.strip()}")
    return completed.stdout


def png_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError("mmdc 沒有產生有效的 PNG")
    return struct.unpack(">II", data[16:24])


def compute_display_size(
    pixel_width: int,
    pixel_height: int,
    retina_scale: float,
    max_width: int,
    max_height: int,
) -> tuple[int, int]:
    logical_width = pixel_width / retina_scale
    logical_height = pixel_height / retina_scale
    display_width = min(logical_width, max_width)
    display_height = logical_height * display_width / logical_width

    if max_height and display_height > max_height:
        height_limited_width = logical_width * max_height / logical_height
        readable_width = min(MIN_READABLE_WIDTH, max_width, logical_width)
        if height_limited_width >= readable_width:
            display_width = height_limited_width
            display_height = max_height
        else:
            display_width = readable_width
            display_height = logical_height * display_width / logical_width

    return max(1, round(display_width)), max(1, round(display_height))


def render_mermaid(
    diagram: str,
    renderer: str,
    directory: Path,
    index: int,
    max_width: int,
    max_height: int,
    retina_scale: float,
) -> str:
    input_path = directory / f"diagram-{index}.mmd"
    output_path = directory / f"diagram-{index}.png"
    input_path.write_text(diagram, encoding="utf-8")
    completed = subprocess.run(
        [
            renderer,
            "-i",
            str(input_path),
            "-o",
            str(output_path),
            "-b",
            "white",
            "-s",
            str(retina_scale),
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0 or not output_path.exists():
        detail = completed.stderr.strip() or completed.stdout.strip() or "沒有輸出 PNG"
        raise RuntimeError(f"mmdc 圖表 {index + 1} 轉換失敗：{detail}")
    png = output_path.read_bytes()
    width, height = png_dimensions(png)
    display_width, display_height = compute_display_size(
        width,
        height,
        retina_scale,
        max_width,
        max_height,
    )
    encoded = base64.b64encode(png).decode("ascii")
    style = (
        f"display:block;width:{display_width}px;max-width:100%;height:auto;"
        "margin:16px 0;border:0;background-color:#ffffff"
    )
    return (
        f'<img src="data:image/png;base64,{encoded}" alt="Mermaid 圖表 {index + 1}" '
        f'title="Mermaid 圖表 {index + 1}" width="{display_width}" '
        f'height="{display_height}" style="{html.escape(style, quote=True)}">'
    )


def style_fragment(fragment: str) -> str:
    styler = InlineStyler()
    styler.feed(fragment)
    styler.close()
    return f'<div style="{html.escape(ROOT_STYLE, quote=True)}">{"".join(styler.parts)}</div>'


def convert_markdown(
    path: Path,
    mmdc: str | None = None,
    max_width: int = DEFAULT_MAX_WIDTH,
    max_height: int = DEFAULT_MAX_HEIGHT,
    retina_scale: float = DEFAULT_RETINA_SCALE,
) -> ConversionResult:
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"找不到 Markdown 檔案：{path}")
    if path.suffix.lower() not in {".md", ".markdown"}:
        raise ValueError("輸入必須是 .md 或 .markdown 檔案")
    source = path.read_text(encoding="utf-8")
    markdown, diagrams = extract_mermaid(source)
    fragment = run_pandoc(markdown, "html5")

    renderer = mmdc or shutil.which("mmdc")
    if diagrams and not renderer:
        raise RuntimeError(
            "檔案含 Mermaid，但找不到 mmdc；請執行 "
            "npm install -g @mermaid-js/mermaid-cli@11.16.0"
        )

    with tempfile.TemporaryDirectory(prefix="md2webmail-") as temp_dir:
        for index, diagram in enumerate(diagrams):
            rendered = render_mermaid(
                diagram,
                str(renderer),
                Path(temp_dir),
                index,
                max_width,
                max_height,
                retina_scale,
            )
            marker = re.compile(
                rf'<div data-md2webmail-mermaid="{index}">\s*</div>', re.IGNORECASE
            )
            fragment, count = marker.subn(rendered, fragment, count=1)
            if count != 1:
                raise RuntimeError(f"找不到 Mermaid 圖表 {index + 1} 的 HTML 佔位符")

    plain_markdown = re.sub(
        r'<div data-md2webmail-mermaid="(\d+)"></div>',
        lambda match: f"[Mermaid 圖表 {int(match.group(1)) + 1}]",
        markdown,
    )
    return ConversionResult(
        html=style_fragment(fragment),
        plain_text=run_pandoc(plain_markdown, "plain").strip() + "\n",
        mermaid_count=len(diagrams),
    )


def write_clipboard(result: ConversionResult) -> list[str]:
    helper = Path(__file__).with_name("clipboard.swift")
    if sys.platform != "darwin":
        raise RuntimeError("md2webmail 的 HTML 剪貼簿目前只支援 macOS")
    if not helper.is_file():
        raise RuntimeError(f"缺少剪貼簿 helper：{helper}")
    with tempfile.TemporaryDirectory(prefix="md2webmail-clipboard-") as temp_dir:
        root = Path(temp_dir)
        html_path = root / "content.html"
        text_path = root / "content.txt"
        html_path.write_text(result.html, encoding="utf-8")
        text_path.write_text(result.plain_text, encoding="utf-8")
        cache = Path(tempfile.gettempdir()) / "md2webmail-swift-cache"
        cache.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["SWIFT_MODULECACHE_PATH"] = str(cache)
        env["CLANG_MODULE_CACHE_PATH"] = str(cache)
        completed = subprocess.run(
            ["/usr/bin/swift", str(helper), str(html_path), str(text_path)],
            text=True,
            capture_output=True,
            check=False,
            env=env,
        )
    if completed.returncode != 0:
        raise RuntimeError(f"寫入 macOS 剪貼簿失敗：{completed.stderr.strip()}")
    types = [line for line in completed.stdout.splitlines() if line]
    if "public.html" not in types:
        raise RuntimeError("剪貼簿寫入後缺少 public.html")
    return types


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="把 Markdown 轉成 Gmail 富文字並放進 macOS 剪貼簿"
    )
    parser.add_argument("markdown", type=Path, help="要轉換的 .md 檔案")
    parser.add_argument(
        "--mmdc", help="mmdc 執行檔路徑；預設從 PATH 尋找", default=None
    )
    parser.add_argument(
        "--max-width",
        type=int,
        default=DEFAULT_MAX_WIDTH,
        help=f"Mermaid 顯示最大寬度（預設 {DEFAULT_MAX_WIDTH}px）",
    )
    parser.add_argument(
        "--max-height",
        type=int,
        default=DEFAULT_MAX_HEIGHT,
        help=f"Mermaid 顯示軟性最大高度；0 表示不限制（預設 {DEFAULT_MAX_HEIGHT}px）",
    )
    parser.add_argument(
        "--retina-scale",
        type=float,
        default=DEFAULT_RETINA_SCALE,
        help=f"Mermaid 點陣倍率，至少 2（預設 {DEFAULT_RETINA_SCALE:g}）",
    )
    args = parser.parse_args(argv)
    if args.max_width <= 0:
        parser.error("--max-width 必須大於 0")
    if args.max_height < 0:
        parser.error("--max-height 不可小於 0")
    if args.retina_scale < 2:
        parser.error("--retina-scale 至少要 2，避免高解析螢幕顯示模糊")
    return args


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv or sys.argv[1:])
        result = convert_markdown(
            args.markdown,
            mmdc=args.mmdc,
            max_width=args.max_width,
            max_height=args.max_height,
            retina_scale=args.retina_scale,
        )
        types = write_clipboard(result)
    except (FileNotFoundError, ValueError, RuntimeError, UnicodeDecodeError) as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 1
    print(
        f"已將 {args.markdown.expanduser()} 轉成 Gmail 富文字並放入剪貼簿"
        f"（Mermaid：{result.mermaid_count}，格式：{', '.join(types)}）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
