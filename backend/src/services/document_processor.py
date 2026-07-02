"""
CounselBridge AI — Document Processing Service

Handles parsing, chunking, metadata extraction, and document type detection
for legal documents. Supports PDF, DOCX, TXT, and common image formats.

All processing is done locally — no document content is sent to external APIs.
"""

from __future__ import annotations

import hashlib
import logging
import mimetypes
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ── Data classes ───────────────────────────────────────────────────────────


@dataclass
class DocumentChunk:
    """A single chunk of a document with metadata."""

    text: str
    chunk_index: int
    start_char: int
    end_char: int
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DocumentMetadata:
    """Extracted metadata from a legal document."""

    title: Optional[str] = None
    document_type: Optional[str] = None
    author: Optional[str] = None
    date_created: Optional[str] = None
    date_modified: Optional[str] = None
    parties: List[str] = field(default_factory=list)
    governing_law: Optional[str] = None
    jurisdiction: Optional[str] = None
    confidentiality_level: Optional[str] = None
    page_count: Optional[int] = None
    word_count: Optional[int] = None
    file_hash: Optional[str] = None
    file_size_bytes: Optional[int] = None
    mime_type: Optional[str] = None
    custom_fields: Dict[str, Any] = field(default_factory=dict)


# ── Document Type Detection Patterns ───────────────────────────────────────

_DOCUMENT_TYPE_PATTERNS: List[Tuple[str, List[str]]] = [
    (
        "contract",
        [
            r"\bAGREEMENT\b",
            r"\bTHIS AGREEMENT\b",
            r"\bPARTIES\b",
            r"\bTERMS AND CONDITIONS\b",
            r"\bCONSIDERATION\b",
            r"\bIN WITNESS WHEREOF\b",
            r"\bexecuted as of\b",
            r"\beffective date\b",
        ],
    ),
    (
        "nda",
        [
            r"\bNON-DISCLOSURE AGREEMENT\b",
            r"\bCONFIDENTIALITY AGREEMENT\b",
            r"\bCONFIDENTIAL INFORMATION\b",
            r"\bNON-?DISCLOSURE\b",
            r"\bproprietary information\b",
        ],
    ),
    (
        "sla",
        [
            r"\bSERVICE LEVEL AGREEMENT\b",
            r"\bSERVICE LEVEL\b",
            r"\bUPTIME\b",
            r"\bAVAILABILITY\b",
            r"\bRESPONSE TIME\b",
            r"\bMTTR\b",
            r"\bMTBF\b",
        ],
    ),
    (
        "mou",
        [
            r"\bMEMORANDUM OF UNDERSTANDING\b",
            r"\bMOU\b",
            r"\bLETTER OF INTENT\b",
            r"\bINTENT TO\b",
        ],
    ),
    (
        "employment",
        [
            r"\bEMPLOYMENT AGREEMENT\b",
            r"\bOFFER LETTER\b",
            r"\bEMPLOYMENT CONTRACT\b",
            r"\bPOSITION\b.*\bSALARY\b",
            r"\bAT-?WILL EMPLOYMENT\b",
        ],
    ),
    (
        "policy",
        [
            r"\bPOLICY\b",
            r"\bPROCEDURE\b",
            r"\bGUIDELINES\b",
            r"\bCOMPLIANCE\b",
            r"\bCODE OF CONDUCT\b",
            r"\bEMPLOYEE HANDBOOK\b",
        ],
    ),
    (
        "litigation",
        [
            r"\bCOMPLAINT\b",
            r"\bMOTION\b",
            r"\bBRIEF\b",
            r"\bPLAINTIFF\b",
            r"\bDEFENDANT\b",
            r"\bCOURT\b",
            r"\bDOCKET\b",
            r"\bCAUSE OF ACTION\b",
        ],
    ),
    (
        "regulatory",
        [
            r"\bREGULATION\b",
            r"\bSEC FILING\b",
            r"\b10-?K\b",
            r"\b10-?Q\b",
            r"\b8-?K\b",
            r"\bGDPR\b",
            r"\bCCPA\b",
            r"\bSOX\b",
        ],
    ),
]

# ── Document Processor ─────────────────────────────────────────────────────


class DocumentProcessor:
    """Handles parsing, chunking, metadata extraction, and document type detection."""

    def __init__(
        self,
        chunk_size: int = 512,
        chunk_overlap: int = 128,
    ) -> None:
        """Initialize the document processor.

        Args:
            chunk_size: Target size of each chunk in characters.
            chunk_overlap: Number of overlapping characters between chunks.
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

        logger.info(
            "DocumentProcessor initialized: chunk_size=%d, overlap=%d",
            chunk_size,
            chunk_overlap,
        )

    # ── Document Parsing ───────────────────────────────────────────────────

    def parse_document(self, file_path: str) -> str:
        """Parse a document file into plain text.

        Supports PDF, DOCX, TXT, and common formats.

        Args:
            file_path: Absolute path to the document file.

        Returns:
            Extracted plain text content.

        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If the file format is unsupported.
            RuntimeError: If parsing fails.
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Document not found: {file_path}")

        mime_type, _ = mimetypes.guess_type(file_path)
        extension = path.suffix.lower()

        logger.info(
            "Parsing document: path=%s, mime=%s, ext=%s", file_path, mime_type, extension
        )

        try:
            if extension == ".pdf":
                return self._parse_pdf(file_path)
            elif extension in (".docx", ".doc"):
                return self._parse_docx(file_path)
            elif extension in (".txt", ".md", ".rst", ".csv", ".json"):
                return self._parse_text(file_path)
            elif extension in (".html", ".htm"):
                return self._parse_html(file_path)
            else:
                # Try as text first, then fail
                try:
                    return self._parse_text(file_path)
                except UnicodeDecodeError:
                    raise ValueError(
                        f"Unsupported document format: {extension} ({mime_type})"
                    )
        except Exception as exc:
            logger.error("Failed to parse document %s: %s", file_path, exc)
            raise RuntimeError(f"Document parsing failed: {exc}") from exc

    def _parse_pdf(self, file_path: str) -> str:
        """Parse a PDF file."""
        try:
            import pypdf

            text_parts: List[str] = []
            with open(file_path, "rb") as f:
                reader = pypdf.PdfReader(f)
                for page in reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)
            return "\n\n".join(text_parts)
        except ImportError:
            logger.error("pypdf not installed, cannot parse PDF")
            raise RuntimeError(
                "PDF parsing requires pypdf. Install: pip install pypdf"
            )

    def _parse_docx(self, file_path: str) -> str:
        """Parse a DOCX file."""
        try:
            import docx

            doc = docx.Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            return "\n\n".join(paragraphs)
        except ImportError:
            logger.error("python-docx not installed, cannot parse DOCX")
            raise RuntimeError(
                "DOCX parsing requires python-docx. Install: pip install python-docx"
            )

    def _parse_text(self, file_path: str) -> str:
        """Parse a plain text file."""
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    def _parse_html(self, file_path: str) -> str:
        """Parse an HTML file, extracting text content."""
        try:
            from bs4 import BeautifulSoup

            with open(file_path, "r", encoding="utf-8") as f:
                soup = BeautifulSoup(f.read(), "html.parser")
                # Remove script and style elements
                for script in soup(["script", "style"]):
                    script.decompose()
                return soup.get_text(separator="\n\n")
        except ImportError:
            logger.warning("BeautifulSoup not installed, returning raw HTML")
            return self._parse_text(file_path)

    # ── Document Chunking ──────────────────────────────────────────────────

    def chunk_document(
        self, text: str, chunk_size: Optional[int] = None, overlap: Optional[int] = None
    ) -> List[DocumentChunk]:
        """Split document text into overlapping chunks.

        Uses a sentence-aware chunking strategy: chunks are split at sentence
        boundaries when possible, falling back to word boundaries.

        Args:
            text: Full document text.
            chunk_size: Target chunk size (defaults to init value).
            overlap: Overlap size (defaults to init value).

        Returns:
            List of DocumentChunk objects.
        """
        size = chunk_size or self.chunk_size
        ovlp = overlap if overlap is not None else self.chunk_overlap

        if not text or not text.strip():
            logger.warning("Empty text provided to chunk_document")
            return []

        # Normalize whitespace
        text = re.sub(r"\s+", " ", text).strip()

        chunks: List[DocumentChunk] = []

        # If text fits in one chunk, return it
        if len(text) <= size:
            return [
                DocumentChunk(
                    text=text,
                    chunk_index=0,
                    start_char=0,
                    end_char=len(text),
                )
            ]

        # Split into sentences for boundary-aware chunking
        sentences = self._split_into_sentences(text)

        current_chunk_text = ""
        current_start = 0
        chunk_idx = 0

        for sentence in sentences:
            # If adding this sentence exceeds chunk size, finalize current chunk
            if current_chunk_text and len(current_chunk_text) + len(sentence) > size:
                chunks.append(
                    DocumentChunk(
                        text=current_chunk_text.strip(),
                        chunk_index=chunk_idx,
                        start_char=current_start,
                        end_char=current_start + len(current_chunk_text),
                    )
                )
                chunk_idx += 1

                # Start new chunk with overlap
                if ovlp > 0 and len(current_chunk_text) > ovlp:
                    overlap_text = current_chunk_text[-ovlp:]
                    # Find sentence boundary in overlap region
                    overlap_sentences = self._split_into_sentences(overlap_text)
                    if len(overlap_sentences) > 1:
                        overlap_text = " ".join(overlap_sentences[1:])
                    current_chunk_text = overlap_text + " " + sentence
                    current_start = max(0, current_start + len(current_chunk_text) - ovlp)
                else:
                    current_chunk_text = sentence
                    current_start = current_start + len(current_chunk_text) - len(sentence)
            else:
                if current_chunk_text:
                    current_chunk_text += " " + sentence
                else:
                    current_chunk_text = sentence

        # Don't forget the last chunk
        if current_chunk_text.strip():
            chunks.append(
                DocumentChunk(
                    text=current_chunk_text.strip(),
                    chunk_index=chunk_idx,
                    start_char=current_start,
                    end_char=min(current_start + len(current_chunk_text), len(text)),
                )
            )

        logger.info(
            "Document chunked: sentences=%d, chunks=%d, avg_chunk_size=%.0f",
            len(sentences),
            len(chunks),
            sum(len(c.text) for c in chunks) / max(len(chunks), 1),
        )
        return chunks

    def _split_into_sentences(self, text: str) -> List[str]:
        """Split text into sentences using regex.

        Handles common legal abbreviations to avoid false splits.
        """
        # Protect common abbreviations
        abbreviations = [
            "Mr.", "Mrs.", "Ms.", "Dr.", "Prof.", "Jr.", "Sr.",
            "Inc.", "Ltd.", "LLC.", "Corp.", "Co.",
            "U.S.", "U.K.", "E.U.", "i.e.", "e.g.", "etc.",
            "No.", "nos.", "v.", "vs.", "et al.",
            "Sec.", "Sect.", "Art.", " arts.", "Para.", "paras.",
            "Jan.", "Feb.", "Mar.", "Apr.", "Jun.", "Jul.", "Aug.",
            "Sep.", "Sept.", "Oct.", "Nov.", "Dec.",
            "Ave.", "Blvd.", "Rd.", "St.", "Dr.",
        ]

        protected = text
        placeholder_map: Dict[str, str] = {}
        placeholder_idx = 0

        for abbrev in abbreviations:
            if abbrev in protected:
                placeholder = f"<<ABBREV{placeholder_idx}>>"
                placeholder_idx += 1
                protected = protected.replace(abbrev, placeholder)
                placeholder_map[placeholder] = abbrev

        # Split on sentence boundaries
        sentence_pattern = r'(?<=[.!?])\s+(?=[A-Z"\'\(])'
        raw_sentences = re.split(sentence_pattern, protected)

        # Restore abbreviations
        sentences = []
        for s in raw_sentences:
            for placeholder, abbrev in placeholder_map.items():
                s = s.replace(placeholder, abbrev)
            s = s.strip()
            if s:
                sentences.append(s)

        return sentences

    # ── Metadata Extraction ────────────────────────────────────────────────

    def extract_metadata(self, text: str, file_path: Optional[str] = None) -> DocumentMetadata:
        """Extract metadata from document text.

        Args:
            text: Document text content.
            file_path: Optional file path for file-based metadata.

        Returns:
            DocumentMetadata with extracted fields.
        """
        meta = DocumentMetadata()

        # Word count
        meta.word_count = len(text.split())

        # File-based metadata
        if file_path:
            path = Path(file_path)
            if path.exists():
                meta.file_size_bytes = path.stat().st_size
                meta.mime_type, _ = mimetypes.guess_type(file_path)
                meta.file_hash = self._compute_file_hash(file_path)

        # Document type detection
        meta.document_type = self.detect_document_type(text)

        # Title extraction — look for common patterns
        title_patterns = [
            r"^\s*([^\n]{10,120})\s*\n\s*(?:AGREEMENT|CONTRACT|POLICY|MEMORANDUM)",
            r"^\s*([A-Z][A-Z\s\-]{5,80}[A-Z])\s*\n",
            r"(?:TITLE|Document Title)[:\s]+([^\n]{5,120})",
        ]
        for pattern in title_patterns:
            match = re.search(pattern, text[:5000], re.IGNORECASE)
            if match:
                candidate = match.group(1).strip()
                if len(candidate) > 5:
                    meta.title = candidate
                    break

        # If no title found, use first non-empty line (limited)
        if not meta.title:
            first_lines = [l.strip() for l in text.split("\n")[:10] if l.strip()]
            for line in first_lines:
                if len(line) > 10 and len(line) < 200:
                    meta.title = line[:200]
                    break

        # Author extraction
        author_patterns = [
            r"(?:Prepared by|Author|Drafted by|By)[:\s]+([A-Z][a-z]+\s+[A-Z][a-z]+)",
            r"(?:Attorney|Counsel)[:\s]+([A-Z][a-z]+\s+[A-Z][a-z]+)",
        ]
        for pattern in author_patterns:
            match = re.search(pattern, text[:10000], re.IGNORECASE)
            if match:
                meta.author = match.group(1)
                break

        # Date extraction (ISO 8601 or common formats)
        date_patterns = [
            r"(\d{4}-\d{2}-\d{2})",  # ISO
            r"((?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4})",
            r"(\d{1,2}/\d{1,2}/\d{4})",
            r"(\d{1,2}-\d{1,2}-\d{4})",
            r"(?:Date|Dated|Effective Date)[:\s]+([^\n]{5,30})",
        ]
        for pattern in date_patterns:
            match = re.search(pattern, text[:10000], re.IGNORECASE)
            if match:
                date_str = match.group(1).strip()
                meta.date_created = date_str
                break

        # Party extraction
        party_patterns = [
            r"(?:between|among)\s+([^,]+(?:,\s*[^,]+)*?)\s+and\s+([^,\n]+)",
            r"([A-Z][A-Za-z\s&,]+(?:Inc\.?|LLC\.?|Ltd\.?|Corp\.?|Company|LP\.?|LLP\.?))",
        ]
        for pattern in party_patterns:
            matches = re.findall(pattern, text[:15000], re.IGNORECASE)
            for m in matches:
                if isinstance(m, tuple):
                    for party in m:
                        cleaned = party.strip().rstrip(",").strip()
                        if len(cleaned) > 2 and cleaned not in meta.parties:
                            meta.parties.append(cleaned)
                else:
                    cleaned = m.strip().rstrip(",").strip()
                    if len(cleaned) > 2 and cleaned not in meta.parties:
                        meta.parties.append(cleaned)
            if meta.parties:
                break

        # Limit parties to reasonable number
        meta.parties = meta.parties[:10]

        # Governing law
        law_match = re.search(
            r"(?:Governing Law|Applicable Law|Jurisdiction)[:\s]+([^\n.]{3,60})",
            text[:20000],
            re.IGNORECASE,
        )
        if law_match:
            meta.governing_law = law_match.group(1).strip()

        # Jurisdiction
        jurisdiction_match = re.search(
            r"(?:State of|Commonwealth of)\s+([A-Z][a-zA-Z\s]+?)(?:\s|,|\.)",
            text[:20000],
        )
        if jurisdiction_match:
            meta.jurisdiction = jurisdiction_match.group(1).strip()

        # Confidentiality
        if re.search(
            r"\b(CONFIDENTIAL|CONFIDENTIALITY|PRIVILEGED|ATTORNEY.?CLIENT)\b",
            text[:5000],
            re.IGNORECASE,
        ):
            meta.confidentiality_level = "confidential"

        logger.info(
            "Metadata extracted: type=%s, title=%s, parties=%d, words=%d",
            meta.document_type,
            meta.title,
            len(meta.parties),
            meta.word_count or 0,
        )
        return meta

    # ── Document Type Detection ────────────────────────────────────────────

    def detect_document_type(self, text: str) -> Optional[str]:
        """Detect the type of legal document from its content.

        Scores each document type by counting regex pattern matches in the text.
        Returns the highest-scoring type, or None if no patterns match.

        Args:
            text: Document text content (first portion is sufficient).

        Returns:
            Document type string or None.
        """
        if not text:
            return None

        sample = text[:20000]  # Check first 20K chars
        best_type: Optional[str] = None
        best_score = 0

        for doc_type, patterns in _DOCUMENT_TYPE_PATTERNS:
            score = 0
            for pattern in patterns:
                matches = len(re.findall(pattern, sample, re.IGNORECASE))
                score += matches

            if score > best_score:
                best_score = score
                best_type = doc_type

        # Require at least 2 matches for confidence
        if best_score >= 2:
            logger.debug(
                "Document type detected: %s (score=%d)", best_type, best_score
            )
            return best_type

        logger.debug("No confident document type detected (best_score=%d)", best_score)
        return "unknown"

    # ── Utility ────────────────────────────────────────────────────────────

    def _compute_file_hash(self, file_path: str) -> str:
        """Compute SHA-256 hash of a file."""
        h = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()


# ── Singleton ──────────────────────────────────────────────────────────────

_processor: Optional[DocumentProcessor] = None


def get_document_processor(
    chunk_size: int = 512, chunk_overlap: int = 128
) -> DocumentProcessor:
    """Get or create the singleton DocumentProcessor.

    Args:
        chunk_size: Target chunk size.
        chunk_overlap: Overlap between chunks.

    Returns:
        DocumentProcessor instance.
    """
    global _processor
    if _processor is None:
        _processor = DocumentProcessor(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return _processor


def reset_document_processor() -> None:
    """Reset the singleton (useful for testing)."""
    global _processor
    _processor = None
