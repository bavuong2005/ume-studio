import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";

export const Thumbnail: React.FC = () => {
  return (
    <AbsoluteFill
      style={{
        background:
          "linear-gradient(128deg, #2b1944 0%, #44276b 45%, #f3d9ff 100%)",
        fontFamily: "'Segoe UI', 'Inter', system-ui, sans-serif",
        overflow: "hidden",
      }}
    >
      {/* Decorative accent glow */}
      <div
        style={{
          position: "absolute",
          top: -120,
          left: -80,
          width: 480,
          height: 480,
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(255,78,155,0.34) 0%, rgba(255,78,155,0) 70%)",
        }}
      />

      {/* Left copy column */}
      <div
        style={{
          position: "absolute",
          top: 64,
          left: 60,
          width: 470,
          display: "flex",
          flexDirection: "column",
          gap: 20,
          zIndex: 2,
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignSelf: "flex-start",
            alignItems: "center",
            gap: 10,
            padding: "8px 18px",
            borderRadius: 999,
            background: "#ff4e9b",
            color: "#ffffff",
            fontSize: 22,
            fontWeight: 800,
            letterSpacing: "0.06em",
            boxShadow: "0 8px 24px rgba(255, 78, 155, 0.4)",
          }}
        >
          RELEASE v0.1.0
        </div>

        <div
          style={{
            fontSize: 78,
            fontWeight: 900,
            color: "#ffffff",
            lineHeight: 1.0,
            letterSpacing: "-0.02em",
            textShadow: "0 6px 24px rgba(0, 0, 0, 0.35)",
          }}
        >
          UME
          <br />
          STUDIO
        </div>

        <div
          style={{
            fontSize: 27,
            fontWeight: 600,
            color: "#f6efff",
            lineHeight: 1.35,
          }}
        >
          Trợ lý AI Pastel cho Streamer &amp; Nhà sáng tạo nội dung
        </div>

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 10,
            marginTop: 6,
          }}
        >
          {["Vivi Avatar", "Chat Streaming", "Virtual Audience", "Twitch Bot"].map(
            (item) => (
              <div
                key={item}
                style={{
                  padding: "7px 14px",
                  borderRadius: 10,
                  background: "rgba(255, 255, 255, 0.14)",
                  border: "1.5px solid rgba(255, 255, 255, 0.28)",
                  color: "#ffffff",
                  fontSize: 18,
                  fontWeight: 700,
                }}
              >
                {item}
              </div>
            )
          )}
        </div>
      </div>

      {/* Right framed screenshot of Ume Studio */}
      <div
        style={{
          position: "absolute",
          top: 72,
          right: -36,
          width: 790,
          borderRadius: 20,
          overflow: "hidden",
          border: "3px solid #faf6eb",
          background: "#faf6eb",
          boxShadow: "0 30px 70px rgba(15, 6, 30, 0.55)",
          transform: "rotate(-1.8deg)",
        }}
      >
        <div
          style={{
            height: 28,
            background: "#f3ebff",
            borderBottom: "1px solid rgba(59, 35, 90, 0.18)",
            display: "flex",
            alignItems: "center",
            gap: 7,
            padding: "0 12px",
          }}
        >
          <div style={{ width: 10, height: 10, borderRadius: "50%", background: "#ff6b8b" }} />
          <div style={{ width: 10, height: 10, borderRadius: "50%", background: "#ffd166" }} />
          <div style={{ width: 10, height: 10, borderRadius: "50%", background: "#6bcb77" }} />
        </div>
        <Img
          src={staticFile("media/studio_hero_capture.png")}
          style={{
            width: "100%",
            height: "auto",
            display: "block",
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
