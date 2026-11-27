export const CHAT_THEMES = {
  custom: {
    name: 'Custom Theme',
    bg: '#0E0C11',
    bubbleMe: 'linear-gradient(135deg, #C9A96E 0%, #B89355 100%)',
    textMe: '#000',
    bubbleOther: 'rgba(255,255,255,0.14)',
    textOther: '#ffffff',
    accent: '#C9A96E',
    borderMe: '1px solid rgba(255,255,255,0.2)',
    borderOther: '1px solid rgba(255,255,255,0.1)',
    backdropBlur: 'blur(16px)',
    boxShadowMe: '0 8px 24px rgba(0,0,0,0.5)',
    boxShadowOther: '0 8px 24px rgba(0,0,0,0.5)',
    elements: 'none'
  },

  classic: {
    name: 'Classic Dark',
    bg: '#0D0D0F',
    bubbleMe: '#C9A96E',
    textMe: '#0D0D0F',
    bubbleOther: 'rgba(255,255,255,0.08)',
    textOther: '#e8e8e8',
    accent: '#C9A96E',
    elements: 'bokeh'
  },

  rose: {
    name: 'Rose Gold',
    bg: 'linear-gradient(135deg, #2d1b1b 0%, #1a0f0f 100%)',
    bubbleMe: '#e5b3a3',
    textMe: '#2d1b1b',
    bubbleOther: 'rgba(229,179,163,0.14)',
    textOther: '#f5d5cc',
    accent: '#e5b3a3',
    elements: 'bokeh'
  },

  cyber: {
    name: 'Cyberpunk',
    bg: '#050505',
    bubbleMe: '#f0abfc',
    textMe: '#0a0010',
    bubbleOther: 'rgba(129,140,248,0.14)',
    textOther: '#c7d2fe',
    accent: '#f0abfc',
    borderMe: '1px solid rgba(240,171,252,0.4)',
    elements: 'neon-grid'
  },

  sunset: {
    name: 'Sunset Dusk',
    bg: 'linear-gradient(160deg, #1a0d1a 0%, #0f0a14 50%, #1a100a 100%)',
    bubbleMe: '#ff8c42',
    textMe: '#1a0d00',
    bubbleOther: 'rgba(255,140,66,0.14)',
    textOther: '#ffdab9',
    accent: '#ff8c42',
    elements: 'bokeh'
  },

  velvet: {
    name: 'Velvet Cocoa',
    bg: 'linear-gradient(160deg, #120a06 0%, #1c1008 100%)',
    bubbleMe: '#c07d4a',
    textMe: '#120a06',
    bubbleOther: 'rgba(192,125,74,0.14)',
    textOther: '#e8c9a0',
    accent: '#c07d4a',
    elements: 'bokeh'
  },

  // ── VIP Premium & 3D Interactive Themes ─────────────────

  lavender: {
    premium: true,
    name: 'Lavender Mist',
    bg: 'linear-gradient(160deg, #141426 0%, #1e1e38 50%, #0d0d18 100%)',
    bubbleMe: 'linear-gradient(135deg, #8b5cf6 0%, #6d28d9 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(139, 92, 246, 0.16) 0%, rgba(20, 20, 38, 0.65) 100%)',
    textOther: '#f3e8ff',
    accent: '#a78bfa',
    borderMe: '1px solid rgba(255, 255, 255, 0.25)',
    borderOther: '1px solid rgba(139, 92, 246, 0.3)',
    boxShadowMe: '0 4px 18px rgba(139, 92, 246, 0.35)',
    boxShadowOther: '0 2px 10px rgba(0, 0, 0, 0.3)',
    elements: 'fireflies'
  },

  ocean: {
    premium: true,
    name: 'Deep Ocean',
    bg: 'linear-gradient(160deg, #0a1322 0%, #0f1f38 50%, #060b14 100%)',
    bubbleMe: 'linear-gradient(135deg, #0284c7 0%, #0369a1 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(2, 132, 199, 0.16) 0%, rgba(10, 19, 34, 0.65) 100%)',
    textOther: '#e0f2fe',
    accent: '#38bdf8',
    borderMe: '1px solid rgba(255, 255, 255, 0.25)',
    borderOther: '1px solid rgba(56, 189, 248, 0.3)',
    boxShadowMe: '0 4px 18px rgba(2, 132, 199, 0.35)',
    boxShadowOther: '0 2px 10px rgba(0, 0, 0, 0.3)',
    elements: 'rain'
  },

  midnight: {
    premium: true,
    name: 'Midnight Rose',
    bg: 'linear-gradient(160deg, #180812 0%, #260c1d 50%, #0e040b 100%)',
    bubbleMe: 'linear-gradient(135deg, #db2777 0%, #9d174d 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(219, 39, 119, 0.16) 0%, rgba(24, 8, 18, 0.65) 100%)',
    textOther: '#fce7f3',
    accent: '#f472b6',
    borderMe: '1px solid rgba(255, 255, 255, 0.25)',
    borderOther: '1px solid rgba(244, 114, 182, 0.3)',
    boxShadowMe: '0 4px 18px rgba(219, 39, 119, 0.35)',
    boxShadowOther: '0 2px 10px rgba(0, 0, 0, 0.3)',
    elements: 'fireflies'
  },

  arctic: {
    premium: true,
    name: 'Arctic Frost',
    bg: 'linear-gradient(160deg, #091524 0%, #0e2036 50%, #050c15 100%)',
    bubbleMe: 'linear-gradient(135deg, #3b82f6 0%, #1d4ed8 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(96, 165, 250, 0.15) 0%, rgba(9, 21, 36, 0.65) 100%)',
    textOther: '#eff6ff',
    accent: '#93c5fd',
    borderMe: '1px solid rgba(255, 255, 255, 0.25)',
    borderOther: '1px solid rgba(147, 197, 253, 0.3)',
    boxShadowMe: '0 4px 18px rgba(59, 130, 246, 0.35)',
    boxShadowOther: '0 2px 10px rgba(0, 0, 0, 0.3)',
    elements: 'stars'
  },

  galaxy: {
    premium: true,
    name: 'Galaxy Starlight',
    bg: 'linear-gradient(160deg, #080a1c 0%, #120e2e 50%, #050612 100%)',
    bubbleMe: 'linear-gradient(135deg, #7c3aed 0%, #4f46e5 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(124, 58, 237, 0.18) 0%, rgba(10, 10, 26, 0.65) 100%)',
    textOther: '#ede9fe',
    accent: '#a78bfa',
    borderMe: '1px solid rgba(255, 255, 255, 0.25)',
    borderOther: '1px solid rgba(167, 139, 250, 0.3)',
    boxShadowMe: '0 4px 20px rgba(124, 58, 237, 0.4)',
    boxShadowOther: '0 2px 10px rgba(0, 0, 0, 0.3)',
    elements: 'stars'
  },

  cherry: {
    premium: true,
    name: 'Cherry Blossom',
    bg: 'linear-gradient(160deg, #1a0812 0%, #2b0c1e 50%, #0f040a 100%)',
    bubbleMe: 'linear-gradient(135deg, #f43f5e 0%, #be123c 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(244, 63, 94, 0.16) 0%, rgba(26, 8, 18, 0.65) 100%)',
    textOther: '#ffe4e6',
    accent: '#fb7185',
    borderMe: '1px solid rgba(255, 255, 255, 0.25)',
    borderOther: '1px solid rgba(251, 113, 133, 0.3)',
    boxShadowMe: '0 4px 18px rgba(244, 63, 94, 0.35)',
    boxShadowOther: '0 2px 10px rgba(0, 0, 0, 0.3)',
    elements: 'petals'
  },

  heartbeat: {
    premium: true,
    name: 'Heartbeat Pulse',
    bg: 'linear-gradient(160deg, #180407 0%, #2b080d 50%, #0e0204 100%)',
    bubbleMe: 'linear-gradient(135deg, #ef4444 0%, #b91c1c 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(239, 68, 68, 0.16) 0%, rgba(24, 4, 7, 0.65) 100%)',
    textOther: '#fee2e2',
    accent: '#f87171',
    borderMe: '1px solid rgba(255, 255, 255, 0.25)',
    borderOther: '1px solid rgba(248, 113, 113, 0.3)',
    boxShadowMe: '0 4px 18px rgba(239, 68, 68, 0.4)',
    boxShadowOther: '0 2px 10px rgba(0, 0, 0, 0.3)',
    elements: 'hearts'
  },

  pastel: {
    premium: true,
    name: 'Pastel Dreams',
    bg: 'linear-gradient(160deg, #181122 0%, #251834 50%, #0d0913 100%)',
    bubbleMe: 'linear-gradient(135deg, #f472b6 0%, #db2777 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(244, 114, 182, 0.16) 0%, rgba(24, 17, 34, 0.65) 100%)',
    textOther: '#fce7f3',
    accent: '#f472b6',
    borderMe: '1px solid rgba(255, 255, 255, 0.25)',
    borderOther: '1px solid rgba(244, 114, 182, 0.3)',
    boxShadowMe: '0 4px 18px rgba(244, 114, 182, 0.35)',
    boxShadowOther: '0 2px 10px rgba(0, 0, 0, 0.3)',
    elements: 'hearts'
  },

  moonlit: {
    premium: true,
    name: 'Moonlit Romance',
    bg: 'linear-gradient(160deg, #080918 0%, #101236 50%, #04050d 100%)',
    bubbleMe: 'linear-gradient(135deg, #818cf8 0%, #6366f1 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(129, 140, 248, 0.16) 0%, rgba(12, 14, 40, 0.65) 100%)',
    textOther: '#e0e7ff',
    accent: '#a5b4fc',
    borderMe: '1px solid rgba(255, 255, 255, 0.25)',
    borderOther: '1px solid rgba(165, 180, 252, 0.3)',
    boxShadowMe: '0 4px 18px rgba(99, 102, 241, 0.4)',
    boxShadowOther: '0 2px 10px rgba(0, 0, 0, 0.3)',
    elements: 'fireflies'
  },

  loveblush: {
    premium: true,
    name: 'Love Blush',
    bg: 'linear-gradient(160deg, #1a0b14 0%, #2a1020 50%, #0f050b 100%)',
    bubbleMe: 'linear-gradient(135deg, #fb7185 0%, #e11d48 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(251, 113, 133, 0.16) 0%, rgba(26, 11, 20, 0.65) 100%)',
    textOther: '#ffe4e6',
    accent: '#fda4af',
    borderMe: '1px solid rgba(255, 255, 255, 0.25)',
    borderOther: '1px solid rgba(253, 164, 175, 0.3)',
    boxShadowMe: '0 4px 18px rgba(251, 113, 133, 0.35)',
    boxShadowOther: '0 2px 10px rgba(0, 0, 0, 0.3)',
    elements: 'petals'
  },

  // ── 3D Living Interactive Themes ────────────────────────

  velvet_rose: {
    name: '3D Velvet Rose',
    bg: 'linear-gradient(160deg, #180509 0%, #260910 50%, #100305 100%)',
    bubbleMe: 'linear-gradient(135deg, #e11d48 0%, #9f1239 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(225, 29, 72, 0.18) 0%, rgba(30, 8, 12, 0.7) 100%)',
    textOther: '#ffe4e6',
    accent: '#fb7185',
    borderMe: '1px solid rgba(255, 255, 255, 0.25)',
    borderOther: '1px solid rgba(251, 113, 133, 0.35)',
    boxShadowMe: '0 6px 22px rgba(225, 29, 72, 0.45)',
    boxShadowOther: '0 4px 16px rgba(0, 0, 0, 0.4)',
    backdropBlur: 'blur(16px)',
    elements: '3d_petals',
    premium: true
  },

  crystal_love: {
    name: '3D Crystal Love',
    bg: 'radial-gradient(circle at top right, #2d1027 0%, #170716 50%, #0a020a 100%)',
    bubbleMe: 'linear-gradient(135deg, #ec4899 0%, #be185d 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(244, 114, 182, 0.18) 0%, rgba(20, 8, 18, 0.7) 100%)',
    textOther: '#fdf2f8',
    accent: '#f472b6',
    borderMe: '1px solid rgba(255, 255, 255, 0.35)',
    borderOther: '1px solid rgba(244, 114, 182, 0.35)',
    boxShadowMe: '0 6px 24px rgba(236, 72, 153, 0.45)',
    boxShadowOther: '0 4px 16px rgba(0, 0, 0, 0.4)',
    backdropBlur: 'blur(16px)',
    elements: '3d_crystal_hearts',
    premium: true
  },

  golden_anniversary: {
    name: '3D Diamond Gold',
    bg: 'linear-gradient(160deg, #141008 0%, #1f1809 50%, #0d0a04 100%)',
    bubbleMe: 'linear-gradient(135deg, #eab308 0%, #ca8a04 100%)',
    textMe: '#171200',
    bubbleOther: 'linear-gradient(135deg, rgba(234, 179, 8, 0.16) 0%, rgba(20, 16, 8, 0.75) 100%)',
    textOther: '#fef9c3',
    accent: '#facc15',
    borderMe: '1px solid rgba(255, 255, 255, 0.4)',
    borderOther: '1px solid rgba(234, 179, 8, 0.35)',
    boxShadowMe: '0 6px 22px rgba(234, 179, 8, 0.45)',
    boxShadowOther: '0 4px 16px rgba(0, 0, 0, 0.4)',
    backdropBlur: 'blur(16px)',
    elements: '3d_rings',
    premium: true
  },

  midnight_starlight: {
    name: '3D Midnight Stars',
    bg: 'linear-gradient(160deg, #050c1e 0%, #0a1738 50%, #030712 100%)',
    bubbleMe: 'linear-gradient(135deg, #3b82f6 0%, #1d4ed8 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(59, 130, 246, 0.18) 0%, rgba(6, 13, 31, 0.7) 100%)',
    textOther: '#eff6ff',
    accent: '#60a5fa',
    borderMe: '1px solid rgba(255, 255, 255, 0.3)',
    borderOther: '1px solid rgba(96, 165, 250, 0.35)',
    boxShadowMe: '0 6px 24px rgba(59, 130, 246, 0.45)',
    boxShadowOther: '0 4px 16px rgba(0, 0, 0, 0.4)',
    backdropBlur: 'blur(16px)',
    elements: '3d_stars',
    premium: true
  },

  ocean_breeze: {
    name: '3D Ocean Breeze',
    bg: 'linear-gradient(160deg, #021a22 0%, #062b38 50%, #010f14 100%)',
    bubbleMe: 'linear-gradient(135deg, #06b6d4 0%, #0891b2 100%)',
    textMe: '#021d24',
    bubbleOther: 'linear-gradient(135deg, rgba(6, 182, 212, 0.18) 0%, rgba(3, 26, 34, 0.7) 100%)',
    textOther: '#cffafe',
    accent: '#22d3ee',
    borderMe: '1px solid rgba(255, 255, 255, 0.35)',
    borderOther: '1px solid rgba(6, 182, 212, 0.35)',
    boxShadowMe: '0 6px 24px rgba(6, 182, 212, 0.45)',
    boxShadowOther: '0 4px 16px rgba(0, 0, 0, 0.4)',
    backdropBlur: 'blur(16px)',
    elements: '3d_bubbles',
    premium: true
  },

  cozy_fireplace: {
    name: '3D Cozy Fireplace',
    bg: 'linear-gradient(160deg, #180903 0%, #291005 50%, #0e0502 100%)',
    bubbleMe: 'linear-gradient(135deg, #f97316 0%, #c2410c 100%)',
    textMe: '#ffffff',
    bubbleOther: 'linear-gradient(135deg, rgba(249, 115, 22, 0.18) 0%, rgba(24, 9, 3, 0.7) 100%)',
    textOther: '#ffedd5',
    accent: '#fb923c',
    borderMe: '1px solid rgba(255, 255, 255, 0.3)',
    borderOther: '1px solid rgba(249, 115, 22, 0.35)',
    boxShadowMe: '0 6px 24px rgba(249, 115, 22, 0.45)',
    boxShadowOther: '0 4px 16px rgba(0, 0, 0, 0.4)',
    backdropBlur: 'blur(16px)',
    elements: '3d_embers',
    premium: true
  }
};
