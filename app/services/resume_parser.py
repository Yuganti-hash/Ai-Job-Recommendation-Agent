"""PDF resume text extraction service using PyMuPDF.

This module intentionally does not perform OCR and never logs extracted text
or personal candidate details.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import pymupdf

logger = logging.getLogger(__name__)

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HORIZONTAL_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_HAS_ALNUM_RE = re.compile(r"[A-Za-z0-9]")


class ResumeParsingError(Exception):
    """Base error raised when a resume PDF cannot be parsed for text."""


class InvalidPDFError(ResumeParsingError):
    """Raised when uploaded bytes are empty, not a valid PDF, encrypted, or corrupted."""


class ScannedPDFError(ResumeParsingError):
    """Raised when a PDF appears to be scanned/image-only with no extractable text."""


@dataclass(frozen=True)
class ParsedResume:
    """Result of extracting and normalizing text from a PDF resume."""

    text: str
    page_count: int


def is_pdf_signature(file_bytes: bytes) -> bool:
    """Verify the PDF magic header (`%PDF-`) appears within the first 1024 bytes."""
    if not file_bytes:
        return False
    return b"%PDF-" in file_bytes[:1024]


def normalize_whitespace(text: str) -> str:
    """Normalize line endings, control characters, spaces, and excessive blank lines."""
    if not text:
        return ""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _CONTROL_CHARS_RE.sub("", cleaned)

    normalized_lines = [
        _HORIZONTAL_SPACE_RE.sub(" ", line).strip()
        for line in cleaned.split("\n")
    ]
    joined = "\n".join(normalized_lines)
    joined = _MULTI_NEWLINE_RE.sub("\n\n", joined)
    return joined.strip()


def extract_text_from_pdf(file_bytes: bytes) -> ParsedResume:
    """Extract readable normalized text from a PDF byte stream using PyMuPDF.

    Handles multi-page PDFs cleanly and rejects empty, corrupted, encrypted,
    scanned/image-only, or textless PDFs with clear error messages.
    """
    if not file_bytes:
        raise InvalidPDFError("The uploaded PDF file is empty.")

    if not is_pdf_signature(file_bytes):
        raise InvalidPDFError(
            "The uploaded file is not a valid PDF document."
        )

    try:
        doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        logger.warning("PyMuPDF failed to open uploaded PDF (%s).", type(exc).__name__)
        raise InvalidPDFError(
            "The uploaded PDF file is corrupted or unreadable."
        ) from exc

    try:
        if doc.is_encrypted:
            raise InvalidPDFError(
                "Password-protected PDF resumes are not supported. "
                "Please upload an unlocked PDF."
            )

        page_count = doc.page_count
        if page_count == 0:
            raise InvalidPDFError("The uploaded PDF contains no pages.")

        page_texts: list[str] = []
        contains_images = False

        for page in doc:
            if page.get_images(full=False):
                contains_images = True
            page_text = page.get_text("text") or ""
            normalized_page = normalize_whitespace(page_text)
            if normalized_page:
                page_texts.append(normalized_page)

        combined_text = normalize_whitespace("\n\n".join(page_texts))

        if not combined_text or not _HAS_ALNUM_RE.search(combined_text):
            if contains_images:
                raise ScannedPDFError(
                    "This PDF appears to be scanned or image-based. "
                    "Text extraction without OCR is not supported in this version. "
                    "Please upload a text-based PDF resume."
                )
            raise ResumeParsingError(
                "No extractable text was found in the uploaded PDF resume."
            )

        logger.debug(
            "Extracted text from PDF resume (pages=%d, chars=%d).",
            page_count,
            len(combined_text),
        )
        return ParsedResume(text=combined_text, page_count=page_count)
    except ResumeParsingError:
        raise
    except Exception as exc:
        logger.warning("Unexpected PDF extraction error (%s).", type(exc).__name__)
        raise InvalidPDFError(
            "Failed to read content from the uploaded PDF file."
        ) from exc
    finally:
        doc.close()
