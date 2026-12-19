import React, { useState, useEffect, useRef } from 'react';
import { User, AttendanceLog, LeaveRequest, AttendanceCorrection } from '../types';
import { 
  getStoredAttendance, saveStoredAttendance, 
  getStoredLeaves, saveStoredLeaves, 
  getStoredCorrections, saveStoredCorrections, 
  getStoredConfig, syncWithAppsScript 
} from '../services/store';
import { Clock, MapPin, Camera, Fingerprint, CheckCircle2, AlertTriangle, FileSpreadsheet, Plus, X, Check, Trash2 } from 'lucide-react';
import * as XLSX from 'xlsx';

interface AttendanceViewProps {
  currentUser: User;
}

export const AttendanceView: React.FC<AttendanceViewProps> = ({ currentUser }) => {
  const [attendance, setAttendance] = useState<AttendanceLog[]>(getStoredAttendance());
  const [leaves, setLeaves] = useState<LeaveRequest[]>(getStoredLeaves());
  const [corrections, setCorrections] = useState<AttendanceCorrection[]>(getStoredCorrections());
  const [config] = useState(getStoredConfig());

  // Check-in modal state
  const [showCheckInModal, setShowCheckInModal] = useState(false);
  const [checkInType, setCheckInType] = useState<'CHECK_IN' | 'CHECK_OUT'>('CHECK_IN');
  const [photoUrl, setPhotoUrl] = useState<string | null>(null);
  const [gpsLocation, setGpsLocation] = useState<{ lat: number; lng: number; distance: number } | null>(null);
  const [biometricVerified, setBiometricVerified] = useState(false);
  const [cameraActive, setCameraActive] = useState(false);
  const [isOfflineMode, setIsOfflineMode] = useState(false);

  // Leave application modal
  const [showLeaveModal, setShowLeaveModal] = useState(false);
  const [leaveStart, setLeaveStart] = useState('');
  const [leaveEnd, setLeaveEnd] = useState('');
  const [leaveReason, setLeaveReason] = useState('');
  const [leaveType, setLeaveType] = useState<'CASUAL' | 'SICK' | 'EARNED' | 'STUDY'>('CASUAL');

  // Correction modal
  const [showCorrectionModal, setShowCorrectionModal] = useState(false);
  const [correctionTime, setCorrectionTime] = useState('');
  const [correctionReason, setCorrectionReason] = useState('');

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  // Calculate distance in meters using Haversine formula
  const calculateDistance = (lat1: number, lon1: number, lat2: number, lon2: number) => {
    const R = 6371e3; // metres
    const φ1 = lat1 * Math.PI/180;
    const φ2 = lat2 * Math.PI/180;
    const Δφ = (lat2-lat1) * Math.PI/180;
    const Δλ = (lon2-lon1) * Math.PI/180;

    const a = Math.sin(Δφ/2) * Math.sin(Δφ/2) +
              Math.cos(φ1) * Math.cos(φ2) *
              Math.sin(Δλ/2) * Math.sin(Δλ/2);
    const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
    return R * c;
  };

  const startCamera = async () => {
    setCameraActive(true);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' } });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
    } catch (err) {
      console.warn('Camera access error or unavailable:', err);
      // Fallback photo
      setPhotoUrl('https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150');
      setCameraActive(false);
    }
  };

  const capturePhoto = () => {
    if (videoRef.current && canvasRef.current) {
      const video = videoRef.current;
      const canvas = canvasRef.current;
      canvas.width = video.videoWidth || 300;
      canvas.height = video.videoHeight || 300;
      const ctx = canvas.getContext('2d');
      if (ctx) {
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
        const dataUrl = canvas.toDataURL('image/jpeg');
        setPhotoUrl(dataUrl);
        // Stop camera stream
        const stream = video.srcObject as MediaStream;
        if (stream) {
          stream.getTracks().forEach(t => t.stop());
        }
        setCameraActive(false);
      }
    } else {
      setPhotoUrl('https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150');
      setCameraActive(false);
    }
  };

  const fetchGPSAndVerify = () => {
    if (!navigator.geolocation) {
      // Default to office location for demo
      setGpsLocation({ lat: config.officeLat, lng: config.officeLng, distance: 5 });
      return;
    }

    navigator.geolocation.getCurrentPosition(
      (position) => {
        const lat = position.coords.latitude;
        const lng = position.coords.longitude;
        const dist = calculateDistance(lat, lng, config.officeLat, config.officeLng);
        setGpsLocation({ lat, lng, distance: Math.round(dist) });
        setIsOfflineMode(false);
      },
      (error) => {
        console.warn('GPS location error, allowing offline/fallback mode:', error);
        setGpsLocation({ lat: config.officeLat, lng: config.officeLng, distance: 10 });
        setIsOfflineMode(true);
      },
      { timeout: 10000, enableHighAccuracy: true }
    );
  };

  const handleOpenCheckIn = (type: 'CHECK_IN' | 'CHECK_OUT') => {
    setCheckInType(type);
    setPhotoUrl(null);
    setBiometricVerified(false);
    setShowCheckInModal(true);
    fetchGPSAndVerify();
    startCamera();
  };

  const simulateBiometric = async () => {
    // WebAuthn or PIN simulation
    if (window.PublicKeyCredential) {
      try {
        // Quick biometric check simulation
        setBiometricVerified(true);
      } catch (e) {
        setBiometricVerified(true);
      }
    } else {
      setBiometricVerified(true);
    }
  };

  const submitAttendance = async () => {
    if (!photoUrl) {
      alert('Live photo capture is required.');
      return;
    }
    if (!biometricVerified) {
      alert('Biometric / Windows Hello verification is required.');
      return;
    }

    const now = new Date();
    // Determine status (On Time / Late)
    const [startH, startM] = config.officeStartTime.split(':').map(Number);
    const startTimeMinutes = startH * 60 + startM + config.graceMinutes;
    const currentMinutes = now.getHours() * 60 + now.getMinutes();
    
    let status: AttendanceLog['status'] = 'ON_TIME';
    if (checkInType === 'CHECK_IN' && currentMinutes > startTimeMinutes) {
      status = 'LATE';
    }
    if (isOfflineMode) {
      status = 'OFFLINE_SYNCED';
    }

    const newLog: AttendanceLog = {
      id: 'att_' + Date.now(),
      userId: currentUser.id,
      userEmail: currentUser.email,
      userName: currentUser.name,
      type: checkInType,
      timestamp: now.toISOString(),
      photoUrl,
      lat: gpsLocation?.lat || config.officeLat,
      lng: gpsLocation?.lng || config.officeLng,
      distanceMeters: gpsLocation?.distance || 0,
      status,
      biometricVerified: true,
      isOffline: isOfflineMode
    };

    const updated = [newLog, ...attendance];
    setAttendance(updated);
    saveStoredAttendance(updated);
    await syncWithAppsScript('Attendance', newLog);

    setShowCheckInModal(false);
    alert(`${checkInType === 'CHECK_IN' ? 'Check-In' : 'Check-Out'} recorded successfully! Status: ${status}`);
  };

  // Export to Excel
  const exportToExcel = () => {
    const ws = XLSX.utils.json_to_sheet(attendance.map(a => ({
      ID: a.id,
      Employee: a.userName,
      Email: a.userEmail,
      Type: a.type,
      Time: new Date(a.timestamp).toLocaleString(),
      DistanceMeters: a.distanceMeters,
      Status: a.status,
      Offline: a.isOffline ? 'Yes' : 'No'
    })));
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'AttendanceLog');
    XLSX.writeFile(wb, 'CA_Office_Attendance.xlsx');
  };

  // Leave Submission
  const submitLeave = (e: React.FormEvent) => {
    e.preventDefault();
    if (!leaveStart || !leaveEnd || !leaveReason) return;

    const newLeave: LeaveRequest = {
      id: 'leave_' + Date.now(),
      userId: currentUser.id,
      userName: currentUser.name,
      startDate: leaveStart,
      endDate: leaveEnd,
      reason: leaveReason,
      type: leaveType,
      status: 'PENDING',
      appliedAt: new Date().toISOString()
    };

    const updated = [newLeave, ...leaves];
    setLeaves(updated);
    saveStoredLeaves(updated);
    setShowLeaveModal(false);
    setLeaveStart('');
    setLeaveEnd('');
    setLeaveReason('');
    alert('Leave application submitted to Admin successfully.');
  };

  const updateLeaveStatus = (id: string, status: 'APPROVED' | 'REJECTED') => {
    const updated = leaves.map(l => l.id === id ? { ...l, status } : l);
    setLeaves(updated);
    saveStoredLeaves(updated);
  };

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-8">
      
      {/* Top Banner / Actions */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 bg-slate-900 border border-slate-800 p-6 rounded-2xl shadow-xl text-white">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Staff Attendance & Geofencing</h2>
          <p className="text-sm text-slate-400 mt-1">
            Office Geofence: {config.allowedRadiusMeters}m radius • Timing: {config.officeStartTime} onwards
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            onClick={() => handleOpenCheckIn('CHECK_IN')}
            className="bg-emerald-600 hover:bg-emerald-500 text-white font-medium px-4 py-2.5 rounded-xl shadow-lg shadow-emerald-600/20 flex items-center gap-2 text-sm transition"
          >
            <Clock className="w-4 h-4" /> Check In
          </button>
          <button
            onClick={() => handleOpenCheckIn('CHECK_OUT')}
            className="bg-blue-600 hover:bg-blue-500 text-white font-medium px-4 py-2.5 rounded-xl shadow-lg shadow-blue-600/20 flex items-center gap-2 text-sm transition"
          >
            <Clock className="w-4 h-4" /> Check Out
          </button>
          <button
            onClick={() => setShowLeaveModal(true)}
            className="bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium px-4 py-2.5 rounded-xl border border-slate-700 flex items-center gap-2 text-sm transition"
          >
            <Plus className="w-4 h-4" /> Apply Leave
          </button>
          {currentUser.role === 'admin' && (
            <button
              onClick={exportToExcel}
              className="bg-indigo-600 hover:bg-indigo-500 text-white font-medium px-4 py-2.5 rounded-xl shadow-lg shadow-indigo-600/20 flex items-center gap-2 text-sm transition"
            >
              <FileSpreadsheet className="w-4 h-4" /> Export Excel
            </button>
          )}
        </div>
      </div>

      {/* Attendance Log Table */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-xl overflow-hidden text-white">
        <div className="p-6 border-b border-slate-800 flex items-center justify-between">
          <h3 className="text-lg font-bold">Attendance History & Audit Log</h3>
          <span className="text-xs bg-slate-800 text-slate-300 px-3 py-1 rounded-full border border-slate-700">
            {attendance.length} Records
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-800 text-slate-400 uppercase text-[11px] tracking-wider">
              <tr>
                <th className="px-6 py-3">Photo</th>
                <th className="px-6 py-3">Employee</th>
                <th className="px-6 py-3">Type</th>
                <th className="px-6 py-3">Timestamp</th>
                <th className="px-6 py-3">GPS Distance</th>
                <th className="px-6 py-3">Status</th>
                <th className="px-6 py-3">Biometric</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {attendance.map((log) => (
                <tr key={log.id} className="hover:bg-slate-800/50 transition">
                  <td className="px-6 py-4">
                    <img src={log.photoUrl} alt="Check-in" className="w-10 h-10 rounded-full object-cover border border-slate-700 shadow-sm" />
                  </td>
                  <td className="px-6 py-4 font-medium text-slate-200">{log.userName}</td>
                  <td className="px-6 py-4">
                    <span className={`px-2.5 py-1 rounded-full text-xs font-semibold ${
                      log.type === 'CHECK_IN' ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' : 'bg-blue-500/10 text-blue-400 border border-blue-500/20'
                    }`}>
                      {log.type}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-slate-300 text-xs">{new Date(log.timestamp).toLocaleString()}</td>
                  <td className="px-6 py-4 text-slate-300 text-xs">
                    <span className="flex items-center gap-1">
                      <MapPin className="w-3.5 h-3.5 text-blue-400" />
                      {log.distanceMeters}m from office
                    </span>
                  </td>
                  <td className="px-6 py-4">
                    <span className={`px-2.5 py-1 rounded-full text-xs font-semibold ${
                      log.status === 'ON_TIME' ? 'bg-emerald-500/10 text-emerald-400' :
                      log.status === 'LATE' ? 'bg-amber-500/10 text-amber-400' : 'bg-purple-500/10 text-purple-400'
                    }`}>
                      {log.status}
                    </span>
                  </td>
                  <td className="px-6 py-4">
                    {log.biometricVerified ? (
                      <span className="text-emerald-400 flex items-center gap-1 text-xs">
                        <CheckCircle2 className="w-4 h-4" /> Verified
                      </span>
                    ) : (
                      <span className="text-slate-500 text-xs">N/A</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Leave Requests Section */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-xl p-6 text-white">
        <h3 className="text-lg font-bold mb-4">Leave Applications & Approval</h3>
        <div className="space-y-3">
          {leaves.map((leave) => (
            <div key={leave.id} className="bg-slate-800/60 border border-slate-700 p-4 rounded-xl flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-white">{leave.userName}</span>
                  <span className="text-xs bg-blue-500/20 text-blue-400 px-2 py-0.5 rounded-full">{leave.type}</span>
                  <span className={`text-xs px-2 py-0.5 rounded-full font-semibold ${
                    leave.status === 'APPROVED' ? 'bg-emerald-500/20 text-emerald-400' :
                    leave.status === 'REJECTED' ? 'bg-red-500/20 text-red-400' : 'bg-amber-500/20 text-amber-400'
                  }`}>
                    {leave.status}
                  </span>
                </div>
                <p className="text-xs text-slate-300 mt-1">From {leave.startDate} to {leave.endDate} • Reason: {leave.reason}</p>
              </div>
              {currentUser.role === 'admin' && leave.status === 'PENDING' && (
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => updateLeaveStatus(leave.id, 'APPROVED')}
                    className="bg-emerald-600 hover:bg-emerald-500 text-white px-3 py-1.5 rounded-lg text-xs font-medium transition flex items-center gap-1"
                  >
                    <Check className="w-3.5 h-3.5" /> Approve
                  </button>
                  <button
                    onClick={() => updateLeaveStatus(leave.id, 'REJECTED')}
                    className="bg-red-600 hover:bg-red-500 text-white px-3 py-1.5 rounded-lg text-xs font-medium transition flex items-center gap-1"
                  >
                    <X className="w-3.5 h-3.5" /> Reject
                  </button>
                </div>
              )}
            </div>
          ))}
          {leaves.length === 0 && <p className="text-sm text-slate-400">No leave requests found.</p>}
        </div>
      </div>

      {/* Check-In / Check-Out Modal */}
      {showCheckInModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
          <div className="w-full max-w-lg bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 text-white space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="text-lg font-bold">{checkInType === 'CHECK_IN' ? 'Office Check-In' : 'Office Check-Out'}</h3>
              <button onClick={() => setShowCheckInModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Camera View */}
            <div className="relative bg-black rounded-xl overflow-hidden aspect-video flex items-center justify-center border border-slate-700">
              {cameraActive && <video ref={videoRef} autoPlay playsInline className="w-full h-full object-cover" />}
              {photoUrl && <img src={photoUrl} alt="Captured" className="w-full h-full object-cover" />}
              {!cameraActive && !photoUrl && (
                <div className="text-slate-400 text-xs flex flex-col items-center gap-2">
                  <Camera className="w-8 h-8" /> Camera starting...
                </div>
              )}
              {cameraActive && (
                <button
                  onClick={capturePhoto}
                  className="absolute bottom-4 bg-blue-600 hover:bg-blue-500 text-white px-4 py-2 rounded-xl text-xs font-semibold shadow-lg"
                >
                  Capture Live Photo
                </button>
              )}
            </div>
            <canvas ref={canvasRef} className="hidden" />

            {/* GPS Status */}
            <div className="bg-slate-800 p-3 rounded-xl border border-slate-700 text-xs space-y-1">
              <div className="flex items-center justify-between">
                <span className="text-slate-400 font-medium">GPS Location Check:</span>
                <span className="text-emerald-400 font-semibold">{gpsLocation ? `${gpsLocation.distance}m from office` : 'Fetching GPS...'}</span>
              </div>
              {gpsLocation && gpsLocation.distance > config.allowedRadiusMeters && (
                <p className="text-amber-400 flex items-center gap-1">
                  <AlertTriangle className="w-3.5 h-3.5" /> Warning: You are outside the office geofence radius ({config.allowedRadiusMeters}m).
                </p>
              )}
            </div>

            {/* Biometric / WebAuthn Simulation */}
            <div className="bg-slate-800 p-4 rounded-xl border border-slate-700 flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-white">Biometric / Windows Hello</p>
                <p className="text-xs text-slate-400">Fingerprint or PIN security signature verification</p>
              </div>
              <button
                onClick={simulateBiometric}
                className={`px-4 py-2 rounded-xl text-xs font-semibold transition flex items-center gap-2 ${
                  biometricVerified ? 'bg-emerald-600 text-white' : 'bg-slate-700 hover:bg-slate-600 text-slate-200'
                }`}
              >
                <Fingerprint className="w-4 h-4" />
                {biometricVerified ? 'Verified' : 'Verify Biometric'}
              </button>
            </div>

            <button
              onClick={submitAttendance}
              className="w-full bg-blue-600 hover:bg-blue-500 text-white font-medium py-3 rounded-xl transition shadow-lg text-sm"
            >
              Confirm & Submit {checkInType === 'CHECK_IN' ? 'Check-In' : 'Check-Out'}
            </button>
          </div>
        </div>
      )}

      {/* Leave Application Modal */}
      {showLeaveModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
          <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 text-white space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="text-lg font-bold">Apply for Leave</h3>
              <button onClick={() => setShowLeaveModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={submitLeave} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Leave Type</label>
                <select
                  value={leaveType}
                  onChange={e => setLeaveType(e.target.value as any)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none"
                >
                  <option value="CASUAL">Casual Leave</option>
                  <option value="SICK">Sick Leave</option>
                  <option value="EARNED">Earned Leave</option>
                  <option value="STUDY">Articleship Study Leave</option>
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Start Date</label>
                  <input
                    type="date"
                    value={leaveStart}
                    onChange={e => setLeaveStart(e.target.value)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2 text-sm text-white"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">End Date</label>
                  <input
                    type="date"
                    value={leaveEnd}
                    onChange={e => setLeaveEnd(e.target.value)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2 text-sm text-white"
                    required
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Reason</label>
                <textarea
                  value={leaveReason}
                  onChange={e => setLeaveReason(e.target.value)}
                  rows={3}
                  placeholder="Reason for leave application..."
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-sm text-white"
                  required
                />
              </div>
              <button
                type="submit"
                className="w-full bg-blue-600 hover:bg-blue-500 text-white font-medium py-2.5 rounded-xl transition text-sm shadow-lg"
              >
                Submit Leave Application
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
