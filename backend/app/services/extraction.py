from io import BytesIO
import os
from pathlib import Path
from shutil import which
import pymupdf
from PIL import Image
import pytesseract
from docx import Document
from app.core.config import settings


def tesseract_executable() -> str | None:
    """Find Tesseract on PATH and support an explicit/standard Windows install path."""
    configured = settings.tesseract_cmd
    executable = (configured if configured and Path(configured).is_file() else which(configured) if configured else None)
    executable = executable or which("tesseract")
    if not executable and os.name == "nt":
        candidate = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        if candidate.is_file():
            folder = str(candidate.parent)
            path_entries = os.environ.get("PATH", "").split(os.pathsep)
            if not any(os.path.normcase(entry) == os.path.normcase(folder) for entry in path_entries):
                os.environ["PATH"] = os.pathsep.join([folder, *filter(None, path_entries)])
            executable = which("tesseract") or str(candidate)
    if executable:
        pytesseract.pytesseract.tesseract_cmd = executable
    return executable


def tesseract_available() -> bool:
    return tesseract_executable() is not None


tesseract_executable()


def extract_pdf_text(contents: bytes) -> str:
    with pymupdf.open(stream=BytesIO(contents), filetype="pdf") as document:
        pages = list(document)[:20]
        text = "\n".join(page.get_text() for page in pages).strip()
        if len(text) >= 20:
            return text
        if not tesseract_available():
            return text
        scanned = []
        for page in pages[:5]:
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False)
            if pixmap.width * pixmap.height > 24_000_000:
                continue
            image = Image.open(BytesIO(pixmap.tobytes("png")))
            try:
                scanned.append(pytesseract.image_to_string(image, timeout=10).strip())
            except pytesseract.pytesseract.TesseractNotFoundError:
                break
        return (text + "\n" + "\n".join(value for value in scanned if value)).strip()


def extract_image_text(contents: bytes) -> str:
    with Image.open(BytesIO(contents)) as image:
        image.verify()
    with Image.open(BytesIO(contents)) as image:
        if image.width * image.height > 40_000_000:
            raise ValueError("Image resolution exceeds the OCR safety limit")
        if not tesseract_available():
            raise pytesseract.pytesseract.TesseractNotFoundError()
        return pytesseract.image_to_string(image, timeout=10).strip()


def extract_docx_text(contents: bytes) -> str:
    import zipfile
    with zipfile.ZipFile(BytesIO(contents)) as archive:
        entries = archive.infolist()
        if len(entries) > 200 or sum(item.file_size for item in entries) > 30_000_000:
            raise ValueError("Document expands beyond the safe extraction limit")
        if "word/document.xml" not in archive.namelist():
            raise ValueError("The DOCX document is missing its content file")
    document = Document(BytesIO(contents))
    parts = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        for row in table.rows:
            values = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if values:
                parts.append(" | ".join(values))
    return "\n".join(parts).strip()
