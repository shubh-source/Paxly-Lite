import React, { useState, useRef, useEffect } from 'react';
import { Icons } from '../ui/Icons';
import { decryptMediaBlob } from '../../services/crypto';

export default function VoiceNotePlayer({ src, isMe, theme, encryptionKey, initialDuration = 0 }) {
  const [isPlaying, setIsPlaying] = useState(false);
  const [duration, setDuration] = useState(() => (initialDuration && isFinite(initialDuration) ? initialDuration : 0));
  const [currentTime, setCurrentTime] = useState(0);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [localSrc, setLocalSrc] = useState(src);
  const audioRef = useRef(null);
  const progressRef = useRef(null);
  const durationRef = useRef(duration);

  useEffect(() => {
    if (initialDuration && isFinite(initialDuration) && initialDuration > 0) {
      setDuration(initialDuration);
      durationRef.current = initialDuration;
    }
  }, [initialDuration]);

  useEffect(() => {
    durationRef.current = duration;
  }, [duration]);

  // Decode audio duration via Web Audio API or seek trick
  const detectDuration = async (blobOrUrl) => {
    if (durationRef.current > 0 && isFinite(durationRef.current)) return;
    try {
      let arrayBuffer;
      if (blobOrUrl instanceof Blob) {
        arrayBuffer = await blobOrUrl.arrayBuffer();
      } else if (typeof blobOrUrl === 'string' && (blobOrUrl.startsWith('blob:') || blobOrUrl.startsWith('data:'))) {
        const res = await fetch(blobOrUrl);
        const b = await res.blob();
        arrayBuffer = await b.arrayBuffer();
      }
      if (arrayBuffer && arrayBuffer.byteLength > 0) {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (AudioCtx) {
          const ctx = new AudioCtx();
          try {
            const decoded = await ctx.decodeAudioData(arrayBuffer.slice(0));
            if (decoded && isFinite(decoded.duration) && decoded.duration > 0) {
              setDuration(decoded.duration);
              durationRef.current = decoded.duration;
              return;
            }
          } finally {
            ctx.close().catch(() => {});
          }
        }
      }
    } catch (e) {
      // Decode audio failed or not supported in this context
    }
  };

  useEffect(() => {
    if (!src) return;
    if (src.startsWith('blob:') || src.startsWith('data:')) {
      setLocalSrc(src);
      detectDuration(src);
      return;
    }

    let isMounted = true;
    let objectUrl = null;

    const token = localStorage.getItem('ros_token');
    const headers = token ? { Authorization: `Bearer ${token}` } : {};

    fetch(src, { headers })
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.blob();
      })
      .then(blob => {
        if (encryptionKey) {
          return decryptMediaBlob(blob, encryptionKey);
        }
        return blob;
      })
      .then(finalBlob => {
        if (!isMounted) return;
        objectUrl = URL.createObjectURL(finalBlob);
        setLocalSrc(objectUrl);
        detectDuration(finalBlob);
      })
      .catch(err => {
        if (!isMounted) return;
        console.error("Audio load failed:", err);
        setLocalSrc(src);
      });

    return () => {
      isMounted = false;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [src, encryptionKey]);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;

    const setAudioData = () => {
      if (audio.duration && isFinite(audio.duration) && audio.duration > 0) {
        setDuration(audio.duration);
        durationRef.current = audio.duration;
      } else if (!durationRef.current || durationRef.current === 0) {
        // Chromium / Android WebM duration seek-to-end fix
        const onSeeked = () => {
          audio.removeEventListener('seeked', onSeeked);
          const dur = audio.currentTime;
          audio.currentTime = 0;
          if (dur > 0 && isFinite(dur)) {
            setDuration(dur);
            durationRef.current = dur;
          }
        };
        audio.addEventListener('seeked', onSeeked, { once: true });
        try {
          audio.currentTime = 1e101;
        } catch {}
      }
    };

    let lastTime = 0;
    let sameTimeCount = 0;

    const setAudioTime = () => {
      const cur = audio.currentTime;
      setCurrentTime(cur);

      const d = durationRef.current;
      // 1. If reached duration, immediately stop and reset to start
      if (d > 0 && cur >= d - 0.08) {
        audio.pause();
        audio.currentTime = 0;
        setCurrentTime(0);
        setIsPlaying(false);
        lastTime = 0;
        sameTimeCount = 0;
        return;
      }

      // 2. Fallback: If playing, but currentTime stopped advancing for several ticks (audio finished but browser didn't fire ended)
      if (cur > 0 && cur === lastTime) {
        sameTimeCount++;
        if (sameTimeCount >= 4) { // ~1 second with no time advance
          audio.pause();
          if (!durationRef.current || durationRef.current === 0) {
            setDuration(cur);
            durationRef.current = cur;
          }
          audio.currentTime = 0;
          setCurrentTime(0);
          setIsPlaying(false);
          sameTimeCount = 0;
        }
      } else {
        lastTime = cur;
        sameTimeCount = 0;
      }
    };

    const onEnd = () => {
      audio.pause();
      audio.currentTime = 0;
      setCurrentTime(0);
      setIsPlaying(false);
      lastTime = 0;
      sameTimeCount = 0;
    };

    const onPause = () => {
      const d = durationRef.current;
      if (d > 0 && audio.currentTime >= d - 0.1) {
        audio.currentTime = 0;
        setCurrentTime(0);
      }
      setIsPlaying(false);
    };

    audio.addEventListener('loadedmetadata', setAudioData);
    audio.addEventListener('canplaythrough', setAudioData);
    audio.addEventListener('timeupdate', setAudioTime);
    audio.addEventListener('ended', onEnd);
    audio.addEventListener('pause', onPause);

    return () => {
      audio.removeEventListener('loadedmetadata', setAudioData);
      audio.removeEventListener('canplaythrough', setAudioData);
      audio.removeEventListener('timeupdate', setAudioTime);
      audio.removeEventListener('ended', onEnd);
      audio.removeEventListener('pause', onPause);
    };
  }, [localSrc]);

  const togglePlay = (e) => {
    e.stopPropagation(); // Prevent opening secure modal
    if (!audioRef.current) return;
    
    if (isPlaying) {
      audioRef.current.pause();
      setIsPlaying(false);
    } else {
      const d = durationRef.current;
      if ((d > 0 && currentTime >= d - 0.1) || audioRef.current.ended) {
        audioRef.current.currentTime = 0;
        setCurrentTime(0);
      }
      audioRef.current.play()
        .then(() => {
          setIsPlaying(true);
        })
        .catch(err => {
          console.warn("Audio play prevented:", err);
          setIsPlaying(false);
        });
    }
  };

  const toggleSpeed = (e) => {
    e.stopPropagation();
    if (!audioRef.current) return;
    const nextRate = playbackRate === 1 ? 1.5 : playbackRate === 1.5 ? 2 : 1;
    audioRef.current.playbackRate = nextRate;
    setPlaybackRate(nextRate);
  };

  const handleSeek = (e) => {
    e.stopPropagation();
    if (!audioRef.current || !duration || !progressRef.current) return;
    const rect = progressRef.current.getBoundingClientRect();
    const clickX = e.clientX - rect.left;
    const ratio = Math.max(0, Math.min(1, clickX / rect.width));
    const newTime = ratio * duration;
    audioRef.current.currentTime = newTime;
    setCurrentTime(newTime);
  };

  const formatTime = (s) => {
    if (isNaN(s) || s < 0) return '0:00';
    const m = Math.floor(s / 60);
    const secs = Math.floor(s % 60);
    return `${m}:${secs.toString().padStart(2, '0')}`;
  };

  // Determine colors based on sender and theme contrast
  const isMeLightText = theme.textMe && (
    theme.textMe.toLowerCase().startsWith('#f') ||
    theme.textMe.toLowerCase().includes('255') ||
    theme.textMe.toLowerCase() === '#fff' ||
    theme.textMe.toLowerCase() === '#ffffff'
  );
  const fgColor = isMe ? (theme.textMe || '#111') : (theme.textOther || '#fff');
  const accentColor = isMe 
    ? (isMeLightText ? 'rgba(255,255,255,0.75)' : 'rgba(0,0,0,0.65)') 
    : (theme.accent || '#b3945a');
  
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 230 }} onClick={e => e.stopPropagation()}>
      <audio ref={audioRef} src={localSrc} preload="metadata" />
      
      {/* Play/Pause Button */}
      <button 
        onClick={togglePlay}
        style={{ 
          width: 38, height: 38, borderRadius: '50%', 
          background: isMe 
            ? (isMeLightText ? 'rgba(255,255,255,0.2)' : 'rgba(0,0,0,0.08)') 
            : 'rgba(255,255,255,0.14)', 
          border: 'none', display: 'flex', alignItems: 'center', justifyContent: 'center',
          cursor: 'pointer', flexShrink: 0, padding: 0
        }}
      >
        {isPlaying 
          ? <Icons.Pause size={18} color={fgColor} /> 
          : <Icons.Play size={18} color={fgColor} style={{ marginLeft: 3 }} />
        }
      </button>

      {/* Visualizer & Timer */}
      <div style={{ display: 'flex', flexDirection: 'column', flex: 1, gap: 4 }}>
        <div 
          ref={progressRef}
          onClick={handleSeek}
          style={{ display: 'flex', alignItems: 'center', gap: 3, height: 26, padding: '0 4px', cursor: 'pointer' }}
          title="Click to seek"
        >
          {/* Animated beats */}
          {[0.9, 0.7, 1.1, 0.8, 1.0, 1.2, 0.85, 1.05, 0.75, 1.15].map((dur, i) => {
            const barProgress = (i + 1) / 10;
            const currentProgress = duration > 0 ? (currentTime / duration) : 0;
            const isPassed = currentProgress >= barProgress;
            return (
              <div 
                key={i} 
                style={{ 
                  flex: 1, maxWidth: 3, background: accentColor, borderRadius: 2, 
                  height: '100%', transformOrigin: 'center',
                  animation: isPlaying ? `audioWave ${dur}s infinite ease-in-out ${dur * 0.5}s` : 'none',
                  transform: 'scaleY(0.25)',
                  opacity: isPlaying ? 1 : isPassed ? 0.9 : 0.35,
                  transition: 'opacity 0.2s'
                }} 
              />
            );
          })}
        </div>
        
        {/* Progress Text */}
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.65rem', color: fgColor, opacity: 0.6, padding: '0 2px', fontWeight: 500 }}>
          <span>{formatTime(currentTime)}</span>
          <span>{duration ? formatTime(duration) : '0:00'}</span>
        </div>
      </div>
      
      {/* 1x / 1.5x / 2x Speed Toggle */}
      <button 
        onClick={toggleSpeed} 
        style={{ 
          padding: '4px 7px', 
          borderRadius: 8, 
          background: isMe ? 'rgba(0,0,0,0.1)' : 'rgba(255,255,255,0.12)', 
          border: 'none', 
          color: fgColor,
          fontSize: '0.68rem',
          fontWeight: 700,
          cursor: 'pointer',
          flexShrink: 0,
          userSelect: 'none'
        }}
        title="Tap to change speed (1x, 1.5x, 2x)"
      >
        {playbackRate}x
      </button>
    </div>
  );
}
