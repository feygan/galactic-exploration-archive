"""Validate creative presets without changing the subject's underlying evidence."""

from source import ArchiveError


def options(catalogue):
    return [{"id": key, "label": label} for key, (label, _direction) in catalogue.items()]


def selected(catalogue, value, field):
    value = next(iter(catalogue)) if value is None else value
    if not isinstance(value, str) or value not in catalogue:
        raise ArchiveError("input_invalid", f"Choose a supported {field}.")
    return value


def report_options(themes, styles):
    return {
        "reportThemes": options(themes), "defaultReportTheme": next(iter(themes)),
        "reportStyles": options(styles), "defaultReportStyle": next(iter(styles)),
    }


def report_selection(request, themes, styles):
    theme = selected(themes, request.get("reportTheme"), "report theme")
    style = selected(styles, request.get("reportStyle"), "report style")
    theme_label, theme_direction = themes[theme]
    style_label, style_direction = styles[style]
    return {
        "reportTheme": theme, "reportThemeLabel": theme_label, "reportThemeDirection": theme_direction,
        "reportStyle": style, "reportStyleLabel": style_label, "reportStyleDirection": style_direction,
    }
