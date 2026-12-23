import Image from "next/image";
import Link from "next/link";
import attributes from "@/lib/attributes.json";
import MiniMap from "@/components/story/MiniMap";
import RevealSlider from "@/components/story/RevealSlider";
import SpinBadge from "@/components/story/SpinBadge";

// The story page: what Decree 1302 is, the problem, how the pipeline works, what it can and can't
// check, the tools, how to read the map, then "Open the map". Every legal claim comes from
// docs/legal-sources.md; photos are our own drive frames with the detector's boxes (plates cropped out).

export const metadata = { title: "1302 · Roadside displays in Lebanon" };

// plain-words version of each article the code checks (keys match rules.ARTICLES)
const CHECKED: Record<string, string> = {
  "1302 Art. 4-4": "Ads on lighting, electricity or phone poles, or on trees",
  "1302 Art. 4-5": "Ads above bridges or at tunnel entrances",
  "1302 Art. 4-7": "Ads on a traffic sign, or blocking one",
  "1302 Art. 4-9": "Ads inside a roundabout",
  "Traffic Law 243 Art. 53-2": "Ads hung over the road",
  "1302 Art. 13": "Large board without the owner's name and licence number",
  "1302 Art. 15-2": "Damaged board (maintenance)",
  "1302 Art. 15-1/15-2": "Leaning board (storm resistance, maintenance)",
  "1302 Art. 15-6": "Bare structure left after a board was removed",
};

const STEPS: [string, string, string][] = [
  ["Film", "Anyone mounts a phone on the windshield and records a drive from this website. The phone logs GPS once a second.", "Browser recorder, resumable upload"],
  ["Detect", "A detector finds every fixed display in each frame: billboards, posters on poles, banners, signs.", "PyTorch · YOLO, trained on Mapillary Vistas + our own labeled frames"],
  ["Track", "The same board appears in dozens of frames. Tracking links them so one board counts once.", "ByteTrack"],
  ["Place", "Each board gets the car's GPS position at the frame where it looks largest. A later drive on the same road matches boards one-to-one instead of duplicating them.", "PostGIS · Hungarian matching"],
  ["Describe", "An AI model looks at the best photo of each board, with its box drawn, and answers fixed questions: what is it, what is it mounted on, what does it show, what condition is it in.", "GPT-6.3 Astra"],
  ["Check", "Plain code turns those answers into flags, one tested rule per article. A flag means “possible violation, needs review”. A person decides.", "Python rules · pytest"],
];

const TOOLS: [string, string][] = [
  ["Python + PyTorch", "Detector training and the processing pipeline"],
  ["Ultralytics YOLO + ByteTrack", "Finding boards and counting each one once"],
  ["Roboflow", "Labeling our Lebanese test set and drive frames"],
  ["GPT-6.3 Astra", "Describing each board from its photo"],
  ["Supabase · Postgres + PostGIS", "Boards, sightings, flags, photos, live updates"],
  ["Docker on Google Cloud Run", "The worker that processes each uploaded drive"],
  ["Next.js + MapLibre on Vercel", "This website, the recorder and the map"],
  ["OpenFreeMap · OCHA boundaries", "Base map and Lebanese administrative areas"],
];

const GALLERY: [string, string, string, number, number][] = [
  ["/story/lamppost-close.jpg", "Poster on a lamppost", "Possible violation of Art. 4-4", 1800, 937],
  ["/story/pole-median.jpg", "Poster on a pole in the median", "Possible violation of Art. 4-4", 1800, 1012],
  ["/story/bridge.jpg", "Boards on a pedestrian bridge", "Possible violation of Art. 4-5, needs review", 1800, 868],
  ["/story/billboard.jpg", "Billboard on its own pole", "Checked for damage, leaning and the owner label", 1800, 911],
];

function Eyebrow({ children }: { children: React.ReactNode }) {
  return <p className="text-[11px] uppercase tracking-[0.12em] text-muted">{children}</p>;
}

function Arrow() {
  return <span aria-hidden className="font-sans text-sm">→</span>;
}

export default function Story() {
  return (
    <div className="h-full overflow-y-auto">
      {/* hero: thesis + the most typical sight, a poster tied to a lamppost */}
      <section className="mx-auto grid max-w-6xl gap-10 px-5 pb-16 pt-12 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] lg:items-center lg:pt-20">
        <div className="grid gap-6">
          <Eyebrow>Decree 1302 of 15 January 2015 · Lebanon</Eyebrow>
          <h1 className="text-balance font-display text-5xl leading-[0.98] tracking-tight sm:text-6xl lg:text-7xl">
            Every board on the road, <em className="border-b-4 border-signal">checked against the law.</em>
          </h1>
          <p className="max-w-lg text-lg text-muted">
            Film a drive with a phone. 1302 finds each roadside display, puts it on a map, and flags the ones
            that may break Decree 1302, for a person to review.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link href="/map" className="btn px-5 py-3">Open the map <Arrow /></Link>
            <Link href="/guide" className="btn-outline px-5 py-3">How to film</Link>
          </div>
        </div>
        <figure className="relative grid gap-2">
          <RevealSlider raw="/story/hero-raw.jpg" boxed="/story/hero.jpg" alt="A street with a furniture poster tied to a lamppost and a food ad on a bridge" width={1800} height={954} />
          <figcaption className="text-xs text-muted lg:pr-32">Drag the yellow handle. Detector output on one of our test drives in the Bekaa.</figcaption>
          <SpinBadge className="absolute -bottom-14 -right-8 hidden lg:block" />
        </figure>
      </section>

      {/* the decree */}
      <section className="border-t border-line">
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 sm:px-8 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
          <div className="grid content-start gap-4">
            <Eyebrow>The law</Eyebrow>
            <h2 className="text-balance font-display text-4xl leading-tight sm:text-5xl">A clear law that nobody checks.</h2>
          </div>
          <div className="grid gap-5 text-[17px] leading-relaxed">
            <p>
              Decree 1302 regulates all outdoor advertising in Lebanon in 19 articles: where boards may stand, who
              licenses them, what they must display, and how they are maintained. Article 4 lists fifteen places
              where ads of all kinds are banned, from lighting poles and trees to bridges, roundabouts and the
              surroundings of traffic signs.
            </p>
            <blockquote className="grid gap-2 border-l-2 border-signal py-1 pl-5">
              <p lang="ar" dir="rtl" className="text-right text-2xl">على اعمدة الانارة والكهرباء والهاتف والاشجار</p>
              <p className="text-sm text-muted">Art. 4-4: no ads “on lighting, electricity and telephone poles, and on trees”.</p>
            </blockquote>
            <p className="text-muted">
              The decree is officially in force, yet so rarely enforced that road-safety advocates call it “the suspended decree”. Posters go up on
              poles, boards lean over roads, and when a storm hits, some fall: onto a bus in Dora in 2020, onto a
              car on the Rmeileh highway in 2023.
            </p>
          </div>
        </div>
      </section>

      {/* the problem */}
      <section className="bg-ink text-white">
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 sm:px-8 lg:grid-cols-2 lg:items-center">
          <div className="grid gap-5">
            <p className="text-[11px] uppercase tracking-[0.12em] text-white/60">The problem</p>
            <h2 className="text-balance font-display text-4xl leading-tight sm:text-5xl">A municipality can’t enforce what it can’t see.</h2>
            <p className="text-lg text-white/75">
              No town has a list of the boards on its streets. Walking every road with a clipboard doesn’t scale,
              and satellite photos can’t see a poster on a pole. So we started where a mayor pointed us: the
              boards along the roads, seen from a car.
            </p>
            <p className="text-lg text-white/75">
              1302 is a free first-pass audit. It doesn’t judge anything. It shows where to look, with a photo and
              the article that may apply.
            </p>
          </div>
          <figure className="grid gap-2">
            <Image src="/story/lamppost-close.jpg" alt="Close-up of a furniture poster mounted on a lamppost, inside a yellow detection box" width={1800} height={937} className="w-full rounded-md" />
            <figcaption className="text-xs text-white/60">A furniture ad on a lamppost: the case Art. 4-4 was written for.</figcaption>
          </figure>
        </div>
      </section>

      {/* how it works: a real sequence, so numbered */}
      <section>
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 sm:px-8">
          <div className="grid max-w-2xl gap-4">
            <Eyebrow>How it works</Eyebrow>
            <h2 className="text-balance font-display text-4xl leading-tight sm:text-5xl">From a drive to a map of flags.</h2>
            <p className="text-muted">The AI describes. Code decides. A person reviews.</p>
          </div>
          <ol className="grid gap-x-10 border-t border-line sm:grid-cols-2 lg:grid-cols-3">
            {STEPS.map(([title, body, tool], i) => (
              <li key={title} className="grid content-start gap-2 border-b border-line py-6">
                <span className="font-display text-3xl leading-none text-muted tabular-nums">{String(i + 1).padStart(2, "0")}</span>
                <h3 className="font-display text-2xl">{title}</h3>
                <p className="text-[15px]">{body}</p>
                <p className="text-xs text-muted">{tool}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* detections */}
      <section className="border-t border-line bg-wash">
        <div className="mx-auto grid max-w-6xl gap-8 px-5 py-16 sm:px-8">
          <div className="grid max-w-2xl gap-4">
            <Eyebrow>What the detector sees</Eyebrow>
            <h2 className="text-balance font-display text-4xl leading-tight sm:text-5xl">Real frames, real boxes.</h2>
            <p className="text-muted">
              Frames from one of our drives, with the model’s boxes in yellow. It also boxes shop signs and misses
              some distant boards, which is why every result goes to a person.
            </p>
          </div>
          <div className="grid gap-6 sm:grid-cols-2">
            {GALLERY.map(([src, title, verdict, w, h]) => (
              <figure key={src} className="grid content-start gap-2.5">
                <Image src={src} alt={`${title}, inside a yellow detection box`} width={w} height={h} className="aspect-[16/9] w-full rounded-md object-cover" />
                <figcaption className="grid gap-0.5">
                  <span className="font-display text-xl">{title}</span>
                  <span className="text-sm text-muted">{verdict}</span>
                </figcaption>
              </figure>
            ))}
          </div>
        </div>
      </section>

      {/* what can and can't be checked */}
      <section className="border-t border-line">
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 sm:px-8 lg:grid-cols-2">
          <div className="grid content-start gap-4">
            <Eyebrow>Checked automatically</Eyebrow>
            <h2 className="font-display text-3xl sm:text-4xl">From the photo</h2>
            <ul className="divide-y divide-line border-y border-line">
              {attributes.articles.map((a) => (
                <li key={a} className="grid gap-0.5 py-3 sm:grid-cols-[9.5rem_1fr] sm:gap-4">
                  <span className="text-sm tabular-nums text-muted">{a.replace("1302 ", "").replace("Traffic Law 243 ", "Traffic Law ")}</span>
                  <span>{CHECKED[a] ?? a}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="grid content-start gap-4">
            <Eyebrow>Not checked, and why</Eyebrow>
            <h2 className="font-display text-3xl sm:text-4xl">Needs more than a photo</h2>
            <ul className="divide-y divide-line border-y border-line">
              {Object.entries(attributes.not_checkable as Record<string, string>).map(([a, why]) => (
                <li key={a} className="grid gap-0.5 py-3 sm:grid-cols-[9.5rem_1fr] sm:gap-4">
                  <span className="text-sm tabular-nums text-muted">{a.replace("1302 ", "").replace("Traffic Law 243 ", "Traffic Law ")}</span>
                  <span className="text-muted">{why}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* tools */}
      <section className="border-t border-line">
        <div className="mx-auto grid max-w-6xl gap-8 px-5 py-16 sm:px-8">
          <div className="grid max-w-2xl gap-4">
            <Eyebrow>Built with</Eyebrow>
            <h2 className="font-display text-4xl leading-tight sm:text-5xl">The tools</h2>
          </div>
          <dl className="grid gap-x-10 border-t border-line sm:grid-cols-2 lg:grid-cols-4">
            {TOOLS.map(([name, job]) => (
              <div key={name} className="grid content-start gap-1 border-b border-line py-5">
                <dt className="font-display text-xl">{name}</dt>
                <dd className="text-sm text-muted">{job}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      {/* reading the map */}
      <section className="border-t border-line">
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 sm:px-8 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
          <div className="grid content-start gap-4">
            <Eyebrow>Using the map</Eyebrow>
            <h2 className="text-balance font-display text-4xl leading-tight sm:text-5xl">Zoom to your town. Click a dot.</h2>
          </div>
          <ul className="grid gap-5 text-[17px]">
            <li className="grid grid-cols-[1.25rem_1fr] gap-3">
              <span className="mt-2 h-3 w-3 rounded-full bg-[#d92d20]" aria-hidden />
              <span><b className="font-medium">Red:</b> a possible violation that needs review. The panel shows the photo, the article and the AI’s reason.</span>
            </li>
            <li className="grid grid-cols-[1.25rem_1fr] gap-3">
              <span className="mt-2 h-3 w-3 rounded-full bg-[#2563eb]" aria-hidden />
              <span><b className="font-medium">Blue:</b> nothing found in the articles we can check. That doesn’t mean the board is licensed.</span>
            </li>
            <li className="grid grid-cols-[1.25rem_1fr] gap-3">
              <span className="mt-2 h-3 w-3 rounded-full bg-[#9aa4ae]" aria-hidden />
              <span><b className="font-medium">Grey:</b> just found, not described yet.</span>
            </li>
            <li className="grid grid-cols-[1.25rem_1fr] gap-3 text-muted">
              <span aria-hidden />
              <span>Use “Search the map” in plain words, like <i>“posters on poles in Zahle”</i>. Each board keeps its history: when it was first and last seen, and when its ad changed.</span>
            </li>
          </ul>
          <div className="lg:col-span-2"><MiniMap /></div>
        </div>
      </section>

      {/* final call */}
      <section className="bg-ink text-white">
        <div className="mx-auto grid max-w-6xl gap-6 px-5 py-20 sm:px-8">
          <h2 className="max-w-3xl text-balance font-display text-5xl leading-[1.02] sm:text-6xl">
            See what’s on the roads.
          </h2>
          <div className="flex flex-wrap gap-3">
            <Link href="/map" className="btn !bg-white px-5 py-3 !text-ink hover:!bg-wash">Open the map <Arrow /></Link>
            <Link href="/record" className="btn-outline px-5 py-3 !text-white ![box-shadow:inset_0_0_0_1px_rgb(255_255_255/0.6)] hover:!bg-white/10">Record a drive</Link>
          </div>
          <p className="max-w-2xl pt-6 text-sm text-white/60">
            Every flag is a candidate for human review, never a legal finding. Article text from Decree 1302 (Official
            Gazette no. 4, 22 January 2015) and Traffic Law 243/2012.{" "}
            <a href="https://lebaneselegislation.com/en/decree/239471/" className="underline underline-offset-2 hover:text-white" target="_blank" rel="noreferrer">Read the decree</a>.
          </p>
        </div>
      </section>
    </div>
  );
}
