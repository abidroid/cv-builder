"""Generate the eight sample CVs used by the tests, the notebook and the golden set.

Run ``uv run python -m evals.make_sample_cvs`` to recreate the files. Every
person, employer and contact detail is invented. Six files are hard to parse in
different ways: plain, two columns, tables, scanned, long, LinkedIn export. Two
have difficult content: a career switcher, and gaps with unclear dates.
"""

import io
import random
from pathlib import Path

import docx
import pymupdf
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    FrameBreak,
    PageTemplate,
    Paragraph,
    SimpleDocTemplate,
)

OUTPUT_DIR = Path(__file__).parent / "cases" / "path_b" / "files"
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 18 * mm

STYLES = {
    "#": ParagraphStyle("name", fontName="Helvetica-Bold", fontSize=18, leading=22),
    "##": ParagraphStyle(
        "heading", fontName="Helvetica-Bold", fontSize=12, leading=15, spaceBefore=8, spaceAfter=3
    ),
    "**": ParagraphStyle("role", fontName="Helvetica-Bold", fontSize=10, leading=13, spaceBefore=4),
    "-": ParagraphStyle(
        "bullet", fontName="Helvetica", fontSize=10, leading=13, leftIndent=10, bulletIndent=0
    ),
    "": ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=13),
}

PLAIN = """\
# Sana Mirza
Lahore, Pakistan | sana.mirza@example.com | +92 300 0000001
## Summary
Data analyst with four years of experience in retail reporting.
## Experience
** Data Analyst, Northwind Retail, Mar 2021 - Present
- Built weekly sales dashboards in Power BI for 12 stores.
- Wrote SQL queries that replaced a manual Excel report.
- Helped the finance team prepare the monthly stock review.
** Junior Analyst, Blue Harbor Foods, Jul 2019 - Feb 2021
- Cleaned supplier data in Excel and Python.
- Answered data requests from the purchasing team.
## Education
BSc Statistics, Riverside University, 2015 - 2019
## Skills
SQL, Power BI, Excel, Python (pandas)
## Languages
English, Urdu"""

TWO_COLUMN_HEADER = """\
# Bilal Hashmi
Backend developer with experience in Python web services and payment systems"""
TWO_COLUMN_LEFT = """\
## Contact
Karachi, Pakistan
bilal.hashmi@example.com
+92 300 0000002
## Skills
Python
FastAPI
PostgreSQL
Docker
Git
## Education
BS Computer Science
Lakeside Institute
2014 - 2018
## Languages
English
Urdu"""
TWO_COLUMN_RIGHT = """\
## Experience
** Backend Developer, Orchid Payments
Jan 2021 - Present
- Built REST APIs in FastAPI for card and wallet payments.
- Moved nightly settlement jobs from cron scripts to a queue.
- Reviewed code for a team of four developers.
** Software Engineer, Cedar Logistics
Aug 2018 - Dec 2020
- Maintained a Django application that tracks deliveries.
- Added automated tests to the order module.
## Projects
** Expense tracker
- Personal project written in Python with a PostgreSQL database."""

SCANNED = """\
# Farah Siddiqui
Islamabad, Pakistan | farah.siddiqui@example.com | +92 300 0000004
## Profile
HR officer with experience in recruitment and staff records.
## Work History
** HR Officer, Maple Textiles, Feb 2020 - Present
- Schedules interviews and keeps records for 250 employees.
- Prepares the monthly payroll sheet in Excel.
** HR Assistant, Summit Clinics, Jun 2017 - Jan 2020
- Filed contracts and updated leave records.
## Education
BBA Human Resources, Hillview College, 2013 - 2017
## Skills
Recruitment, Payroll, Excel, Record keeping"""

LINKEDIN_LEFT = """\
## Contact
hina.qureshi@example.com
www.linkedin.com/in/hina-qureshi-example (LinkedIn)
## Top Skills
Content Strategy
SEO
Copywriting
## Languages
English (Professional Working)
Urdu (Native or Bilingual)
## Certifications
Digital Marketing Basics"""
LINKEDIN_RIGHT = """\
# Hina Qureshi
Content Marketing Specialist at Juniper Media
Lahore, Punjab, Pakistan
## Summary
I plan and write content for software companies.
## Experience
** Juniper Media
Content Marketing Specialist
April 2022 - Present (2 years 9 months)
- Plan the blog calendar and write two articles a week.
- Work with designers on email campaigns.
** Pine Street Agency
Copywriter
June 2020 - March 2022 (1 year 10 months)
- Wrote website copy for small business clients.
## Education
Garden City University
Bachelor of Arts, English Literature (2016 - 2020)"""

CAREER_SWITCHER = """\
# Adeel Raza
Multan, Pakistan | adeel.raza@example.com | +92 300 0000006
## Profile
Mathematics teacher moving into data analysis.
## Experience
** Mathematics Teacher, Greenfield High School, Aug 2017 - Present
- Teach algebra and statistics to classes of 35 students.
- Track exam results for 210 students in Excel and present them to parents and the principal.
- Wrote a Python script that turns exam results into charts for each class.
** Private Tutor, Self-employed, 2015 - 2017
- Taught mathematics to secondary school students.
## Projects
** City bus delays
- Analysed open data on bus delays with pandas and wrote a short report.
## Education
BSc Mathematics, Southern Plains University, 2011 - 2015
## Certifications
Introduction to SQL, Open Course Academy, 2024
## Skills
Excel, Python, pandas, Statistics, Presenting"""

UNCLEAR_DATES = """\
# Nadia Karim
Faisalabad, Pakistan | nadia.karim@example.com | +92 300 0000007
## Work Experience
** Accounts Officer, Birchwood Foods, 2022 onwards
- Records supplier invoices in QuickBooks.
- Prepares the monthly bank reconciliation.
** Accounts Assistant, Stonebridge Traders, 2015 - 17
- Filed invoices and receipts.
- Helped with the yearly stock count.
** Cashier, Corner Lane Bakery
- Handled cash and daily closing.
## Education
BCom, Eastgate College, 2014
## Skills
QuickBooks, Excel, Bank reconciliation, Invoicing"""


def flowables(text: str) -> list[Flowable]:
    """Turn the small markup above into ReportLab paragraphs.

    Args:
        text: Lines starting with ``#``, ``##``, ``**``, ``-`` or nothing.

    Returns:
        One paragraph per line.
    """
    result: list[Flowable] = []
    for line in text.splitlines():
        marker, _, rest = line.partition(" ")
        if marker not in STYLES:
            marker, rest = "", line
        bullet = "\u2022" if marker == "-" else None
        result.append(Paragraph(rest, STYLES[marker], bulletText=bullet))
    return result


def one_column_pdf(text: str) -> bytes:
    """Lay out a plain, single-column CV; long text continues on new pages."""
    buffer = io.BytesIO()
    # invariant=1 leaves out the creation time, so re-running gives the same file.
    document = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, invariant=1
    )
    document.build(flowables(text))
    return buffer.getvalue()


def sidebar_pdf(header: str, left: str, right: str) -> bytes:
    """Lay out a narrow left column and a wide right column under a header."""
    left_width = 55 * mm
    right_x = MARGIN + left_width + 6 * mm
    header_height = 28 * mm if header else 0
    body_height = PAGE_HEIGHT - 2 * MARGIN - header_height
    frames = [
        Frame(MARGIN, MARGIN, left_width, body_height, id="left"),
        Frame(right_x, MARGIN, PAGE_WIDTH - MARGIN - right_x, body_height, id="right"),
    ]
    story = [*flowables(left), FrameBreak(), *flowables(right)]
    if header:
        top = Frame(MARGIN, MARGIN + body_height, PAGE_WIDTH - 2 * MARGIN, header_height, id="top")
        frames.insert(0, top)
        story = [*flowables(header), FrameBreak(), *story]
    buffer = io.BytesIO()
    document = BaseDocTemplate(buffer, pagesize=A4, invariant=1)
    document.addPageTemplates(PageTemplate(frames=frames))
    document.build(story)
    return buffer.getvalue()


def table_docx() -> bytes:
    """Build a Word CV whose work history and skills live inside tables."""
    document = docx.Document()
    document.sections[0].header.paragraphs[0].text = "omar.farooqi@example.com | +92 300 0000003"
    document.add_heading("Omar Farooqi", level=0)
    document.add_paragraph("Civil engineer working on road and drainage projects.")

    document.add_heading("Experience", level=1)
    rows = [
        ("Dates", "Position", "Employer"),
        ("May 2019 - Present", "Site Engineer", "Granite Road Works"),
        ("Jul 2017 - Apr 2019", "Trainee Engineer", "Delta Survey Group"),
    ]
    table = document.add_table(rows=0, cols=3, style="Table Grid")
    for row in rows:
        for cell, value in zip(table.add_row().cells, row, strict=True):
            cell.text = value
    document.add_paragraph("Supervised daily work on a 14 km road section.", style="List Bullet")
    document.add_paragraph("Prepared quantity sheets in AutoCAD and Excel.", style="List Bullet")

    # A layout table: several lines per cell, read cell by cell.
    layout = document.add_table(rows=1, cols=2)
    for cell, lines in zip(
        layout.rows[0].cells,
        [
            ("Skills", "AutoCAD", "Quantity surveying", "Excel"),
            ("Education", "BSc Civil Engineering", "Northern Technical University", "2013 - 2017"),
        ],
        strict=True,
    ):
        cell.text = lines[0]
        for line in lines[1:]:
            cell.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def scanned_pdf(text: str) -> bytes:
    """Make a PDF that is only a slightly crooked grey picture of a page."""
    with pymupdf.open(stream=one_column_pdf(text), filetype="pdf") as source:
        pixmap = source[0].get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
    picture = Image.frombytes("L", (pixmap.width, pixmap.height), pixmap.samples)
    # Scanners rarely pull the paper in perfectly straight.
    picture = picture.rotate(0.7, fillcolor=255, resample=Image.Resampling.BICUBIC)
    jpeg = io.BytesIO()
    picture.save(jpeg, format="JPEG", quality=70)
    with pymupdf.open() as scan:
        page = scan.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
        page.insert_image(page.rect, stream=jpeg.getvalue())
        return scan.tobytes(no_new_id=True)


def long_cv_text() -> str:
    """Write a CV long enough for six pages (edge case: must become two)."""
    rng = random.Random(35)  # fixed seed: the same CV every time
    employers = [
        "Falcon Telecom", "Harbour Bank", "Willow Insurance", "Crescent Airlines",
        "Meadow Energy", "Ivory Software", "Copperfield Motors", "Lantern Hospitals",
        "Quartz Cement", "Saffron Hotels", "Tulip Pharma", "Anchor Shipping",
    ]  # fmt: skip
    titles = ["Senior Project Manager", "Project Manager", "Project Coordinator", "Project Officer"]
    verbs = ["Planned", "Coordinated", "Documented", "Reviewed", "Tracked", "Presented"]
    objects = [
        "the rollout of a billing system", "a data centre move", "the staff training programme",
        "vendor contracts for network equipment", "the monthly risk register",
        "a customer portal upgrade", "the office relocation plan", "an audit of project records",
        "the testing schedule for a mobile app", "a procurement process for laptops",
    ]  # fmt: skip
    details = [
        "with the operations and finance teams, including weekly status meetings",
        "together with an external supplier and the internal support desk",
        "and reported progress to the steering committee every two weeks",
        "using Microsoft Project and Jira to follow tasks and open issues",
        "and collected feedback from department heads after each phase",
    ]
    lines = [
        "# Kamran Sheikh",
        "Rawalpindi, Pakistan | kamran.sheikh@example.com | +92 300 0000005",
        "## Summary",
        "Project manager with 24 years of experience in telecom, banking and transport.",
        "## Experience",
    ]
    for index, employer in enumerate(employers):
        end = "Present" if index == 0 else str(2024 - 2 * index + 1)
        lines.append(f"** {titles[index // 3]}, {employer}, {2024 - 2 * index - 1} - {end}")
        tasks = rng.sample([(v, o) for v in verbs for o in objects], 14)
        lines += [f"- {verb} {task} {rng.choice(details)}." for verb, task in tasks]
    lines += [
        "## Education",
        "MBA, Westbridge University, 1999 - 2001",
        "BCom, Westbridge University, 1996 - 1999",
        "## Certifications",
        "Project Management Professional (PMP), 2008",
        "## Skills",
        "Microsoft Project, Jira, Risk management, Budgeting, Procurement",
    ]
    return "\n".join(lines)


def main() -> None:
    """Write all eight files."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    files = {
        "plain.pdf": one_column_pdf(PLAIN),
        "two_column.pdf": sidebar_pdf(TWO_COLUMN_HEADER, TWO_COLUMN_LEFT, TWO_COLUMN_RIGHT),
        "table.docx": table_docx(),
        "scanned.pdf": scanned_pdf(SCANNED),
        "long_six_pages.pdf": one_column_pdf(long_cv_text()),
        "linkedin_export.pdf": sidebar_pdf("", LINKEDIN_LEFT, LINKEDIN_RIGHT),
        "career_switcher.pdf": one_column_pdf(CAREER_SWITCHER),
        "unclear_dates.pdf": one_column_pdf(UNCLEAR_DATES),
    }
    for name, content in files.items():
        (OUTPUT_DIR / name).write_bytes(content)
        print(f"{name}: {len(content) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
