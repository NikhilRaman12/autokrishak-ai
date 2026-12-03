import React, { useState } from 'react';
import { X, KeyRound } from 'lucide-react';

interface SettingsModalProps {
  open: boolean;
  onClose: () => void;
  apiKey: string;
  modelId: string;
  voiceName: string;
  onSave: (cfg: { apiKey: string; modelId: string; voiceName: string }) => void;
}

export const SettingsModal: React.FC<SettingsModalProps> = ({
  open,
  onClose,
  apiKey,
  modelId,
  voiceName,
  onSave,
}) => {
  const [keyVal, setKeyVal] = useState(apiKey);
  const [modelVal, setModelVal] = useState(modelId);
  const [voiceVal, setVoiceVal] = useState(voiceName);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
      <div className="bg-white rounded-xl border border-stone-200 max-w-md w-full p-6 shadow-xl space-y-4">
        <div className="flex items-center justify-between border-b border-stone-100 pb-3">
          <div className="flex items-center gap-2 font-semibold text-slate-900">
            <KeyRound className="w-4 h-4 text-[#14532d]" />
            <span>Gemini Live Audio Configuration</span>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-700">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="space-y-3 text-sm">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Google Gemini API Key (optional session override)
            </label>
            <input
              type="password"
              value={keyVal}
              onChange={(e) => setKeyVal(e.target.value)}
              placeholder="Leave blank to use server GEMINI_API_KEY env var"
              className="w-full px-3 py-2 border border-stone-300 rounded-lg text-sm focus:ring-2 focus:ring-[#166534] focus:outline-none"
            />
            <p className="text-[11px] text-slate-500 mt-1">
              Used only in memory for your WebSocket Live Audio handshake; never stored in database.
            </p>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Gemini Live Native Audio Model</label>
            <input
              type="text"
              value={modelVal}
              onChange={(e) => setModelVal(e.target.value)}
              className="w-full px-3 py-2 border border-stone-300 rounded-lg font-mono text-xs focus:ring-2 focus:ring-[#166534] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Native Voice Profile</label>
            <select
              value={voiceVal}
              onChange={(e) => setVoiceVal(e.target.value)}
              className="w-full px-3 py-2 border border-stone-300 rounded-lg text-sm bg-white focus:ring-2 focus:ring-[#166534] focus:outline-none"
            >
              {['Aoede', 'Puck', 'Charon', 'Kore', 'Fenrir'].map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm rounded-lg border border-stone-300 text-slate-700 hover:bg-stone-50"
          >
            Cancel
          </button>
          <button
            onClick={() => {
              onSave({ apiKey: keyVal, modelId: modelVal, voiceName: voiceVal });
              onClose();
            }}
            className="px-4 py-2 text-sm rounded-lg bg-[#14532d] text-white font-medium hover:bg-[#166534]"
          >
            Apply Settings
          </button>
        </div>
      </div>
    </div>
  );
};
