import Link from "next/link";

export const metadata = { title: "How to film" };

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
    <div className="mx-auto max-w-xl overflow-y-auto p-6">
      <h1 className="mb-4 text-xl font-semibold">How to film a drive</h1>
      <ol className="space-y-4">
        {STEPS.map(([title, body], i) => (
          <li key={title} className="flex gap-3">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-blue-700 text-sm font-bold text-white">{i + 1}</span>
            <div>
              <h2 className="font-medium">{title}</h2>
              <p className="text-neutral-700">{body}</p>
            </div>
          </li>
        ))}
      </ol>
      <Link href="/record" className="mt-6 block rounded-xl bg-blue-700 py-4 text-center text-lg font-semibold text-white">Start recording</Link>
    </div>
  );
}
