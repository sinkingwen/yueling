import { useCallback, useEffect, useRef, useState } from "react";

type SpeechRecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onstart: (() => void) | null;
  onend: (() => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
  onresult: ((event: any) => void) | null;
};

type WindowWithSpeech = Window & {
  SpeechRecognition?: new () => SpeechRecognitionLike;
  webkitSpeechRecognition?: new () => SpeechRecognitionLike;
};

const ERROR_TEXT: Record<string, string> = {
  "not-allowed": "麦克风权限被拒绝，请在浏览器地址栏允许麦克风。",
  "service-not-allowed": "当前环境不允许语音识别，请使用文字输入。",
  "no-speech": "没有听到声音，请再说一次。",
  network: "语音识别服务网络异常，请改用文字输入。",
  aborted: "语音识别已取消。",
  "audio-capture": "没有找到麦克风，请检查设备。",
};

export function useSpeech(onFinal: (text: string) => void) {
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const onFinalRef = useRef(onFinal);
  onFinalRef.current = onFinal;

  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [voiceOn, setVoiceOn] = useState(true);
  const [rate, setRateState] = useState(0.98);
  const [volume, setVolumeState] = useState(1);
  const [error, setError] = useState("");
  const voiceRef = useRef<SpeechSynthesisVoice | null>(null);
  const interactedRef = useRef(false);

  useEffect(() => {
    const w = window as WindowWithSpeech;
    const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (Ctor) {
      const rec = new Ctor();
      rec.lang = "zh-CN";
      rec.continuous = false;
      rec.interimResults = true;
      rec.maxAlternatives = 1;
      rec.onstart = () => {
        setListening(true);
        setError("");
      };
      rec.onend = () => setListening(false);
      rec.onerror = (event) => {
        setListening(false);
        setError(ERROR_TEXT[event.error || ""] || `语音识别失败：${event.error || "未知错误"}`);
      };
      rec.onresult = (event: any) => {
        let finalText = "";
        let interimText = "";
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const chunk = event.results[i][0].transcript as string;
          if (event.results[i].isFinal) finalText += chunk;
          else interimText += chunk;
        }
        setInterim(interimText);
        if (finalText.trim()) {
          setInterim("");
          setListening(false);
          interactedRef.current = true;
          onFinalRef.current(finalText.trim());
        }
      };
      recognitionRef.current = rec;
      setSupported(true);
    }

    const loadVoices = () => {
      const voices = window.speechSynthesis?.getVoices?.() || [];
      voiceRef.current =
        voices.find((v) => /zh[-_]CN/i.test(v.lang) && /Xiaoxiao|Huihui|Tingting|Yaoyao|female/i.test(v.name)) ||
        voices.find((v) => /zh[-_]CN/i.test(v.lang)) ||
        null;
    };
    loadVoices();
    if (window.speechSynthesis) {
      window.speechSynthesis.onvoiceschanged = loadVoices;
    }
    return () => {
      recognitionRef.current?.abort();
      if (window.speechSynthesis) {
        window.speechSynthesis.onvoiceschanged = null;
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  const start = useCallback(() => {
    const rec = recognitionRef.current;
    if (!rec) {
      setError("当前浏览器不支持语音识别，请使用文字输入（Chrome / Edge 手机版支持）。");
      return;
    }
    try {
      interactedRef.current = true;
      rec.stop();
    } catch {
      /* ignore */
    }
    try {
      rec.start();
    } catch {
      setError("语音识别正在启动，请稍后再试。");
    }
  }, []);

  const stop = useCallback(() => {
    try {
      recognitionRef.current?.stop();
    } catch {
      /* ignore */
    }
    setListening(false);
  }, []);

  const abort = useCallback(() => {
    recognitionRef.current?.abort();
    setListening(false);
    setInterim("");
  }, []);

  const markInteraction = useCallback(() => { interactedRef.current = true; }, []);

  const speak = useCallback(
    (text: string, options?: { force?: boolean }) => {
      const force = options?.force === true;
      if ((!voiceOn && !force) || !text || (!interactedRef.current && !force)) return;
      const synth = window.speechSynthesis;
      if (!synth) return;
      if (force) interactedRef.current = true;
      synth.cancel();
      const u = new SpeechSynthesisUtterance(text.replace(/[•·]/g, "，").slice(0, 400));
      u.lang = "zh-CN";
      u.rate = rate;
      u.volume = volume;
      u.pitch = 1;
      if (voiceRef.current) u.voice = voiceRef.current;
      synth.speak(u);
    },
    [voiceOn, rate, volume]
  );

  const setRate = useCallback((value: number) => setRateState(Math.max(0.5, Math.min(1.5, value))), []);
  const setVolume = useCallback((value: number) => setVolumeState(Math.max(0, Math.min(1, value))), []);

  return {
    supported, listening, interim, error, voiceOn, setVoiceOn, rate, setRate, volume, setVolume,
    start, stop, abort, speak, markInteraction, setError,
  };
}
