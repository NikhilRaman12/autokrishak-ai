import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  GitBranch,
  ImagePlus,
  Mic,
  MicOff,
  Paperclip,
  PhoneOff,
  Radio,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldCheck,
  Volume2,
  X,
} from 'lucide-react';
import { api, getStoredAccessToken } from '../api';
import { MicStreamer16k, PcmPlayer24k, readFileAsBase64 } from '../audio/liveAudio';
import { useLocale } from '../context/LocaleContext';
import { useToast } from '../context/ToastContext';
import { formatINR } from '../i18n/translations';
import type { LanguageCode, OrderRecord, StateCode, UserProfile } from '../types';
import { PageHeader } from './ui/PageHeader';
import { StatusBadge } from './ui/StatusBadge';

interface VoiceOrderWorkspaceProps {
  user: UserProfile;
  geminiConfigured: boolean;
  liveModel: string;
  voiceName: string;
  liveConnected: boolean;
  onLiveConnectedChange: (v: boolean) => void;
  onOrderMutated: () => void;
}

interface ChatTurn {
  id: string;
  role: 'retailer' | 'assistant' | 'system';
  text: string;
  language?: LanguageCode;
  timestamp: string;
  attachmentLabel?: string;
}

interface PendingAttachment {
  kind: 'image' | 'audio';
  name: string;
  mimeType: string;
  base64: string;
}

const FIVE_SCENARIOS: Array<{
  title: string;
  lang: LanguageCode;
  state: StateCode;
  scope: string;
  utterance: string;
  notes: string;
}> = [
  {
    title: 'A. Telugu Order (AP)',
    lang: 'te-IN',
    state: 'AP',
    scope: 'DIST-SOUTH-01',
    utterance: 'DLR-104 యూరియా 20 బస్తాలు మరియు DAP 10 బస్తాలు పంపించండి.',
    notes: 'Extracts Telugu request, prices in INR, reads back in Telugu.',
  },
  {
    title: 'B. Marathi Ambiguity (MH)',
    lang: 'mr-IN',
    state: 'MH',
    scope: 'DIST-WEST-01',
    utterance: 'DLR-101 बुरशीनाशक 10 बाटल्या पाठवा',
    notes: 'Detects 500ml vs 1L fungicide ambiguity in Marathi without guessing.',
  },
  {
    title: 'C. Hindi Stock Shortage (UP)',
    lang: 'hi-IN',
    state: 'UP',
    scope: 'DIST-NORTH-01',
    utterance: 'DLR-108 एनपीके 19:19:19 की 50 बोरी भेज दीजिए',
    notes: '50 requested vs 30 available; proposes partial fulfilment without reserving.',
  },
  {
    title: 'D. Tamil Duplicate Guard (TN)',
    lang: 'ta-IN',
    state: 'TN',
    scope: 'DIST-SOUTH-01',
    utterance: 'DLR-107 யூரியா 20 மூட்டைகள் அனுப்புங்கள்',
    notes: 'Idempotency guard prevents duplicate transaction on repeat submit.',
  },
];

export const VoiceOrderWorkspace: React.FC<VoiceOrderWorkspaceProps> = ({
  user,
  geminiConfigured,
  liveModel,
  voiceName,
  liveConnected,
  onLiveConnectedChange,
  onOrderMutated,
}) => {
  const { language, activeState, strings } = useLocale();
  const { notify } = useToast();

  const [conversationId, setConversationId] = useState<string | undefined>(undefined);
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() => `IDEM-${Date.now()}`);
  const [inputLanguage, setInputLanguage] = useState<LanguageCode>(language);
  const [inputState, setInputState] = useState<StateCode>(activeState);
  const [utterance, setUtterance] = useState('');
  const [messages, setMessages] = useState<ChatTurn[]>([]);
  const [interimTranscript, setInterimTranscript] = useState('');
  const [detectedLang, setDetectedLang] = useState<LanguageCode>(language);
  const [extractionSource, setExtractionSource] = useState<string>('DETERMINISTIC_ADAPTER');
  const [nodeTrace, setNodeTrace] = useState<Array<{ node: string; status: string; [k: string]: unknown }>>([]);
  const [clarification, setClarification] = useState<{
    query: string;
    quantity: number;
    unit: string;
    candidates: Array<{ sku: string; name: string; pack_size: number; unit: string }>;
  } | null>(null);
  const [partialProposals, setPartialProposals] = useState<
    Array<{ sku: string; product_name: string; requested_qty: number; available_qty: number; shortage_qty: number; unit: string; message: string }>
  >([]);
  const [stagedOrder, setStagedOrder] = useState<OrderRecord | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [readbackState, setReadbackState] = useState<'IDLE' | 'READY' | 'SPOKEN'>('IDLE');
  const [busy, setBusy] = useState(false);

  // Live API Audio, VAD, Resumption & Multimodal state
  const [vadMode, setVadMode] = useState<'auto' | 'manual'>('auto');
  const [vadSignal, setVadSignal] = useState<string>('IDLE');
  const [pttActive, setPttActive] = useState(false);
  const [micActive, setMicActive] = useState(false);
  const [micMuted, setMicMuted] = useState(false);
  const [micLevel, setMicLevel] = useState(0);
  const [resumptionHandle, setResumptionHandle] = useState<string | null>(null);
  const [tokenUsage, setTokenUsage] = useState<number | null>(null);
  const [fallbackMode, setFallbackMode] = useState<boolean>(!geminiConfigured);
  const [attachment, setAttachment] = useState<PendingAttachment | null>(null);
  const [liveStatus, setLiveStatus] = useState<string>(
    geminiConfigured
      ? 'Gemini Live WebSocket ready (Auto VAD + SessionResumption).'
      : 'Graceful Text & Multimodal Adapter active (no GEMINI_API_KEY configured).'
  );

  const wsRef = useRef<WebSocket | null>(null);
  const micRef = useRef<MicStreamer16k | null>(null);
  const playerRef = useRef<PcmPlayer24k | null>(null);
  const manualStopRef = useRef(false);
  const resumptionRef = useRef<string | null>(null);
  const conversationIdRef = useRef<string | undefined>(undefined);
  const reconnectTimerRef = useRef<number | null>(null);
  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const audioInputRef = useRef<HTMLInputElement | null>(null);

  const canApprove = user.permissions.includes('orders:approve');

  useEffect(() => {
    conversationIdRef.current = conversationId;
  }, [conversationId]);

  useEffect(() => {
    resumptionRef.current = resumptionHandle;
  }, [resumptionHandle]);

  const pushMsg = (role: ChatTurn['role'], text: string, lang?: LanguageCode, attachmentLabel?: string) => {
    setMessages((prev) => [
      ...prev,
      {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        role,
        text,
        language: lang,
        timestamp: new Date().toLocaleTimeString(),
        attachmentLabel,
      },
    ]);
  };

  const cleanupTransport = (sendStop = false) => {
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    micRef.current?.stop();
    micRef.current = null;
    playerRef.current?.close();
    playerRef.current = null;
    if (wsRef.current) {
      try {
        if (sendStop && wsRef.current.readyState === WebSocket.OPEN) {
          wsRef.current.send(JSON.stringify({ type: 'stop' }));
        }
        wsRef.current.close();
      } catch {
        // ignore
      }
      wsRef.current = null;
    }
    setMicActive(false);
    setMicMuted(false);
    setMicLevel(0);
    setPttActive(false);
    setInterimTranscript('');
    setVadSignal('IDLE');
    onLiveConnectedChange(false);
  };

  const stopLive = () => {
    manualStopRef.current = true;
    cleanupTransport(true);
    setLiveStatus('Live session stopped; Graceful Text Mode remains active.');
  };

  useEffect(() => () => cleanupTransport(true), []);

  // Propagate UI context updates to an active Live socket without reconnecting
  useEffect(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: 'update_context',
          ui_language: inputLanguage,
          state_code: inputState,
          idempotency_key: idempotencyKey,
        })
      );
    }
  }, [inputLanguage, inputState, idempotencyKey]);

  const connectLiveAudio = (overrideHandle?: string | null) => {
    manualStopRef.current = false;
    cleanupTransport(false);

    const token = getStoredAccessToken();
    if (!token) {
      setFallbackMode(true);
      setLiveStatus('Authentication token missing; sign in again before opening Live Audio.');
      return;
    }

    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/live`);
    ws.binaryType = 'arraybuffer';
    wsRef.current = ws;
    playerRef.current = new PcmPlayer24k();
    setLiveStatus(overrideHandle ? 'Resuming Gemini Live session...' : 'Connecting to Gemini Live...');

    ws.onopen = () => {
      ws.send(
        JSON.stringify({
          type: 'start',
          token,
          distributor_id: user.distributor_id || 'DIST-WEST-01',
          dealer_code: user.dealer_code || undefined,
          model: liveModel,
          voice: voiceName,
          ui_language: inputLanguage,
          state_code: inputState,
          conversation_id: conversationIdRef.current,
          idempotency_key: idempotencyKey,
          vad_mode: vadMode,
          resumption_handle: overrideHandle ?? resumptionRef.current ?? undefined,
        })
      );
    };

    ws.onmessage = async (ev) => {
      if (ev.data instanceof ArrayBuffer) {
        setVadSignal('MODEL_SPEAKING');
        playerRef.current?.enqueuePcm16(ev.data);
        return;
      }
      const msg = JSON.parse(ev.data as string);
      if (msg.conversation_id && !conversationIdRef.current) {
        setConversationId(msg.conversation_id);
      }

      if (msg.type === 'session_status') {
        setLiveStatus(msg.message);
        const isLive = Boolean(msg.live);
        onLiveConnectedChange(isLive);
        if (msg.fallback_to_text) {
          setFallbackMode(true);
          setExtractionSource('GRACEFUL_TEXT_FALLBACK');
          micRef.current?.stop();
          micRef.current = null;
          setMicActive(false);
          notify('info', msg.message);
          return;
        }
        if (isLive) {
          setFallbackMode(false);
          setExtractionSource(`GEMINI_LIVE:${liveModel || 'native-audio'}`);
          if (!micRef.current) {
            try {
              const mic = new MicStreamer16k();
              await mic.start(
                (pcm) => {
                  if (ws.readyState === WebSocket.OPEN) ws.send(pcm);
                },
                setMicLevel
              );
              micRef.current = mic;
              setMicActive(true);
            } catch {
              setLiveStatus('Gemini Live connected (microphone unavailable; use text or image capture).');
            }
          }
        }
      } else if (msg.type === 'session_resumption') {
        if (msg.handle) {
          setResumptionHandle(msg.handle);
        }
      } else if (msg.type === 'go_away') {
        setLiveStatus(msg.message || 'Rotating Gemini Live session...');
      } else if (msg.type === 'vad_signal') {
        setVadSignal(String(msg.signal || 'ACTIVE'));
      } else if (msg.type === 'tool_call') {
        setNodeTrace((prev) => [...prev, { node: `Tool:${msg.name}`, status: 'RUNNING' }]);
      } else if (msg.type === 'tool_result') {
        const resStatus = String(msg.result?.status || 'OK');
        setNodeTrace((prev) => [...prev, { node: `Tool:${msg.name}`, status: resStatus }]);
        if (resStatus === 'AMBIGUOUS' && Array.isArray(msg.result?.candidates)) {
          setClarification({
            query: String(msg.result?.query || 'Product'),
            quantity: 1,
            unit: msg.result.candidates[0]?.unit || 'units',
            candidates: msg.result.candidates,
          });
        }
      } else if (msg.type === 'tool_call_cancelled') {
        setNodeTrace((prev) => [...prev, { node: 'ToolCallCancellation', status: 'INTERRUPTED' }]);
      } else if (msg.type === 'input_transcript') {
        if (msg.final === false) {
          setInterimTranscript(msg.text);
        } else {
          setInterimTranscript('');
          pushMsg('retailer', msg.text, detectedLang);
        }
      } else if (msg.type === 'output_transcript') {
        pushMsg('assistant', msg.text, detectedLang);
      } else if (msg.type === 'interrupted') {
        playerRef.current?.interrupt();
        setVadSignal('INTERRUPTED');
        setInterimTranscript('');
        pushMsg('system', 'Caller interrupted (barge-in detected; playback buffer cleared).');
      } else if (msg.type === 'order_staged' && msg.order) {
        setStagedOrder(msg.order);
        setClarification(null);
        setReadbackState('READY');
        onOrderMutated();
      } else if (msg.type === 'turn_complete') {
        setVadSignal('IDLE');
        if (msg.detected_language) {
          setDetectedLang(msg.detected_language as LanguageCode);
        }
      } else if (msg.type === 'usage' && typeof msg.total_tokens === 'number') {
        setTokenUsage(msg.total_tokens);
      }
    };

    ws.onclose = () => {
      onLiveConnectedChange(false);
      setMicActive(false);
      if (!manualStopRef.current && resumptionRef.current) {
        setLiveStatus('Live socket dropped; auto-resuming session...');
        reconnectTimerRef.current = window.setTimeout(() => {
          connectLiveAudio(resumptionRef.current);
        }, 1200);
      }
    };
  };

  const toggleMicMute = () => {
    if (!micRef.current) return;
    const next = !micMuted;
    micRef.current.setMuted(next);
    setMicMuted(next);
    if (next && wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'audio_stream_end' }));
    }
  };

  const toggleManualPtt = () => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    const next = !pttActive;
    setPttActive(next);
    wsRef.current.send(JSON.stringify({ type: next ? 'activity_start' : 'activity_end' }));
    setVadSignal(next ? 'MANUAL_SPEECH_START' : 'MANUAL_SPEECH_END');
  };

  const handleFileAttach = async (e: React.ChangeEvent<HTMLInputElement>, kind: 'image' | 'audio') => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (file.size > 4 * 1024 * 1024) {
      notify('error', 'Selected file exceeds 4 MB limit.');
      return;
    }
    try {
      const { base64, mimeType } = await readFileAsBase64(file);
      setAttachment({ kind, name: file.name, mimeType, base64 });
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Unable to attach file');
    }
  };

  const handleTurn = async (textOverride?: string, idemOverride?: string, allowPartial = false) => {
    const text = (textOverride ?? utterance).trim();
    const currentAtt = attachment;
    if (!text && !currentAtt) return;

    // Route live turns over WebSocket when Gemini Live Audio session is active and no REST audio upload is pending
    if (
      liveConnected &&
      wsRef.current?.readyState === WebSocket.OPEN &&
      !allowPartial &&
      (!currentAtt || currentAtt.kind === 'image')
    ) {
      if (currentAtt?.kind === 'image') {
        wsRef.current.send(
          JSON.stringify({
            type: 'image',
            mime_type: currentAtt.mimeType,
            data_b64: currentAtt.base64,
            caption: text,
          })
        );
        pushMsg('retailer', text || `[Image attached: ${currentAtt.name}]`, inputLanguage, currentAtt.name);
        setAttachment(null);
        if (!textOverride) setUtterance('');
        return;
      }
      if (text) {
        wsRef.current.send(JSON.stringify({ type: 'text', text }));
        pushMsg('retailer', text, inputLanguage);
        if (!textOverride) setUtterance('');
        return;
      }
    }

    setBusy(true);
    setValidationError(null);
    pushMsg(
      'retailer',
      text || `[Multimodal ${currentAtt?.kind}: ${currentAtt?.name}]`,
      inputLanguage,
      currentAtt?.name
    );
    if (!textOverride) setUtterance('');
    if (currentAtt) setAttachment(null);

    try {
      const res = await api.conversationTurn({
        conversation_id: conversationId,
        utterance: text,
        ui_language: inputLanguage,
        state_code: inputState,
        dealer_code: user.dealer_code || undefined,
        idempotency_key: idemOverride || idempotencyKey,
        allow_partial_fulfilment: allowPartial,
        channel: currentAtt ? 'MULTIMODAL' : 'TEXT',
        ...(currentAtt?.kind === 'audio'
          ? { audio_b64: currentAtt.base64, audio_mime_type: currentAtt.mimeType }
          : {}),
        ...(currentAtt?.kind === 'image'
          ? { image_b64: currentAtt.base64, image_mime_type: currentAtt.mimeType }
          : {}),
      });
      setConversationId(res.conversation_id);
      setDetectedLang(res.detected_language);
      setNodeTrace(res.node_trace || []);
      if (res.extraction_source) setExtractionSource(res.extraction_source);
      setClarification(res.clarification || null);
      setPartialProposals(res.partial_proposals || []);
      if (res.order) {
        setStagedOrder(res.order);
        setReadbackState('READY');
        onOrderMutated();
      }
      if (res.status === 'DUPLICATE_PREVENTED') {
        notify('warning', res.assistant_reply);
      }
      pushMsg('assistant', res.assistant_reply, res.detected_language);
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Request failed';
      setValidationError(m);
      notify('error', m);
      pushMsg('system', m);
    } finally {
      setBusy(false);
    }
  };

  const handleApprove = async () => {
    if (!stagedOrder) return;
    setBusy(true);
    try {
      const res = await api.approveOrder(
        stagedOrder.order_id,
        'APPROVED',
        'Authorized approval from Voice Order Workspace'
      );
      setStagedOrder(res.order);
      pushMsg('system', `Order ${res.order.order_ref} approved & confirmed. Inventory reserved.`, detectedLang);
      notify('success', `Order ${res.order.order_ref} confirmed.`);
      onOrderMutated();
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Approval error';
      notify('error', m);
      pushMsg('system', m);
    } finally {
      setBusy(false);
    }
  };

  const speakReadback = (text: string, lang: LanguageCode) => {
    if (!('speechSynthesis' in window)) {
      notify('info', 'Browser speech synthesis is unavailable in this environment.');
      return;
    }
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = lang;
    window.speechSynthesis.speak(utter);
    setReadbackState('SPOKEN');
  };

  const startBrowserVoiceDictation = () => {
    const SpeechRec =
      (window as unknown as { SpeechRecognition?: new () => { lang: string; interimResults: boolean; onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void; start: () => void }; webkitSpeechRecognition?: new () => { lang: string; interimResults: boolean; onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void; start: () => void } }).SpeechRecognition ||
      (window as unknown as { webkitSpeechRecognition?: new () => { lang: string; interimResults: boolean; onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void; start: () => void } }).webkitSpeechRecognition;
    if (!SpeechRec) {
      pushMsg('system', 'Browser Web Speech Recognition not available; use Live Audio or upload audio / type below.');
      return;
    }
    const rec = new SpeechRec();
    rec.lang = inputLanguage;
    rec.interimResults = false;
    rec.onresult = (ev) => {
      const txt = ev.results[0][0].transcript;
      setUtterance(txt);
    };
    rec.start();
  };

  const resetSession = () => {
    cleanupTransport(true);
    setConversationId(undefined);
    setResumptionHandle(null);
    setTokenUsage(null);
    setIdempotencyKey(`IDEM-${Date.now()}`);
    setMessages([]);
    setNodeTrace([]);
    setClarification(null);
    setPartialProposals([]);
    setStagedOrder(null);
    setValidationError(null);
    setAttachment(null);
    setReadbackState('IDLE');
  };

  return (
    <div className="space-y-4">
      <PageHeader
        breadcrumbs={[strings.groups.operations, strings.nav.voice]}
        title={strings.voice.title}
        subtitle={strings.voice.subtitle}
        freshness={liveConnected ? 'LIVE_AUDIO' : extractionSource}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={inputState}
              onChange={(e) => setInputState(e.target.value as StateCode)}
              aria-label="Workspace state"
              className="px-2 py-1.5 text-xs border border-slate-300 rounded-md bg-white font-medium"
            >
              <option value="MH">Maharashtra (MH)</option>
              <option value="AP">Andhra Pradesh (AP)</option>
              <option value="TN">Tamil Nadu (TN)</option>
              <option value="MP">Madhya Pradesh (MP)</option>
              <option value="UP">Uttar Pradesh (UP)</option>
            </select>
            <select
              value={inputLanguage}
              onChange={(e) => setInputLanguage(e.target.value as LanguageCode)}
              aria-label="Input language"
              className="px-2 py-1.5 text-xs border border-slate-300 rounded-md bg-white font-medium"
            >
              <option value="en-IN">English (en-IN)</option>
              <option value="hi-IN">हिन्दी (hi-IN)</option>
              <option value="te-IN">తెలుగు (te-IN)</option>
              <option value="ta-IN">தமிழ் (ta-IN)</option>
              <option value="mr-IN">मराठी (mr-IN)</option>
            </select>
            <select
              value={vadMode}
              onChange={(e) => setVadMode(e.target.value as 'auto' | 'manual')}
              aria-label="VAD Mode"
              disabled={liveConnected}
              className="px-2 py-1.5 text-xs border border-slate-300 rounded-md bg-white font-medium disabled:opacity-60"
            >
              <option value="auto">Auto VAD</option>
              <option value="manual">Manual PTT VAD</option>
            </select>
            <button
              type="button"
              onClick={resetSession}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-300 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>{strings.voice.reset}</span>
            </button>
            {!liveConnected ? (
              <button
                type="button"
                onClick={() => connectLiveAudio(null)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#0b1426] hover:bg-slate-800 text-white text-xs font-medium"
              >
                <Radio className="w-3.5 h-3.5 text-cyan-400" />
                <span>{strings.voice.startLive}</span>
              </button>
            ) : (
              <div className="flex items-center gap-1.5">
                {resumptionHandle && (
                  <button
                    type="button"
                    onClick={() => connectLiveAudio(resumptionHandle)}
                    title="Resume Live Socket"
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-cyan-600 text-cyan-700 hover:bg-cyan-50 text-xs font-medium"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    <span>Resume</span>
                  </button>
                )}
                <button
                  type="button"
                  onClick={stopLive}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-rose-600 hover:bg-rose-700 text-white text-xs font-medium"
                >
                  <PhoneOff className="w-3.5 h-3.5" />
                  <span>{strings.voice.stopLive}</span>
                </button>
              </div>
            )}
          </div>
        }
      />

      {/* Audio, VAD & Session Status Strip */}
      <div className="bg-[#0b1426] text-slate-200 rounded-lg px-4 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2 min-w-0">
          <span className={`w-2 h-2 rounded-full shrink-0 ${liveConnected ? 'bg-emerald-400 animate-pulse' : fallbackMode ? 'bg-amber-400' : 'bg-cyan-400'}`} />
          <span className="truncate">{liveStatus}</span>
        </div>
        <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-cyan-300">
          <span>{strings.voice.detectedLanguage}: {detectedLang}</span>
          <span>VAD: {vadSignal}</span>
          <span>Read-Back: {readbackState}</span>
          <span>Idem: {idempotencyKey}</span>
          {resumptionHandle && <span className="text-emerald-300">Resumable</span>}
          {tokenUsage !== null && <span>Tokens: {tokenUsage}</span>}
          {micActive && <span>Mic: {micMuted ? 'MUTED' : `${(micLevel * 100).toFixed(0)}%`}</span>}
        </div>
      </div>

      {/* Quick Scenario Bar */}
      <div className="bg-white rounded-lg border border-slate-200 p-3 grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-2">
        {FIVE_SCENARIOS.map((sc) => (
          <button
            key={sc.title}
            type="button"
            onClick={() => {
              setInputLanguage(sc.lang);
              setInputState(sc.state);
              setUtterance(sc.utterance);
            }}
            className="p-2.5 rounded-md border border-slate-200 hover:border-cyan-500 hover:bg-cyan-50/40 text-left transition-colors"
          >
            <div className="text-xs font-semibold text-slate-900">{sc.title}</div>
            <div className="text-[11px] text-slate-500 mt-0.5 line-clamp-1">{sc.notes}</div>
            <div className="text-[10px] font-mono text-cyan-700 mt-0.5">{sc.scope} • {sc.lang}</div>
          </button>
        ))}
      </div>

      {/* 3-Column Enterprise Workspace: Left Conversation | Centre Extracted Details | Right Validation & Approval */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* LEFT: Conversation & Multimodal Audio Interaction (5 cols) */}
        <section className="lg:col-span-5 bg-white rounded-lg border border-slate-200 flex flex-col min-h-[480px]">
          <div className="px-4 py-2.5 border-b border-slate-200 bg-slate-50/70 flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900">1. Live Audio & Multimodal Capture</h2>
            <div className="flex items-center gap-2">
              {liveConnected && vadMode === 'manual' && (
                <button
                  type="button"
                  onClick={toggleManualPtt}
                  className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                    pttActive ? 'bg-emerald-600 text-white' : 'bg-slate-200 text-slate-800 hover:bg-slate-300'
                  }`}
                >
                  {pttActive ? 'End Turn (ActivityEnd)' : 'Push-to-Talk'}
                </button>
              )}
              {micActive && (
                <button
                  type="button"
                  onClick={toggleMicMute}
                  className="px-2 py-0.5 rounded border border-slate-300 bg-white text-[10px] font-mono text-slate-700"
                >
                  {micMuted ? 'Unmute Mic' : 'Mute Mic'}
                </button>
              )}
              <span className="font-mono text-[10px] text-slate-500">{conversationId || 'NEW_SESSION'}</span>
            </div>
          </div>

          <div className="flex-1 p-3.5 space-y-2.5 overflow-y-auto max-h-[380px]">
            {messages.length === 0 && !interimTranscript && (
              <div className="text-xs text-slate-400 py-10 text-center">
                Start Gemini Live native audio, upload an order slip image / audio clip, or use a multilingual text request below.
              </div>
            )}
            {messages.map((m) => (
              <div
                key={m.id}
                className={`p-2.5 rounded-lg text-xs space-y-1 ${
                  m.role === 'retailer'
                    ? 'bg-blue-50 border border-blue-200 ml-6'
                    : m.role === 'assistant'
                    ? 'bg-slate-50 border border-slate-200 mr-6'
                    : 'bg-amber-50 border border-amber-200 text-amber-900'
                }`}
              >
                <div className="flex items-center justify-between text-[10px] font-mono text-slate-500">
                  <span>{m.role.toUpperCase()} {m.language ? `(${m.language})` : ''}</span>
                  <span>{m.timestamp}</span>
                </div>
                {m.attachmentLabel && (
                  <div className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-white border border-blue-200 text-[10px] font-mono text-blue-800">
                    <Paperclip className="w-2.5 h-2.5" />
                    <span>{m.attachmentLabel}</span>
                  </div>
                )}
                <div className="text-slate-900 leading-relaxed">{m.text}</div>
                {m.role === 'assistant' && (
                  <button
                    type="button"
                    onClick={() => speakReadback(m.text, m.language || detectedLang)}
                    className="inline-flex items-center gap-1 text-[11px] text-cyan-700 hover:underline pt-0.5"
                  >
                    <Volume2 className="w-3 h-3" />
                    <span>{strings.voice.readAloud}</span>
                  </button>
                )}
              </div>
            ))}

            {interimTranscript && (
              <div className="p-2 rounded-lg bg-blue-50/50 border border-dashed border-blue-300 ml-6 text-xs text-slate-600 italic">
                Listening: {interimTranscript}...
              </div>
            )}

            {clarification && (
              <div className="p-3 rounded-lg bg-cyan-50 border border-cyan-200 space-y-2">
                <div className="text-xs font-semibold text-cyan-900">
                  Clarification Required for "{clarification.query}"
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {clarification.candidates.map((c) => (
                    <button
                      key={c.sku}
                      type="button"
                      onClick={() => void handleTurn(c.sku)}
                      className="px-2.5 py-1.5 rounded-md bg-white border border-cyan-300 hover:bg-cyan-600 hover:text-white text-xs font-medium text-cyan-900 transition-colors"
                    >
                      {c.name} ({c.sku})
                    </button>
                  ))}
                </div>
              </div>
            )}

            {partialProposals.length > 0 && (
              <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 space-y-2">
                <div className="text-xs font-semibold text-amber-900">Partial Stock Proposal (Unreserved)</div>
                {partialProposals.map((p) => (
                  <div key={p.sku} className="text-xs text-amber-800">{p.message}</div>
                ))}
                <button
                  type="button"
                  onClick={() => void handleTurn('Yes, proceed with partial stock', undefined, true)}
                  className="px-3 py-1.5 rounded-md bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium"
                >
                  Accept Partial Fulfilment & Stage
                </button>
              </div>
            )}
          </div>

          {attachment && (
            <div className="mx-3 mb-1 px-2.5 py-1.5 rounded-md bg-slate-100 border border-slate-200 flex items-center justify-between text-xs">
              <span className="font-mono text-[11px] text-slate-700 truncate">
                Attached {attachment.kind}: {attachment.name}
              </span>
              <button type="button" onClick={() => setAttachment(null)} aria-label="Remove attachment" className="text-slate-500 hover:text-slate-800">
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleTurn();
            }}
            className="p-3 border-t border-slate-200 flex items-center gap-1.5"
          >
            <input
              ref={imageInputRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => void handleFileAttach(e, 'image')}
            />
            <input
              ref={audioInputRef}
              type="file"
              accept="audio/*"
              className="hidden"
              onChange={(e) => void handleFileAttach(e, 'audio')}
            />
            <button
              type="button"
              onClick={startBrowserVoiceDictation}
              title="Browser Speech Dictation"
              aria-label="Start browser voice dictation"
              className="p-2 rounded-md border border-slate-300 text-slate-700 hover:bg-slate-50"
            >
              {micActive ? <Mic className="w-4 h-4 text-emerald-600" /> : <MicOff className="w-4 h-4" />}
            </button>
            <button
              type="button"
              onClick={() => imageInputRef.current?.click()}
              title="Attach order slip or product label photo"
              aria-label="Attach multimodal image"
              className="p-2 rounded-md border border-slate-300 text-slate-700 hover:bg-slate-50"
            >
              <ImagePlus className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => audioInputRef.current?.click()}
              title="Attach recorded audio clip (fallback)"
              aria-label="Attach recorded audio"
              className="p-2 rounded-md border border-slate-300 text-slate-700 hover:bg-slate-50"
            >
              <Paperclip className="w-4 h-4" />
            </button>
            <input
              type="text"
              value={utterance}
              onChange={(e) => setUtterance(e.target.value)}
              placeholder={liveConnected ? 'Send message/image to live Gemini session...' : 'Enter or attach multilingual order...'}
              aria-label="Order utterance"
              className="flex-1 px-3 py-1.5 border border-slate-300 rounded-md text-xs focus:ring-2 focus:ring-cyan-600 focus:outline-none"
            />
            <button
              type="submit"
              disabled={busy || (!utterance.trim() && !attachment)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-cyan-600 hover:bg-cyan-700 text-white text-xs font-medium disabled:opacity-50"
            >
              <Send className="w-3.5 h-3.5" />
              <span>{strings.voice.send}</span>
            </button>
          </form>
        </section>

        {/* CENTRE: Extracted Order Details & Node Trace (3 cols) */}
        <section className="lg:col-span-3 bg-white rounded-lg border border-slate-200 p-4 space-y-4">
          <div className="border-b border-slate-100 pb-2">
            <h2 className="text-sm font-semibold text-slate-900">2. Extracted Order Details</h2>
            <p className="text-[11px] text-slate-500">Product resolution confidence & agent nodes</p>
          </div>

          {stagedOrder ? (
            <div className="space-y-2.5 text-xs">
              <div className="p-2.5 rounded-md bg-slate-50 border border-slate-200 space-y-0.5">
                <div className="font-semibold text-slate-900">{stagedOrder.dealer_name}</div>
                <div className="font-mono text-[10px] text-slate-500">
                  {stagedOrder.dealer_code} • {stagedOrder.district}, {stagedOrder.state_code}
                </div>
              </div>

              <div className="space-y-1.5">
                {stagedOrder.items.map((it) => (
                  <div key={it.id} className="p-2 rounded-md border border-slate-200 space-y-1">
                    <div className="flex justify-between gap-2">
                      <span className="font-medium text-slate-900">{it.product_name}</span>
                      <span className="font-mono font-semibold shrink-0">{it.allocated_qty} {it.unit}</span>
                    </div>
                    <div className="flex justify-between font-mono text-[10px] text-slate-500">
                      <span>{it.sku}</span>
                      <span>Conf {(it.resolution_confidence * 100).toFixed(0)}%</span>
                    </div>
                    {it.matched_alias && (
                      <div className="text-[10px] text-cyan-800">Alias: {it.matched_alias}</div>
                    )}
                    {it.backorder_qty > 0 && (
                      <div className="text-[10px] text-amber-700 font-mono">Backorder: {it.backorder_qty} {it.unit}</div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-400">Extracted entities and SKU confidence scores appear here.</p>
          )}

          <div className="pt-2 border-t border-slate-100 space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
              <GitBranch className="w-3.5 h-3.5 text-cyan-600" />
              <span>{strings.voice.nodeTrace}</span>
            </div>
            <div className="space-y-1 max-h-52 overflow-y-auto">
              {nodeTrace.map((n, idx) => (
                <div key={`${n.node}-${idx}`} className="flex items-center justify-between text-[11px] px-2 py-1 rounded bg-slate-50 border border-slate-200">
                  <span className="font-mono text-slate-800 truncate pr-2">{n.node}</span>
                  <StatusBadge status={n.status} />
                </div>
              ))}
              {nodeTrace.length === 0 && <p className="text-[11px] text-slate-400">No execution trace yet.</p>}
            </div>
          </div>
        </section>

        {/* RIGHT: Validation & Transaction Summary (4 cols) */}
        <section className="lg:col-span-4 bg-white rounded-lg border border-slate-200 p-4 space-y-3.5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">3. {strings.voice.orderSummary}</h2>
              <p className="text-[11px] text-slate-500">Deterministic pricing, read-back & approval gate</p>
            </div>
            {stagedOrder && <StatusBadge status={stagedOrder.status} label={strings.statuses[stagedOrder.status]} />}
          </div>

          {validationError && (
            <div className="p-2.5 rounded-md bg-rose-50 border border-rose-200 text-xs text-rose-800">
              {validationError}
            </div>
          )}

          {!stagedOrder ? (
            <div className="text-xs text-slate-400 py-8 text-center">
              Validated order subtotal, GST, localized read-back, and explicit approval controls will appear here once staged.
            </div>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="p-3 rounded-md bg-slate-50 border border-slate-200 space-y-1.5 font-mono">
                <div className="flex justify-between">
                  <span className="text-slate-500">Order Ref</span>
                  <span className="font-semibold text-slate-900">{stagedOrder.order_ref}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Delivery</span>
                  <span className="text-slate-800">{stagedOrder.delivery_date}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Subtotal</span>
                  <span>{formatINR(stagedOrder.subtotal_inr)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Discount</span>
                  <span>-{formatINR(stagedOrder.discount_inr)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">GST</span>
                  <span>{formatINR(stagedOrder.tax_inr)}</span>
                </div>
                <div className="flex justify-between pt-1.5 border-t border-slate-200 text-sm font-bold text-slate-900">
                  <span>Authoritative Total</span>
                  <span>{formatINR(stagedOrder.grand_total_inr)}</span>
                </div>
              </div>

              {stagedOrder.readback_script && (
                <div className="p-2.5 rounded-md bg-cyan-50/60 border border-cyan-200 space-y-1">
                  <div className="flex items-center justify-between text-[11px] font-semibold text-cyan-900">
                    <span>Localized Read-Back ({stagedOrder.source_language})</span>
                    <button
                      type="button"
                      onClick={() => speakReadback(stagedOrder.readback_script, stagedOrder.source_language)}
                      className="inline-flex items-center gap-1 text-cyan-700 hover:underline"
                    >
                      <Volume2 className="w-3 h-3" />
                      <span>Speak</span>
                    </button>
                  </div>
                  <p className="text-xs text-slate-800 leading-relaxed">{stagedOrder.readback_script}</p>
                </div>
              )}

              {stagedOrder.status === 'PENDING_APPROVAL' && (
                <div className="space-y-2 pt-1">
                  {canApprove ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleApprove()}
                      className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                    >
                      <ShieldCheck className="w-4 h-4" />
                      <span>{strings.voice.approveOrder}</span>
                    </button>
                  ) : (
                    <div className="p-2.5 rounded-md bg-amber-50 border border-amber-200 text-amber-900 flex items-center gap-2">
                      <AlertCircle className="w-4 h-4 shrink-0" />
                      <span>Staged in PENDING_APPROVAL. Authorized Distributor Manager/Admin approval required.</span>
                    </div>
                  )}
                  <button
                    type="button"
                    onClick={() => void handleTurn(stagedOrder.readback_script, idempotencyKey)}
                    className="w-full py-1.5 px-3 rounded-md border border-slate-300 text-slate-700 hover:bg-slate-50 text-[11px] font-medium"
                  >
                    Test Duplicate Idempotency Protection
                  </button>
                </div>
              )}

              {stagedOrder.status === 'CONFIRMED' && (
                <div className="p-2.5 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-900 flex items-center gap-2 font-medium">
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                  <span>Confirmed & Inventory Reserved atomically.</span>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
