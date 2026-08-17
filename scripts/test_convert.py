#!/usr/bin/env python3
import base64
import importlib.util
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock
import zlib


SCRIPT = Path(__file__).with_name("convert.py")


def load_module():
    spec = importlib.util.spec_from_file_location("md2webmail_convert", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def png_bytes(width=320, height=180):
    def chunk(kind, data):
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    raw = b"".join(b"\x00" + b"\xff\xff\xff" * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


class ConvertTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module()

    def test_extracts_backtick_and_tilde_mermaid_blocks(self):
        source = """# Test

```mermaid
flowchart LR
  A --> B
```

~~~mermaid
sequenceDiagram
  A->>B: Hi
~~~
"""
        markdown, diagrams = self.module.extract_mermaid(source)
        self.assertEqual(2, len(diagrams))
        self.assertIn("flowchart LR", diagrams[0])
        self.assertIn("sequenceDiagram", diagrams[1])
        self.assertNotIn("```mermaid", markdown)
        self.assertIn('data-md2webmail-mermaid="0"', markdown)

    def test_converts_markdown_to_inline_styled_gmail_html(self):
        source = """# 標題

**粗體**與[連結](https://example.com)。

> 引言

- 第一層
  - 第二層

| 欄一 | 欄二 |
| --- | --- |
| A | B |

```bash
echo "hello"
```
"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "sample.md"
            path.write_text(source, encoding="utf-8")
            result = self.module.convert_markdown(path, mmdc=None)

        html = result.html
        self.assertIn("<h1 style=", html)
        self.assertIn("<strong style=", html)
        self.assertIn('href="https://example.com"', html)
        self.assertIn("<blockquote style=", html)
        self.assertIn("<ul style=", html)
        self.assertIn("<table style=", html)
        self.assertIn("<th style=", html)
        self.assertIn("<pre style=", html)
        self.assertIn("white-space:pre-wrap", html)
        self.assertNotIn("<style", html.lower())
        self.assertNotIn("class=", html.lower())
        self.assertIn("標題", result.plain_text)

    def test_mermaid_png_is_embedded_as_img_data_uri_for_gmail_cid_upload(self):
        source = """# Diagram

```mermaid
flowchart TD
  Start --> Done
```
"""
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            md = root / "diagram.md"
            renderer = root / "fake-mmdc"
            md.write_text(source, encoding="utf-8")
            renderer.write_text(
                "#!/usr/bin/env python3\n"
                "import pathlib, sys\n"
                "args=sys.argv\n"
                "out=pathlib.Path(args[args.index('-o')+1])\n"
                f"out.write_bytes({png_bytes()!r})\n",
                encoding="utf-8",
            )
            renderer.chmod(0o755)
            result = self.module.convert_markdown(md, mmdc=str(renderer))

        html = result.html
        self.assertIn('<img src="data:image/png;base64,', html)
        self.assertIn('width="160"', html)
        self.assertIn('height="90"', html)
        self.assertIn("max-width:100%", html)
        self.assertIn("height:auto", html)
        self.assertNotIn("background-image", html.lower())
        self.assertNotIn("<script", html.lower())
        encoded = html.split("base64,", 1)[1].split('"', 1)[0]
        self.assertTrue(base64.b64decode(encoded).startswith(b"\x89PNG"))

    def test_inline_styler_rejects_non_png_data_images(self):
        styled = self.module.style_fragment(
            '<img src="data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=">'
        )
        self.assertNotIn("data:image", styled.lower())

    def test_retina_pixels_are_not_used_as_css_display_dimensions(self):
        size = self.module.compute_display_size(
            pixel_width=650,
            pixel_height=1820,
            retina_scale=2,
            max_width=600,
            max_height=720,
        )
        self.assertEqual((260, 728), size)

    def test_height_limit_is_applied_when_text_remains_readable(self):
        size = self.module.compute_display_size(
            pixel_width=1200,
            pixel_height=2400,
            retina_scale=2,
            max_width=600,
            max_height=720,
        )
        self.assertEqual((360, 720), size)

    def test_height_limit_is_soft_for_extremely_tall_diagrams(self):
        size = self.module.compute_display_size(
            pixel_width=1200,
            pixel_height=4000,
            retina_scale=2,
            max_width=600,
            max_height=720,
        )
        self.assertEqual((260, 867), size)

    def test_size_controls_have_useful_defaults(self):
        args = self.module.parse_args(["message.md"])
        self.assertEqual(600, args.max_width)
        self.assertEqual(720, args.max_height)
        self.assertEqual(2.0, args.retina_scale)

    def test_rejects_unsafe_link_schemes(self):
        source = "[不要執行](javascript:alert(1))"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "unsafe.md"
            path.write_text(source, encoding="utf-8")
            result = self.module.convert_markdown(path, mmdc=None)
        self.assertNotIn("javascript:", result.html.lower())

    def test_requires_mmdc_only_when_mermaid_exists(self):
        source = "```mermaid\nflowchart LR\nA --> B\n```\n"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "diagram.md"
            path.write_text(source, encoding="utf-8")
            real_which = self.module.shutil.which
            with mock.patch.object(
                self.module.shutil,
                "which",
                side_effect=lambda command: (
                    None if command == "mmdc" else real_which(command)
                ),
            ):
                with self.assertRaisesRegex(RuntimeError, "mmdc"):
                    self.module.convert_markdown(path, mmdc=None)


if __name__ == "__main__":
    unittest.main()
