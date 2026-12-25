"""Turn uploaded files into clean text, in memory (nothing is written to disk).

extract.py is the entry point. It calls validate.py (size, type, magic bytes),
then pdf.py (PyMuPDF, column-aware), docx.py (paragraphs + tables) or text.py
(TXT/MD), and vision.py (Claude Haiku) for scanned pages. jd_source.py reads a
job description from text, a file or a URL.
"""
