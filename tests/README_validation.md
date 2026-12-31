# Technical validation — sonification research (synthetic data)

CSV inputs are synthetic, not LSST observational data. Each has 3 columns: MJD, Y, reported positive or zero error. Upload through the app and choose filter/instrument/Flux checkbox indicated below. DO NOT load unrelated groups simultaneously: shared-mode pooling changes reference/scale.

## Test A — Baseline independent mappings and MJD timing
Load 01_baseline_g_piano.csv as **g / Piano / magnitude**, and 02_baseline_r_guitar.csv as **r / Acoustic guitar / magnitude**. Choose **Baseline**, default register offsets 0. For g: median 20, min spacing .1, min positive error .05, s_B=.1 Y/semitone; MIDI [60,61,60,59,60]. For r: median 19, s_B=.1, MIDI [62,63,62,61,62]. Both occupy the same real MJD timeline: r events occur +0.5, +1.5, +3, +4.5, +5.5 relative to MJD 60000, while g events occur at 0, 1, 2, 4, 5. At temporal scale 1 day/audio second these are the audio event onsets in seconds. The g/r physical-magnitude offsets are NOT preserved on one common baseline MIDI scale.

## Test B — fractional MIDI and audible detune
CLEAR ALL previous curves, load 03_detune_g_piano.csv as **g / Piano / magnitude** and choose Baseline. Median Y=20.15, smallest positive spacing .05, positive min error .10 -> s_B=.10. Predicted original MIDI: Y=20 -> 61.5, Y=20.10 -> 60.5, Y=20.15 -> 60, Y=20.20 -> 59.5, Y=20.30 -> 58.5. For MIDI 60.5, nearest MIDI note 61 and detune = -50 cents. Reference pitch f(60.5) about 269.29 Hz. Check the display, then use a recorded note spectrum or comparison against a separate tuning source to verify actual sampler detune. Beware boundaries such as x.5: JS Math.round rounds upward (e.g. 60.5 to 61).

## Test C — Full-range, min–max limits
CLEAR, load 04_fullrange_g_piano.csv as **g / Piano / magnitude** and select Full-range. Min Y=18, max=22, piano MIDI 21..108, step s_FR=4/87 Y/semitone. Expected raw MIDI for Y [18,19,19.5,20,22]: [108,86.25,75.375,64.5,21]. All original values stay in the melodic register. Interactively fine-tuning end-point Y values beyond 18 or 22 may cause percussion (if the error permits).

## Test D — Shared Register-fit across filters
CLEAR, load 05_shared_g_piano.csv as g/Piano/magnitude and 06_shared_r_guitar.csv as r/Acoustic guitar/magnitude, select Shared Register-fit. Check: one pooled median maps to raw MIDI 72; all datasets have same computed Y/semitone; each dataset's ORIGINAL Y 5th and 95th percentile, when mapped to raw MIDI then shifted by its own constant 12*k, must lie in instrument MIDI range [21,108] for piano or [40,84] for guitar. For any two original values, raw pitch difference MUST equal -(Y1-Y2)/s_SRF, regardless of filter. Sounding MIDI can differ due to octave shifts; do not compare audible absolute notes without shifts. All events retain their original MJD time onsets.

## Test E — Zero variance, zero errors (fallback)
CLEAR, load 07_edge_constant_g.csv as g/Piano/magnitude. Baseline has zero distinct positive Y differences and no positive errors; code fallback s=max((max-min)/24,0.01)=0.01. All pitches equal anchor C4 MIDI 60. In Full-range, all pitches are piano midpoint (21+108)/2=64.5. This is an explicit implementation edge rule not shown in the regular analytical formulas.

## Test F — Sub-picounit separation threshold
CLEAR, load 08_edge_tiny_spacing_g.csv as g/Piano/magnitude. Difference 5e-13 is <=1e-12 and ignored for choosing minimum positive spacing. Larger separation ~0.01 determines s_B around 0.01; the tiny original Y separation is still included as a value, not removed from the data. At 20+5e-13, displayed raw pitch differs negligibly from 20. Javascript IEEE double representation may slightly perturb last digits.

## Test G — Flux reverses mapping direction
CLEAR, load 09_flux_g_piano.csv as g/Piano/**check Flux**. Baseline min positive spacing 1; min positive error 2; scale=2 Y/semitone, median=102 -> MIDI [59,59.5,60,60.5,61]. Bright/higher flux yields higher pitch. Do not mix flux and magnitude in Shared Register-fit.

## Notes
- Change note length independently of audio onset time.
- The table's detune cents are computed even if the runtime sampler cannot apply detune. On the audio status panel look for 'fine pitch adjustment unavailable for ...'; in the browser console inspect errors/warnings.
- A per-instrument sample may have prominent overtones; FFT maximum is not necessarily the fundamental note.
- Excluded rows must leave original CSV unchanged, but re-compute mapping statistics for the included subset.
- Independent validation of shared numerical minimum requires comparing code's selected s_SRF against a search over slightly smaller and larger candidate scales.
