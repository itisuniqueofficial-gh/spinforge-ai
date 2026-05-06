# Rotation Engine Notes

SpinForge AI renders every video from a deterministic frame pipeline.

- The source image is normalized once.
- The normalized object canvas is reused for every frame.
- The object is pasted at the exact canvas center.
- Frame progress uses `frame_index / total_frames`.
- The final duplicate `360°` frame is not rendered.

This prevents object jitter and makes the generated MP4 loop smoothly.
