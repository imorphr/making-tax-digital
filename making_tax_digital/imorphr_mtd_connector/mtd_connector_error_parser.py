# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

from dataclasses import dataclass
from typing import Any

import frappe
from frappe import _

MAX_HMRC_ERRORS = 10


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
        try:
            payload = response.json()
        except ValueError:
            return MTDConnectorError(
                code="connector_error",
                message=response.text or _("MTD Connector request failed."),
            )

        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                return MTDConnectorError(
                    code=error.get("code") or "connector_error",
                    message=error.get("message") or str(payload),
                    correlation_id=error.get("correlation_id"),
                    retry_after_seconds=cls._coerce_retry_after_seconds(
                        error.get("retry_after_seconds")
                    ),
                    details=cls._normalize_details(error.get("details")),
                )

            return MTDConnectorError(
                code=payload.get("code") or "connector_error",
                message=payload.get("message") or str(payload),
            )

        return MTDConnectorError(
            code="connector_error",
            message=str(payload),
        )

    @classmethod
    def format_message_lines(cls, error: MTDConnectorError) -> list[str]:
        if not cls._has_displayable_details(error):
            return [cls._format_code_line(error.message, error.code)]

        lines: list[str] = []
        details = error.details or {}

        hmrc_code = details.get("hmrc_code")
        hmrc_message = details.get("hmrc_message")
        if cls._is_non_empty_string(hmrc_code) and cls._is_non_empty_string(
            hmrc_message
        ):
            lines.append(cls._format_code_line(hmrc_message, hmrc_code))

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

        code = error.code or ""
        title_by_prefix = (
            ("hmrc.", _("HMRC Error")),
            ("subscription.", _("Subscription Error")),
            ("auth.", _("Authentication Error")),
            ("validation.", _("Validation Error")),
            ("rate_limit.", _("Rate Limit Exceeded")),
            ("plans.", _("Plan Error")),
            ("webhook.", _("Webhook Error")),
        )
        for prefix, title in title_by_prefix:
            if code.startswith(prefix):
                return title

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
        code_suffix = code
        if cls._is_non_empty_string(path):
            code_suffix = f"{code}, {path}"

        if cls._is_non_empty_string(message):
            return f"{message} ({code_suffix})"

        if cls._is_non_empty_string(path):
            return f"{code} ({path})"

        return code

    @staticmethod
    def _is_non_empty_string(value: Any) -> bool:
        return isinstance(value, str) and bool(value.strip())
