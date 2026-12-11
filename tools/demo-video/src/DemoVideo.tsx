import React from "react";
import {
  AbsoluteFill,
  Audio,
  Easing,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import timelineData from "./generated/timeline_sync.json";
import eventsData from "./generated/events.json";
import metaData from "./generated/recording_meta.json";

export const FPS = 60;
export const INTRO_FRAMES = 120; // 2.0s @ 60fps
export const OUTRO_FRAMES = 150; // 2.5s @ 60fps
export const MAIN_FRAMES = Math.ceil(metaData.clean_duration_seconds * FPS);

interface SyncChapter {
  id: string;
  title: string;
  video_start_sec: number;
  video_end_sec: number;
  video_duration_sec: number;
  audio_file: string;
  audio_duration_sec: number;
  subtitle: string;
}

interface ZoomEvent {
  time_sec: number;
  x: number;
  y: number;
  action: string;
  selector: string;
  zoom_scale: number;
  duration_sec: number;
}

const chapters: SyncChapter[] = timelineData as SyncChapter[];
const zoomEvents: ZoomEvent[] = eventsData as ZoomEvent[];

const clamp = (v: number, min: number, max: number) => Math.max(min, Math.min(max, v));

const PastelBackdrop: React.FC = () => (
  <AbsoluteFill
    style={{
      background:
        "linear-gradient(135deg, #f3ebff 0%, #fff6f1 48%, #ebf3ff 100%)",
      overflow: "hidden",
    }}
  >
    {/* Subtle pastel decorative glows */}
    <div
      style={{
        position: "absolute",
        top: -180,
        left: -140,
        width: 620,
        height: 620,
        borderRadius: "50%",
        background:
          "radial-gradient(circle, rgba(184,146,255,0.28) 0%, rgba(184,146,255,0) 70%)",
      }}
    />
    <div
      style={{
        position: "absolute",
        bottom: -200,
        right: -120,
        width: 680,
        height: 680,
        borderRadius: "50%",
        background:
          "radial-gradient(circle, rgba(255,126,182,0.24) 0%, rgba(255,126,182,0) 70%)",
      }}
    />
    {/* Subtle dot pattern */}
    <div
      style={{
        position: "absolute",
        inset: 0,
        backgroundImage:
          "radial-gradient(rgba(59, 35, 90, 0.065) 1.5px, transparent 1.5px)",
        backgroundSize: "28px 28px",
      }}
    />
  </AbsoluteFill>
);

const IntroCard: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    config: { damping: 18, stiffness: 120, mass: 0.9 },
  });
  const fadeOut = interpolate(frame, [INTRO_FRAMES - 24, INTRO_FRAMES], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const translateY = interpolate(enter, [0, 1], [28, 0]);
  const scale = interpolate(enter, [0, 1], [0.94, 1]);

  return (
    <AbsoluteFill
      style={{
        justifyContent: "center",
        alignItems: "center",
        opacity: fadeOut,
        fontFamily: "'Segoe UI', 'Inter', system-ui, sans-serif",
      }}
    >
      <div
        style={{
          transform: `translateY(${translateY}px) scale(${scale})`,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 22,
          padding: "56px 84px",
          borderRadius: 28,
          background: "rgba(255, 253, 250, 0.88)",
          border: "2.5px solid #3b235a",
          boxShadow: "12px 12px 0 rgba(59, 35, 90, 0.16), 0 28px 60px rgba(59, 35, 90, 0.12)",
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 10,
            padding: "8px 20px",
            borderRadius: 999,
            background: "#f1e5ff",
            border: "1.5px solid #3b235a",
            color: "#3b235a",
            fontSize: 20,
            fontWeight: 700,
            letterSpacing: "0.06em",
          }}
        >
          <span
            style={{
              width: 10,
              height: 10,
              borderRadius: "50%",
              background: "#ff4e9b",
            }}
          />
          PRODUCT SHOWCASE · v0.1.0
        </div>

        <div
          style={{
            fontSize: 82,
            fontWeight: 900,
            letterSpacing: "-0.02em",
            color: "#2b1944",
            lineHeight: 1.05,
          }}
        >
          UME STUDIO
        </div>

        <div
          style={{
            fontSize: 28,
            fontWeight: 600,
            color: "#5b427a",
            textAlign: "center",
          }}
        >
          Không gian trợ lý AI cho Streamer &amp; Nhà sáng tạo nội dung
        </div>

        <div
          style={{
            display: "flex",
            gap: 14,
            marginTop: 8,
          }}
        >
          {["AI Chatbot & Vivi", "Virtual Audience", "Twitch Bot"].map((tag) => (
            <div
              key={tag}
              style={{
                padding: "8px 18px",
                borderRadius: 12,
                background: "#faf6eb",
                border: "1.5px solid rgba(59, 35, 90, 0.35)",
                color: "#3b235a",
                fontSize: 18,
                fontWeight: 600,
              }}
            >
              {tag}
            </div>
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};

const OutroCard: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    config: { damping: 20, stiffness: 110 },
  });
  const translateY = interpolate(enter, [0, 1], [24, 0]);

  return (
    <AbsoluteFill
      style={{
        justifyContent: "center",
        alignItems: "center",
        fontFamily: "'Segoe UI', 'Inter', system-ui, sans-serif",
      }}
    >
      <div
        style={{
          transform: `translateY(${translateY}px)`,
          opacity: enter,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 20,
          padding: "52px 84px",
          borderRadius: 28,
          background: "rgba(255, 253, 250, 0.92)",
          border: "2.5px solid #3b235a",
          boxShadow: "12px 12px 0 rgba(59, 35, 90, 0.16), 0 28px 60px rgba(59, 35, 90, 0.12)",
        }}
      >
        <div
          style={{
            fontSize: 22,
            fontWeight: 700,
            color: "#ff4e9b",
            letterSpacing: "0.08em",
            textTransform: "uppercase",
          }}
        >
          Cảm ơn bạn đã theo dõi
        </div>
        <div
          style={{
            fontSize: 68,
            fontWeight: 900,
            color: "#2b1944",
            letterSpacing: "-0.02em",
          }}
        >
          UME STUDIO v0.1.0
        </div>
        <div
          style={{
            fontSize: 24,
            fontWeight: 500,
            color: "#5b427a",
          }}
        >
          Local-first AI Chatbot · Vivi Avatar · Virtual Audience · Twitch Bot
        </div>
        <div
          style={{
            marginTop: 8,
            padding: "10px 24px",
            borderRadius: 999,
            background: "#2b1944",
            color: "#faf6eb",
            fontSize: 20,
            fontWeight: 700,
            letterSpacing: "0.02em",
          }}
        >
          Milestone v0.1.0 · Xem mục lục chi tiết bên dưới phần mô tả
        </div>
      </div>
    </AbsoluteFill>
  );
};

function computeCameraTransform(mainFrame: number, fps: number): {
  scale: number;
  txPct: number;
  tyPct: number;
} {
  let bestWeight = 0;
  let bestScale = 1;
  let bestNx = 0.5;
  let bestNy = 0.5;

  const vw = metaData.viewport.width;
  const vh = metaData.viewport.height;

  for (const ev of zoomEvents) {
    const leadFrames = Math.round(0.25 * fps);
    const tailFrames = Math.round(1.35 * fps);
    const startF = Math.round(ev.time_sec * fps) - leadFrames;
    const endF = Math.round((ev.time_sec + ev.duration_sec) * fps);

    if (mainFrame < startF - 10 || mainFrame > endF + tailFrames) {
      continue;
    }

    const enter = spring({
      frame: Math.max(0, mainFrame - startF),
      fps,
      config: { damping: 24, stiffness: 75, mass: 1 },
    });
    const exit =
      mainFrame > endF
        ? spring({
            frame: mainFrame - endF,
            fps,
            config: { damping: 26, stiffness: 70, mass: 1 },
          })
        : 0;

    const w = clamp(enter - exit, 0, 1);
    if (w > bestWeight) {
      bestWeight = w;
      bestScale = ev.zoom_scale;
      bestNx = ev.x / vw;
      bestNy = ev.y / vh;
    }
  }

  const scale = 1 + (bestScale - 1) * bestWeight;
  if (scale <= 1.001) {
    return { scale: 1, txPct: 0, tyPct: 0 };
  }

  const maxShiftPct = ((scale - 1) / (2 * scale)) * 100;
  const rawTx = (0.5 - bestNx) * 100 * bestWeight;
  const rawTy = (0.5 - bestNy) * 100 * bestWeight;

  return {
    scale,
    txPct: clamp(rawTx, -maxShiftPct, maxShiftPct),
    tyPct: clamp(rawTy, -maxShiftPct, maxShiftPct),
  };
}

const MainShowcase: React.FC = () => {
  const frame = useCurrentFrame(); // 0 .. MAIN_FRAMES
  const { fps } = useVideoConfig();
  const sec = frame / fps;

  const fadeIn = interpolate(frame, [0, 24], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
  const fadeOut = interpolate(frame, [MAIN_FRAMES - 24, MAIN_FRAMES], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Active chapter
  let activeIdx = 0;
  for (let i = 0; i < chapters.length; i++) {
    if (sec >= chapters[i].video_start_sec) {
      activeIdx = i;
    }
  }
  const activeChapter = chapters[activeIdx];
  const { scale, txPct, tyPct } = computeCameraTransform(frame, fps);

  const isLanding = activeChapter.id.startsWith("landing");
  const addressLabel = isLanding
    ? "ume-studio.local/"
    : "ume-studio.local/studio";

  return (
    <AbsoluteFill
      style={{
        opacity: Math.min(fadeIn, fadeOut),
        fontFamily: "'Segoe UI', 'Inter', system-ui, sans-serif",
      }}
    >
      {/* Top status strip — completely OUTSIDE the app window */}
      <div
        style={{
          position: "absolute",
          top: 12,
          left: 200,
          right: 200,
          height: 36,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 10,
            padding: "5px 16px",
            borderRadius: 999,
            background: "rgba(255, 253, 250, 0.9)",
            border: "1.5px solid rgba(59, 35, 90, 0.25)",
            color: "#3b235a",
            fontSize: 16,
            fontWeight: 700,
            boxShadow: "0 4px 12px rgba(59, 35, 90, 0.06)",
          }}
        >
          <span
            style={{
              padding: "2px 8px",
              borderRadius: 999,
              background: "#3b235a",
              color: "#faf6eb",
              fontSize: 13,
              fontWeight: 800,
            }}
          >
            0{activeIdx + 1} / 0{chapters.length}
          </span>
          <span>{activeChapter.title}</span>
        </div>

        <div
          style={{
            padding: "5px 14px",
            borderRadius: 999,
            background: "rgba(59, 35, 90, 0.08)",
            color: "#3b235a",
            fontSize: 15,
            fontWeight: 700,
            letterSpacing: "0.04em",
          }}
        >
          UME STUDIO · v0.1.0
        </div>
      </div>

      {/* Rounded macOS / Pastel OS Window Frame */}
      <div
        style={{
          position: "absolute",
          top: 56,
          left: 200,
          width: 1520,
          height: 887, // 32px title bar + 855px (exact 16:9) content
          borderRadius: 18,
          overflow: "hidden",
          border: "2px solid rgba(59, 35, 90, 0.24)",
          background: "#faf6eb",
          boxShadow:
            "0 28px 70px rgba(59, 35, 90, 0.18), 0 8px 20px rgba(59, 35, 90, 0.08)",
          display: "flex",
          flexDirection: "column",
        }}
      >
        {/* Window Title Bar */}
        <div
          style={{
            height: 32,
            minHeight: 32,
            background: "linear-gradient(90deg, #f5eeff 0%, #faf6eb 55%, #f5eeff 100%)",
            borderBottom: "1px solid rgba(59, 35, 90, 0.14)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "0 14px",
          }}
        >
          <div style={{ display: "flex", gap: 7, alignItems: "center" }}>
            <div style={{ width: 11, height: 11, borderRadius: "50%", background: "#ff6b8b" }} />
            <div style={{ width: 11, height: 11, borderRadius: "50%", background: "#ffd166" }} />
            <div style={{ width: 11, height: 11, borderRadius: "50%", background: "#6bcb77" }} />
          </div>
          <div
            style={{
              padding: "2px 18px",
              borderRadius: 999,
              background: "rgba(255, 255, 255, 0.78)",
              border: "1px solid rgba(59, 35, 90, 0.12)",
              color: "#5b427a",
              fontSize: 13,
              fontWeight: 600,
              letterSpacing: "0.02em",
            }}
          >
            {addressLabel}
          </div>
          <div style={{ width: 48 }} />
        </div>

        {/* Clipped 16:9 App Viewport with Auto-Zoom & Pan */}
        <div
          style={{
            position: "relative",
            width: 1520,
            height: 855,
            overflow: "hidden",
            background: "#faf6eb",
          }}
        >
          <div
            style={{
              width: "100%",
              height: "100%",
              transformOrigin: "50% 50%",
              transform: `scale(${scale.toFixed(4)}) translate(${txPct.toFixed(3)}%, ${tyPct.toFixed(3)}%)`,
              willChange: "transform",
            }}
          >
            <OffthreadVideo
              src={staticFile("media/clean_master.mp4")}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
              }}
              muted
            />
          </div>
        </div>
      </div>

      {/* Dedicated Subtitle Bar — strictly BELOW the app window (never overlaps UI) */}
      <div
        style={{
          position: "absolute",
          top: 958,
          left: 140,
          right: 140,
          height: 98,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <div
          style={{
            maxWidth: 1520,
            padding: "14px 34px",
            borderRadius: 16,
            background: "rgba(43, 25, 68, 0.92)",
            border: "1.5px solid rgba(255, 255, 255, 0.16)",
            boxShadow: "0 12px 30px rgba(43, 25, 68, 0.22)",
            color: "#ffffff",
            fontSize: 25,
            fontWeight: 600,
            lineHeight: 1.35,
            textAlign: "center",
          }}
        >
          {activeChapter.subtitle}
        </div>
      </div>

      {/* Synchronized Vietnamese TTS Voiceover per Chapter */}
      {chapters.map((ch) => {
        const startFrame = Math.round(ch.video_start_sec * fps) + Math.round(0.13 * fps);
        return (
          <Sequence key={ch.id} from={startFrame} name={`TTS-${ch.id}`}>
            <Audio src={staticFile(`media/${ch.audio_file}`)} volume={1.0} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};

export const DemoVideo: React.FC = () => {
  return (
    <AbsoluteFill>
      <PastelBackdrop />

      <Sequence from={0} durationInFrames={INTRO_FRAMES} name="Intro">
        <IntroCard />
      </Sequence>

      <Sequence from={INTRO_FRAMES} durationInFrames={MAIN_FRAMES} name="MainShowcase">
        <MainShowcase />
      </Sequence>

      <Sequence
        from={INTRO_FRAMES + MAIN_FRAMES}
        durationInFrames={OUTRO_FRAMES}
        name="Outro"
      >
        <OutroCard />
      </Sequence>
    </AbsoluteFill>
  );
};
