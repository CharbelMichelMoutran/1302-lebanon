# Capture guide: recording road footage

## Mount
- Phone in a stand **just behind the windshield**, centered (behind the rear-view mirror is ideal: it doesn't block the driver's view).
- **Landscape.** Which way round doesn't matter as long as the preview shows the road upright. Put the **lens as close to the glass as possible** to avoid dashboard reflections, and check the stand and wipers don't cover it.
- **Aim:** horizon slightly **below the middle** of the frame. Road in the bottom part, plenty of room above for rooftop boards and unipoles. Hood/dashboard at most a thin strip at the bottom.
- Clean the glass, inside and out.

## Open Camera settings (Android)
- Grant **location** permission; phone GPS on.
- Settings → Location → **Store location data: on**.
- Settings → Video → **Video subtitles: on**. This writes a `.srt` file with GPS once per second next to each video.
- Settings → Video → **Resolution: 4K** if available (else 1080p), **30 fps**, **stabilization on**.
- Settings → Video → **Max file size**: set **"restart on max filesize"** so long recordings don't stop.
- Focus: continuous video (or infinity). Exposure: auto.
- **Audio off** if the option exists (privacy; we don't need it).
- **Lock orientation to landscape** (camera controls / preview settings), so the video doesn't flip on bumps.

## iPhone (the user's setup)
Open Camera doesn't exist on iOS. Two apps at once:
- **GPS:** a GPX logger app (e.g. Open GPX Tracker, free and open source; any app that exports GPX works). Location permission **"Always"** so it logs in the background. **Start the logger first, then the camera; stop the camera, then the logger.** Same phone clock means video and GPS match by timestamp.
- **Video:** the built-in Camera app. Settings → Camera: **4K at 30 fps** (or 1080p 30), **Formats: Most Compatible** (H.264), **HDR Video: off**. No Action Mode or Cinematic. Audio is stripped during processing.
- **Test:** 1 minute, export the GPX, and check it has `<trkpt lat=... lon=...>` points with times.

## Portrait mount (the user's only stable position)
Portrait works; frames are rotated upright in processing. At 1× portrait the view is narrow (about 40° horizontally), so roadside displays leave the frame early. **Prefer 0.5× (ultra-wide) in portrait**: about as wide as 1× landscape, and taller (rooftops, unipoles), at the cost of fewer pixels on distant boards and some edge distortion. Tap 0.5 before recording (Lock Camera keeps it there). First drive (IMG_2603, 2026-12-15) was 1× portrait; next, compare 0.5× on the same road.

## Dashboard mount (raised stand)
OK, and it matches the Mapillary viewpoint. **Use the same position on every drive.** Lens close to the glass; a dark cloth under the phone cuts dashboard reflections. Tilt so the hood is at most a thin strip. The dashboard is the hottest spot: keep the phone shaded and plugged in.

## Before the first real drive
Record a **1-minute test**. In `DCIM/OpenCamera/` check for a video **and** a `.srt` with the same name, containing latitude/longitude lines. No `.srt` means no GPS: fix that first.

## Driving
- **Never touch the phone while driving.** Start before leaving, stop after parking; better, a passenger handles it.
- **Daylight**, sun **behind** you where possible (backlight is a known failure case).
- Display-dense streets, ideally in the mayor's municipality. Normal, steady speed. Cover **both directions** of each street.
- Plug the phone into power. Keep it out of direct sun: **overheating stops recording**.
- 4K uses a lot of space: free several GB beforehand.
- Afterwards, jot down roughly where and when you drove.

## Privacy
Footage contains faces and plates. Fine for internal processing; blur before publishing anything.
