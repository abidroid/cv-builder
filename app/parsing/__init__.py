"""Turn uploaded files into clean text, in memory (nothing is written to disk).

Planned: validate.py (type, size, magic bytes), pdf.py (PyMuPDF, column-aware),
docx.py (paragraphs + tables), text.py (TXT/MD), vision.py (scanned pages ->
Claude Haiku, one page at a time), jd_source.py (JD as text, file or URL).
"""
