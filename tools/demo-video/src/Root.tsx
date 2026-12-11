import React from "react";
import { Composition, Still } from "remotion";
import { DemoVideo, FPS, INTRO_FRAMES, OUTRO_FRAMES, MAIN_FRAMES } from "./DemoVideo";
import { Thumbnail } from "./Thumbnail";

export const RemotionRoot: React.FC = () => {
  const totalFrames = INTRO_FRAMES + MAIN_FRAMES + OUTRO_FRAMES;

  return (
    <>
      <Composition
        id="UmeStudioDemo"
        component={DemoVideo}
        durationInFrames={totalFrames}
        fps={FPS}
        width={1920}
        height={1080}
      />
      <Still
        id="Thumbnail"
        component={Thumbnail}
        width={1280}
        height={720}
      />
    </>
  );
};
