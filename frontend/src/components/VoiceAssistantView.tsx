import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Mic,
  MicOff,
  PhoneOff,
  Radio,
  RotateCcw,
  Send,
  ShieldCheck,
  Terminal,
  Volume2,
} from 'lucide-react';
import { api } from '../api';
import { MicStreamer16k, PcmPlayer24k } from '../audio/liveAudio';
import type { OrderExecution, OrderPreview } from '../types';

interface TranscriptEntry {
  id: string;
  role: 'dealer' | 'assistant' | 'system';
  text: string;
  timestamp: string;
}

interface ToolTraceItem {
  id: string;
  name: string;
  args: Record<string, unknown>;
  result?: Record<string, unknown>;
}

interface VoiceAssistantViewProps {
  apiKey: string;
  modelId: string;
  voiceName: string;
  apiKeyConfigured: boolean;
  liveConnected: boolean;
  onLiveConnectedChange: (connected: boolean) => void;
  onOrderCompleted: () => void;
}

const DEMO_SCENARIOS = [
  {
    label: '1. Standard Urea & DAP Order (DLR-101)',
    utterance: 'Hello, this is Kisan Seva Agro Kendra DLR-101. I need 40 bags of Urea and 15 bags of DAP for tomorrow.',
  },
  {
    label: '2. Ambiguous SKU Clarification (DLR-102)',
    utterance: 'This is Malwa Krishi Bhandar DLR-102. Send 10 bottles of fungicide.',
  },
  {
    label: '3. Insufficient Stock Guardrail',
    utterance: 'DLR-101 here, I want 500 bags of NPK 19:19:19.',
  },
  {
    label: '4. Credit HOLD Dealer Guardrail (DLR-106)',
    utterance: 'Deccan Crop Care DLR-106 requesting 20 bags of Urea.',
  },
];

export const VoiceAssistantView: React.FC<VoiceAssistantViewProps> = ({
  apiKey,
  modelId,
  voiceName,
  apiKeyConfigured,
  liveConnected,
  onLiveConnectedChange,
  onOrderCompleted,
}) => {
  const [mode, setMode] = useState<'LIVE' | 'DEMO'>(apiKeyConfigured || apiKey ? 'LIVE' : 'DEMO');
  const [statusMessage, setStatusMessage] = useState<string>(
    apiKeyConfigured || apiKey
      ? 'Ready to establish Gemini Live WebSocket native audio session.'
      : 'No Gemini API key detected — running in transparent Deterministic Demo Mode.'
  );
  const [micActive, setMicActive] = useState(false);
  const [micLevel, setMicLevel] = useState(0);
  const [textInput, setTextInput] = useState('');
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [toolTrace, setToolTrace] = useState<ToolTraceItem[]>([]);
  const [orderPreview, setOrderPreview] = useState<OrderPreview | null>(null);
  const [orderExecution, setOrderExecution] = useState<OrderExecution | null>(null);
  const [busy, setBusy] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const micRef = useRef<MicStreamer16k | null>(null);
  const playerRef = useRef<PcmPlayer24k | null>(null);
  const demoSessionId = useRef(`demo-${Math.random().toString(36).slice(2, 9)}`);

  const appendTranscript = (role: TranscriptEntry['role'], text: string, streamAppend = false) => {
    if (!text.trim()) return;
    setTranscript((prev) => {
      if (streamAppend && prev.length > 0 && prev[prev.length - 1].role === role) {
        const updated = [...prev];
        const last = updated[updated.length - 1];
        const separator = last.text.endsWith(' ') || text.startsWith(' ') ? '' : ' ';
        updated[updated.length - 1] = {
          ...last,
          text: `${last.text}${separator}${text}`,
        };
        return updated;
      }
      return [
        ...prev,
        {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          role,
          text,
          timestamp: new Date().toLocaleTimeString(),
        },
      ];
    });
  };

  const stopLiveSession = () => {
    if (micRef.current) {
      micRef.current.stop();
      micRef.current = null;
    }
    if (playerRef.current) {
      playerRef.current.close();
      playerRef.current = null;
    }
    if (wsRef.current) {
      try {
        wsRef.current.send(JSON.stringify({ type: 'stop' }));
        wsRef.current.close();
      } catch {
        // Ignore close errors
      }
      wsRef.current = null;
    }
    setMicActive(false);
    setMicLevel(0);
    onLiveConnectedChange(false);
  };

  useEffect(() => {
    return () => {
      stopLiveSession();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const startLiveSession = () => {
    stopLiveSession();
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/live`);
    ws.binaryType = 'arraybuffer';
    wsRef.current = ws;
    playerRef.current = new PcmPlayer24k();

    setStatusMessage('Connecting to Gemini Live WebSocket...');

    ws.onopen = () => {
      ws.send(
        JSON.stringify({
          type: 'start',
          model: modelId,
          voice: voiceName,
          api_key: apiKey || undefined,
        })
      );
    };

    ws.onmessage = (event) => {
      if (event.data instanceof ArrayBuffer) {
        playerRef.current?.enqueuePcm16(event.data);
        return;
      }
      try {
        const msg = JSON.parse(String(event.data));
        if (msg.type === 'session_status') {
          setStatusMessage(msg.message);
          const isLive = Boolean(msg.live);
          onLiveConnectedChange(isLive);
          if (isLive) {
            setMode('LIVE');
            appendTranscript('system', `Live Audio Connected (${msg.model}, voice: ${msg.voice}).`);
          } else {
            appendTranscript('system', `Live Audio Status [${msg.status}]: ${msg.message}`);
            stopLiveSession();
          }
        } else if (msg.type === 'interrupted') {
          playerRef.current?.interrupt();
          appendTranscript('system', 'Barge-in detected — cleared audio playback buffer.');
        } else if (msg.type === 'input_transcript') {
          appendTranscript('dealer', msg.text, true);
        } else if (msg.type === 'output_transcript' || msg.type === 'model_text') {
          appendTranscript('assistant', msg.text, true);
        } else if (msg.type === 'tool_call') {
          setToolTrace((prev) => [...prev, { id: msg.id, name: msg.name, args: msg.args }]);
        } else if (msg.type === 'tool_result') {
          setToolTrace((prev) =>
            prev.map((t) => (t.id === msg.id ? { ...t, result: msg.result } : t))
          );
        } else if (msg.type === 'order_preview') {
          setOrderPreview(msg.preview as OrderPreview);
          setOrderExecution(null);
        } else if (msg.type === 'order_executed') {
          setOrderExecution(msg.execution as OrderExecution);
          setOrderPreview(null);
          onOrderCompleted();
        }
      } catch {
        // Ignore malformed JSON
      }
    };

    ws.onerror = () => {
      setStatusMessage('WebSocket connection error. Verify backend and API key, or switch to Demo Mode.');
      onLiveConnectedChange(false);
    };

    ws.onclose = () => {
      onLiveConnectedChange(false);
    };
  };

  const toggleMic = async () => {
    if (!liveConnected || !wsRef.current) return;
    if (micActive) {
      micRef.current?.stop();
      micRef.current = null;
      setMicActive(false);
      setMicLevel(0);
      wsRef.current.send(JSON.stringify({ type: 'audio_stream_end' }));
      return;
    }
    try {
      const streamer = new MicStreamer16k();
      micRef.current = streamer;
      await streamer.start(
        (pcm16k) => {
          if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
            wsRef.current.send(pcm16k);
          }
        },
        (rms) => setMicLevel(rms)
      );
      setMicActive(true);
    } catch (err) {
      appendTranscript('system', `Microphone permission or capture error: ${String(err)}`);
    }
  };

  const sendMessage = async (customText?: string) => {
    const content = (customText ?? textInput).trim();
    if (!content) return;
    if (!customText) setTextInput('');

    appendTranscript('dealer', content);

    if (mode === 'LIVE' && liveConnected && wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'text', text: content }));
      return;
    }

    // Deterministic Demo Mode
    setBusy(true);
    try {
      const res = await api.demoTurn(demoSessionId.current, content);
      appendTranscript('assistant', res.assistant_reply);
      if (res.tool_events?.length) {
        setToolTrace((prev) => [
          ...prev,
          ...res.tool_events.map((ev, i) => ({
            id: `${Date.now()}-${i}`,
            name: ev.tool,
            args: ev.args,
            result: ev.result,
          })),
        ]);
      }
      if (res.order_preview) {
        setOrderPreview(res.order_preview);
        setOrderExecution(null);
      }
      if (res.order_execution) {
        setOrderExecution(res.order_execution);
        setOrderPreview(null);
        onOrderCompleted();
      }
    } catch (err) {
      appendTranscript('system', `Demo turn error: ${String(err)}`);
    } finally {
      setBusy(false);
    }
  };

  const handleExplicitConfirmUI = async () => {
    if (!orderPreview?.confirmation_token) return;
    setBusy(true);
    try {
      const exec = await api.confirmOrder(
        orderPreview.confirmation_token,
        orderPreview.idempotency_key,
        'Explicitly confirmed via Order Confirmation Panel'
      );
      setOrderExecution(exec);
      setOrderPreview(null);
      setToolTrace((prev) => [
        ...prev,
        {
          id: `${Date.now()}-confirm`,
          name: 'execute_confirmed_order',
          args: {
            confirmation_token: orderPreview.confirmation_token,
            dealer_confirmed: true,
          },
          result: exec as unknown as Record<string, unknown>,
        },
      ]);
      appendTranscript('assistant', exec.message);
      onOrderCompleted();
    } catch (err) {
      appendTranscript('system', `Confirmation error: ${String(err)}`);
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    setTranscript([]);
    setToolTrace([]);
    setOrderPreview(null);
    setOrderExecution(null);
    if (mode === 'DEMO') {
      await api.demoReset(demoSessionId.current);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-white border border-stone-200 rounded-xl p-4 shadow-xs flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="flex items-start gap-3">
          <div
            className={`w-10 h-10 rounded-lg flex items-center justify-center shrink-0 ${
              liveConnected
                ? 'bg-emerald-100 text-[#14532d]'
                : mode === 'DEMO'
                ? 'bg-amber-100 text-amber-800'
                : 'bg-stone-100 text-slate-600'
            }`}
          >
            <Radio className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-semibold text-slate-900">Voice Order Operations Desk</h1>
              <span
                className={`px-2 py-0.5 rounded text-[11px] font-semibold ${
                  liveConnected
                    ? 'bg-emerald-100 text-[#14532d]'
                    : 'bg-amber-100 text-amber-800'
                }`}
              >
                {liveConnected
                  ? 'GEMINI LIVE NATIVE AUDIO ACTIVE'
                  : 'DETERMINISTIC DEMO MODE (NOT LIVE AUDIO)'}
              </span>
            </div>
            <p className="text-xs text-slate-600 mt-0.5">{statusMessage}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-stone-200 p-0.5 bg-stone-50 text-xs">
            <button
              onClick={() => {
                setMode('LIVE');
              }}
              className={`px-3 py-1.5 rounded-md font-medium ${
                mode === 'LIVE' ? 'bg-white text-[#14532d] shadow-xs' : 'text-slate-600'
              }`}
            >
              Gemini Live Audio
            </button>
            <button
              onClick={() => {
                stopLiveSession();
                setMode('DEMO');
                setStatusMessage(
                  'Deterministic Demo Mode active — simulates dealer turns against real Python validation & SQLite transactions.'
                );
              }}
              className={`px-3 py-1.5 rounded-md font-medium ${
                mode === 'DEMO' ? 'bg-white text-amber-900 shadow-xs' : 'text-slate-600'
              }`}
            >
              Demo Mode
            </button>
          </div>

          {mode === 'LIVE' && !liveConnected && (
            <button
              onClick={startLiveSession}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#14532d] hover:bg-[#166534] text-white text-xs font-medium"
            >
              <Volume2 className="w-3.5 h-3.5" />
              Connect Live Session
            </button>
          )}

          {liveConnected && (
            <>
              <button
                onClick={toggleMic}
                className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-medium ${
                  micActive
                    ? 'bg-red-600 hover:bg-red-700 text-white'
                    : 'bg-[#14532d] hover:bg-[#166534] text-white'
                }`}
              >
                {micActive ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
                {micActive ? 'Mute Mic' : 'Speak (16kHz PCM)'}
              </button>
              <button
                onClick={stopLiveSession}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-stone-300 text-slate-700 hover:bg-stone-50 text-xs font-medium"
              >
                <PhoneOff className="w-3.5 h-3.5" />
                End Call
              </button>
            </>
          )}

          <button
            onClick={handleReset}
            className="inline-flex items-center gap-1 px-3 py-2 rounded-lg border border-stone-300 text-slate-700 hover:bg-stone-50 text-xs font-medium"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset
          </button>
        </div>
      </div>

      {micActive && (
        <div className="bg-emerald-50 border border-emerald-200 rounded-lg px-4 py-2 flex items-center gap-3 text-xs text-[#14532d]">
          <span className="font-medium">Live 16kHz PCM Mic Stream:</span>
          <div className="flex-1 h-2 bg-emerald-200 rounded-full overflow-hidden max-w-xs">
            <div
              className="h-full bg-[#14532d] transition-all duration-75"
              style={{ width: `${Math.round(micLevel * 100)}%` }}
            />
          </div>
          <span>Barge-in enabled</span>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Left: Conversation + Demo Scenarios */}
        <div className="xl:col-span-7 bg-white border border-stone-200 rounded-xl flex flex-col h-[580px] shadow-xs">
          <div className="px-4 py-3 border-b border-stone-100 flex items-center justify-between">
            <span className="text-sm font-semibold text-slate-900">Conversation & Spoken Read-Back</span>
            <span className="text-[11px] text-slate-500 font-mono">
              {liveConnected ? modelId : 'Deterministic Engine'}
            </span>
          </div>

          <div className="px-4 py-2.5 bg-stone-50 border-b border-stone-100 flex flex-wrap gap-1.5">
            {DEMO_SCENARIOS.map((sc) => (
              <button
                key={sc.label}
                onClick={() => void sendMessage(sc.utterance)}
                disabled={busy}
                className="px-2.5 py-1 rounded-md bg-white border border-stone-200 hover:border-[#166534] text-[11px] font-medium text-slate-700 transition-colors"
              >
                {sc.label}
              </button>
            ))}
          </div>

          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {transcript.length === 0 && (
              <div className="text-sm text-slate-500 text-center py-12 max-w-md mx-auto">
                Click one of the sample dealer scenarios above, type an order request below, or connect a Gemini Live native audio session to speak directly.
              </div>
            )}
            {transcript.map((item) => (
              <div
                key={item.id}
                className={`flex flex-col ${
                  item.role === 'dealer' ? 'items-end' : item.role === 'assistant' ? 'items-start' : 'items-center'
                }`}
              >
                <div
                  className={`max-w-[85%] rounded-xl px-3.5 py-2.5 text-sm ${
                    item.role === 'dealer'
                      ? 'bg-[#14532d] text-white'
                      : item.role === 'assistant'
                      ? 'bg-stone-100 text-slate-900 border border-stone-200'
                      : 'bg-amber-50 text-amber-900 border border-amber-200 text-xs'
                  }`}
                >
                  <div className="text-[10px] opacity-75 mb-0.5 uppercase tracking-wide">
                    {item.role} • {item.timestamp}
                  </div>
                  <div>{item.text}</div>
                </div>
              </div>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void sendMessage();
            }}
            className="p-3 border-t border-stone-200 flex gap-2"
          >
            <input
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              placeholder={
                liveConnected
                  ? 'Send text turn into active Gemini Live session (or speak into mic)...'
                  : 'Enter dealer order or confirmation (e.g., "Yes, confirm order")...'
              }
              className="flex-1 px-3.5 py-2 text-sm border border-stone-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#166534]"
            />
            <button
              type="submit"
              disabled={busy}
              className="px-4 py-2 rounded-lg bg-[#14532d] hover:bg-[#166534] text-white text-sm font-medium inline-flex items-center gap-1.5 disabled:opacity-50"
            >
              <Send className="w-4 h-4" />
              Send
            </button>
          </form>
        </div>

        {/* Right: Order Preview & Confirmation Gate + Tool Trace */}
        <div className="xl:col-span-5 space-y-5">
          <div className="bg-white border border-stone-200 rounded-xl p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between border-b border-stone-100 pb-3">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-[#14532d]" />
                <h2 className="text-sm font-semibold text-slate-900">Order Preview & Confirmation Gate</h2>
              </div>
              {orderPreview && (
                <span className="px-2 py-0.5 rounded text-[11px] font-medium bg-amber-50 text-amber-800 border border-amber-200">
                  {orderPreview.status}
                </span>
              )}
            </div>

            {orderExecution && (
              <div className="p-4 rounded-lg bg-emerald-50 border border-emerald-200 space-y-2">
                <div className="flex items-center gap-2 text-[#14532d] font-semibold text-sm">
                  <CheckCircle2 className="w-4 h-4" />
                  <span>{orderExecution.status}: {orderExecution.order_id}</span>
                </div>
                <div className="text-xs text-slate-700">{orderExecution.message}</div>
                <div className="grid grid-cols-2 gap-2 text-[11px] font-mono text-slate-600 pt-1">
                  <div>Dispatch: {orderExecution.dispatch_id}</div>
                  <div>Status: {orderExecution.dispatch_status}</div>
                </div>
              </div>
            )}

            {!orderPreview && !orderExecution && (
              <div className="text-xs text-slate-500 py-4">
                No pending order draft yet. Speak or submit a dealer order to validate SKUs, stock, pricing, and delivery before explicit confirmation.
              </div>
            )}

            {orderPreview && orderPreview.status === 'READY_FOR_CONFIRMATION' && (
              <div className="space-y-3 text-xs">
                <div className="flex justify-between">
                  <span className="text-slate-500">Dealer</span>
                  <span className="font-semibold text-slate-900">
                    {orderPreview.dealer?.business_name} ({orderPreview.dealer?.dealer_code})
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Delivery</span>
                  <span className="text-slate-800 text-right">
                    {orderPreview.delivery_location} ({orderPreview.delivery_date})
                  </span>
                </div>

                <div className="border-t border-b border-stone-100 py-2 space-y-1.5">
                  {orderPreview.items.map((it) => (
                    <div key={it.sku} className="flex justify-between">
                      <span>
                        {it.quantity} {it.unit} × {it.product_name}
                      </span>
                      <span className="font-mono font-medium">
                        ₹{it.line_total_inr.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                      </span>
                    </div>
                  ))}
                </div>

                <div className="flex justify-between text-sm font-semibold text-slate-900">
                  <span>Grand Total (incl. GST)</span>
                  <span>₹{orderPreview.grand_total_inr.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>
                </div>

                <div className="p-2.5 rounded bg-stone-50 border border-stone-200 text-[11px] text-slate-700">
                  <span className="font-semibold block text-slate-900 mb-0.5">Spoken Read-Back Script:</span>
                  {orderPreview.voice_readback_script}
                </div>

                <div className="text-[11px] font-mono text-slate-400">
                  Token: {orderPreview.confirmation_token} • Idempotency: {orderPreview.idempotency_key}
                </div>

                <div className="flex gap-2 pt-1">
                  <button
                    onClick={() => void handleExplicitConfirmUI()}
                    disabled={busy}
                    className="flex-1 py-2.5 px-4 rounded-lg bg-[#14532d] hover:bg-[#166534] text-white font-medium text-xs"
                  >
                    Confirm & Execute Order
                  </button>
                  <button
                    onClick={() => {
                      setOrderPreview(null);
                      appendTranscript('system', 'Order preview cancelled before confirmation.');
                    }}
                    className="py-2.5 px-3 rounded-lg border border-stone-300 text-slate-700 hover:bg-stone-50 text-xs font-medium"
                  >
                    Reject
                  </button>
                </div>
              </div>
            )}

            {orderPreview && orderPreview.status !== 'READY_FOR_CONFIRMATION' && (
              <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-800 flex items-start gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <div>
                  {(orderPreview.errors.length ? orderPreview.errors : orderPreview.clarification_questions).join(' ')}
                </div>
              </div>
            )}
          </div>

          <div className="bg-white border border-stone-200 rounded-xl p-4 shadow-xs">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-900 mb-3">
              <Terminal className="w-4 h-4 text-[#14532d]" />
              <span>Deterministic Tool Execution Trace</span>
            </div>
            <div className="max-h-52 overflow-y-auto space-y-2 text-[11px] font-mono">
              {toolTrace.length === 0 && <div className="text-slate-400">No tool calls executed yet.</div>}
              {toolTrace.map((t) => (
                <div key={t.id} className="p-2 rounded bg-stone-50 border border-stone-200">
                  <div className="font-semibold text-[#14532d]">{t.name}</div>
                  <div className="text-slate-500 truncate">args: {JSON.stringify(t.args)}</div>
                  {t.result && (
                    <div className="text-slate-700 mt-0.5 truncate">
                      status: {String((t.result as { status?: string }).status ?? 'OK')}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
