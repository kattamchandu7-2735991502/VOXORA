import React, { useRef, useState } from 'react';
import { Camera, FileText, Mic, MicOff, Paperclip, Trash2, UploadCloud, Video } from 'lucide-react';
import { apiFetch } from '../api';
import { LANGUAGES } from '../types';
import { useToast } from './ui';

export interface StagedAttachment {
  id: number;
  file_type: 'image' | 'audio' | 'video' | 'pdf';
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  extracted_text: string;
  preview_url?: string;
  caption?: string;
}

interface MultimodalInputProps {
  language: string;
  onLanguageChange: (lang: string) => void;
  title: string;
  onTitleChange: (v: string) => void;
  text: string;
  onTextChange: (v: string) => void;
  voiceTranscript: string;
  onVoiceTranscriptChange: (v: string) => void;
  attachments: StagedAttachment[];
  onAttachmentsChange: (list: StagedAttachment[]) => void;
}

export const MultimodalInput: React.FC<MultimodalInputProps> = ({
  language,
  onLanguageChange,
  title,
  onTitleChange,
  text,
  onTextChange,
  voiceTranscript,
  onVoiceTranscriptChange,
  attachments,
  onAttachmentsChange,
}) => {
  const toast = useToast();
  const [recording, setRecording] = useState(false);
  const [uploading, setUploading] = useState(false);
  const recRef = useRef<any>(null);

  const toggleRecording = () => {
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      toast.push('Live mic speech API is unavailable in this browser. Upload an audio clip or type transcript below.', 'info');
      return;
    }
    if (recording && recRef.current) {
      recRef.current.stop();
      setRecording(false);
      return;
    }
    const langObj = LANGUAGES.find((l) => l.code === language);
    const recognition = new SpeechRec();
    recognition.lang = langObj?.speech || 'en-IN';
    recognition.continuous = true;
    recognition.interimResults = false;
    recognition.onresult = (event: any) => {
      let chunk = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        chunk += event.results[i][0].transcript + ' ';
      }
      onVoiceTranscriptChange((voiceTranscript + ' ' + chunk).trim());
    };
    recognition.onerror = () => {
      setRecording(false);
      toast.push('Microphone stopped or permission denied.', 'error');
    };
    recognition.onend = () => setRecording(false);
    recRef.current = recognition;
    recognition.start();
    setRecording(true);
  };

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    if (attachments.length + fileList.length > 4) {
      toast.push('You can attach up to 4 files.', 'error');
      return;
    }
    setUploading(true);
    try {
      const added: StagedAttachment[] = [];
      for (const file of Array.from(fileList)) {
        const fd = new FormData();
        fd.append('file', file);
        const res = await apiFetch<StagedAttachment>('/api/ai/upload-stage', { method: 'POST', body: fd });
        const preview_url =
          res.file_type === 'image' || res.file_type === 'video' || res.file_type === 'audio'
            ? URL.createObjectURL(file)
            : undefined;
        added.push({ ...res, preview_url, caption: '' });
      }
      onAttachmentsChange([...attachments, ...added]);
      toast.push(`${added.length} file(s) attached. Add an optional note below each file to help AI suggest departments.`, 'success');
    } catch (err: any) {
      toast.push(err.message || 'Upload failed.', 'error');
    } finally {
      setUploading(false);
    }
  };

  const updateCaption = (id: number, caption: string) => {
    onAttachmentsChange(attachments.map((a) => (a.id === id ? { ...a, caption } : a)));
  };

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="sm:col-span-2">
          <label className="block text-[13px] font-medium text-[#0B1F3A] mb-1.5">Short Title</label>
          <input
            type="text"
            value={title}
            onChange={(e) => onTitleChange(e.target.value)}
            placeholder="e.g., Drainage leakage damaging main road"
            className="w-full h-11 px-3.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[14px]"
          />
        </div>
        <div>
          <label className="block text-[13px] font-medium text-[#0B1F3A] mb-1.5">Language</label>
          <select
            value={language}
            onChange={(e) => onLanguageChange(e.target.value)}
            className="w-full h-11 px-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[14px]"
          >
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>{l.label}</option>
            ))}
          </select>
        </div>
      </div>

      <div>
        <label className="block text-[13px] font-medium text-[#0B1F3A] mb-1.5">
          Text Description <span className="text-slate-400 font-normal">(optional if using photo, video, or audio)</span>
        </label>
        <textarea
          rows={3}
          value={text}
          onChange={(e) => onTextChange(e.target.value)}
          placeholder="Describe what happened. Even if 2+ departments are needed (like drainage leak + road), write it in one box."
          className="w-full p-3.5 rounded-[8px] border border-[#E2E8F0] bg-white text-[14px]"
        />
      </div>

      {/* Voice / Audio Input */}
      <div className="rounded-[10px] border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-[14px] font-medium text-[#0B1F3A]">Voice / Audio Input</div>
            <div className="text-[12px] text-slate-500">Speak directly or upload audio (MP3, WAV, WEBM, M4A, OGG · max 10 MB)</div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={toggleRecording}
              className={`inline-flex items-center gap-1.5 px-3.5 h-10 rounded-[8px] text-[13px] font-medium border transition ${
                recording
                  ? 'bg-[#DC2626] text-white border-[#DC2626]'
                  : 'bg-white text-[#0B1F3A] border-[#E2E8F0] hover:border-[#1D4ED8]'
              }`}
            >
              {recording ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
              {recording ? 'Stop Mic' : 'Start Mic'}
            </button>
            <label className="inline-flex items-center gap-1.5 px-3.5 h-10 rounded-[8px] text-[13px] font-medium bg-white border border-[#E2E8F0] text-[#0B1F3A] cursor-pointer hover:border-[#1D4ED8]">
              <Paperclip className="w-4 h-4" /> Upload Audio
              <input
                type="file"
                accept="audio/mpeg,audio/wav,audio/webm,audio/mp4,audio/ogg,.mp3,.wav,.webm,.m4a,.ogg"
                className="hidden"
                onChange={(e) => handleFiles(e.target.files)}
              />
            </label>
          </div>
        </div>
        <textarea
          rows={2}
          value={voiceTranscript}
          onChange={(e) => onVoiceTranscriptChange(e.target.value)}
          placeholder="Voice words appear here automatically — you can also edit or type what your audio clip says..."
          className="w-full p-3 rounded-[8px] border border-[#E2E8F0] bg-white text-[13px]"
        />
      </div>

      {/* Photo, Video & PDF Upload Buttons */}
      <div className="space-y-3">
        <div className="text-[13px] font-medium text-[#0B1F3A]">
          Photos, Video & Documents <span className="text-slate-400 font-normal">(up to 4 files · Photos/PDF 5 MB · Video 20 MB)</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <label className="flex items-center justify-center gap-2 h-12 rounded-[10px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0B1F3A] cursor-pointer hover:border-[#1D4ED8] transition">
            <Camera className="w-4 h-4 text-[#1D4ED8]" /> Upload Photo
            <input
              type="file"
              multiple
              accept="image/*"
              capture="environment"
              className="hidden"
              onChange={(e) => handleFiles(e.target.files)}
            />
          </label>
          <label className="flex items-center justify-center gap-2 h-12 rounded-[10px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0B1F3A] cursor-pointer hover:border-[#1D4ED8] transition">
            <Video className="w-4 h-4 text-[#EA580C]" /> Upload Video
            <input
              type="file"
              accept="video/mp4,video/webm,video/quicktime,.mp4,.webm,.mov,.mkv"
              capture="environment"
              className="hidden"
              onChange={(e) => handleFiles(e.target.files)}
            />
          </label>
          <label className="flex items-center justify-center gap-2 h-12 rounded-[10px] border border-[#E2E8F0] bg-white text-[13px] font-medium text-[#0B1F3A] cursor-pointer hover:border-[#1D4ED8] transition">
            <FileText className="w-4 h-4 text-[#15803D]" /> Upload PDF
            <input
              type="file"
              accept="application/pdf,.pdf"
              className="hidden"
              onChange={(e) => handleFiles(e.target.files)}
            />
          </label>
        </div>

        {uploading && (
          <div className="flex items-center gap-2 text-[13px] text-[#1D4ED8]">
            <UploadCloud className="w-4 h-4" /> Validating & uploading file safely...
          </div>
        )}

        <p className="text-[12px] text-slate-500">
          AI combines <strong>text + photo (OCR/vision when enabled) + video + audio clues</strong> to suggest one or multiple departments automatically.
        </p>

        {attachments.length > 0 && (
          <div className="space-y-3">
            {attachments.map((att) => (
              <div key={att.id} className="rounded-[10px] border border-[#E2E8F0] bg-white p-3 space-y-2">
                <div className="flex items-center justify-between gap-2 text-[13px]">
                  <div className="truncate">
                    <span className="uppercase text-[12px] font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-700 mr-2">{att.file_type}</span>
                    <span className="text-[#0B1F3A] font-medium">{att.original_filename}</span>
                    <span className="text-slate-400 ml-2 tabular-nums">({Math.round(att.size_bytes / 1024)} KB)</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      if (att.preview_url) URL.revokeObjectURL(att.preview_url);
                      onAttachmentsChange(attachments.filter((x) => x.id !== att.id));
                    }}
                    className="text-slate-400 hover:text-[#DC2626]"
                    aria-label="Remove attachment"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>

                {att.file_type === 'image' && att.preview_url && (
                  <img src={att.preview_url} alt={att.original_filename} className="w-full max-h-48 object-cover rounded-[8px] border border-[#E2E8F0]" />
                )}
                {att.file_type === 'video' && att.preview_url && (
                  <video controls src={att.preview_url} className="w-full max-h-56 rounded-[8px] border border-[#E2E8F0] bg-black" />
                )}
                {att.file_type === 'audio' && att.preview_url && (
                  <audio controls src={att.preview_url} className="w-full" />
                )}

                <input
                  type="text"
                  value={att.caption || ''}
                  onChange={(e) => updateCaption(att.id, e.target.value)}
                  placeholder={`Optional note for AI: What does this ${att.file_type} show? (e.g., drainage leak damaging road)`}
                  className="w-full h-9 px-3 rounded-[8px] border border-[#E2E8F0] bg-[#F8FAFC] text-[12px]"
                />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
