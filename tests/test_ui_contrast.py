"""Scoped WCAG 2.2 contrast regression for first-party palette tokens.

This checks defined normal-text colors, not all rendered states or accessibility.
"""
import re
import unittest
from importlib.resources import files


def _rgb(hex_color):
    return tuple(int(hex_color[index:index + 2], 16) / 255 for index in (1, 3, 5))


def _luminance(rgb):
    linear = tuple(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in rgb)
    return sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


def _contrast(first, second):
    lighter, darker = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


class PaletteContrastTests(unittest.TestCase):
    def test_normal_text_palette_contrast_on_base_surfaces(self):
        css = files('agent_reliability_lab').joinpath('web/app.css').read_text(encoding='utf-8')
        for selector in (r':root\s*\{([^}]+)\}', r':root\[data-theme="light"\]\s*\{([^}]+)\}'):
            match = re.search(selector, css)
            self.assertIsNotNone(match)
            colors = dict(re.findall(r'--([\w-]+):\s*(#[0-9a-fA-F]{6})', match.group(1)))
            for fg in ('text', 'muted', 'subtle', 'teal', 'amber', 'red'):
                for bg in ('canvas', 'surface', 'surface-raised', 'surface-soft'):
                    with self.subTest(theme=selector, foreground=fg, background=bg):
                        self.assertGreaterEqual(_contrast(_rgb(colors[fg]), _rgb(colors[bg])), 4.5)
            self.assertGreaterEqual(_contrast(_rgb(colors['teal-ink']), _rgb(colors['teal'])), 4.5)
            for semantic in ('teal', 'amber', 'red'):
                rgba = re.search(r'--' + semantic + r'-wash:\s*rgba\((\d+),\s*(\d+),\s*(\d+),\s*([.\d]+)\)', match.group(1))
                self.assertIsNotNone(rgba)
                r, g, b, alpha = map(float, rgba.groups())
                wash = (r / 255, g / 255, b / 255)
                for background in ('canvas', 'surface', 'surface-raised', 'surface-soft'):
                    composite = tuple(a * alpha + z * (1 - alpha) for a, z in zip(wash, _rgb(colors[background])))
                    with self.subTest(theme=selector, state=semantic, background=background):
                        self.assertGreaterEqual(_contrast(_rgb(colors[semantic]), composite), 4.5)


if __name__ == '__main__':
    unittest.main()
