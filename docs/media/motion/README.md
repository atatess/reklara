# Reklara pitch films

Two 1920×1080 films for the deck. Each is a single HTML page where every frame is a
pure function of time (`window.seek(t)`), rendered to MP4 with Playwright and ffmpeg.

| Film | File | Length | Use |
| --- | --- | --- | --- |
| A, DM flow | `../Reklara-film-dm.mp4` | 23 s | Lead-in to the live demo |
| B, promo | `../Reklara-film-promo.mp4` | 20 s | Opener or closer |

**Film A** is one continuous take. The Reklara wordmark squeezes into a dot, then becomes the
"Gönderini kontrol et" button. Clicking it opens the shop's drafts. The candle post is
shared to Reklara in a DM, which asks for the old price and the campaign dates. The camera
moves in on the chat so the bubbles can be read from the back of the room. The reply grows
into the Dosya card, which shows:

- a red underline under "Her Şeyde %50 İndirim" and the Düzelt stamp
- the Madde 14/1 finding
- the closest Board decision
- the blue suggested line

The film holds on the finished Dosya for about four beats. Then "Açıklamayı kopyala" turns
into Kopyalandı → Paylaşılıyor → Yayında, and the film ends back on the wordmark.

Film A sets up the live demo:

- The caption is word for word the one in `docs/demo-chat.md` ("Her Şeyde %50 İndirim! Tüm
  mumlarda geçerli, kokulu mumlar ve tütsüler hariç."), so the post the audience sees in the
  film is the one you then check live.
- The Board decision card shows the same case the bot cites in its "Benzer karar" line.
  Meeting 363, 13 Kasım 2025, decision 24 (`data/raw/text/rk_363.txt`) was about a
  "Her Şeyde %50 İndirim" campaign: the shop left out the kokulu mum and tütsü exclusions and
  the campaign dates, and the Board ordered the ads stopped (durdurma).
- The advertiser is a sole trader, so the film leaves out their name. The live bot shows it.

**Film B** follows a 10-bar structure:
1. The hook.
2. The composer.
3. A wall of shop posts with a scan line, where two posts get a Düzelt mark and one a Kontrol et mark.
4. The three bands as big type.
5. A 3D carousel.
6. The phone next to a panel that flips into the result.
7. Three stats.
8. The ticker "Gönder · Düzelt · Yayınla".
9. The logo.

## Credits

The structures are adapted from two prompts on [Prompt Motion](https://prompt-motion.com/) by
@twoclipping:

- [Photo print app launch film](https://prompt-motion.com/twoclipping-221cab), the basis for film A
- [UGC ad generator promo](https://prompt-motion.com/twoclipping-6dd14e), the basis for film B

The site says prompts belong to their creators and states no licence. The code here is our
own, so credit @twoclipping wherever the films are shown publicly.

Changes for Reklara:

- The "İşaret" look from `web/` replaces liquid glass and neon: red pen = Düzelt, yellow
  highlighter = Kontrol et, blue pencil = what Reklara wrote, no mark = Bulgu yok, no green.
- The fonts (Bricolage Grotesque, Figtree) and colours come from `web/assets`.
- The shops (`@ornek.mumatolyesi`, `@ornek.sabunevi`) are fictional, and the photos come from
  the web app's generated set.
- No platform logos appear. The DM is a generic chat.

## Numbers on screen (film B)

- **99.339 TL**, the lower bound of ad fines in 2026. Source: `docs/small-sellers.md`, which
  cites the Ministry of Trade notice. Check it against the notice before presenting.
- **4.507**, the Board decisions parsed in our dataset (`data/dataset/citation_audit.json`,
  see `docs/status.md`).
- **1 DM**, the product flow, not a measurement.

The 8 Oct "161 files, 136 violations, 17.2M TL" figures from the old pitch outline are left
out on purpose, because they were never checked against the bulletin.

## Edit and re-render

On-screen text lives in the HTML. Timings are in the `T` object near the top of each script,
on a 120 BPM grid where one beat is 0.5 s.

```sh
cd docs/media/motion
npm install                     # Playwright and a bundled ffmpeg
npx playwright install chromium
node render.mjs film-a.html --stills 3,9.5,16.8 --sheet probe/check.jpg   # check frames
npm run render:a                # → ../Reklara-film-dm.mp4   (60 fps, 4 subframes blended for motion blur, 16 on the fast moves)
npm run render:b                # → ../Reklara-film-promo.mp4
```

The `--hi` ranges in `render:a` cover four fast moves in film A: the tiles flying off, the
phone pushing out as the Dosya opens, the Dosya dropping away after the copy click, and the
flood. Four subframes leave visible stepped copies on those moves. If you move them in `T`,
move the ranges in `package.json` to match.

## Sound (film A)

`../Reklara-film-dm-sound.mp4` is film A with music and sound effects. It is the one film
committed to git, because the deck plays it. The silent MP4 stays on Drive, for rooms without
audio.

- **Music.** A 24 s instrumental at 120 BPM, made with ElevenLabs Music v2.5 through
  Higgsfield (6 Dec, 3.49 credits). The file is `audio/music.mp3`, which is not committed, so
  get it from Drive. Higgsfield's free plan may not cover commercial use, so check its terms
  before the film goes anywhere public.
- **Fitting.** `beats.mjs` measured the track at 119.95 BPM with its beats 35 ms late.
  `sound.mjs` shifts it 30 ms so every kick lands within 10 ms of the film's beats. It then
  shapes the track around the story:
  - 16–18.5 s: the highs and the bass are filtered out while the Dosya holds.
  - 18.5 s: the filter opens from the copy click, with a noise riser.
  - Just before 20.0 s: a quarter-beat of silence.
  - 20.0 s: the drop on "Yayında ✓".
  - 22.0 s: the band cuts after the final downbeat and the reverb rings out.
- **Effects.** All of them are synthesized in `sound.mjs`, at the times in the film's `T`
  object:
  - clicks
  - pops
  - pen and highlighter strokes
  - the stamp knock
  - paper swishes
  - typing ticks
  - whooshes
  - the impact on the drop
  - chimes in the track's key (A minor, detected from the track)
- **Level.** −14 LUFS integrated, true peak about −1.6 dBTP: one gain for the whole film, then
  a look-ahead limiter at −2.3 dBFS.

After changing film A's timing, re-render it, then run `npm run sound:a`. To look at another
track, run `node beats.mjs track.mp3` first; it prints the tempo, the beat phase and a loudness
map.

To put a ready-made 120 BPM track under film B (for example one from Mixkit that is licensed
for commercial use), use:

```sh
node_modules/ffmpeg-static/ffmpeg.exe -i ../Reklara-film-promo.mp4 -i track.mp3 \
  -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -shortest \
  -af "afade=t=out:st=18.5:d=1.5,loudnorm=I=-14" ../Reklara-film-promo-music.mp4
```

`node_modules/` and `probe/` are ignored by the local `.gitignore`. The silent film A and film
B sit in `docs/media/` and are not committed, so share them through Drive. After changing film
A, commit the new `Reklara-film-dm-sound.mp4` so the deck plays the current cut.
