# Stage 2 cry-cause classifier (not implemented)

This directory is a plan for Roadmap task A6. It contains no code, no weights,
and no metrics. AuraGuard does not train, serve, or score a cry-cause model.
The on-device check still only answers whether a sound is a cry.

Nothing in the cited papers or the Kaggle notebook is an AuraGuard result.
Do not copy their accuracy or F1 figures into the README, the evaluation
report, or the hackathon form.

## Two stages

Stage 1 stays where it is. The AI baby sketch (`firmware/esp32_baby_unit_ai`)
classifies cry versus other sound from 2 kHz bursts. The flashed v2 baby
sketch (`firmware/esp32_baby_unit_v2`) does not run that classifier; it uses
its microphone threshold and sends `CRY`. Neither sketch will grow a
five-class cause model.

Stage 2, when it is built, runs in this directory on the Python server. The
planned input is 16 kHz audio from a room microphone or a future I2S
microphone. The output is a non-diagnostic note for `server/care/`. It must
not set the risk tier or the disclaimer, and it stays out of the risk rules
until a clinician agrees how a pain label may be used.

## Dataset

Selected public corpus: Donate a Cry (`donateacry_corpus`). The Kaggle
listing is
[Infant cry audio corpus](https://www.kaggle.com/datasets/warcoder/infant-cry-audio-corpus/data).
The upstream repository is
[gveres/donateacry-corpus](https://github.com/gveres/donateacry-corpus),
cleaned folder `donateacry_corpus_cleaned_and_updated_data`.
The publisher lists 457 `.wav` files in five class folders:

| Class | Files |
| --- | ---: |
| hungry | 382 |
| discomfort | 27 |
| tired | 24 |
| belly_pain | 16 |
| burping | 8 |
| **Total** | **457** |

Hungry is 382/457 of the clips (83.7% to one decimal place). The cleaned-folder
note says those WAVs were converted to 8 kHz. This repository has not
downloaded or recounted them, so those figures are the publisher's, not a
measurement made here. Labels were entered by the app contributors. They are
not a clinical review. The database is under the
[Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1.0/)
and the contents under the
[Database Contents License 1.0](https://opendatacommons.org/licenses/dbcl/1.0/).

Each filename encodes
`<app_instance_uuid>-<timestamp>-<version>-<gender>-<age>-<reason>`.
The upstream note says the UUID is an app install, not a verified infant id.
The planned split groups on that UUID with `StratifiedGroupKFold`, so one
install cannot sit in both a training fold and a test fold. The splitter is
not written.

An optional table,
[donateacrycorpusfeaturesdataset](https://www.kaggle.com/datasets/bhoomikavalani/donateacrycorpusfeaturesdataset),
is only for a quick tabular check. Raw audio remains the training set, so
augmentation can stay inside the training fold and the features can match a
later 16 kHz room-mic path. The table is not downloaded.

Do not commit the audio. `data/donateacry_corpus/` is listed in `.gitignore`.

Download locally, then check the five counts before any training:

```bash
git clone --depth 1 https://github.com/gveres/donateacry-corpus.git
# Copy only donateacry_corpus_cleaned_and_updated_data into data/donateacry_corpus/
# Leave that directory untracked.
```

Training has to pick one sample rate. The paper below extracts 13 MFCCs at
16 kHz, while the cleaned files are described as 8 kHz. The resample is not
written yet.

## Baselines to build later

Compare these three. Do not treat any published score as ours.

1. Tayyip Ozcan and Hafize Gungor (2025), "Baby Cry Classification Using
   Structure-Tuned Artificial Neural Networks with Data Augmentation and MFCC
   Features", *Applied Sciences* 15(5), 2648.
   [doi:10.3390/app15052648](https://doi.org/10.3390/app15052648).
   Their feature step uses 13 MFCCs with the sample rate set to 16 kHz. The
   network they describe starts with five hidden layers and grid-searches the
   architecture, and the output activation is LogSoftmax.
2. Log-Mel spectrogram plus a 2D-CNN, from the reference notebook
   <https://www.kaggle.com/code/warcoder/classifying-infant-cry-type/notebook>.
   Store spectrograms as raw float32 arrays. Before that notebook can be our
   baseline, our implementation still has to: remove the lossy PNG round-trip,
   replace the RandomFourierFeatures output mismatch with Softmax, use
   grouped stratified splits, augment inside the training fold only, and report
   Macro-F1. None of that code is in this repository.
3. Mohammed Hammoud, Melaku N. Getahun, Anna Baldycheva, and Andrey Somov
   (2024), "Machine learning-based infant crying interpretation", *Frontiers
   in Artificial Intelligence* 7:1337356
   ([PMC10882089](https://pmc.ncbi.nlm.nih.gov/articles/PMC10882089/)).
   They extract 20 MFCCs, zero-crossing rate, and RMS, and they compare
   classical classifiers including Random Forest. The lightweight baseline
   to implement is Random Forest on 20 MFCCs plus ZCR and RMS. Their clips
   were resampled to 22050 Hz. That setup is not reproduced here.

Stage 1, separately, may later retrain cry-versus-noise with
[ESC-50](https://github.com/karolpiczak/ESC-50) domestic non-cry clips
(CC BY-NC 3.0) as negatives and downsampled Donate a Cry clips as positives.
That retrain is Roadmap A3. It is not downloaded and not trained. Leave
ESC-50's crying-baby class out of the negative set. `data/esc50/` is
git-ignored.

## Evaluation rules (not run)

- `StratifiedGroupKFold` across the five classes, grouped by the
  app-instance UUID in the filename.
- Audio augmentation only inside the training fold of each split, so an
  augmented copy cannot sit in the test fold. The optional feature table
  cannot take that augmentation, which is why raw audio stays primary.
- Class-weighted loss, because hungry is most of the corpus.
- Report Macro-F1 and recall for every class. Accuracy alone hides the four
  small classes.
- The grouped splitter is not built. The UUID is an install id, not a
  verified infant id.
- No result from this protocol exists. `evals/run_eval.py` has no cry-cause
  suite, and `server/requirements-audio.txt` does not exist yet.

See [Roadmap A6](../../../docs/ROADMAP.md).
