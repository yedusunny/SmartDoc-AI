"""Generates labelled sample contracts (some scanned) so evaluation works out of the box."""
import textwrap
from datetime import date
from pathlib import Path

from .config import settings

SPECS = [
    dict(title="Software License Agreement", a="Northwind Analytics Inc.", b="Contoso Retail LLC",
         agree=date(2024, 3, 1), eff=date(2024, 3, 15), exp=date(2027, 3, 14), renew=12, notice=60,
         cap=500000, noncomp=True, excl=False, law="Delaware"),
    dict(title="Master Services Agreement", a="Helios Cloud Corp.", b="Fabrikam Logistics Ltd.",
         agree=date(2023, 11, 8), eff=date(2023, 12, 1), exp=date(2026, 11, 30), renew=24, notice=90,
         cap=1250000, noncomp=False, excl=True, law="New York"),
    dict(title="Distribution Agreement", a="Brightwave Foods Inc.", b="Alpine Markets LLC",
         agree=date(2022, 6, 20), eff=date(2022, 7, 1), exp=date(2025, 6, 30), renew=None, notice=30,
         cap=None, noncomp=False, excl=True, law="California"),
    dict(title="Consulting Services Agreement", a="Quantum Advisory Group", b="Redwood Biotech Inc.",
         agree=date(2025, 1, 10), eff=date(2025, 2, 1), exp=date(2026, 1, 31), renew=6, notice=45,
         cap=250000, noncomp=True, excl=False, law="Texas"),
    dict(title="Reseller Agreement", a="Vertex Devices Corp.", b="Lumen Partners LLC",
         agree=date(2024, 9, 2), eff=date(2024, 9, 16), exp=date(2026, 9, 15), renew=12, notice=120,
         cap=None, noncomp=False, excl=False, law="Washington"),
]


def _fmt(d: date) -> str:
    return d.strftime("%B %d, %Y").replace(" 0", " ")


def contract_text(s: dict) -> str:
    lines = [s["title"], "",
             f'This {s["title"]} (the "Agreement") is made as of {_fmt(s["agree"])} by and between {s["a"]}, '
             f'a Delaware corporation ("Provider"), and {s["b"]}, a Nevada limited liability company ("Customer").',
             "", f'This Agreement shall become effective on {_fmt(s["eff"])} (the "Effective Date").', "",
             f'1. Term. The initial term shall commence on the Effective Date and expire on {_fmt(s["exp"])}.']
    if s["renew"]:
        lines[-1] += (f' Thereafter this Agreement shall automatically renew for successive periods of {s["renew"]} months '
                      f'unless either party gives written notice of non-renewal at least {s["notice"]} days prior to the end of the then-current term.')
    else:
        lines[-1] += f' Either party may terminate on at least {s["notice"]} days written notice.'
    lines += ["", "2. Fees. Customer shall pay the fees set out in each order form within thirty days of invoice."]
    if s["cap"]:
        lines += ["", f'3. Limitation of Liability. In no event shall either party\'s aggregate liability under this Agreement exceed ${s["cap"]:,}.']
    if s["noncomp"]:
        lines += ["", "4. Restrictive Covenant. During the term and for one year thereafter, Customer shall not compete with Provider in the supply of comparable services."]
    if s["excl"]:
        lines += ["", "5. Exclusivity. Provider shall be the exclusive supplier of the Services to Customer in the Territory."]
    lines += ["", f'6. Governing Law. This Agreement shall be governed by the laws of the State of {s["law"]}.',
              "", "IN WITNESS WHEREOF, the parties have executed this Agreement."]
    return "\n".join(lines)


def ground_truth(s: dict) -> dict:
    return {"title": s["title"], "parties": [s["a"], s["b"]], "agreement_date": s["agree"].isoformat(),
            "effective_date": s["eff"].isoformat(), "expiration_date": s["exp"].isoformat(),
            "renewal_term_months": s["renew"], "governing_law": s["law"], "notice_period_days": s["notice"],
            "liability_cap_usd": s["cap"], "non_compete": True if s["noncomp"] else None,
            "exclusivity": True if s["excl"] else None}


def _write_text_pdf(text: str, path: Path) -> None:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=letter)
    y = 740
    c.setFont("Helvetica", 11)
    for para in text.split("\n"):
        for ln in (textwrap.wrap(para, 92) or [""]):
            if y < 60:
                c.showPage(); c.setFont("Helvetica", 11); y = 740
            c.drawString(60, y, ln); y -= 15
    c.save()


def _write_scanned_pdf(text: str, path: Path) -> None:
    """Image-only PDF: forces the OCR path."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    img = Image.new("RGB", (1700, 2200), "white")
    d = ImageDraw.Draw(img)
    y = 140
    for para in text.split("\n"):
        for ln in (textwrap.wrap(para, 85) or [""]):
            d.text((120, y), ln, fill="black", font=font); y += 34
    img.save(path, "PDF", resolution=200)


def generate(out_dir: Path | None = None) -> list[tuple[Path, dict]]:
    out_dir = out_dir or settings.upload_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    result = []
    for i, s in enumerate(SPECS, 1):
        scanned = i == 3  # one scanned contract
        name = f"demo_{i}_{s['title'].replace(' ', '_')}{'_scanned' if scanned else ''}.pdf"
        path = out_dir / name
        (_write_scanned_pdf if scanned else _write_text_pdf)(contract_text(s), path)
        result.append((path, ground_truth(s)))
    return result
