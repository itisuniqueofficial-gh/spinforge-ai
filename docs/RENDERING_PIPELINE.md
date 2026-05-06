# Rendering Pipeline Notes

The rendering flow is:

1. Validate upload and settings.
2. Normalize the image/object once.
3. Generate PNG frames in `outputs/frames/<job_id>/`.
4. Encode frames to H.264 MP4 with FFmpeg.
5. Fall back to OpenCV MP4 encoding if FFmpeg fails.
6. Delete temporary frames.
