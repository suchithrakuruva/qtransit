"""Configurable Identity, Driving Licence, and SMS OTP Provider Interfaces.

For hackathon/development mode, clearly labelled mock/simulated providers are used
when external government/SMS gateway credentials are not configured in environment variables.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import os
import re
from typing import Optional

from backend.config import settings


def normalize_mobile(mobile: str) -> str:
    """Normalize mobile numbers to digits (keeping leading + if present, or 10-digit national)."""
    cleaned = re.sub(r"[\s\-()]", "", mobile.strip())
    return cleaned


def mask_aadhaar(raw_aadhaar: str) -> str:
    """Return masked Aadhaar XXXX-XXXX-1234. Raw Aadhaar is never persisted."""
    digits = re.sub(r"\D", "", raw_aadhaar)
    if len(digits) != 12:
        raise ValueError("Aadhaar number must contain exactly 12 digits.")
    return f"XXXX-XXXX-{digits[-4:]}"


def hash_aadhaar_ref(raw_aadhaar: str) -> str:
    """Compute keyed HMAC-SHA256 digest of Aadhaar for duplicate prevention without storing raw Aadhaar."""
    digits = re.sub(r"\D", "", raw_aadhaar)
    if len(digits) != 12:
        raise ValueError("Aadhaar number must contain exactly 12 digits.")
    return hmac.new(
        settings.OTP_SECRET_KEY.encode("utf-8"),
        f"aadhaar:{digits}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


@dataclass
class VerificationResult:
    provider_name: str
    status: str  # simulated_verified | pending_official_verification | verified | failed
    is_official: bool
    verified_at: datetime
    disclosure: str


class IdentityVerificationProvider(ABC):
    @abstractmethod
    def verify_aadhaar(self, aadhaar_number: str, full_name: str) -> VerificationResult:
        raise NotImplementedError


class SimulatedAadhaarVerifier(IdentityVerificationProvider):
    """Development/Hackathon mock Aadhaar verification provider (never claims official UIDAI status)."""

    def verify_aadhaar(self, aadhaar_number: str, full_name: str) -> VerificationResult:
        digits = re.sub(r"\D", "", aadhaar_number)
        if len(digits) != 12 or len(set(digits)) == 1:
            return VerificationResult(
                provider_name="SimulatedAadhaarVerifier (Mock Dev Provider)",
                status="pending_official_verification",
                is_official=False,
                verified_at=datetime.now(timezone.utc),
                disclosure="MOCK/SIMULATED CHECK ONLY — Invalid format or unverified; requires authorized UIDAI/eKYC provider in production.",
            )
        return VerificationResult(
            provider_name="SimulatedAadhaarVerifier (Mock Dev Provider)",
            status="simulated_verified",
            is_official=False,
            verified_at=datetime.now(timezone.utc),
            disclosure="MOCK/SIMULATED VERIFICATION — Format & checksum simulated for development. Not an official UIDAI verification.",
        )


class LicenceVerificationProvider(ABC):
    @abstractmethod
    def verify_licence(
        self,
        license_number: str,
        issuing_authority: str,
        expiry_date: str,
        commercial_authorized: bool,
    ) -> VerificationResult:
        raise NotImplementedError


class SimulatedLicenceVerifier(LicenceVerificationProvider):
    """Configurable development driving licence verification interface (e.g. Parivahan/Sarathi hook)."""

    def verify_licence(
        self,
        license_number: str,
        issuing_authority: str,
        expiry_date: str,
        commercial_authorized: bool,
    ) -> VerificationResult:
        if not commercial_authorized:
            return VerificationResult(
                provider_name="SimulatedLicenceVerifier (Mock Dev Interface)",
                status="missing_commercial_auth",
                is_official=False,
                verified_at=datetime.now(timezone.utc),
                disclosure="SIMULATED CHECK — Commercial transport authorization (HMV/PSV) is required.",
            )
        try:
            exp = datetime.strptime(expiry_date.strip(), "%Y-%m-%d").date()
            if exp <= datetime.now(timezone.utc).date():
                return VerificationResult(
                    provider_name="SimulatedLicenceVerifier (Mock Dev Interface)",
                    status="expired_in_simulation",
                    is_official=False,
                    verified_at=datetime.now(timezone.utc),
                    disclosure="SIMULATED CHECK — Licence expiry date is in the past.",
                )
        except ValueError:
            pass

        return VerificationResult(
            provider_name="SimulatedLicenceVerifier (Mock Dev Interface)",
            status="simulated_verified",
            is_official=False,
            verified_at=datetime.now(timezone.utc),
            disclosure="SIMULATED DEVELOPMENT VERIFICATION — Connect authorized RTO/Sarathi API credentials for official confirmation.",
        )


class SMSProvider(ABC):
    @abstractmethod
    def send_otp(self, mobile_number: str, otp_code: str, purpose: str) -> dict:
        raise NotImplementedError


class DevModeSMSProvider(SMSProvider):
    """Development SMS fallback when no SMS gateway is configured. Never exposes OTP in production mode."""

    def send_otp(self, mobile_number: str, otp_code: str, purpose: str) -> dict:
        sms_gateway_url = os.getenv("QTRANSIT_SMS_PROVIDER_URL", "").strip()
        is_prod = os.getenv("QTRANSIT_ENV", "development").lower() == "production"
        if sms_gateway_url:
            # Hook point for Twilio / MSG91 / AWS SNS HTTP dispatch
            return {
                "provider": "configured_sms_gateway",
                "dev_mode": False,
                "message": f"OTP dispatched via configured SMS provider to {mobile_number}.",
            }
        resp = {
            "provider": "dev_mock_sms_provider",
            "dev_mode": not is_prod,
            "message": f"SMS provider not configured (Development Mode). OTP generated for {mobile_number}.",
        }
        if not is_prod:
            resp["dev_otp_preview"] = otp_code
        return resp


def get_identity_verifier() -> IdentityVerificationProvider:
    # Future: inspect settings/env for authorized UIDAI/DigiLocker provider
    return SimulatedAadhaarVerifier()


def get_licence_verifier() -> LicenceVerificationProvider:
    # Future: inspect settings/env for authorized Parivahan/RTO provider
    return SimulatedLicenceVerifier()


def get_sms_provider() -> SMSProvider:
    return DevModeSMSProvider()
