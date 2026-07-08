# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

from dataclasses import dataclass
from typing import Any

import frappe
from frappe import _

MAX_HMRC_ERRORS = 10
GENERIC_CONNECTOR_ERROR_CODES = frozenset(
    {
        "connector_error",
        "connector.connection_failed",
        "connector.invalid_response",
    }
)


@dataclass(frozen=True)
class MTDConnectorError:
    code: str
    message: str
    correlation_id: str | None = None
    retry_after_seconds: int | None = None
    details: dict[str, Any] | None = None


class MTDConnectorErrorParser:
    @classmethod
    def from_response(cls, response) -> MTDConnectorError:
        status_code = getattr(response, "status_code", None)

        try:
            payload = response.json()
        except ValueError:
            return MTDConnectorError(
                code="connector_error",
                message=cls._message_from_non_json_response(response, status_code),
            )

        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                return MTDConnectorError(
                    code=cls._normalize_code(error.get("code")),
                    message=cls._resolve_message(
                        error.get("message"),
                        status_code=status_code,
                    ),
                    correlation_id=error.get("correlation_id"),
                    retry_after_seconds=cls._coerce_retry_after_seconds(
                        error.get("retry_after_seconds")
                    ),
                    details=cls._normalize_details(error.get("details")),
                )

            return MTDConnectorError(
                code=cls._normalize_code(payload.get("code")),
                message=cls._resolve_message(
                    payload.get("message"),
                    status_code=status_code,
                ),
            )

        return MTDConnectorError(
            code="connector_error",
            message=cls._resolve_message(str(payload), status_code=status_code),
        )

    @classmethod
    def format_message_lines(cls, error: MTDConnectorError) -> list[str]:
        if not cls._has_displayable_details(error):
            return [cls._format_code_line(error.message, error.code)]

        lines: list[str] = []
        details = error.details or {}

        hmrc_code = details.get("hmrc_code")
        hmrc_message = details.get("hmrc_message")
        has_hmrc_detail_message = cls._is_non_empty_string(
            hmrc_code
        ) and cls._is_non_empty_string(hmrc_message)
        if has_hmrc_detail_message:
            lines.append(cls._format_code_line(hmrc_message, hmrc_code))

        if not (
            has_hmrc_detail_message
            and cls._messages_are_equivalent(error.message, hmrc_message)
        ):
            lines.append(cls._format_code_line(error.message, error.code))
        lines.extend(cls._format_hmrc_errors(details.get("hmrc_errors")))
        lines.extend(cls._format_validation_fields(details.get("fields")))
        lines.extend(cls._format_oauth_details(details))
        lines.extend(cls._format_retry_after(error.retry_after_seconds))

        return lines

    @classmethod
    def format_message(cls, error: MTDConnectorError) -> str:
        return "\n".join(cls.format_message_lines(error))

    @classmethod
    def format_title(cls, error: MTDConnectorError) -> str:
        details = error.details or {}
        hmrc_code = details.get("hmrc_code")
        hmrc_message = details.get("hmrc_message")
        if cls._is_non_empty_string(hmrc_code) and cls._is_non_empty_string(
            hmrc_message
        ):
            return f"HMRC {hmrc_code}"

        code = cls._normalize_code(error.code)
        title_by_prefix = (
            ("hmrc.", _("HMRC Error")),
            ("subscription.", _("Subscription Error")),
            ("auth.", _("Authentication Error")),
            ("validation.", _("Validation Error")),
            ("rate_limit.", _("Rate Limit Exceeded")),
            ("plans.", _("Plan Error")),
            ("webhook.", _("Webhook Error")),
            ("connector.", _("Connection Error")),
        )
        for prefix, title in title_by_prefix:
            if code.startswith(prefix):
                return title

        if code in GENERIC_CONNECTOR_ERROR_CODES:
            return _("Connection Error")

        return _("MTD Connector Error")

    @classmethod
    def log_error(cls, error: MTDConnectorError) -> None:
        log_payload: dict[str, Any] = {
            "code": error.code,
            "message": error.message,
        }
        if error.correlation_id:
            log_payload["correlation_id"] = error.correlation_id
        if error.retry_after_seconds is not None:
            log_payload["retry_after_seconds"] = error.retry_after_seconds
        if error.details:
            log_payload["details"] = error.details

        frappe.log_error(
            title=f"MTD Connector error: {error.code}",
            message=frappe.as_json(log_payload),
        )

    @classmethod
    def raise_connection_error(cls, exc: Exception | None = None) -> None:
        message = _(
            "Could not reach MTD Connector. Check the connector URL in MTD General Settings and try again."
        )
        if exc and str(exc).strip():
            message = _("Could not reach MTD Connector. Detailed error description: {0}").format(str(exc))

        error = MTDConnectorError(code="connector.connection_failed", message=message)
        cls.log_error(error)
        frappe.throw(message, title=_("Connection Error"))

    @classmethod
    def raise_invalid_json_response(cls) -> None:
        message = _(
            "MTD Connector returned an invalid response. Check the connector URL."
        )
        error = MTDConnectorError(code="connector.invalid_response", message=message)
        cls.log_error(error)
        frappe.throw(message, title=_("Connection Error"))

    @classmethod
    def raise_for_response(cls, response) -> None:
        error = cls.from_response(response)
        cls.log_error(error)
        message_lines = cls.format_message_lines(error)
        title = cls.format_title(error)

        if len(message_lines) == 1:
            frappe.throw(message_lines[0], title=title)
            return

        frappe.throw(message_lines, title=title, as_list=True)

    @staticmethod
    def _normalize_details(details: Any) -> dict[str, Any] | None:
        if isinstance(details, dict) and details:
            return details
        return None

    @staticmethod
    def _coerce_retry_after_seconds(value: Any) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        return None

    @classmethod
    def _has_displayable_details(cls, error: MTDConnectorError) -> bool:
        if error.retry_after_seconds is not None:
            return True

        details = error.details
        if not details:
            return False

        if cls._is_non_empty_string(details.get("hmrc_code")) and cls._is_non_empty_string(
            details.get("hmrc_message")
        ):
            return True

        if cls._normalize_hmrc_errors(details.get("hmrc_errors")):
            return True

        if cls._normalize_validation_fields(details.get("fields")):
            return True

        if cls._is_non_empty_string(details.get("oauth_error")):
            return True

        if cls._is_non_empty_string(details.get("oauth_error_description")):
            return True

        return False

    @classmethod
    def _format_hmrc_errors(cls, hmrc_errors: Any) -> list[str]:
        normalized_errors = cls._normalize_hmrc_errors(hmrc_errors)
        if not normalized_errors:
            return []

        lines: list[str] = []
        overflow_count = 0
        for index, item in enumerate(normalized_errors):
            if index >= MAX_HMRC_ERRORS:
                overflow_count += 1
                continue

            line = cls._format_code_line(
                item["message"],
                item["code"],
                path=item.get("path"),
            )
            lines.append(line)

        if overflow_count:
            lines.append(
                _("... and {0} more HMRC errors").format(overflow_count)
            )

        return lines

    @classmethod
    def _format_validation_fields(cls, fields: Any) -> list[str]:
        normalized_fields = cls._normalize_validation_fields(fields)
        return [
            cls._format_code_line(message, field)
            for field, message in normalized_fields.items()
        ]

    @classmethod
    def _format_oauth_details(cls, details: dict[str, Any]) -> list[str]:
        lines: list[str] = []
        oauth_error = details.get("oauth_error")
        if cls._is_non_empty_string(oauth_error):
            lines.append(cls._format_code_line(oauth_error, "oauth_error"))

        oauth_error_description = details.get("oauth_error_description")
        if cls._is_non_empty_string(oauth_error_description):
            lines.append(
                cls._format_code_line(
                    oauth_error_description,
                    "oauth_error_description",
                )
            )

        return lines

    @staticmethod
    def _format_retry_after(retry_after_seconds: int | None) -> list[str]:
        if retry_after_seconds is None:
            return []
        return [_("Retry after: {0} seconds").format(retry_after_seconds)]

    @classmethod
    def _normalize_hmrc_errors(cls, hmrc_errors: Any) -> list[dict[str, str]]:
        if not isinstance(hmrc_errors, list):
            return []

        normalized: list[dict[str, str]] = []
        for item in hmrc_errors:
            if not isinstance(item, dict):
                continue

            code = item.get("code")
            if not cls._is_non_empty_string(code):
                continue

            message = item.get("message")
            normalized_item = {
                "code": code,
                "message": message if cls._is_non_empty_string(message) else "",
            }
            path = item.get("path")
            if cls._is_non_empty_string(path):
                normalized_item["path"] = path
            normalized.append(normalized_item)

        return normalized

    @classmethod
    def _normalize_validation_fields(cls, fields: Any) -> dict[str, str]:
        if not isinstance(fields, dict):
            return {}

        normalized: dict[str, str] = {}
        for field, message in fields.items():
            if not cls._is_non_empty_string(field):
                continue
            normalized[field] = (
                message if cls._is_non_empty_string(message) else str(message)
            )
        return normalized

    @classmethod
    def _format_code_line(
        cls,
        message: str,
        code: str,
        *,
        path: str | None = None,
    ) -> str:
        normalized_code = cls._normalize_code(code)
        resolved_message = (
            message.strip()
            if cls._is_meaningful_message(message)
            else cls._fallback_message_for_status(None)
        )

        if cls._should_hide_code_suffix(normalized_code, resolved_message):
            return resolved_message

        code_suffix = normalized_code
        if cls._is_non_empty_string(path):
            code_suffix = f"{normalized_code}, {path}"

        if resolved_message.lower() == normalized_code.lower():
            return resolved_message

        return f"{resolved_message} ({code_suffix})"

    @classmethod
    def _message_from_non_json_response(cls, response, status_code: int | None) -> str:
        text = (getattr(response, "text", None) or "").strip()
        if cls._looks_like_html(text):
            return cls._fallback_message_for_status(status_code)
        return cls._resolve_message(text, status_code=status_code)

    @classmethod
    def _resolve_message(
        cls,
        message: Any,
        *,
        status_code: int | None = None,
    ) -> str:
        if cls._is_meaningful_message(message):
            return message.strip()
        return cls._fallback_message_for_status(status_code)

    @classmethod
    def _fallback_message_for_status(cls, status_code: int | None) -> str:
        if status_code == 404:
            return _(
                "The MTD Connector URL could not be found. Check the URL in MTD General Settings."
            )
        if status_code in {502, 503, 504}:
            return _("The MTD Connector is unavailable. Try again later.")
        if status_code is not None and status_code >= 400:
            return _(
                "The MTD Connector rejected the request. Check the connector URL and try again."
            )
        return _(
            "Could not connect to the MTD Connector. Check the connector URL in MTD General Settings and try again."
        )

    @classmethod
    def _normalize_code(cls, code: Any) -> str:
        if cls._is_non_empty_string(code):
            return code.strip()
        if code is not None and code is not False:
            return str(code)
        return "connector_error"

    @classmethod
    def _is_meaningful_message(cls, message: Any) -> bool:
        if not cls._is_non_empty_string(message):
            return False

        normalized = message.strip().lower()
        if normalized in {"connector_error", "error", "unknown"}:
            return False
        if cls._looks_like_html(message):
            return False
        if normalized.startswith("{") and normalized.endswith("}"):
            return False

        return True

    @classmethod
    def _looks_like_html(cls, value: str) -> bool:
        stripped = value.strip().lower()
        return (
            stripped.startswith("<!doctype")
            or stripped.startswith("<html")
            or "<body" in stripped
        )

    @classmethod
    def _should_hide_code_suffix(cls, code: str, message: str) -> bool:
        return code in GENERIC_CONNECTOR_ERROR_CODES

    @staticmethod
    def _is_non_empty_string(value: Any) -> bool:
        return isinstance(value, str) and bool(value.strip())

    @classmethod
    def _messages_are_equivalent(cls, message_a: Any, message_b: Any) -> bool:
        if not cls._is_non_empty_string(message_a):
            return False
        if not cls._is_non_empty_string(message_b):
            return False
        return message_a.strip().lower() == message_b.strip().lower()
