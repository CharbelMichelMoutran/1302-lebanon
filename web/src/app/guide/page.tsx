import Link from "next/link";

export const metadata = { title: "How to film · 1302" };

const STEPS: [string, string][] = [
  ["Open the link in Safari or Chrome", "Not inside WhatsApp or Instagram. Tap ⋯ and choose “Open in browser”."],
  ["Mount the phone", "Use a windshield or dashboard phone holder, in the middle, behind the mirror if possible. Never hold the phone while driving."],
  ["Turn it sideways", "Landscape, with the camera facing the road. The road should fill the middle of the screen, with a strip of the car hood at the bottom."],
  ["Plug it in", "Recording uses a lot of battery. Turn off auto-lock if your phone keeps going dark."],
  ["Wait for green", "The frame turns green when GPS is ready and the angle is fine. Slightly crooked is OK."],
  ["Drive normally", "Daylight is best. Keep the windshield clean. Speed doesn't matter much; city streets and highways both work."],
  ["Tap stop, then wait", "Keep the page open until the upload reaches 100%. On mobile data it can take a while; it continues where it stopped if the signal drops."],
];

export default function Guide() {
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-2xl px-5 pb-16 pt-10 sm:px-8 sm:pt-16">
        <p className="text-xs text-muted">How to film · 7 steps</p>
        <h1 className="mt-3 font-display text-5xl leading-[0.95] tracking-tight sm:text-6xl">
          Film a drive, <em>map every board.</em>
        </h1>
        <p className="mt-5 max-w-lg text-muted">
          Your phone records the road and its GPS. We find each roadside display, put it on the map and
          check it against Decree 1302.
        </p>

        <ol className="mt-10 divide-y divide-line border-y border-line">
          {STEPS.map(([title, body], i) => (
            <li key={title} className="grid grid-cols-[3rem_1fr] gap-x-2 py-5">
              <span className="font-display text-3xl leading-none text-muted tabular-nums">{String(i + 1).padStart(2, "0")}</span>
              <div>
                <h2 className="font-medium">{title}</h2>
                <p className="mt-1 text-muted">{body}</p>
              </div>
            </li>
          ))}
        </ol>

        <div className="mt-10 flex flex-wrap items-center gap-3">
          <Link href="/record" className="btn px-5 py-3">Start recording <span aria-hidden className="font-sans text-sm">→</span></Link>
          <Link href="/map" className="btn-outline px-5 py-3">See the map</Link>
        </div>
      </div>
    </div>
  );
}
