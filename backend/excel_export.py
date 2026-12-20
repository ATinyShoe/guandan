"""Export rankings and pairings as a two-sheet XLSX workbook."""

from __future__ import annotations

import io
import re
import zipfile
from xml.sax.saxutils import escape

from backend.tournament import score_match, standings


def column_name(number: int) -> str:
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def xlsx_cell(ref: str, value: object, style: int) -> str:
    if value is None:
        return f'<c r="{ref}" s="{style}"/>'
    if isinstance(value, (int, float)):
        return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'
    text = escape(re.sub(r"[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]", "", str(value)))
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def worksheet_xml(rows: list[tuple[float, list[tuple[object, int]]]], widths: list[float], merge_to: str, filter_to: str) -> str:
    body = []
    for row_number, (height, cells) in enumerate(rows, 1):
        values = "".join(xlsx_cell(f"{column_name(index)}{row_number}", value, style) for index, (value, style) in enumerate(cells, 1))
        body.append(f'<row r="{row_number}" ht="{height}" customHeight="1">{values}</row>')
    columns = "".join(f'<col min="{index}" max="{index}" width="{width}" customWidth="1"/>' for index, width in enumerate(widths, 1))
    return f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>
  <dimension ref="A1:{merge_to}{len(rows)}"/>
  <sheetViews><sheetView showGridLines="0" workbookViewId="0"><pane ySplit="2" topLeftCell="A3" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>
  <sheetFormatPr defaultRowHeight="22"/><cols>{columns}</cols><sheetData>{''.join(body)}</sheetData>
  <autoFilter ref="A2:{filter_to}{len(rows)}"/><mergeCells count="1"><mergeCell ref="A1:{merge_to}1"/></mergeCells>
  <pageMargins left="0.25" right="0.25" top="0.5" bottom="0.5" header="0.2" footer="0.2"/>
  <pageSetup orientation="landscape" fitToWidth="1" fitToHeight="0" paperSize="9"/>
</worksheet>'''


def round_points(round_: dict, team_id: int) -> float | None:
    if round_["bye"] == team_id:
        return 1.5
    for match in round_["matches"]:
        if team_id not in {match["home"], match["away"]} or match["result"] is None:
            continue
        home, away = score_match(match["result"], match["delta"])
        return home[0] if match["home"] == team_id else away[0]
    return None


def result_label(match: dict, teams: dict[int, dict]) -> str:
    if match["result"] is None:
        return "待录入"
    if match["result"] == "draw":
        return "平局 13:13"
    winner_id = match["home"] if match["result"] == "home" else match["away"]
    return f'{teams[winner_id]["name"]} 胜（级差 {match["delta"]}）'


def export_xlsx(state: dict) -> bytes:
    tournament = state["tournament"]
    ranked = standings(state)
    teams = {team["id"]: team for team in tournament["teams"]}
    round_headers = [f'{round_["number"]}轮' for round_ in tournament["rounds"]]
    score_headers = ["队号", "队伍", "队员", "名次", "场分", "级差分", *round_headers, "胜", "平", "负", "对手分"]
    score_rows: list[tuple[float, list[tuple[object, int]]]] = [
        (34, [(f'{tournament["name"]} · 成绩表', 1)] + [(None, 1)] * (len(score_headers) - 1)),
        (26, [(header, 2) for header in score_headers]),
    ]
    for row_index, item in enumerate(ranked):
        base_style = 3 if row_index % 2 == 0 else 6
        left_style = 4 if row_index % 2 == 0 else 7
        rank_style = 5 if item["rank"] <= 3 else base_style
        values = [
            (item["id"], base_style),
            (item["name"], left_style),
            (item["players"] or "—", left_style),
            (item["rank"], rank_style),
            (item["match_points"], rank_style),
            (item["level_points"], base_style),
            *[(round_points(round_, item["id"]), base_style) for round_ in tournament["rounds"]],
            (item["wins"], base_style),
            (item["draws"], base_style),
            (item["losses"], base_style),
            (item["opponent_points"], base_style),
        ]
        score_rows.append((25, values))

    pairing_headers = ["轮次", "桌号", "主队", "主队队员", "客队", "客队队员", "比赛结果", "级差"]
    pairing_rows: list[tuple[float, list[tuple[object, int]]]] = [
        (34, [(f'{tournament["name"]} · 对阵汇总', 1)] + [(None, 1)] * 7),
        (26, [(header, 2) for header in pairing_headers]),
    ]
    row_index = 0
    for round_ in tournament["rounds"]:
        for match in round_["matches"]:
            base_style = 3 if row_index % 2 == 0 else 6
            left_style = 4 if row_index % 2 == 0 else 7
            pairing_rows.append(
                (25, [
                    (f'第 {round_["number"]} 轮', base_style), (match["table"], base_style),
                    (teams[match["home"]]["name"], left_style), (teams[match["home"]]["players"] or "—", left_style),
                    (teams[match["away"]]["name"], left_style), (teams[match["away"]]["players"] or "—", left_style),
                    (result_label(match, teams), left_style), (match["delta"], base_style),
                ])
            )
            row_index += 1
        if round_["bye"] is not None:
            team = teams[round_["bye"]]
            pairing_rows.append((25, [(f'第 {round_["number"]} 轮', 8), ("—", 8), (team["name"], 9), (team["players"] or "—", 9), ("轮空", 8), ("—", 8), ("1.5 场分 / 17 级差分", 9), (17, 8)]))

    styles = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="5"><font><sz val="11"/><name val="Microsoft YaHei"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="20"/><name val="Microsoft YaHei"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="12"/><name val="Microsoft YaHei"/></font><font><color rgb="FFFFFFFF"/><sz val="11"/><name val="Microsoft YaHei"/></font><font><b/><color rgb="FFFFD166"/><sz val="12"/><name val="Microsoft YaHei"/></font></fonts>
  <fills count="7"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF151270"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FF2F26A6"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FF0B0754"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FF211A89"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FF6A4C12"/><bgColor indexed="64"/></patternFill></fill></fills>
  <borders count="2"><border/><border><left style="thin"><color rgb="FF6975FF"/></left><right style="thin"><color rgb="FF6975FF"/></right><top style="thin"><color rgb="FF6975FF"/></top><bottom style="thin"><color rgb="FF6975FF"/></bottom><diagonal/></border></borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="10"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/><xf numFmtId="0" fontId="1" fillId="4" borderId="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf><xf numFmtId="0" fontId="2" fillId="3" borderId="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf><xf numFmtId="0" fontId="3" fillId="2" borderId="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf><xf numFmtId="0" fontId="3" fillId="2" borderId="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf><xf numFmtId="0" fontId="4" fillId="2" borderId="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf><xf numFmtId="0" fontId="3" fillId="5" borderId="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf><xf numFmtId="0" fontId="3" fillId="5" borderId="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf><xf numFmtId="0" fontId="4" fillId="6" borderId="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf><xf numFmtId="0" fontId="4" fillId="6" borderId="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf></cellXfs>
  <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>'''
    score_last = column_name(len(score_headers))
    pairing_last = column_name(len(pairing_headers))
    files = {
        "[Content_Types].xml": '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>''',
        "_rels/.rels": '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>''',
        "xl/workbook.xml": '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><bookViews><workbookView/></bookViews><sheets><sheet name="成绩排名" sheetId="1" r:id="rId1"/><sheet name="对阵汇总" sheetId="2" r:id="rId2"/></sheets><calcPr calcId="0"/></workbook>''',
        "xl/_rels/workbook.xml.rels": '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/><Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>''',
        "xl/styles.xml": styles,
        "xl/worksheets/sheet1.xml": worksheet_xml(score_rows, [8, 18, 24, 9, 10, 11, *([9] * len(round_headers)), 8, 8, 8, 11], score_last, score_last),
        "xl/worksheets/sheet2.xml": worksheet_xml(pairing_rows, [12, 8, 18, 24, 18, 24, 26, 10], pairing_last, pairing_last),
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return output.getvalue()
