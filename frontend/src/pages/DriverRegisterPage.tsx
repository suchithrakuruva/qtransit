import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, CheckCircle2, ShieldAlert } from "lucide-react";
import apiClient from "../api/client";

export const DriverRegisterPage: React.FC = () => {
  // Personal details
  const [fullName, setFullName] = useState("");
  const [dob, setDob] = useState("1991-06-15");
  const [gender, setGender] = useState("");
  const [mobile, setMobile] = useState("");
  const [email, setEmail] = useState("");
  const [address, setAddress] = useState("");

  // Mobile OTP verification
  const [otpCode, setOtpCode] = useState("");
  const [otpSentMsg, setOtpSentMsg] = useState("");
  const [mobileToken, setMobileToken] = useState("");

  // Identity (Aadhaar — masked & hashed only)
  const [aadhaar, setAadhaar] = useState("");

  // Driving details
  const [licenseNum, setLicenseNum] = useState("");
  const [issuingAuth, setIssuingAuth] = useState("Regional Transport Office (RTO)");
  const [expiryDate, setExpiryDate] = useState("2031-12-31");
  const [commercialAuth, setCommercialAuth] = useState(true);

  // Employment & Bus details
  const [empCode, setEmpCode] = useState("");
  const [busNumber, setBusNumber] = useState("QT-115");
  const [busReg, setBusReg] = useState("DL-01-QT-1115");
  const [busType, setBusType] = useState("Electric");
  const [routeCode, setRouteCode] = useState("R1");
  const [depot, setDepot] = useState("Central Metro Division");
  const [empStatus, setEmpStatus] = useState("full_time");

  // Additional details
  const [emergencyContact, setEmergencyContact] = useState("");
  const [photoData, setPhotoData] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<any>(null);

  const handlePhotoUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 150 * 1024) {
      setError("Profile photo must be under 150 KB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => setPhotoData(String(reader.result || ""));
    reader.readAsDataURL(file);
  };

  const sendMobileOtp = async () => {
    setError("");
    setOtpSentMsg("");
    setBusy(true);
    try {
      const res = await apiClient.post("/auth/driver/register/otp-request", {
        mobile_number: mobile.trim(),
        purpose: "driver_register",
      });
      const preview = res.data.dev_otp_preview ? ` [Dev Test OTP: ${res.data.dev_otp_preview}]` : "";
      setOtpSentMsg(`${res.data.message}${preview}`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const verifyMobileOtp = async () => {
    setError("");
    setBusy(true);
    try {
      const res = await apiClient.post("/auth/driver/register/otp-verify", {
        mobile_number: mobile.trim(),
        otp_code: otpCode.trim(),
        purpose: "driver_register",
      });
      setMobileToken(res.data.mobile_verification_token);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!mobileToken) {
      setError("Please complete Mobile OTP verification before submitting registration.");
      return;
    }
    setBusy(true);
    try {
      const res = await apiClient.post("/drivers/register", {
        full_name: fullName,
        date_of_birth: dob,
        gender: gender || null,
        mobile_number: mobile,
        email: email || null,
        residential_address: address,
        aadhaar_number: aadhaar,
        license_number: licenseNum,
        license_issuing_authority: issuingAuth,
        license_expiry_date: expiryDate,
        commercial_transport_authorized: commercialAuth,
        employee_code: empCode,
        assigned_bus_number: busNumber,
        bus_registration_number: busReg,
        bus_type: busType,
        assigned_route_code: routeCode,
        depot_division: depot,
        employment_status: empStatus,
        emergency_contact: emergencyContact,
        profile_photo_url: photoData,
        mobile_verification_token: mobileToken,
      });
      setResult(res.data);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  if (result) {
    return (
      <div className="min-h-screen bg-[#070b14] text-slate-100 flex items-center justify-center p-4">
        <div className="w-full max-w-xl bg-[#121c31] border border-slate-800 rounded-2xl p-7 space-y-4">
          <div className="flex items-center gap-3 text-emerald-400">
            <CheckCircle2 className="w-7 h-7" />
            <h1 className="text-xl font-bold">Driver Registration Submitted</h1>
          </div>
          <p className="text-sm text-slate-300">{result.message}</p>
          <div className="bg-[#0a101d] border border-slate-800 rounded-xl p-4 text-xs space-y-2">
            <div><strong>Employee ID:</strong> {result.employee_code}</div>
            <div><strong>Approval Status:</strong> <span className="px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 font-semibold">{result.approval_status}</span></div>
            <div><strong>Masked Aadhaar Reference:</strong> {result.aadhaar_masked}</div>
            <div className="pt-2 border-t border-slate-800">
              <strong>Identity Provider ({result.identity_verification.provider}):</strong>{" "}
              <span className="text-amber-300">{result.identity_verification.status}</span>
              <div className="text-slate-400 mt-0.5">{result.identity_verification.disclosure}</div>
            </div>
            <div className="pt-2 border-t border-slate-800">
              <strong>Licence Provider ({result.licence_verification.provider}):</strong>{" "}
              <span className="text-amber-300">{result.licence_verification.status}</span>
              <div className="text-slate-400 mt-0.5">{result.licence_verification.disclosure}</div>
            </div>
          </div>
          <div className="flex gap-3 pt-2">
            <Link to="/login/driver" className="flex-1 text-center py-2.5 rounded-lg bg-amber-500 text-slate-950 font-bold text-sm">
              Go to Existing Driver Login
            </Link>
            <Link to="/" className="px-4 py-2.5 rounded-lg border border-slate-700 text-sm">
              Home
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 py-8 px-4">
      <div className="max-w-4xl mx-auto bg-[#121c31] border border-slate-800 rounded-2xl p-6 md:p-8 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link to="/login/driver" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-amber-400">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Driver Login
          </Link>
          <span className="text-[11px] font-semibold px-2.5 py-1 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
            Admin Approval Required Before Dispatch
          </span>
        </div>

        <div>
          <h1 className="text-2xl font-bold">New Bus Driver Registration</h1>
          <p className="text-xs text-slate-400 mt-1">
            Complete personal, identity, commercial licence, and assigned bus details, then verify your mobile via OTP.
          </p>
        </div>

        <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-3.5 flex items-start gap-2.5 text-xs text-amber-200">
          <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
          <div>
            <strong>Security &amp; Verification Disclosure:</strong> Raw Aadhaar numbers are never stored in the database — only
            a masked reference (<code>XXXX-XXXX-1234</code>) and salted cryptographic hash are kept. In hackathon/development mode,
            Aadhaar and Driving Licence checks run through a clearly labelled <strong>Mock / Simulated Verification Provider</strong> and
            require Transport Admin review.
          </div>
        </div>

        {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

        <form onSubmit={handleSubmit} className="space-y-6 text-xs">
          {/* 1. Personal Details & Mobile OTP */}
          <div className="space-y-3">
            <h2 className="text-sm font-bold text-sky-400 border-b border-slate-800 pb-1">1. Personal Details &amp; Mobile OTP Verification</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label className="block text-slate-400 mb-1">Full Name *</label>
                <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Date of Birth *</label>
                <input type="date" required value={dob} onChange={(e) => setDob(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Gender (optional)</label>
                <select value={gender} onChange={(e) => setGender(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  <option value="">Prefer not to say</option>
                  <option value="Male">Male</option>
                  <option value="Female">Female</option>
                  <option value="Non-binary">Non-binary</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-400 mb-1">Mobile Number * (OTP Required)</label>
                <div className="flex gap-2">
                  <input required type="tel" value={mobile} onChange={(e) => { setMobile(e.target.value); setMobileToken(""); }} placeholder="+919876500001" className="flex-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                  <button type="button" disabled={busy || !mobile} onClick={sendMobileOtp} className="px-3 rounded-lg bg-amber-500 text-slate-950 font-bold">
                    Send OTP
                  </button>
                </div>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Verify Mobile OTP</label>
                <div className="flex gap-2">
                  <input value={otpCode} onChange={(e) => setOtpCode(e.target.value)} maxLength={6} placeholder="6-digit OTP" className="flex-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2.5 tracking-widest" />
                  <button type="button" disabled={busy || otpCode.length !== 6} onClick={verifyMobileOtp} className="px-3 rounded-lg bg-emerald-500 text-slate-950 font-bold">
                    {mobileToken ? "Verified ✓" : "Verify"}
                  </button>
                </div>
              </div>
            </div>
            {otpSentMsg && <div className="text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded-lg px-3 py-2">{otpSentMsg}</div>}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-400 mb-1">Email Address (optional)</label>
                <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Residential Address *</label>
                <input required value={address} onChange={(e) => setAddress(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
            </div>
          </div>

          {/* 2. Identity & Driving Details */}
          <div className="space-y-3">
            <h2 className="text-sm font-bold text-sky-400 border-b border-slate-800 pb-1">2. Identity &amp; Commercial Driving Licence</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-400 mb-1">Aadhaar Number (12 digits — masked &amp; hashed only) *</label>
                <input required maxLength={16} value={aadhaar} onChange={(e) => setAadhaar(e.target.value)} placeholder="123456789012" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Driving Licence Number *</label>
                <input required value={licenseNum} onChange={(e) => setLicenseNum(e.target.value)} placeholder="DL-01-20220012345" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Licence Issuing Authority *</label>
                <input required value={issuingAuth} onChange={(e) => setIssuingAuth(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Licence Expiry Date *</label>
                <input type="date" required value={expiryDate} onChange={(e) => setExpiryDate(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
            </div>
            <label className="flex items-center gap-2 cursor-pointer text-slate-200">
              <input type="checkbox" checked={commercialAuth} onChange={(e) => setCommercialAuth(e.target.checked)} />
              <span>I confirm valid Commercial Transport Vehicle Authorization (HMV / PSV Badge) *</span>
            </label>
          </div>

          {/* 3. Employment, Bus & Additional Details */}
          <div className="space-y-3">
            <h2 className="text-sm font-bold text-sky-400 border-b border-slate-800 pb-1">3. Employment, Assigned Bus &amp; Emergency Contact</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label className="block text-slate-400 mb-1">Employee / Driver ID *</label>
                <input required value={empCode} onChange={(e) => setEmpCode(e.target.value)} placeholder="DRV-205" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Assigned Bus Number *</label>
                <input required value={busNumber} onChange={(e) => setBusNumber(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Bus Registration Number *</label>
                <input required value={busReg} onChange={(e) => setBusReg(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Bus Type *</label>
                <select value={busType} onChange={(e) => setBusType(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  <option value="Electric">Electric</option>
                  <option value="Hybrid">Hybrid</option>
                  <option value="CNG">CNG</option>
                  <option value="Diesel">Diesel</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Assigned Route *</label>
                <select value={routeCode} onChange={(e) => setRouteCode(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  {["R1", "R2", "R3", "R4", "R5", "R6"].map((r) => <option key={r} value={r}>{r}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Depot / Transport Division *</label>
                <input required value={depot} onChange={(e) => setDepot(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Employment Status *</label>
                <select value={empStatus} onChange={(e) => setEmpStatus(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  <option value="full_time">Full-Time</option>
                  <option value="contract">Contract</option>
                  <option value="probation">Probation</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Emergency Contact *</label>
                <input required value={emergencyContact} onChange={(e) => setEmergencyContact(e.target.value)} placeholder="+919811009988" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Profile Photo (optional, &lt;150KB)</label>
                <input type="file" accept="image/*" onChange={handlePhotoUpload} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
            </div>
          </div>

          <button type="submit" disabled={busy || !mobileToken} className="w-full py-3 rounded-xl bg-amber-500 hover:bg-amber-600 disabled:opacity-45 text-slate-950 font-bold text-sm">
            {busy ? "Submitting Registration..." : "Submit Driver Registration for Admin Approval"}
          </button>
        </form>
      </div>
    </div>
  );
};
