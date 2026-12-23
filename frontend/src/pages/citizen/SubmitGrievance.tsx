import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, LocateFixed, MapPin, Send, Sparkles } from 'lucide-react';
import { apiFetch } from '../../api';
import { AIAnalysisCard } from '../../components/AIAnalysisCard';
import { MapView } from '../../components/MapView';
import { MultimodalInput, type StagedAttachment } from '../../components/MultimodalInput';
import { useToast } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useLang } from '../../context/LangContext';
import { INDIAN_STATES, type GrievanceDetail, type MultimodalAnalyzeResponse } from '../../types';

export const SubmitGrievance: React.FC = () => {
  const { user } = useAuth();
  const { lang: uiLang, t } = useLang();
  const [searchParams] = useSearchParams();
  const toast = useToast();

  const [language, setLanguage] = useState(user?.preferred_lang || uiLang || 'en');
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const [voiceTranscript, setVoiceTranscript] = useState('');
  const [attachments, setAttachments] = useState<StagedAttachment[]>([]);

  const [stateVal, setStateVal] = useState(user?.state || 'Telangana');
  const [district, setDistrict] = useState(user?.district || 'Hyderabad');
  const [mandal, setMandal] = useState(user?.mandal || '');
  const [ward, setWard] = useState(user?.ward || '');
  const [address, setAddress] = useState('');
  const [pin, setPin] = useState<[number, number] | null>([17.4486, 78.3908]);
  const [mapZoom, setMapZoom] = useState(12);
  const [locating, setLocating] = useState(false);
  const [locStatus, setLocStatus] = useState('');

  const [analysis, setAnalysis] = useState<MultimodalAnalyzeResponse | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [submitted, setSubmitted] = useState<GrievanceDetail | null>(null);

  useEffect(() => {
    setLanguage(uiLang);
  }, [uiLang]);

  useEffect(() => {
    const preset = searchParams.get('preset');
    if (preset === 'drain_road') {
      setTitle('Drainage leakage damaging the road');
      setText('Drainage sewage is leaking onto the main road, causing stagnant water and deep road potholes.');
    } else if (preset === 'elec_water') {
      setTitle('Power failure affecting water supply');
      setText('Power outage has stopped the water pump, leaving our area without electricity and drinking water.');
    } else if (preset === 'pole_road') {
      setTitle('Fallen electric pole blocking road');
      setText('An electric pole has fallen across the main road with exposed wires obstructing traffic.');
    } else if (preset === 'pipe_drain_road') {
      setTitle('Damaged water pipeline flooding road and leaving mud');
      setText('Main water pipeline burst causing mud accumulation, stagnant water, and road asphalt damage.');
    } else if (preset === 'garbage_drain') {
      setTitle('Garbage pileup blocking drainage');
      setText('Uncollected garbage is blocking the stormwater drain and causing overflowing dirty water.');
    } else if (preset === 'water') {
      setTitle('Drinking water supply problem');
    } else if (preset === 'elec') {
      setTitle('Electricity power outage or wire hazard');
    } else if (preset === 'road') {
      setTitle('Road damage or pothole issue');
    } else if (preset === 'streetlights') {
      setTitle('Streetlights not working on road');
    }
  }, [searchParams]);

  const reverseGeocode = async (lat: number, lng: number) => {
    try {
      const resp = await fetch(
        `https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lng}&zoom=18&addressdetails=1`,
        { headers: { Accept: 'application/json' } }
      );
      if (!resp.ok) throw new Error('Geocoder unavailable');
      const data = await resp.json();
      const addr = data?.address || {};
      const detectedState = addr.state || '';
      const detectedDistrict = addr.state_district || addr.county || addr.city || addr.town || '';
      const detectedMandal = addr.suburb || addr.municipality || addr.city_district || addr.town || addr.village || '';
      const detectedWard = addr.neighbourhood || addr.quarter || addr.road || '';
      if (detectedState) setStateVal(detectedState);
      if (detectedDistrict) setDistrict(detectedDistrict.replace(/ district$/i, '').trim());
      if (detectedMandal) setMandal(detectedMandal);
      if (detectedWard) setWard(detectedWard);
      if (data?.display_name) setAddress(data.display_name.slice(0, 260));
      setLocStatus(`Detected: ${detectedMandal ? detectedMandal + ', ' : ''}${detectedDistrict || lat + ', ' + lng}`);
      toast.push('Location and address detected!', 'success');
    } catch {
      setLocStatus(`GPS pinned at ${lat.toFixed(5)}, ${lng.toFixed(5)} (enter street name manually if needed)`);
      toast.push('GPS coordinates pinned on map.', 'success');
    }
  };

  const useMyLocation = () => {
    if (!navigator.geolocation) {
      setLocStatus('GPS is not supported in this browser. Click the map to pin your location.');
      toast.push('GPS not supported on this browser.', 'error');
      return;
    }
    setLocating(true);
    setLocStatus('Detecting your GPS location...');
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const lat = Number(pos.coords.latitude.toFixed(5));
        const lng = Number(pos.coords.longitude.toFixed(5));
        setPin([lat, lng]);
        setMapZoom(16);
        await reverseGeocode(lat, lng);
        setLocating(false);
      },
      (err) => {
        const msg =
          err.code === err.PERMISSION_DENIED
            ? 'Location permission blocked by browser. Allow location access or click directly on the map.'
            : err.code === err.TIMEOUT
            ? 'Location request timed out. Try again or click directly on the map.'
            : 'Unable to detect GPS location. Click directly on the map to pin your spot.';
        setLocStatus(msg);
        toast.push(msg, 'error');
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 0 }
    );
  };

  const handleMapPick = async (lat: number, lng: number) => {
    setPin([lat, lng]);
    setMapZoom(15);
    await reverseGeocode(lat, lng);
  };

  const runAIAnalysis = async (): Promise<MultimodalAnalyzeResponse | null> => {
    if (!text.trim() && !voiceTranscript.trim() && attachments.length === 0) {
      toast.push('Please describe your issue using text, voice, photo, video, or audio.', 'error');
      return null;
    }
    const mediaCaptions = attachments.map((a) => (a.caption || '').trim()).filter(Boolean);
    const ai = await apiFetch<MultimodalAnalyzeResponse>('/api/ai/analyze-multimodal', {
      method: 'POST',
      body: JSON.stringify({
        text: `${title}. ${text}`.trim(),
        voice_transcript: voiceTranscript,
        language,
        state: stateVal,
        district,
        mandal,
        ward,
        latitude: pin?.[0] ?? null,
        longitude: pin?.[1] ?? null,
        attachment_ids: attachments.map((a) => a.id),
        image_labels: mediaCaptions,
      }),
    });
    setAnalysis(ai);
    return ai;
  };

  const handleAnalyzeClick = async () => {
    setAnalyzing(true);
    try {
      const ai = await runAIAnalysis();
      if (ai) toast.push('AI analysis complete — see routed department(s) below.', 'success');
    } catch (err: any) {
      toast.push(err.message || 'AI analysis failed.', 'error');
    } finally {
      setAnalyzing(false);
    }
  };

  const submitWithAI = async () => {
    if (!text.trim() && !voiceTranscript.trim() && attachments.length === 0) {
      toast.push('Please describe your issue using text, voice, photo, video, or audio.', 'error');
      return;
    }
    setBusy(true);
    try {
      const ai = analysis || (await runAIAnalysis());
      if (!ai) return;

      const res = await apiFetch<GrievanceDetail>('/api/grievances', {
        method: 'POST',
        body: JSON.stringify({
          title: title.trim() || ai.detected_issue.slice(0, 120),
          description: text,
          voice_transcript: voiceTranscript,
          original_language: language,
          primary_department_id: ai.primary_department_id,
          primary_sector: ai.primary_sector,
          state: stateVal,
          district,
          mandal,
          ward,
          address_text: address,
          latitude: pin?.[0] ?? null,
          longitude: pin?.[1] ?? null,
          attachment_ids: attachments.map((a) => a.id),
          analysis_id: ai.analysis_id,
          enable_multi_dept: (ai.additional_sectors || []).length > 0,
          additional_sectors: ai.additional_sectors || [],
        }),
      });
      setSubmitted(res);
      toast.push(`Submitted! AI routed & notified departments (${res.tracking_id}).`, 'success');
    } catch (err: any) {
      toast.push(err.message || 'Submission failed.', 'error');
    } finally {
      setBusy(false);
    }
  };

  if (submitted) {
    const notifiedDepts = submitted.subtasks.length > 0
      ? submitted.subtasks.map((s) => ({ dept: s.department_name, officer: s.assigned_officer_name, code: s.task_code }))
      : [{ dept: submitted.primary_department_name, officer: submitted.assigned_officer_name, code: '' }];

    return (
      <div className="max-w-[680px] mx-auto rounded-[12px] border border-[#E2E8F0] bg-white p-8 text-center space-y-5">
        <CheckCircle2 className="w-11 h-11 text-[#15803D] mx-auto" />
        <div className="space-y-1">
          <h1 className="text-[24px] font-semibold text-[#0B1F3A]">Complaint Submitted</h1>
          <p className="text-[14px] text-slate-600">
            AI automatically routed your complaint and notified all responsible department(s).
          </p>
        </div>
        <div className="text-[22px] font-semibold text-[#1D4ED8] tabular-nums">{submitted.tracking_id}</div>

        <div className="text-left rounded-[10px] border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-2">
          <div className="text-[12px] font-medium uppercase tracking-wide text-slate-500">
            Notified Department(s)
          </div>
          {notifiedDepts.map((d, i) => (
            <div key={i} className="flex flex-wrap items-center justify-between gap-2 text-[14px] text-[#0B1F3A]">
              <span className="font-semibold">{d.dept}</span>
              <span className="text-[12px] text-slate-600">
                {d.officer ? `Officer: ${d.officer}` : 'Assigned to department queue'}
                {d.code ? ` · ${d.code}` : ''}
              </span>
            </div>
          ))}
        </div>

        <div className="flex flex-wrap justify-center gap-3 pt-1">
          <Link to={`/citizen/grievances/${submitted.id}`} className="px-5 h-10 inline-flex items-center rounded-[8px] bg-[#1D4ED8] text-white text-[14px] font-medium">
            Track Progress
          </Link>
          <button
            onClick={() => {
              setSubmitted(null);
              setAnalysis(null);
              setTitle('');
              setText('');
              setVoiceTranscript('');
              setAttachments([]);
              setLocStatus('');
            }}
            className="px-5 h-10 rounded-[8px] border border-[#E2E8F0] text-[14px] font-medium text-[#0B1F3A]"
          >
            Report Another Issue
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-[680px] mx-auto space-y-6">
      <div>
        <h1 className="text-[28px] font-semibold text-[#0B1F3A]">Submit a Grievance</h1>
        <p className="text-[14px] text-slate-600 mt-1">
          Share your issue using text, voice, photo, video, or audio. AI automatically detects and notifies all needed departments.
        </p>
      </div>

      {/* Step 1: Describe / Upload */}
      <section className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-4">
        <h2 className="text-[16px] font-semibold text-[#0B1F3A]">1. Tell Us What Happened</h2>
        <MultimodalInput
          language={language}
          onLanguageChange={setLanguage}
          title={title}
          onTitleChange={setTitle}
          text={text}
          onTextChange={setText}
          voiceTranscript={voiceTranscript}
          onVoiceTranscriptChange={setVoiceTranscript}
          attachments={attachments}
          onAttachmentsChange={setAttachments}
        />

        <button
          type="button"
          disabled={analyzing || busy}
          onClick={handleAnalyzeClick}
          className="w-full inline-flex items-center justify-center gap-2 px-5 h-11 rounded-[8px] border border-[#0B1F3A] bg-white text-[#0B1F3A] text-[14px] font-medium hover:bg-[#F8FAFC] disabled:opacity-50 transition"
        >
          <Sparkles className="w-4 h-4" />
          {analyzing ? 'Analyzing...' : 'Analyze with AI'}
        </button>
      </section>

      {analysis && <AIAnalysisCard analysis={analysis} />}

      {/* Step 2: Detect Location + Submit */}
      <section className="rounded-[12px] border border-[#E2E8F0] bg-white p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-[16px] font-semibold text-[#0B1F3A]">2. Location</h2>
          <button
            type="button"
            onClick={useMyLocation}
            disabled={locating}
            className="inline-flex items-center gap-1.5 px-4 h-10 rounded-[8px] bg-[#0B1F3A] text-white text-[13px] font-medium hover:bg-slate-800 disabled:opacity-50"
          >
            <LocateFixed className="w-4 h-4" /> {locating ? 'Detecting...' : t('useLocation')}
          </button>
        </div>

        {locStatus && (
          <div className="flex items-start gap-2 rounded-[8px] border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-[12px] text-slate-700">
            <MapPin className="w-4 h-4 shrink-0 mt-0.5 text-[#1D4ED8]" />
            <span>{locStatus}</span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <select value={stateVal} onChange={(e) => setStateVal(e.target.value)} className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[14px]">
            {!INDIAN_STATES.includes(stateVal) && stateVal && <option value={stateVal}>{stateVal}</option>}
            {INDIAN_STATES.map((s) => <option key={s}>{s}</option>)}
          </select>
          <input value={district} onChange={(e) => setDistrict(e.target.value)} placeholder="District" className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[14px]" />
          <input value={mandal} onChange={(e) => setMandal(e.target.value)} placeholder="Mandal / Municipality" className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[14px]" />
          <input value={ward} onChange={(e) => setWard(e.target.value)} placeholder="Ward / Village" className="h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[14px]" />
        </div>
        <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="Landmark / Street (auto-filled by GPS or type manually)" className="w-full h-10 px-3 rounded-[8px] border border-[#E2E8F0] text-[14px]" />
        <p className="text-[12px] text-slate-500">Tap the button above for GPS or click anywhere on the map to pin your exact spot.</p>
        <MapView
          center={pin || [17.4486, 78.3908]}
          zoom={mapZoom}
          height={260}
          selectable
          selectedPin={pin}
          onSelectPin={handleMapPick}
        />

        <button
          type="button"
          disabled={busy || analyzing}
          onClick={submitWithAI}
          className="w-full inline-flex items-center justify-center gap-2 h-12 rounded-[8px] bg-[#1D4ED8] text-white text-[15px] font-medium hover:bg-blue-800 disabled:opacity-50 transition"
        >
          <Send className="w-4 h-4" />
          {busy ? 'AI is routing & notifying departments...' : t('submitMyComplaint')}
        </button>
      </section>
    </div>
  );
};
