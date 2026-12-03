"""Per-restaurant branding palette.

Every restaurant owns one ``RestaurantTheme`` row. A palette is a flat dict of
15 HEX colours; light and dark palettes are stored separately so a tenant can
tune each mode. The values are exposed as CSS variables by the SPA and through
the public menu API for the QR menu and the mobile app.
"""
import re

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

COLOR_KEYS = (
    "primary",
    "secondary",
    "accent",
    "sidebar_bg",
    "header_bg",
    "main_bg",
    "card_bg",
    "button_bg",
    "button_text",
    "text",
    "muted_text",
    "border",
    "success",
    "warning",
    "danger",
)

DEFAULT_LIGHT = {
    "primary": "#0F604A",
    "secondary": "#C9932F",
    "accent": "#E6B45A",
    "sidebar_bg": "#0A1A14",
    "header_bg": "#FDF9F2",
    "main_bg": "#F4EDE1",
    "card_bg": "#FDF9F2",
    "button_bg": "#0F604A",
    "button_text": "#FFFFFF",
    "text": "#17211D",
    "muted_text": "#6D746A",
    "border": "#E3D6C2",
    "success": "#2F7D5B",
    "warning": "#86591B",
    "danger": "#C0392B",
}

DEFAULT_DARK = {
    "primary": "#3AA87F",
    "secondary": "#E6B45A",
    "accent": "#E6B45A",
    "sidebar_bg": "#08110E",
    "header_bg": "#0F1B16",
    "main_bg": "#08110E",
    "card_bg": "#0F1B16",
    "button_bg": "#3AA87F",
    "button_text": "#07231A",
    "text": "#F2F0E6",
    "muted_text": "#99A89C",
    "border": "#24382E",
    "success": "#4FB98A",
    "warning": "#E0B25C",
    "danger": "#F07A6A",
}


def _palette(base, **overrides):
    return {**base, **overrides}


TEMPLATES = [
    {
        "code": "classic-green",
        "name": "Classic Green",
        "light": dict(DEFAULT_LIGHT),
        "dark": dict(DEFAULT_DARK),
    },
    {
        "code": "ocean-blue",
        "name": "Ocean Blue",
        "light": _palette(
            DEFAULT_LIGHT,
            primary="#2563EB",
            secondary="#0EA5E9",
            accent="#38BDF8",
            sidebar_bg="#0B2545",
            header_bg="#F8FAFF",
            main_bg="#EEF4FF",
            card_bg="#FFFFFF",
            button_bg="#2563EB",
            text="#0F172A",
            muted_text="#5B6B84",
            border="#D8E3F5",
            success="#0F9D58",
            warning="#B45309",
            danger="#DC2626",
        ),
        "dark": _palette(
            DEFAULT_DARK,
            primary="#60A5FA",
            secondary="#38BDF8",
            accent="#7DD3FC",
            sidebar_bg="#071426",
            header_bg="#0B1B2E",
            main_bg="#071426",
            card_bg="#0F2438",
            button_bg="#3B82F6",
            button_text="#F8FAFC",
            text="#E2ECFF",
            muted_text="#89A3C2",
            border="#1E3A55",
            success="#34D399",
            warning="#FBBF24",
            danger="#F87171",
        ),
    },
    {
        "code": "royal-purple",
        "name": "Royal Purple",
        "light": _palette(
            DEFAULT_LIGHT,
            primary="#7C3AED",
            secondary="#A855F7",
            accent="#D8B4FE",
            sidebar_bg="#2B1055",
            header_bg="#FAF7FF",
            main_bg="#F4EEFF",
            card_bg="#FFFFFF",
            button_bg="#7C3AED",
            text="#1B1235",
            muted_text="#6B5F86",
            border="#E3D9F7",
            success="#16A34A",
            warning="#B45309",
            danger="#DC2626",
        ),
        "dark": _palette(
            DEFAULT_DARK,
            primary="#A78BFA",
            secondary="#C084FC",
            accent="#E9D5FF",
            sidebar_bg="#160829",
            header_bg="#1E0F38",
            main_bg="#160829",
            card_bg="#241247",
            button_bg="#8B5CF6",
            button_text="#FFFFFF",
            text="#F3EBFF",
            muted_text="#B7A6D6",
            border="#3B2660",
            success="#34D399",
            warning="#FBBF24",
            danger="#F87171",
        ),
    },
    {
        "code": "graphite-dark",
        "name": "Graphite Dark",
        "light": _palette(
            DEFAULT_LIGHT,
            primary="#334155",
            secondary="#64748B",
            accent="#94A3B8",
            sidebar_bg="#0F172A",
            header_bg="#FFFFFF",
            main_bg="#F1F5F9",
            card_bg="#FFFFFF",
            button_bg="#334155",
            text="#0F172A",
            muted_text="#64748B",
            border="#CBD5E1",
            success="#15803D",
            warning="#A16207",
            danger="#B91C1C",
        ),
        "dark": _palette(
            DEFAULT_DARK,
            primary="#CBD5E1",
            secondary="#94A3B8",
            accent="#E2E8F0",
            sidebar_bg="#0B1120",
            header_bg="#111827",
            main_bg="#0B1120",
            card_bg="#111827",
            button_bg="#334155",
            button_text="#F8FAFC",
            text="#E5E7EB",
            muted_text="#94A3B8",
            border="#1F2937",
            success="#4ADE80",
            warning="#FACC15",
            danger="#F87171",
        ),
    },
    {
        "code": "black-gold",
        "name": "Elegant Black & Gold",
        "light": _palette(
            DEFAULT_LIGHT,
            primary="#0F172A",
            secondary="#D4AF37",
            accent="#F0C75E",
            sidebar_bg="#0B0F19",
            header_bg="#FFFDF7",
            main_bg="#F7F3E8",
            card_bg="#FFFFFF",
            button_bg="#0F172A",
            button_text="#F7E7B4",
            text="#141414",
            muted_text="#6E6656",
            border="#E4DAC0",
            success="#15803D",
            warning="#A16207",
            danger="#B91C1C",
        ),
        "dark": _palette(
            DEFAULT_DARK,
            primary="#D4AF37",
            secondary="#B8952C",
            accent="#F0C75E",
            sidebar_bg="#08090D",
            header_bg="#111218",
            main_bg="#08090D",
            card_bg="#15161D",
            button_bg="#D4AF37",
            button_text="#1A1408",
            text="#F5EFE1",
            muted_text="#A79B82",
            border="#2C2A24",
            success="#4ADE80",
            warning="#FACC15",
            danger="#F87171",
        ),
    },
    {
        "code": "clean-white",
        "name": "Clean White",
        "light": _palette(
            DEFAULT_LIGHT,
            primary="#16A34A",
            secondary="#0EA5E9",
            accent="#22C55E",
            sidebar_bg="#FFFFFF",
            header_bg="#FFFFFF",
            main_bg="#F8FAFC",
            card_bg="#FFFFFF",
            button_bg="#16A34A",
            text="#0F172A",
            muted_text="#64748B",
            border="#E2E8F0",
            success="#16A34A",
            warning="#D97706",
            danger="#DC2626",
        ),
        "dark": _palette(
            DEFAULT_DARK,
            primary="#4ADE80",
            secondary="#38BDF8",
            accent="#86EFAC",
            sidebar_bg="#111827",
            header_bg="#111827",
            main_bg="#0B1120",
            card_bg="#111827",
            button_bg="#22C55E",
            button_text="#052E16",
            text="#F1F5F9",
            muted_text="#94A3B8",
            border="#1F2937",
            success="#4ADE80",
            warning="#FBBF24",
            danger="#F87171",
        ),
    },
    {
        "code": "emerald-premium",
        "name": "Emerald Premium",
        "light": _palette(
            DEFAULT_LIGHT,
            primary="#065F46",
            secondary="#D4AF37",
            accent="#10B981",
            sidebar_bg="#04231A",
            header_bg="#F7FBF8",
            main_bg="#ECF5F0",
            card_bg="#FFFFFF",
            button_bg="#065F46",
            text="#0B1F19",
            muted_text="#5C766C",
            border="#CFE3D9",
            success="#10B981",
            warning="#B45309",
            danger="#DC2626",
        ),
        "dark": _palette(
            DEFAULT_DARK,
            primary="#34D399",
            secondary="#D4AF37",
            accent="#6EE7B7",
            sidebar_bg="#031712",
            header_bg="#082019",
            main_bg="#031712",
            card_bg="#0B2A21",
            button_bg="#10B981",
            button_text="#022C22",
            text="#E7F5EF",
            muted_text="#8FB3A5",
            border="#14402F",
            success="#34D399",
            warning="#FBBF24",
            danger="#F87171",
        ),
    },
    {
        "code": "custom",
        "name": "Custom Theme",
        "light": dict(DEFAULT_LIGHT),
        "dark": dict(DEFAULT_DARK),
    },
]

TEMPLATES_BY_CODE = {template["code"]: template for template in TEMPLATES}


def template_choices():
    return [(template["code"], template["name"]) for template in TEMPLATES]


def default_palette(mode):
    return dict(DEFAULT_DARK if mode == "dark" else DEFAULT_LIGHT)


def validate_palette(value, mode):
    """Return a complete palette, rejecting unknown keys and invalid HEX values.

    Empty/None keeps the mode defaults, so a client may PATCH only light colours
    without wiping the dark ones.
    """
    if value in (None, ""):
        return default_palette(mode)
    if not isinstance(value, dict):
        raise ValueError("Palette must be an object of colour keys.")
    unknown = set(value) - set(COLOR_KEYS)
    if unknown:
        raise ValueError(f"Unknown colour key(s): {', '.join(sorted(unknown))}.")
    palette = default_palette(mode)
    for key, raw in value.items():
        if raw in (None, ""):
            continue
        color = str(raw).strip()
        if not HEX_RE.match(color):
            raise ValueError(f"{key} must be a HEX colour like #16A34A.")
        palette[key] = color.upper()
    return palette


def template_payload():
    return [
        {
            "code": template["code"],
            "name": template["name"],
            "light": dict(template["light"]),
            "dark": dict(template["dark"]),
        }
        for template in TEMPLATES
    ]
