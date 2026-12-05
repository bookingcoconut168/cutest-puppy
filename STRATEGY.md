# Strategy — Draw the Cutest Puppy

The judge is an AI that picks the cuter image at first glance, weighing
cuteness first, then craft, originality and theme fit. So the entry is
built for an instant "aww": one huge front-facing puppy face filling the
frame, oversized glossy eyes with double sparkles, rosy cheeks, a tiny
tongue peeking out, and a forehead blaze — the classic cartoon-puppy
cuteness cues, all drawn with code.

Distinctiveness (originality is judged third): the pup is not a generic
puppy — one floppy ear is cocked higher than the other, it wears a red
polka-dot bandana, a tiny yellow butterfly flutters in from the top
right on a dotted flight path, and two small hearts float beside it.
Warm cream-to-peach background with soft pastel polka dots keeps the
composition clean and the puppy the unmistakable centre of attention.

Craft: the image is rendered at 2x supersampling and box-downsampled so
edges are smooth, and the PNG is encoded by hand with the Python stdlib
only — no PIL, no network, fully deterministic across runs.
