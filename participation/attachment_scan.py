#!/usr/bin/env python3
"""Attachment content scanning (defense in depth, standard library only).

Layers:
1. Extension allowlist + magic-byte match (png/jpg/gif/pdf/txt/md).
2. Executable / archive signatures anywhere at the head of the file
   (PE/MZ, ELF, Mach-O, shebang, ZIP/JAR polyglot) are rejected.
3. Embedded-script detection: HTML/SVG script markup, PHP tags,
   javascript: URIs, and active PDF constructs (/JavaScript, /JS,
   /OpenAction, /AA, /Launch, /EmbeddedFile) are rejected.
4. Optional ClamAV integration: set EXMOS_CLAMAV=1 (and optionally
   EXMOS_CLAMSCAN=/path/to/clamscan) to scan with a local ClamAV.
   When enabled but the scanner is missing or errors, the upload is
   rejected (fail closed). Files are never sent to external APIs,
   because that would disclose user content to a third party.

Limits: this is a heuristic screen, not a full antivirus. It cannot
detect all malware (e.g. obfuscated payloads, exploits in image
parsers). Production should enable ClamAV (or equivalent) with
up-to-date signatures and keep attachments served with
Content-Disposition: attachment and a restrictive CSP.
"""
import os, re, subprocess, tempfile

ALLOWED_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".pdf", ".txt", ".md")
MAX_SIZE = 2_000_000

_MAGIC = {".png": (b"\x89PNG\r\n\x1a\n",), ".jpg": (b"\xff\xd8\xff",),
          ".jpeg": (b"\xff\xd8\xff",), ".gif": (b"GIF87a", b"GIF89a"),
          ".pdf": (b"%PDF-",)}

_EXECUTABLE_HEADS = (
    b"MZ",                    # Windows PE
    b"\x7fELF",               # Linux ELF
    b"\xfe\xed\xfa\xce", b"\xce\xfa\xed\xfe",   # Mach-O 32
    b"\xfe\xed\xfa\xcf", b"\xcf\xfa\xed\xfe",   # Mach-O 64
    b"\xca\xfe\xba\xbe",      # Java class / Mach-O fat
    b"PK\x03\x04",            # ZIP / JAR / Office polyglot
    b"Rar!", b"\x1f\x8b",     # RAR / gzip archives
    b"#!",                    # shell / script shebang
)

_SCRIPT_PATTERNS = [
    rb"<\s*script\b", rb"<\s*iframe\b", rb"<\s*svg\b", rb"<\s*html\b",
    rb"javascript\s*:", rb"<\?php\b", rb"<%\s*=", rb"on\w+\s*=\s*[\"']",
    rb"data\s*:\s*text/html",
]
_PDF_ACTIVE = [rb"/JavaScript\b", rb"/JS\b", rb"/OpenAction\b", rb"/AA\b",
               rb"/Launch\b", rb"/EmbeddedFile", rb"/RichMedia\b",
               rb"/SubmitForm\b", rb"/GoToR\b"]


class AttachmentRejected(ValueError):
    pass


def _clamav_scan(data):
    """Run local ClamAV if enabled. Fail closed on any problem."""
    if not os.environ.get("EXMOS_CLAMAV"):
        return
    scanner = os.environ.get("EXMOS_CLAMSCAN") or "clamscan"
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(data)
        path = f.name
    try:
        proc = subprocess.run([scanner, "--no-summary", "--infected", path],
                              capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AttachmentRejected(f"virus scanner unavailable: {e}")
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    # clamscan exit codes: 0 clean, 1 infected, 2 error.
    if proc.returncode == 1:
        raise AttachmentRejected("attachment failed virus scan")
    if proc.returncode != 0:
        raise AttachmentRejected("virus scanner error")


def validate_attachment(name, data):
    """Raise AttachmentRejected if the attachment must not be stored."""
    if not data:
        raise AttachmentRejected("empty attachment")
    if len(data) > MAX_SIZE:
        raise AttachmentRejected("attachment too large (2MB max)")
    ext = os.path.splitext(name or "")[1].lower()
    if ext not in ALLOWED_EXTS:
        raise AttachmentRejected("attachment type not allowed")
    head = data[:8]
    for sig in _EXECUTABLE_HEADS:
        if head.startswith(sig):
            raise AttachmentRejected("executable or archive content not allowed")
    if ext in _MAGIC and not any(data.startswith(m) for m in _MAGIC[ext]):
        raise AttachmentRejected("attachment content does not match its type")
    lowered = data.lower()
    for pat in _SCRIPT_PATTERNS:
        if re.search(pat, lowered):
            raise AttachmentRejected("embedded script content not allowed")
    if ext == ".pdf":
        for pat in _PDF_ACTIVE:
            if re.search(pat, data):
                raise AttachmentRejected("active PDF content not allowed")
        if b"%%EOF" not in data[-2048:]:
            raise AttachmentRejected("malformed PDF attachment")
    if ext in (".txt", ".md"):
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            raise AttachmentRejected("text attachment must be UTF-8")
        if b"\x00" in data:
            raise AttachmentRejected("text attachment must not contain NUL")
    _clamav_scan(data)
    return ext
