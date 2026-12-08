"""The four-sheet star disk content interchange format."""

from io import BytesIO
from zipfile import ZipFile

from defusedxml.ElementTree import iterparse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .star_disk_content import SHEETS, issue

MAX_BYTES = 5 * 1024 * 1024
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FORMAT_VERSION = 1
FIELDS = {"id": "标识", "region": "区域", "name": "名称", "content": "内容",
          "template_version": "模板版本", "base_version": "基础内容版本"}
SCHEMAS = {"四象": ("id", "name", "content"), "星宿": ("id", "region", "name", "content"),
           "灯色": ("id", "name", "content"), "元信息": ("template_version", "base_version")}


def make_workbook(config, *, template=False):
    book = Workbook()
    book.remove(book.active)
    for title, fields in SCHEMAS.items():
        sheet = book.create_sheet(title)
        sheet.freeze_panes = "A2"
        for column, field in enumerate(fields, 1):
            cell = sheet.cell(1, column, FIELDS[field])
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="335467")
            sheet.column_dimensions[get_column_letter(column)].width = 65 if field == "content" else 20
        if title == "元信息":
            sheet.append([FORMAT_VERSION, config["version"]])
            continue
        for line, row in enumerate((r for r in config["rows"] if SHEETS[r["kind"]] == title), 2):
            for column, field in enumerate(fields, 1):
                cell = sheet.cell(line, column)
                cell.value = "" if template and field == "content" else row[field]
                cell.data_type = "s"
    out = BytesIO()
    book.save(out)
    book.close()
    return out.getvalue()


def _check_package(data):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("请上传 5 MB 以内的 .xlsx 文件")
    with ZipFile(BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 250 or sum(entry.file_size for entry in entries) > 20 * 1024 * 1024:
            raise ValueError("工作簿解压后过大，请使用星盘模板")
        for entry in entries:
            name = entry.filename.lower()
            if any(token in name for token in ("vbaproject", "externallinks/", "/embeddings/")) or name.endswith(".bin"):
                raise ValueError("请移除宏、外部链接及嵌入对象")
            if not name.endswith((".xml", ".rels")):
                continue
            with archive.open(entry) as stream:
                for count, (_, element) in enumerate(iterparse(stream, events=("end",), forbid_dtd=True), 1):
                    if count > 100000 or element.get("TargetMode", "").lower() == "external":
                        raise ValueError("工作簿结构过大或含外部链接")
                    if name.startswith("xl/worksheets/") and element.tag.endswith("}row"):
                        if int(element.get("r", "1")) > 1000:
                            raise ValueError("请移除第 1000 行以后的多余数据或格式")
                    element.clear()


def parse_workbook(data):
    try:
        _check_package(data)
        book = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("无法读取工作簿，请使用星盘 .xlsx 模板") from error
    rows, errors, metadata = [], [], []
    try:
        if set(book.sheetnames) != set(SCHEMAS):
            raise ValueError("工作簿须包含四象、星宿、灯色和元信息四张表")
        kinds = {sheet: kind for kind, sheet in SHEETS.items()}
        for title, fields in SCHEMAS.items():
            sheet = book[title]
            sheet.reset_dimensions()
            cells_iter = iter(sheet.iter_rows())
            headers = [cell.value for cell in next(cells_iter, ())]
            while headers and headers[-1] is None:
                headers.pop()
            expected = [FIELDS[f] for f in fields]
            if len(expected) != len(headers) or not all(h in headers for h in expected):
                errors.append(issue(title, 1, "表头", "列名缺失、重复或多余", "使用模板列名：" + "、".join(expected)))
                continue
            for line, cells in enumerate(cells_iter, 2):
                if not any(c.value is not None for c in cells):
                    continue
                if any(c.value is not None for c in cells[len(headers):]):
                    errors.append(issue(title, line, "表头", "数据超出模板列", "移除额外单元格"))
                record = {}
                for f in fields:
                    index = headers.index(FIELDS[f])
                    c = cells[index] if index < len(cells) else None
                    if c is not None and c.data_type in ("f", "e"):
                        errors.append(issue(title, line, FIELDS[f], "公式或 Excel 错误值不能导入", "粘贴为普通值"))
                    record[f] = c.value if c is not None else None
                if title == "元信息":
                    metadata.append(record)
                else:
                    rows.append(dict(kind=kinds[title], row=line, **record))
        version = None
        if (len(metadata) != 1 or type(metadata[0]["template_version"]) is not int
            or metadata[0]["template_version"] != FORMAT_VERSION
            or type(metadata[0]["base_version"]) is not int or metadata[0]["base_version"] < 1):
            errors.append(issue("元信息", 2, "模板版本", "模板或基础版本无效", "重新下载当前版本"))
        else:
            version = metadata[0]["base_version"]
        return version, rows, errors
    finally:
        book.close()
