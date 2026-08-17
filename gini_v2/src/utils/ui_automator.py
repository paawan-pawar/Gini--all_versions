"""
UI Automator — Parses Android UI hierarchy XML into structured elements.
Replaces all hardcoded coordinate tapping with intelligent element discovery.
"""
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class UIElement:
    """Represents a single UI element on screen."""
    text: str = ""
    resource_id: str = ""
    content_desc: str = ""
    class_name: str = ""
    package: str = ""
    bounds: str = ""
    clickable: bool = False
    checkable: bool = False
    checked: bool = False
    enabled: bool = True
    focused: bool = False
    scrollable: bool = False
    selected: bool = False
    hint: str = ""

    # Computed coordinates
    x1: int = 0
    y1: int = 0
    x2: int = 0
    y2: int = 0

    @property
    def center_x(self) -> int:
        return (self.x1 + self.x2) // 2

    @property
    def center_y(self) -> int:
        return (self.y1 + self.y2) // 2

    @property
    def center(self) -> tuple[int, int]:
        return self.center_x, self.center_y

    @property
    def width(self) -> int:
        return self.x2 - self.x1

    @property
    def height(self) -> int:
        return self.y2 - self.y1

    @property
    def display_text(self) -> str:
        """Best available text for this element."""
        return self.text or self.content_desc or self.hint or self.resource_id.split("/")[-1] if self.resource_id else ""

    def __repr__(self):
        txt = self.display_text[:40] if self.display_text else "no-text"
        return f"UIElement('{txt}' @ [{self.x1},{self.y1}][{self.x2},{self.y2}] click={self.clickable})"


def _parse_bounds(bounds_str: str) -> tuple[int, int, int, int]:
    """Parse bounds string '[x1,y1][x2,y2]' into integers."""
    match = re.findall(r'\[(\d+),(\d+)\]', bounds_str)
    if len(match) == 2:
        x1, y1 = int(match[0][0]), int(match[0][1])
        x2, y2 = int(match[1][0]), int(match[1][1])
        return x1, y1, x2, y2
    return 0, 0, 0, 0


def _node_to_element(node: ET.Element) -> UIElement:
    """Convert XML node to UIElement."""
    bounds = node.get("bounds", "")
    x1, y1, x2, y2 = _parse_bounds(bounds)

    return UIElement(
        text=node.get("text", ""),
        resource_id=node.get("resource-id", ""),
        content_desc=node.get("content-desc", ""),
        class_name=node.get("class", ""),
        package=node.get("package", ""),
        bounds=bounds,
        clickable=node.get("clickable", "false") == "true",
        checkable=node.get("checkable", "false") == "true",
        checked=node.get("checked", "false") == "true",
        enabled=node.get("enabled", "true") == "true",
        focused=node.get("focused", "false") == "true",
        scrollable=node.get("scrollable", "false") == "true",
        selected=node.get("selected", "false") == "true",
        hint=node.get("hint", ""),
        x1=x1, y1=y1, x2=x2, y2=y2,
    )


def parse_ui_xml(xml_content: str) -> list[UIElement]:
    """Parse UI hierarchy XML into flat list of UIElements."""
    elements = []
    try:
        root = ET.fromstring(xml_content)
        for node in root.iter("node"):
            elem = _node_to_element(node)
            if elem.width > 0 and elem.height > 0:  # Skip zero-size elements
                elements.append(elem)
    except ET.ParseError:
        pass
    return elements


def find_by_text(elements: list[UIElement], text: str, exact: bool = False) -> list[UIElement]:
    """Find elements containing or matching given text (case-insensitive)."""
    text_lower = text.lower()
    results = []
    for el in elements:
        search_in = f"{el.text} {el.content_desc} {el.hint}".lower()
        if exact:
            if el.text.lower() == text_lower or el.content_desc.lower() == text_lower:
                results.append(el)
        else:
            if text_lower in search_in:
                results.append(el)
    return results


def find_by_resource_id(elements: list[UIElement], resource_id: str, partial: bool = True) -> list[UIElement]:
    """Find elements by resource-id (exact or partial match)."""
    results = []
    for el in elements:
        if partial:
            if resource_id.lower() in el.resource_id.lower():
                results.append(el)
        else:
            if el.resource_id == resource_id:
                results.append(el)
    return results


def find_clickable(elements: list[UIElement]) -> list[UIElement]:
    """Get all clickable elements."""
    return [el for el in elements if el.clickable and el.enabled]


def find_scrollable(elements: list[UIElement]) -> list[UIElement]:
    """Get all scrollable elements."""
    return [el for el in elements if el.scrollable]


def find_input_fields(elements: list[UIElement]) -> list[UIElement]:
    """Find text input fields (EditText)."""
    return [el for el in elements if "EditText" in el.class_name]


def find_buttons(elements: list[UIElement]) -> list[UIElement]:
    """Find all button-like elements."""
    return [
        el for el in elements
        if el.clickable and el.enabled and (
            "Button" in el.class_name
            or el.text.strip()  # Clickable elements with text are often buttons
        )
    ]


def extract_all_text(elements: list[UIElement]) -> list[str]:
    """Extract all visible text from screen elements."""
    texts = []
    for el in elements:
        if el.text.strip():
            texts.append(el.text.strip())
        if el.content_desc.strip():
            texts.append(el.content_desc.strip())
    return texts


def extract_prices(elements: list[UIElement]) -> list[dict]:
    """Extract price-like values from screen."""
    prices = []
    price_pattern = re.compile(r'[₹$][\d,]+\.?\d*|Rs\.?\s*[\d,]+\.?\d*|\d+%\s*off', re.IGNORECASE)
    for el in elements:
        for text in [el.text, el.content_desc]:
            matches = price_pattern.findall(text)
            for m in matches:
                prices.append({
                    "value": m,
                    "element_text": el.text,
                    "resource_id": el.resource_id,
                    "position": el.center,
                })
    return prices


def get_screen_summary(elements: list[UIElement]) -> str:
    """Generate a concise text summary of the current screen for AI analysis."""
    lines = []
    lines.append(f"Screen has {len(elements)} elements, {len(find_clickable(elements))} clickable")

    all_text = extract_all_text(elements)
    if all_text:
        lines.append(f"Visible text: {' | '.join(all_text[:30])}")

    prices = extract_prices(elements)
    if prices:
        lines.append(f"Prices found: {', '.join(p['value'] for p in prices)}")

    inputs = find_input_fields(elements)
    if inputs:
        lines.append(f"Input fields: {len(inputs)}")

    buttons = find_buttons(elements)
    if buttons:
        btn_texts = [b.display_text for b in buttons if b.display_text][:10]
        lines.append(f"Buttons: {', '.join(btn_texts)}")

    return "\n".join(lines)
