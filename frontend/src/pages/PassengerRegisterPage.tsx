import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, UserPlus } from "lucide-react";
import apiClient from "../api/client";
import { useAuth } from "../context/AuthContext";

export const PassengerRegisterPage: React.FC = () => {
  const { setSessionFromToken } = useAuth();
  const navigate = useNavigate();

  // Personal details
  const [fullName, setFullName] = useState("");
  const [dob, setDob] = useState("1997-05-10");
  const [gender, setGender] = useState("");
  const [mobile, setMobile] = useState("");
  const [email, setEmail] = useState("");
  const [address, setAddress] = useState("");

  // Mobile OTP verification
  const [otpCode, setOtpCode] = useState("");
  const [otpSentMsg, setOtpSentMsg] = useState("");
  const [mobileToken, setMobileToken] = useState("");

  // Optional identity & additional details (Aadhaar is strictly optional)
  const [passType, setPassType] = useState("commuter");
  const [optIdType, setOptIdType] = useState("none");
  const [optIdNumber, setOptIdNumber] = useState("");
  const [emergencyContact, setEmergencyContact] = useState("");
  const [photoData, setPhotoData] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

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
      const res = await apiClient.post("/auth/passenger/register/otp-request", {
        mobile_number: mobile.trim(),
        purpose: "passenger_register",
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
      const res = await apiClient.post("/auth/passenger/register/otp-verify", {
        mobile_number: mobile.trim(),
        otp_code: otpCode.trim(),
        purpose: "passenger_register",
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
      setError("Please verify your mobile number via OTP first.");
      return;
    }
    setBusy(true);
    try {
      const res = await apiClient.post("/passengers/register", {
        full_name: fullName,
        date_of_birth: dob,
        gender: gender || null,
        mobile_number: mobile,
        email: email || null,
        residential_address: address || null,
        optional_id_type: optIdType,
        optional_id_number: optIdType !== "none" ? optIdNumber : null,
        emergency_contact: emergencyContact || null,
        profile_photo_url: photoData,
        pass_type: passType,
        mobile_verification_token: mobileToken,
      });
      setSessionFromToken(res.data.access_token, res.data.user);
      navigate("/passenger");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 py-8 px-4">
      <div className="max-w-2xl mx-auto bg-[#121c31] border border-slate-800 rounded-2xl p-6 md:p-8 space-y-5 shadow-2xl">
        <Link to="/login/passenger" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-emerald-400">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Passenger Login
        </Link>

        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 grid place-items-center">
            <UserPlus className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-2xl font-bold">New Passenger Registration</h1>
            <p className="text-xs text-slate-400">
              Quick, accessible sign-up with mobile OTP verification — Aadhaar is completely optional
            </p>
          </div>
        </div>

        {error && <div className="text-xs bg-rose-500/15 border border-rose-500/40 text-rose-300 px-3 py-2 rounded-lg">{error}</div>}

        <form onSubmit={handleSubmit} className="space-y-5 text-xs">
          {/* Personal Details */}
          <div className="space-y-3">
            <h2 className="text-sm font-bold text-emerald-400 border-b border-slate-800 pb-1">1. Personal Details &amp; Mobile Verification</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label className="block text-slate-400 mb-1">Full Name *</label>
                <input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Maya Verma" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Date of Birth *</label>
                <input type="date" required value={dob} onChange={(e) => setDob(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Gender (optional)</label>
                <select value={gender} onChange={(e) => setGender(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  <option value="">Prefer not to say</option>
                  <option value="Female">Female</option>
                  <option value="Male">Male</option>
                  <option value="Non-binary">Non-binary</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-400 mb-1">Mobile Number * (OTP Required)</label>
                <div className="flex gap-2">
                  <input required type="tel" value={mobile} onChange={(e) => { setMobile(e.target.value); setMobileToken(""); }} placeholder="+919876511122" className="flex-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                  <button type="button" disabled={busy || !mobile} onClick={sendMobileOtp} className="px-3 rounded-lg bg-emerald-500 text-slate-950 font-bold">
                    Send OTP
                  </button>
                </div>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Verify Mobile OTP</label>
                <div className="flex gap-2">
                  <input value={otpCode} onChange={(e) => setOtpCode(e.target.value)} maxLength={6} placeholder="6-digit OTP" className="flex-1 bg-[#0a101d] border border-slate-800 rounded-lg p-2.5 tracking-widest" />
                  <button type="button" disabled={busy || otpCode.length !== 6} onClick={verifyMobileOtp} className="px-3 rounded-lg bg-sky-500 text-white font-bold">
                    {mobileToken ? "Verified ✓" : "Verify"}
                  </button>
                </div>
              </div>
            </div>
            {otpSentMsg && <div className="text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded-lg px-3 py-2">{otpSentMsg}</div>}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-400 mb-1">Email Address (optional)</label>
                <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="maya@example.com" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Residential Address (optional)</label>
                <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="Optional neighborhood / address" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
            </div>
          </div>

          {/* Optional Identity & Additional Information */}
          <div className="space-y-3">
            <h2 className="text-sm font-bold text-emerald-400 border-b border-slate-800 pb-1">2. Pass &amp; Optional Details</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label className="block text-slate-400 mb-1">Transit Pass Type</label>
                <select value={passType} onChange={(e) => setPassType(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  <option value="commuter">Standard Commuter</option>
                  <option value="student">Student Pass</option>
                  <option value="senior">Senior Citizen Pass</option>
                  <option value="day_pass">Day Pass</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Optional Identity Method</label>
                <select value={optIdType} onChange={(e) => setOptIdType(e.target.value)} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5">
                  <option value="none">None (Skip ID verification)</option>
                  <option value="student_id">Student ID (for discount)</option>
                  <option value="senior_id">Senior Citizen Card</option>
                  <option value="passport_or_voter">Passport / Voter ID</option>
                  <option value="aadhaar_optional">Aadhaar (Optional — masked only)</option>
                </select>
              </div>
              {optIdType !== "none" && (
                <div>
                  <label className="block text-slate-400 mb-1">Optional ID Reference</label>
                  <input value={optIdNumber} onChange={(e) => setOptIdNumber(e.target.value)} placeholder="Optional ID #" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-400 mb-1">Emergency Contact (optional)</label>
                <input value={emergencyContact} onChange={(e) => setEmergencyContact(e.target.value)} placeholder="+919811000000" className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2.5" />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Profile Photograph (optional, &lt;150KB)</label>
                <input type="file" accept="image/*" onChange={handlePhotoUpload} className="w-full bg-[#0a101d] border border-slate-800 rounded-lg p-2" />
              </div>
            </div>
          </div>

          <button type="submit" disabled={busy || !mobileToken} className="w-full py-3 rounded-xl bg-emerald-500 hover:bg-emerald-600 disabled:opacity-45 text-slate-950 font-bold text-sm">
            {busy ? "Creating Account..." : "Create Passenger Account & Open Dashboard"}
          </button>
        </form>
      </div>
    </div>
  );
};
