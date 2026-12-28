"""Service de génération de documents PDF (Bloc 5.2)."""
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

_PLANNING_MAX_DAYS_PER_PAGE = 14
_WEEKDAYS_FR = ("Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim")

_COLOR_HEADER_BG = colors.HexColor("#1e293b")
_COLOR_SUBHEADER_BG = colors.HexColor("#f1f5f9")
_COLOR_WEEKEND_BG = colors.HexColor("#e2e8f0")
_COLOR_WEEKEND_CELL_BG = colors.HexColor("#f8fafc")
_COLOR_HOLIDAY_BG = colors.HexColor("#fef3c7")
_COLOR_HOLIDAY_CELL_BG = colors.HexColor("#fffbeb")
_COLOR_ROW_ALT_BG = colors.HexColor("#f8fafc")
_COLOR_GRID = colors.HexColor("#cbd5e1")
_COLOR_TOTAL_BG = colors.HexColor("#e2e8f0")
_COLOR_MUTED_TEXT = colors.HexColor("#475569")


def register_pdf_fonts() -> tuple[str, str]:
    """Enregistre les polices TrueType Unicode Vera avec repli propre sur Helvetica."""
    registered = set(pdfmetrics.getRegisteredFontNames())
    if "Vera" in registered and "VeraBd" in registered:
        return "Vera", "VeraBd"
    try:
        fonts_dir = Path(reportlab.__file__).resolve().parent / "fonts"
        vera_path = fonts_dir / "Vera.ttf"
        verabd_path = fonts_dir / "VeraBd.ttf"
        if vera_path.is_file() and verabd_path.is_file():
            pdfmetrics.registerFont(TTFont("Vera", str(vera_path)))
            pdfmetrics.registerFont(TTFont("VeraBd", str(verabd_path)))
            pdfmetrics.registerFontFamily("Vera", normal="Vera", bold="VeraBd")
            return "Vera", "VeraBd"
    except Exception:
        pass
    return "Helvetica", "Helvetica-Bold"


def contrast_text_color(hex_color: str | None) -> colors.Color:
    """Retourne noir ou blanc selon la luminance perceptive de la couleur #RRGGBB."""
    if not hex_color:
        return colors.black
    raw = hex_color.strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        return colors.black
    try:
        r = int(raw[0:2], 16)
        g = int(raw[2:4], 16)
        b = int(raw[4:6], 16)
    except ValueError:
        return colors.black
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return colors.black if luminance > 0.55 else colors.white


def _parse_hex_color(
    hex_color: str | None, fallback: colors.Color = colors.white
) -> colors.Color:
    if not hex_color:
        return fallback
    raw = hex_color.strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        return fallback
    try:
        return colors.HexColor(f"#{raw}")
    except Exception:
        return fallback


def _to_date(value: date | str) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


def _slot_value(demi_journee: Any) -> str:
    return demi_journee.value if hasattr(demi_journee, "value") else str(demi_journee)


def _format_period(start_date: date, end_date: date, font_regular: str) -> str:
    arrow = "→" if font_regular == "Vera" else "->"
    return f"{start_date.strftime('%d/%m/%Y')} {arrow} {end_date.strftime('%d/%m/%Y')}"


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def _make_styles(font_regular: str, font_bold: str) -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "PdfTitle",
            parent=base["Normal"],
            fontName=font_bold,
            fontSize=13,
            leading=16,
            textColor=colors.HexColor("#0f172a"),
            spaceAfter=2,
        ),
        "subtitle": ParagraphStyle(
            "PdfSubtitle",
            parent=base["Normal"],
            fontName=font_regular,
            fontSize=9,
            leading=12,
            textColor=_COLOR_MUTED_TEXT,
            spaceAfter=6,
        ),
        "empty": ParagraphStyle(
            "PdfEmpty",
            parent=base["Normal"],
            fontName=font_regular,
            fontSize=10,
            leading=14,
            textColor=_COLOR_MUTED_TEXT,
            spaceBefore=12,
        ),
        "cell": ParagraphStyle(
            "PdfCell",
            parent=base["Normal"],
            fontName=font_regular,
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor("#0f172a"),
        ),
        "cell_bold": ParagraphStyle(
            "PdfCellBold",
            parent=base["Normal"],
            fontName=font_bold,
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor("#0f172a"),
        ),
        "header": ParagraphStyle(
            "PdfHeader",
            parent=base["Normal"],
            fontName=font_bold,
            fontSize=8,
            leading=10,
            textColor=colors.white,
        ),
        "section": ParagraphStyle(
            "PdfSection",
            parent=base["Normal"],
            fontName=font_bold,
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#0f172a"),
            spaceBefore=8,
            spaceAfter=4,
        ),
    }


def _resolve_planning_scope_label(grid_data: dict[str, Any]) -> str:
    explicit = grid_data.get("scope_label")
    if explicit:
        return str(explicit)
    parts: list[str] = []
    svc = grid_data.get("service")
    dept = grid_data.get("departement")
    eq = grid_data.get("equipe")
    if isinstance(svc, dict) and svc.get("nom"):
        parts.append(str(svc["nom"]))
    if isinstance(dept, dict) and dept.get("nom"):
        parts.append(str(dept["nom"]))
    if isinstance(eq, dict) and eq.get("nom"):
        parts.append(str(eq["nom"]))
    return " - ".join(parts) if parts else "Tous les services"


def _build_pdf_bytes(
    story: list[Any], *, pagesize: tuple[float, float], margin_mm: float = 10.0
) -> bytes:
    buf = BytesIO()
    margin = margin_mm * mm
    doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
    )
    doc.build(story)
    return buf.getvalue()


def _base_listing_table_style(
    font_regular: str, font_bold: str, row_count: int
) -> TableStyle:
    cmds: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), _COLOR_HEADER_BG),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), font_bold),
        ("FONTNAME", (0, 1), (-1, -1), font_regular),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTSIZE", (0, 1), (-1, -1), 7.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, _COLOR_GRID),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]
    for idx in range(1, row_count):
        if idx % 2 == 0:
            cmds.append(("BACKGROUND", (0, idx), (-1, idx), _COLOR_ROW_ALT_BG))
    return TableStyle(cmds)


def render_planning_pdf(
    grid_data: dict[str, Any], start_date: date, end_date: date
) -> bytes:
    """Génère le PDF A4 paysage de la grille planning (14 jours max par page)."""
    font_regular, font_bold = register_pdf_fonts()
    styles = _make_styles(font_regular, font_bold)
    scope_label = _resolve_planning_scope_label(grid_data)
    period_str = _format_period(start_date, end_date, font_regular)

    rows: list[dict[str, Any]] = list(grid_data.get("rows") or [])
    holiday_dates: set[date] = {
        _to_date(h["date"]) for h in (grid_data.get("holidays") or []) if h.get("date")
    }

    total_days = max(1, (end_date - start_date).days + 1)
    all_days = [start_date + timedelta(days=i) for i in range(total_days)]
    chunks = [
        all_days[i : i + _PLANNING_MAX_DAYS_PER_PAGE]
        for i in range(0, len(all_days), _PLANNING_MAX_DAYS_PER_PAGE)
    ]

    story: list[Any] = []
    if not rows:
        story.append(_p("Planning des équipes", styles["title"]))
        story.append(
            _p(f"Périmètre : {scope_label} | Période : {period_str}", styles["subtitle"])
        )
        story.append(_p("Aucun agent à afficher sur cette période.", styles["empty"]))
        return _build_pdf_bytes(story, pagesize=landscape(A4), margin_mm=10.0)

    # Pré-indexation des affectations par agent et légende des types utilisés
    legend_types: dict[str, tuple[str, str]] = {}
    row_slot_maps: list[dict[tuple[date, str], list[dict[str, Any]]]] = []
    for row in rows:
        slot_map: dict[tuple[date, str], list[dict[str, Any]]] = {}
        for assign in row.get("assignments") or []:
            a_date = _to_date(assign["date"])
            if not (start_date <= a_date <= end_date):
                continue
            slot = _slot_value(assign["demi_journee"])
            slot_map.setdefault((a_date, slot), []).append(assign)
            code = str(assign.get("type_horaire_code") or "")
            if code and code not in legend_types:
                legend_types[code] = (
                    str(assign.get("type_horaire_nom") or code),
                    str(assign.get("type_horaire_couleur") or "#e2e8f0"),
                )
        row_slot_maps.append(slot_map)

    usable_width = landscape(A4)[0] - 20.0 * mm
    agent_col_w = 102.0
    info_col_w = 78.0
    total_chunks = len(chunks)

    for chunk_idx, chunk_days in enumerate(chunks):
        if chunk_idx > 0:
            story.append(PageBreak())

        story.append(_p("Planning des équipes", styles["title"]))
        chunk_period = _format_period(chunk_days[0], chunk_days[-1], font_regular)
        page_suffix = (
            f" | Page {chunk_idx + 1}/{total_chunks} ({chunk_period})"
            if total_chunks > 1
            else ""
        )
        story.append(
            _p(
                f"Périmètre : {scope_label} | Période : {period_str}{page_suffix}",
                styles["subtitle"],
            )
        )

        header_row_0: list[Any] = ["Agent", "Équipe / Poste"]
        header_row_1: list[Any] = ["", ""]
        for d in chunk_days:
            header_row_0.extend(
                [f"{_WEEKDAYS_FR[d.weekday()]}\n{d.strftime('%d/%m')}", ""]
            )
            header_row_1.extend(["J", "N"])

        table_data: list[list[Any]] = [header_row_0, header_row_1]
        style_cmds: list[Any] = [
            ("SPAN", (0, 0), (0, 1)),
            ("SPAN", (1, 0), (1, 1)),
            ("BACKGROUND", (0, 0), (1, 1), _COLOR_SUBHEADER_BG),
            ("FONTNAME", (0, 0), (-1, 1), font_bold),
            ("FONTNAME", (0, 2), (1, -1), font_regular),
            ("FONTSIZE", (0, 0), (-1, 1), 6.5),
            ("FONTSIZE", (2, 2), (-1, -1), 6),
            ("ALIGN", (2, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("GRID", (0, 0), (-1, -1), 0.4, _COLOR_GRID),
            ("LEFTPADDING", (0, 0), (1, -1), 3),
            ("RIGHTPADDING", (0, 0), (1, -1), 3),
            ("LEFTPADDING", (2, 0), (-1, -1), 1.5),
            ("RIGHTPADDING", (2, 0), (-1, -1), 1.5),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ]

        for day_idx, d in enumerate(chunk_days):
            col_j = 2 + day_idx * 2
            col_n = col_j + 1
            style_cmds.append(("SPAN", (col_j, 0), (col_n, 0)))
            if d in holiday_dates:
                hdr_bg = _COLOR_HOLIDAY_BG
            elif d.weekday() >= 5:
                hdr_bg = _COLOR_WEEKEND_BG
            else:
                hdr_bg = _COLOR_SUBHEADER_BG
            style_cmds.append(("BACKGROUND", (col_j, 0), (col_n, 1), hdr_bg))

        for r_idx, (row, slot_map) in enumerate(zip(rows, row_slot_maps), start=2):
            if row.get("is_vacant_placeholder"):
                agent_text = "Poste vacant"
            else:
                agent_text = f"{row.get('nom', '')} {row.get('prenom', '')}".strip()
            info_parts = [
                p for p in (row.get("equipe_nom"), row.get("poste_nom")) if p
            ]
            info_text = " / ".join(info_parts) if info_parts else "-"

            line: list[Any] = [
                _p(agent_text, styles["cell_bold"]),
                _p(info_text, styles["cell"]),
            ]

            for day_idx, d in enumerate(chunk_days):
                for sub_idx, slot in enumerate(("07-19", "19-07")):
                    col_idx = 2 + day_idx * 2 + sub_idx
                    cell_assigns = slot_map.get((d, slot), [])
                    if cell_assigns:
                        codes = "/".join(
                            str(a.get("type_horaire_code") or "") for a in cell_assigns
                        )
                        bg_hex = cell_assigns[0].get("type_horaire_couleur")
                        bg_color = _parse_hex_color(bg_hex, _COLOR_SUBHEADER_BG)
                        txt_color = contrast_text_color(bg_hex)
                        line.append(codes)
                        style_cmds.append(
                            ("BACKGROUND", (col_idx, r_idx), (col_idx, r_idx), bg_color)
                        )
                        style_cmds.append(
                            ("TEXTCOLOR", (col_idx, r_idx), (col_idx, r_idx), txt_color)
                        )
                        style_cmds.append(
                            ("FONTNAME", (col_idx, r_idx), (col_idx, r_idx), font_bold)
                        )
                    else:
                        line.append("")
                        if d in holiday_dates:
                            style_cmds.append(
                                (
                                    "BACKGROUND",
                                    (col_idx, r_idx),
                                    (col_idx, r_idx),
                                    _COLOR_HOLIDAY_CELL_BG,
                                )
                            )
                        elif d.weekday() >= 5:
                            style_cmds.append(
                                (
                                    "BACKGROUND",
                                    (col_idx, r_idx),
                                    (col_idx, r_idx),
                                    _COLOR_WEEKEND_CELL_BG,
                                )
                            )
            table_data.append(line)

        slot_w = min(26.0, (usable_width - agent_col_w - info_col_w) / (2 * len(chunk_days)))
        col_widths = [agent_col_w, info_col_w] + [slot_w] * (2 * len(chunk_days))
        table = Table(table_data, colWidths=col_widths, repeatRows=2)
        table.setStyle(TableStyle(style_cmds))
        story.append(table)

    if legend_types:
        story.append(Spacer(1, 6))
        story.append(_p("Légende des types horaires", styles["section"]))
        legend_rows: list[list[Any]] = []
        legend_cmds: list[Any] = [
            ("FONTNAME", (0, 0), (-1, -1), font_regular),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("GRID", (0, 0), (-1, -1), 0.3, _COLOR_GRID),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]
        sorted_codes = sorted(legend_types.keys(), key=str.lower)
        per_line = 4
        for idx_start in range(0, len(sorted_codes), per_line):
            row_cells: list[Any] = []
            row_num = len(legend_rows)
            for idx_offset in range(per_line):
                pos = idx_start + idx_offset
                col_code = idx_offset * 2
                if pos < len(sorted_codes):
                    code = sorted_codes[pos]
                    nom, hex_col = legend_types[code]
                    bg = _parse_hex_color(hex_col, _COLOR_SUBHEADER_BG)
                    fg = contrast_text_color(hex_col)
                    row_cells.extend([code, _p(nom, styles["cell"])])
                    legend_cmds.extend(
                        [
                            ("BACKGROUND", (col_code, row_num), (col_code, row_num), bg),
                            ("TEXTCOLOR", (col_code, row_num), (col_code, row_num), fg),
                            ("FONTNAME", (col_code, row_num), (col_code, row_num), font_bold),
                            ("ALIGN", (col_code, row_num), (col_code, row_num), "CENTER"),
                        ]
                    )
                else:
                    row_cells.extend(["", ""])
            legend_rows.append(row_cells)

        leg_col_widths = [38, 158] * per_line
        legend_table = Table(legend_rows, colWidths=leg_col_widths)
        legend_table.setStyle(TableStyle(legend_cmds))
        story.append(legend_table)

    return _build_pdf_bytes(story, pagesize=landscape(A4), margin_mm=10.0)


def render_transport_pdf(
    rows: list[dict[str, Any]],
    title_scope: str,
    start_date: date,
    end_date: date,
) -> bytes:
    """Génère le PDF A4 portrait des trajets / arrêts navette."""
    font_regular, font_bold = register_pdf_fonts()
    styles = _make_styles(font_regular, font_bold)
    period_str = _format_period(start_date, end_date, font_regular)

    story: list[Any] = [
        _p("Liste Transport / Navettes", styles["title"]),
        _p(f"Périmètre : {title_scope} | Période : {period_str}", styles["subtitle"]),
    ]

    if not rows:
        story.append(_p("Aucun trajet à afficher sur cette période.", styles["empty"]))
        return _build_pdf_bytes(story, pagesize=A4, margin_mm=12.0)

    table_data: list[list[Any]] = [
        [
            _p("Date", styles["header"]),
            _p("Créneau", styles["header"]),
            _p("Agent", styles["header"]),
            _p("Équipe", styles["header"]),
            _p("Poste", styles["header"]),
            _p("Arrêt navette", styles["header"]),
            _p("Heure", styles["header"]),
        ]
    ]

    for row in rows:
        d_val = _to_date(row["date"]).strftime("%d/%m/%Y")
        creneau = str(row.get("creneau") or _slot_value(row.get("demi_journee") or ""))
        agent = str(
            row.get("agent")
            or f"{row.get('nom', '')} {row.get('prenom', '')}".strip()
        )
        equipe = str(row.get("equipe") or row.get("equipe_nom") or "-")
        poste = str(row.get("poste") or row.get("poste_nom") or "-")
        arret = str(row.get("arret_navette") or "").strip() or "Non renseigné (Phase 6)"
        trajet = str(row.get("trajet") or "").strip()
        if trajet:
            arret = f"{arret} ({trajet})"
        heure = str(row.get("heure") or "-")
        table_data.append(
            [
                _p(d_val, styles["cell"]),
                _p(creneau, styles["cell"]),
                _p(agent, styles["cell_bold"]),
                _p(equipe, styles["cell"]),
                _p(poste, styles["cell"]),
                _p(arret, styles["cell"]),
                _p(heure, styles["cell"]),
            ]
        )

    col_widths = [56, 48, 105, 80, 75, 103, 60]
    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(_base_listing_table_style(font_regular, font_bold, len(table_data)))
    story.append(table)
    return _build_pdf_bytes(story, pagesize=A4, margin_mm=12.0)


def render_transport_daily_pdf(
    days: list[dict[str, Any]],
    title_scope: str,
    start_date: date,
    end_date: date,
) -> bytes:
    """Génère le PDF A4 portrait des listes journalières regroupées par jour -> horaire -> trajet -> arrêt."""
    font_regular, font_bold = register_pdf_fonts()
    styles = _make_styles(font_regular, font_bold)
    period_str = _format_period(start_date, end_date, font_regular)

    day_banner_style = ParagraphStyle(
        "TransportDayBanner",
        fontName=font_bold,
        fontSize=10,
        leading=13,
        textColor=colors.white,
    )
    slot_heading_style = ParagraphStyle(
        "TransportSlotHeading",
        fontName=font_bold,
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=6,
        spaceAfter=2,
    )
    trajet_heading_style = ParagraphStyle(
        "TransportTrajetHeading",
        fontName=font_bold,
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#1e3a8a"),
        spaceBefore=3,
        spaceAfter=2,
    )
    relay_note_style = ParagraphStyle(
        "TransportRelayNote",
        fontName=font_regular,
        fontSize=7.2,
        leading=9.5,
        textColor=colors.HexColor("#0369a1"),
        spaceAfter=2,
    )

    story: list[Any] = [
        _p("Listes journalières Transport / Navettes", styles["title"]),
        _p(f"Périmètre : {title_scope} | Période : {period_str}", styles["subtitle"]),
    ]

    if not days:
        story.append(_p("Aucune navette planifiée sur cette période.", styles["empty"]))
        return _build_pdf_bytes(story, pagesize=A4, margin_mm=12.0)

    col_widths = [155, 58, 314]
    for day_idx, day_data in enumerate(days):
        if day_idx > 0:
            story.append(Spacer(1, 8))
        d_val = _to_date(day_data["date"])
        weekday = _WEEKDAYS_FR[d_val.weekday()]
        day_total = int(day_data.get("total_passagers", 0))
        day_label = (
            f"{weekday} {d_val.strftime('%d/%m/%Y')} — "
            f"{day_total} passager{'s' if day_total > 1 else ''}"
        )
        banner = Table(
            [[Paragraph(escape(day_label), day_banner_style)]],
            colWidths=[527],
        )
        banner.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), _COLOR_HEADER_BG),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(banner)

        for slot in day_data.get("creneaux", []):
            is_aller = (
                slot["type"].value if hasattr(slot["type"], "value") else slot["type"]
            ) == "aller"
            h_site = slot.get("heure_sur_site")
            h_str = h_site.strftime("%H:%M") if h_site is not None else "—"
            slot_title = (
                f"Vers service — Arrivée site {h_str}"
                if is_aller
                else f"Vers domicile — Départ site {h_str}"
            )
            slot_total = int(slot.get("total_passagers", 0))
            story.append(
                Paragraph(
                    escape(
                        f"{slot_title} ({slot_total} passager{'s' if slot_total > 1 else ''})"
                    ),
                    slot_heading_style,
                )
            )

            for tr in slot.get("trajets", []):
                h_dep = tr.get("heure_depart")
                dep_str = f" — Départ {h_dep.strftime('%H:%M')}" if h_dep is not None else ""
                tr_total = int(tr.get("total_passagers", 0))
                story.append(
                    Paragraph(
                        escape(
                            f"{tr['trajet_nom']}{dep_str} ({tr_total} passager{'s' if tr_total > 1 else ''})"
                        ),
                        trajet_heading_style,
                    )
                )
                corr_sources = tr.get("correspondance_sources") or []
                if corr_sources:
                    corr_label = (
                        f"En correspondance depuis : {', '.join(corr_sources)}"
                        if is_aller
                        else f"Correspondance vers : {', '.join(corr_sources)}"
                    )
                    story.append(Paragraph(escape(corr_label), relay_note_style))

                table_data: list[list[Any]] = [
                    [
                        _p("Arrêt", styles["header"]),
                        _p("Passage", styles["header"]),
                        _p("Agents", styles["header"]),
                    ]
                ]
                for arret in tr.get("arrets", []):
                    h_pass = arret.get("heure_passage")
                    pass_str = h_pass.strftime("%H:%M") if h_pass is not None else "-"
                    passagers = arret.get("passagers") or []
                    if passagers:
                        agents_str = ", ".join(
                            f"{p['prenom']} {p['nom']}".strip()
                            + (f" ({p['equipe_nom']})" if p.get("equipe_nom") else "")
                            for p in passagers
                        )
                    else:
                        agents_str = "—"
                    table_data.append(
                        [
                            _p(arret["arret_nom"], styles["cell_bold"]),
                            _p(pass_str, styles["cell"]),
                            _p(agents_str, styles["cell"]),
                        ]
                    )

                if len(table_data) > 1:
                    table = Table(table_data, colWidths=col_widths, repeatRows=1)
                    table.setStyle(
                        _base_listing_table_style(font_regular, font_bold, len(table_data))
                    )
                    story.append(table)
                    story.append(Spacer(1, 3))

    return _build_pdf_bytes(story, pagesize=A4, margin_mm=12.0)


def render_base_vie_pdf(
    rows: list[dict[str, Any]],
    title_scope: str,
    start_date: date,
    end_date: date,
) -> bytes:
    """Génère le PDF A4 portrait des séjours et mises à blanc Base Vie."""
    font_regular, font_bold = register_pdf_fonts()
    styles = _make_styles(font_regular, font_bold)
    period_str = _format_period(start_date, end_date, font_regular)

    story: list[Any] = [
        _p("Liste Base Vie / Hébergement", styles["title"]),
        _p(f"Périmètre : {title_scope} | Période : {period_str}", styles["subtitle"]),
    ]

    if not rows:
        story.append(
            _p("Aucune occupation de base vie à afficher sur cette période.", styles["empty"])
        )
        return _build_pdf_bytes(story, pagesize=A4, margin_mm=12.0)

    table_data: list[list[Any]] = [
        [
            _p("Date", styles["header"]),
            _p("Chambre", styles["header"]),
            _p("Agent", styles["header"]),
            _p("Équipe", styles["header"]),
            _p("Statut", styles["header"]),
        ]
    ]

    style = _base_listing_table_style(font_regular, font_bold, len(rows) + 1)
    for idx, row in enumerate(rows, start=1):
        d_val = _to_date(row["date"]).strftime("%d/%m/%Y")
        chambre = str(row.get("n_chambre") or "").strip() or "Non renseignée (Phase 6)"
        agent = str(
            row.get("agent")
            or f"{row.get('nom', '')} {row.get('prenom', '')}".strip()
        )
        equipe = str(row.get("equipe") or row.get("equipe_nom") or "-")
        statut = str(row.get("statut") or "Présence")
        table_data.append(
            [
                _p(d_val, styles["cell"]),
                _p(chambre, styles["cell"]),
                _p(agent, styles["cell_bold"]),
                _p(equipe, styles["cell"]),
                _p(statut, styles["cell_bold"] if "blanc" in statut.lower() else styles["cell"]),
            ]
        )
        if "blanc" in statut.lower():
            style.add("BACKGROUND", (0, idx), (-1, idx), _COLOR_HOLIDAY_BG)

    col_widths = [65, 125, 135, 100, 102]
    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(style)
    story.append(table)
    return _build_pdf_bytes(story, pagesize=A4, margin_mm=12.0)


def render_suivi_pdf(suivi_data: dict[str, Any]) -> bytes:
    """Génère le PDF A4 paysage du récapitulatif de suivi des heures."""
    font_regular, font_bold = register_pdf_fonts()
    styles = _make_styles(font_regular, font_bold)

    periode = suivi_data.get("periode") or {}
    start_date = _to_date(periode["start"])
    end_date = _to_date(periode["end"])
    period_str = _format_period(start_date, end_date, font_regular)

    story: list[Any] = [
        _p("Suivi des heures", styles["title"]),
        _p(f"Période : {period_str}", styles["subtitle"]),
    ]

    agents: list[dict[str, Any]] = list(suivi_data.get("agents") or [])
    if not agents:
        story.append(
            _p("Aucune donnée de suivi d'heures sur cette période.", styles["empty"])
        )
        return _build_pdf_bytes(story, pagesize=landscape(A4), margin_mm=10.0)

    num_hdr_style = ParagraphStyle(
        "PdfHeaderRight", parent=styles["header"], alignment=2
    )
    num_cell_style = ParagraphStyle(
        "PdfCellRight", parent=styles["cell"], alignment=2
    )
    num_bold_style = ParagraphStyle(
        "PdfCellBoldRight", parent=styles["cell_bold"], alignment=2
    )

    table_data: list[list[Any]] = [
        [
            _p("Agent", styles["header"]),
            _p("Matricule", styles["header"]),
            _p("Équipe", styles["header"]),
            _p("Travaillées (h)", num_hdr_style),
            _p("Repos (h)", num_hdr_style),
            _p("Astreintes (h)", num_hdr_style),
            _p("Total (h)", num_hdr_style),
            _p("Détail types", styles["header"]),
        ]
    ]

    for ag in agents:
        compteurs = ag.get("compteurs") or []
        detail_str = (
            ", ".join(
                f"{c['type_horaire_code']}: {float(c['heures']):.2f}h ({int(c.get('creneaux') or 0)} cr.)"
                for c in compteurs
            )
            or "-"
        )
        table_data.append(
            [
                _p(f"{ag.get('nom', '')} {ag.get('prenom', '')}".strip(), styles["cell_bold"]),
                _p(ag.get("matricule") or "-", styles["cell"]),
                _p(ag.get("equipe_nom") or "Sans équipe", styles["cell"]),
                _p(f"{float(ag.get('heures_travaillees') or 0.0):.2f}", num_cell_style),
                _p(f"{float(ag.get('heures_repos') or 0.0):.2f}", num_cell_style),
                _p(f"{float(ag.get('heures_astreinte') or 0.0):.2f}", num_cell_style),
                _p(f"{float(ag.get('total_heures') or 0.0):.2f}", num_bold_style),
                _p(detail_str, styles["cell"]),
            ]
        )

    totaux = suivi_data.get("totaux") or {}
    par_type = suivi_data.get("par_type_horaire") or []
    tot_detail = (
        ", ".join(
            f"{t['type_horaire_code']}: {float(t['heures']):.2f}h ({int(t.get('creneaux') or 0)} cr.)"
            for t in par_type
        )
        or "-"
    )
    tot_row_idx = len(table_data)
    table_data.append(
        [
            _p(f"Totaux ({int(totaux.get('nb_agents') or len(agents))} agents)", styles["cell_bold"]),
            _p("", styles["cell_bold"]),
            _p("", styles["cell_bold"]),
            _p(f"{float(totaux.get('heures_travaillees') or 0.0):.2f}", num_bold_style),
            _p(f"{float(totaux.get('heures_repos') or 0.0):.2f}", num_bold_style),
            _p(f"{float(totaux.get('heures_astreinte') or 0.0):.2f}", num_bold_style),
            _p(f"{float(totaux.get('total_heures') or 0.0):.2f}", num_bold_style),
            _p(tot_detail, styles["cell_bold"]),
        ]
    )

    style = _base_listing_table_style(font_regular, font_bold, tot_row_idx)
    style.add("BACKGROUND", (0, tot_row_idx), (-1, tot_row_idx), _COLOR_TOTAL_BG)
    style.add("FONTNAME", (0, tot_row_idx), (-1, tot_row_idx), font_bold)
    style.add("LINEABOVE", (0, tot_row_idx), (-1, tot_row_idx), 1.0, _COLOR_HEADER_BG)

    col_widths = [115, 65, 90, 65, 55, 65, 55, 275]
    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(style)
    story.append(table)
    return _build_pdf_bytes(story, pagesize=landscape(A4), margin_mm=10.0)
