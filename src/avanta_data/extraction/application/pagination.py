"""Opaque page cursors for offset pagination.

Pages are read in a total order (the row id by default, see ``DatasetSpec.order_by``) with a
limit/offset window, which the sources serve consistently (on datos.gov.co an offset of one
million rows answered in about 5 s during verification). The cursor carries:

* the offset of the next page,
* the dataset's last-modified timestamp seen on the first page, to detect that the provider
  changed the dataset mid-pagination (rows could then be skipped or repeated), and
* a fingerprint of the source and filters, so a cursor cannot be reused with different filters.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from avanta_data.extraction.domain.errors import InvalidRequestError


def filters_fingerprint(source_id: str, filters: Mapping[str, Sequence[object]] | None) -> str:
    """Return a short, stable hash of a source and its filters."""
    canonical = json.dumps(
        [source_id, sorted((k, [str(v) for v in vs]) for k, vs in (filters or {}).items() if vs)],
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


@dataclass(frozen=True, slots=True)
class PageCursor:
    """Position of the next page.

    Attributes:
        offset: Rows to skip.
        fingerprint: Hash of the source and filters the cursor belongs to.
        last_modified: ISO timestamp of the dataset when pagination started, if known.
    """

    offset: int
    fingerprint: str
    last_modified: str | None = None

    def encode(self) -> str:
        """Serialise the cursor as a URL-safe token."""
        payload = {"o": self.offset, "f": self.fingerprint, "m": self.last_modified}
        raw = json.dumps(payload, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    @classmethod
    def decode(cls, token: str, *, expected_fingerprint: str) -> PageCursor:
        """Parse a token produced by :meth:`encode`.

        Args:
            token: Cursor token.
            expected_fingerprint: Fingerprint of the current source and filters.

        Returns:
            The cursor.

        Raises:
            InvalidRequestError: The token is malformed or belongs to other filters.
        """
        try:
            padded = token + "=" * (-len(token) % 4)
            payload = json.loads(base64.urlsafe_b64decode(padded.encode()))
            cursor = cls(
                offset=int(payload["o"]),
                fingerprint=str(payload["f"]),
                last_modified=payload.get("m"),
            )
        except (binascii.Error, ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
            raise InvalidRequestError("Malformed cursor") from exc
        if cursor.offset < 0:
            raise InvalidRequestError("Malformed cursor")
        if cursor.fingerprint != expected_fingerprint:
            raise InvalidRequestError("The cursor belongs to a different source or filter set")
        return cursor
