"""PDF/image text extraction with OCR fallback for scanned pages."""
from pathlib import Path

from .config import settings

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


def _ocr_image(img) -> str:
    import pytesseract
    return pytesseract.image_to_string(img)


def _ocr_pdf_page(path: str, page_no: int) -> str:
    from pdf2image import convert_from_path
    imgs = convert_from_path(path, dpi=200, first_page=page_no + 1, last_page=page_no + 1)
    return _ocr_image(imgs[0]) if imgs else ""


def _native_text(path: str) -> list[str]:
    try:
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            return [(p.extract_text() or "") for p in pdf.pages]
    except Exception:
        from pypdf import PdfReader
        return [(p.extract_text() or "") for p in PdfReader(path).pages]


def parse_document(path: str) -> dict:
    """Returns {text, page_count, used_ocr, ocr_pages}."""
    p = Path(path)
    if p.suffix.lower() in IMAGE_EXT:
        from PIL import Image
        return {"text": _ocr_image(Image.open(p)), "page_count": 1, "used_ocr": True, "ocr_pages": [1]}

    pages = _native_text(path)
    ocr_pages: list[int] = []
    for i, t in enumerate(pages):
        if len(t.strip()) < settings.ocr_min_chars and len(ocr_pages) < settings.max_ocr_pages:
            try:
                text = _ocr_pdf_page(path, i)
            except Exception:
                continue
            if len(text.strip()) > len(t.strip()):
                pages[i] = text
                ocr_pages.append(i + 1)
    return {"text": "\n\n".join(pages).strip(), "page_count": len(pages),
            "used_ocr": bool(ocr_pages), "ocr_pages": ocr_pages}
